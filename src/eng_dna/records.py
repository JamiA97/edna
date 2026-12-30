"""Attributed engineering memory and execution provenance."""

import json
import re
from uuid import uuid4

from . import artefacts, operations
from .queries import check, local, resolve, select
from .schemas import Problem


def project(conn, key):
    row = artefacts.get_project(conn, key)
    if not row:
        raise Problem("PROJECT_NOT_FOUND", f"Unknown project {key}")
    return row


def notes(conn, args):
    criteria = ["1"]
    params = []
    if "project" in args:
        criteria.append("""(m.project=? OR (m.project IS NULL AND EXISTS(
            SELECT 1 FROM memory_links l JOIN artefacts a ON a.dna_token=l.dna
            JOIN artefact_projects p ON p.artefact_id=a.id WHERE l.memory=m.id AND p.project_id=?)))""")
        params.extend([args["project"], args["project"]])
    state = args.get("state", "all")
    if state != "all":
        prefix = "" if state == "superseded" else "NOT "
        criteria.append(prefix + "EXISTS(SELECT 1 FROM memory n WHERE n.supersedes=m.id)")
    if state == "unresolved":
        criteria.append("m.review IN ('proposed','reviewed') AND m.kind IN ('hypothesis','question','issue','task')")
    for key in ("run", "kind", "review"):
        if key in args:
            criteria.append(f"m.{key}=?")
            params.append(args[key])
    if "target" in args:
        criteria.append(
            "EXISTS(SELECT 1 FROM memory_links WHERE memory=m.id AND dna=?)"
        )
        params.append(resolve(conn, args["target"])["dna_token"])
    if "query" in args:
        criteria.append("m.text LIKE ?")
        params.append("%" + args["query"] + "%")
    result = select(
        conn,
        """SELECT m.*,EXISTS(SELECT 1 FROM memory newer WHERE newer.supersedes=m.id) superseded
        FROM memory m WHERE """
        + " AND ".join(criteria)
        + " ORDER BY m.created DESC,m.rowid DESC",
        params,
        args,
    )
    for row in result["items"]:
        row["targets"] = [
            x["dna"]
            for x in conn.execute(
                "SELECT dna FROM memory_links WHERE memory=? ORDER BY dna", (row["id"],)
            )
        ]
    return result


def add_note(conn, args, author, session):
    targets = args.get("targets", []) + ([args["target"]] if "target" in args else [])
    links = {resolve(conn, t)["dna_token"] for t in targets}
    pid = args.get("project")
    if args.get("run"):
        run = get_run(conn, args["run"])
        if pid and run["project"] and run["project"] != pid:
            raise ValueError("Project differs from run")
        pid = pid or run["project"]
    if not links and not pid and not args.get("run"):
        raise ValueError("Supply project, run or target")
    if "supersedes" in args:
        old = conn.execute(
            "SELECT project FROM memory WHERE id=?", (args["supersedes"],)
        ).fetchone()
        if not old or old["project"] != pid:
            raise ValueError("Superseded note must exist in the same project")
    key = "memo_" + uuid4().hex
    conn.execute(
        """INSERT INTO memory(id,kind,text,project,run,evidence,review,supersedes,author,session)
        VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (
            key,
            args["kind"],
            args["text"],
            pid,
            args.get("run"),
            args.get("evidence"),
            args.get("review", "proposed"),
            args.get("supersedes"),
            author,
            session,
        ),
    )
    conn.executemany(
        "INSERT INTO memory_links VALUES(?,?)", [(key, dna) for dna in links]
    )
    return {"id": key, "targets": sorted(links)}


def get_run(conn, key):
    row = conn.execute("SELECT * FROM runs WHERE id=?", (key,)).fetchone()
    if not row:
        raise Problem("RUN_NOT_FOUND", f"Unknown run {key}")
    row["parameters"] = json.loads(row["parameters"])
    return row


def run_detail(conn, key):
    row = get_run(conn, key)
    row["files"] = conn.execute(
        "SELECT role,dna,hash FROM run_files WHERE run=? ORDER BY role,dna", (key,)
    ).fetchall()
    row["metrics"] = conn.execute(
        "SELECT name,value,unit FROM metrics WHERE run=? ORDER BY name", (key,)
    ).fetchall()
    return row


def capture(conn, key, role, target):
    row = resolve(conn, target)
    if check(conn, row)["integrity"] != "verified":
        raise Problem(
            "HASH_MISMATCH", "Tag and verify content before recording the run"
        )
    old = conn.execute(
        "SELECT hash FROM run_files WHERE run=? AND role=? AND dna=?",
        (key, role, row["dna_token"]),
    ).fetchone()
    if old and old["hash"] != row["hash"]:
        raise Problem("VERSION_CONFLICT", "Already captured different content")
    conn.execute(
        "INSERT OR IGNORE INTO run_files VALUES(?,?,?,?)",
        (key, role, row["dna_token"], row["hash"]),
    )
    project_id = get_run(conn, key)["project"]
    if project_id:
        artefacts.assign_projects(conn, row["id"], [project_id])


def safe_settings(settings):
    if re.search(
        r"(?i)(password|passwd|secret|api[_-]?key|access[_-]?token|authorization|bearer |://[^/ ]+@)",
        json.dumps(settings),
    ):
        raise ValueError("Remove credentials from execution metadata")


def record_run(conn, name, args, author, session):
    if name == "run start":
        key = "run_" + uuid4().hex
        safe_settings([args.get("command"), args.get("parameters")])
        cwd = str(local(conn, args.get("cwd", ".")))
        conn.execute(
            """INSERT INTO runs(id,project,tool,version,parameters,command,cwd,author,session,status)
        VALUES(?,?,?,?,?,?,?,?,?,'running')""",
            (
                key,
                args.get("project"),
                args["tool"],
                args.get("version"),
                json.dumps(args.get("parameters", {}), sort_keys=True),
                args.get("command"),
                cwd,
                author,
                session,
            ),
        )
        for target in args.get("inputs", []):
            capture(conn, key, "input", target)
        return run_detail(conn, key)
    key = args["run"]
    run = get_run(conn, key)
    if run["status"] != "running":
        raise Problem("VERSION_CONFLICT", "Run is closed")
    if name in ("run input", "run output"):
        capture(conn, key, name.split()[1], args["target"])
    elif name == "run metric":
        conn.execute(
            """INSERT INTO metrics VALUES(?,?,?,?) ON CONFLICT(run,name)
          DO UPDATE SET value=excluded.value,unit=excluded.unit""",
            (key, args["name"], args["value"], args.get("unit")),
        )
    elif name == "run finish":
        for target in args.get("outputs", []):
            capture(conn, key, "output", target)
        if args["status"] == "success":
            files = run_detail(conn, key)["files"]
            parents = [resolve(conn, f["dna"]) for f in files if f["role"] == "input"]
            for item in files:
                if item["role"] == "output":
                    child = resolve(conn, item["dna"])
                    operations.link_artefacts(
                        conn,
                        child,
                        [r for r in parents if r["id"] != child["id"]],
                        "derived_from",
                        key,
                    )
        conn.execute(
            "UPDATE runs SET status=?,validation=?,finished=CURRENT_TIMESTAMP WHERE id=?",
            (args["status"], args.get("validation"), key),
        )
    return run_detail(conn, key)


def list_runs(conn, args):
    values = []
    conditions = ["1"]
    for key in ("project", "tool", "status"):
        if key in args:
            values.append(args[key])
            conditions.append(key + "=?")
    if args.get("target"):
        values.append(resolve(conn, args["target"])["dna_token"])
        conditions.append("EXISTS(SELECT 1 FROM run_files WHERE run=runs.id AND dna=?)")
    return select(
        conn,
        "SELECT id,project,tool,version,status,started,finished FROM runs WHERE "
        + " AND ".join(conditions)
        + " ORDER BY started DESC,rowid DESC",
        values,
        args,
    )


def find(conn, args):
    manifest = args["manifest"]
    required = {"tool", "version", "parameters", "inputs"}
    if not required <= manifest.keys() or manifest.keys() - required - {
        "project",
        "command",
        "cwd",
    }:
        raise ValueError(
            "Supply tool, version, parameters and inputs. Optional project, command, cwd."
        )
    if (
        not isinstance(manifest["inputs"], list)
        or not manifest["inputs"]
        or not manifest["version"]
        or not isinstance(manifest["parameters"], dict)
    ):
        raise ValueError("Require version, parameter object and nonempty inputs")
    inputs = {}
    for target in manifest["inputs"]:
        if not isinstance(target, str):
            raise ValueError("Use path or DNA strings as inputs")
        row = resolve(conn, target)
        if check(conn, row)["integrity"] != "verified":
            raise Problem("HASH_MISMATCH", "Input not verified")
        inputs[row["dna_token"]] = row["hash"]
    matches = []
    skip = args.get("offset", 0)
    limit = args.get("limit", 25)
    for candidate in conn.execute(
        "SELECT id FROM runs WHERE status='success' AND tool=? AND version=? ORDER BY started DESC,rowid DESC",
        (manifest["tool"], manifest["version"]),
    ):
        run = run_detail(conn, candidate["id"])
        if any(run[k] != v for k, v in manifest.items() if k not in ("inputs", "cwd")):
            continue
        if "cwd" in manifest and str(local(conn, manifest["cwd"])) != run["cwd"]:
            continue
        if inputs != {
            f["dna"]: f["hash"] for f in run["files"] if f["role"] == "input"
        }:
            continue
        if skip:
            skip -= 1
            continue
        if len(matches) == limit:
            return {"items": matches, "next_offset": args.get("offset", 0) + limit}
        outputs = [f for f in run["files"] if f["role"] == "output"]

        def available_output(item):
            state = check(conn, resolve(conn, item["dna"]))
            return (
                state["integrity"] == "verified"
                and state["observed_hash"] == item["hash"]
            )

        available = bool(outputs) and all(available_output(item) for item in outputs)
        matches.append(
            {
                "id": run["id"],
                "outputs_available": available,
                "validation": run["validation"],
            }
        )
    return {"items": matches, "next_offset": None}


def compare(left, right):
    return {
        key: {"left": left.get(key), "right": right.get(key)}
        for key in sorted(left.keys() | right.keys())
        if left.get(key) != right.get(key)
    }
