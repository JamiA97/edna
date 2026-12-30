"""Evaluate declarative engineering checks against immutable run evidence."""

import hashlib
import json
from collections import Counter
from sqlite3 import Connection

from . import __version__, queries, records, units
from .schemas import Problem

FORMAT = "edna.validation.v1"
LIMITS = {"min", "max", "target", "abs_tol", "rel_tol", "max_drop", "max_rise"}


def _validate_rules(rules):
    if rules.keys() - {"checks", "name", "require_inputs", "require_outputs"}:
        raise ValueError("Unknown rules field")
    checks = rules.get("checks", [])
    if not isinstance(checks, list) or len(checks) > 100:
        raise ValueError("Supply at most 100 checks")
    for flag in ("require_inputs", "require_outputs"):
        if flag in rules and type(rules[flag]) is not bool:
            raise ValueError(f"Expected boolean {flag}")
    if "name" in rules and (
        not isinstance(rules["name"], str) or not rules["name"].strip()
    ):
        raise ValueError("Expected nonempty rules name")
    if not checks and not (rules.get("require_inputs") or rules.get("require_outputs")):
        raise ValueError("Require checks or explicit file evidence")
    for rule in checks:
        if not isinstance(rule, dict) or rule.keys() - LIMITS - {
            "metric",
            "unit",
            "severity",
        }:
            raise ValueError("Unknown or malformed metric check")
        if not isinstance(rule.get("metric"), str) or not rule["metric"].strip():
            raise ValueError("Every check needs a metric name")
        units.parse(rule.get("unit"))
        if rule.get("severity", "error") not in ("error", "warning"):
            raise ValueError("Choose error or warning severity")
        for key in LIMITS & rule.keys():
            if key == "target" and rule[key] == "baseline":
                continue
            value = units.number(rule[key])
            if key in ("abs_tol", "rel_tol", "max_drop", "max_rise") and value < 0:
                raise ValueError(
                    "Tolerances and regression allowances must be nonnegative"
                )
        if "min" in rule and "max" in rule and rule["min"] > rule["max"]:
            raise ValueError("min exceeds max")
        if "target" not in rule and {"abs_tol", "rel_tol"} & rule.keys():
            raise ValueError("Tolerances require a target")
        if rule.get("rel_tol") and units.parse(rule["unit"]).offset:
            raise ValueError("Use absolute tolerances for offset temperature units")


def _baseline(conn, run, key):
    if key == "accepted":
        if not run["project"]:
            raise ValueError("An accepted baseline requires a project")
        notes = records.notes(
            conn,
            {
                "project": run["project"],
                "kind": "baseline",
                "review": "accepted",
                "state": "current",
                "limit": 1,
            },
        )["items"]
        if not notes or not notes[0]["run"]:
            raise Problem(
                "BASELINE_NOT_FOUND", "Link the current accepted baseline to a run"
            )
        key = notes[0]["run"]
    base = records.run_detail(conn, key)
    if not run["project"] or base["project"] != run["project"] or key == run["id"]:
        raise ValueError("Choose a different baseline run from the same project")
    if base["status"] != "success":
        raise ValueError("Baseline run must have succeeded")
    return base


def _files(conn, run, rules, source):
    results = []
    for role in ("input", "output"):
        if rules.get("require_" + role + "s") and not any(
            f["role"] == role for f in run["files"]
        ):
            results.append(
                {
                    "kind": "file",
                    "source": source,
                    "role": role,
                    "status": "inconclusive",
                    "code": "MISSING_" + role.upper(),
                }
            )
    for file in run["files"]:
        row = queries.resolve(conn, file["dna"])
        state = queries.check(conn, row)
        ok = state["integrity"] == "verified" and state["observed_hash"] == file["hash"]
        result = {
            "kind": "file",
            "source": source,
            **file,
            **state,
            "status": "pass" if ok else "fail",
        }
        if not ok:
            result["code"] = "STALE_EVIDENCE"
        results.append(result)
    return results


def _read(metric, unit):
    if not metric:
        raise Problem("MISSING_METRIC", "Metric was not recorded")
    if not metric["unit"]:
        raise Problem("MISSING_UNIT", "Metric has no recorded unit")
    return units.convert(units.number(metric["value"]), metric["unit"], unit)


def _needs_base(rule):
    return rule.get("target") == "baseline" or bool(
        {"max_drop", "max_rise"} & rule.keys()
    )


def _target(result, actual, target):
    rule = result["rule"]
    allowed = max(
        units.number(rule.get("abs_tol", 0)),
        abs(target) * units.number(rule.get("rel_tol", 0)),
    )
    result.update(
        target=float(target), error=float(actual - target), tolerance=float(allowed)
    )
    if abs(actual - target) > allowed:
        result["violations"].append("target")


def _check(rule, metrics, reference):
    name = rule["metric"]
    result = {
        "kind": "metric",
        "metric": name,
        "unit": rule["unit"],
        "observed": metrics.get(name),
        "severity": rule.get("severity", "error"),
        "rule": rule,
        "violations": [],
    }
    violations = result["violations"]
    result["status"] = "pass"
    try:
        actual = _read(metrics.get(name), rule["unit"])
        result["value"] = float(actual)
        if "min" in rule and actual < units.number(rule["min"]):
            violations.append("min")
        if "max" in rule and actual > units.number(rule["max"]):
            violations.append("max")
        if "target" in rule and rule["target"] != "baseline":
            _target(result, actual, units.number(rule["target"]))
        if _needs_base(rule):
            result["reference"] = reference.get(name)
            base = _read(reference.get(name), rule["unit"])
            result.update(baseline_value=float(base), delta=float(actual - base))
            if rule.get("target") == "baseline":
                _target(result, actual, base)
            if "max_drop" in rule and base - actual > units.number(rule["max_drop"]):
                violations.append("max_drop")
            if "max_rise" in rule and actual - base > units.number(rule["max_rise"]):
                violations.append("max_rise")
    except Problem as exc:
        result.update(
            status="fail" if exc.code == "DIMENSION_MISMATCH" else "inconclusive",
            code=exc.code,
            message=str(exc),
        )
    except ValueError as exc:
        result.update(status="inconclusive", code="INVALID_READING", message=str(exc))
    if violations:
        result["status"] = "fail"
        result.setdefault("code", "OUT_OF_LIMITS")
    if result["severity"] == "warning" and result["status"] != "pass":
        result["status"] = "warning"
    return result


def _evaluate(conn, run_id, rules, baseline, strict):
    _validate_rules(rules)
    run = records.run_detail(conn, run_id)
    checks = rules.get("checks", [])
    if any(_needs_base(rule) for rule in checks) != bool(baseline):
        raise ValueError(
            "Supply baseline exactly when checks use target baseline, max_drop or max_rise"
        )
    base = _baseline(conn, run, baseline) if baseline else None
    status = {"success": "pass", "running": "inconclusive"}.get(run["status"], "fail")
    results = [
        {"kind": "execution", "status": status, "execution_status": run["status"]}
    ]
    results.extend(_files(conn, run, rules, "candidate"))
    if base:
        results.extend(_files(conn, base, rules, "baseline"))
    metrics = {m["name"]: m for m in run["metrics"]}
    reference = {m["name"]: m for m in base["metrics"]} if base else {}
    results.extend(_check(rule, metrics, reference) for rule in checks)
    counts = Counter(r["status"] for r in results)
    verdict = "pass"
    if counts["fail"] or (strict and counts["warning"]):
        verdict = "fail"
    elif counts["inconclusive"]:
        verdict = "inconclusive"
    elif counts["warning"]:
        verdict = "warning"
    return {
        "format": FORMAT,
        "version": __version__,
        "run": run_id,
        "project": run["project"],
        "baseline": base["id"] if base else None,
        "strict": strict,
        "rules": rules,
        "rules_hash": _digest(rules),
        "status": verdict,
        "passed": verdict in ("pass", "warning"),
        "counts": dict(counts),
        "results": results,
    }


def _digest(rules):
    return hashlib.sha256(json.dumps(rules, sort_keys=True).encode()).hexdigest()


def _saved(conn, key):
    note = conn.execute(
        "SELECT id,project,run,author,session,created,evidence FROM memory WHERE id=? AND kind='validation'",
        (key,),
    ).fetchone()
    if not note or not note["evidence"]:
        raise Problem("REPORT_NOT_FOUND", "Choose a recorded validation report")
    try:
        report = json.loads(note.pop("evidence"))
        if (
            not isinstance(report, dict)
            or report.get("format") != FORMAT
            or report["run"] != note["run"]
            or not isinstance(report["rules"], dict)
            or report["rules_hash"] != _digest(report["rules"])
            or type(report["strict"]) is not bool
            or report["status"] not in ("pass", "fail", "inconclusive", "warning")
            or not (report["baseline"] is None or isinstance(report["baseline"], str))
        ):
            raise ValueError
    except (ValueError, KeyError):
        raise Problem(
            "INVALID_REPORT", "Expected structured EDNA validation evidence"
        ) from None
    return {**report, **note}


def dispatch(
    conn: Connection, name: str, args: dict, author: str, session: str | None
) -> dict:
    """Check a run, record attributed evidence or re-evaluate saved rules."""
    if name == "validation list":
        if not ("project" in args or "run" in args):
            raise ValueError("Supply a project or run")
        where = ["kind='validation'", "evidence LIKE ?"]
        params = ['{"format": "' + FORMAT + '",%']
        for key in ("project", "run"):
            if key in args:
                where.append(key + "=?")
                params.append(args[key])
        page = queries.select(
            conn,
            "SELECT id,project,run,text,author,session,created,evidence FROM memory WHERE "
            + " AND ".join(where)
            + " ORDER BY created DESC,rowid DESC",
            params,
            args,
        )
        for row in page["items"]:
            evidence = row.pop("evidence")
            try:
                saved = json.loads(evidence)
                row.update(status=saved["status"], rules_hash=saved["rules_hash"])
            except (KeyError, ValueError, TypeError):
                row["status"] = "invalid"
        return page
    if name == "validation show":
        return _saved(conn, args["report"])
    if name == "validation replay":
        previous = _saved(conn, args["report"])
        run_id = args.get("run", previous["run"])
        if records.get_run(conn, run_id)["project"] != previous["project"]:
            raise ValueError("Replay in the original project")
        result = _evaluate(
            conn, run_id, previous["rules"], previous["baseline"], previous["strict"]
        )
        return {
            **result,
            "previous_status": previous["status"],
            "source_report": previous["id"],
        }
    report = _evaluate(
        conn,
        args["run"],
        args["rules"],
        args.get("baseline"),
        args.get("strict", False),
    )
    if name == "validation record":
        note = records.add_note(
            conn,
            {
                "run": args["run"],
                "kind": "validation",
                "text": f"Engineering checks {report['status']} ({report['rules'].get('name', 'unnamed')})",
                "evidence": json.dumps(report, allow_nan=False),
            },
            author,
            session,
        )
        report["id"] = note["id"]
    return report
