"""Engineering checks across units, recorded results, evidence and CLI exits."""

import json

import pytest
from typer.testing import CliRunner

from eng_dna.api import Client
from eng_dna.cli import app


def ok(client, op, **args):
    reply = client.call(op, **args)
    assert reply["success"], reply
    return reply["data"]


@pytest.fixture
def db(tmp_path):
    c = Client(
        workspace=tmp_path, profile="maintainer", author="reviewer", session="check"
    )
    ok(c, "init")
    ok(c, "project add", project="p", name="Study")
    for file in ("input", "output"):
        (tmp_path / file).write_text(file)
        ok(c, "tag", target=file, projects=["p"])
    return c


def run(c, value=210, unit="kPa", project="p", status="success"):
    key = ok(c, "run start", tool="solver", project=project, inputs=["input"])["id"]
    ok(
        c,
        "run metric",
        run=key,
        name="pressure",
        value=value,
        **({"unit": unit} if unit else {}),
    )
    if status:
        ok(c, "run finish", run=key, status=status, outputs=["output"])
    return key


def rules(**fields):
    return {"checks": [{"metric": "pressure", "unit": "bar", **fields}]}


@pytest.mark.parametrize(
    "source,value,target,expected",
    [
        ("N/m^2", 100000, "bar", 1),
        ("kg*m/s^2", 2, "N", 2),
        ("kW", 1, "J/s", 1000),
        ("degC", 0, "K", 273.15),
        ("degF", 212, "°C", 100),
        ("rpm", 3000, "Hz", 50),
        ("kg/h", 3600, "g/s", 1000),
        ("1", 0.84, "%", 84),
        ("m^3", 1, "L", 1000),
        ("Pa*s", 1, "kg/m/s", 1),
    ],
)
def test_units_no_study(tmp_path, source, value, target, expected):
    c = Client(workspace=tmp_path)
    assert ok(c, "units check", unit=source, to=target)["compatible"]
    assert ok(c, "units convert", unit=source, to=target, value=value)[
        "value"
    ] == pytest.approx(expected)
    assert not (tmp_path / "eng_dna.db").exists()


def test_invalid_units_and_rules(db):
    key = run(db)
    assert not ok(db, "units check", unit="Pa", to="s")["compatible"]
    for unit in ("unknown", "degC/s", "m//s", "m^99", "kg", ""):
        assert not db.call("units convert", value=1, unit=unit, to="m")["success"]
    for bad in (
        {},
        {"checks": []},
        {"checks": [None]},
        rules(min=True),
        rules(min=5, max=1),
        rules(abs_tol=1),
        rules(targt=5),
        rules(unit="wat"),
        rules(target=1, rel_tol=-1),
        rules(target=1, rel_tol=0.1, unit="degC"),
        rules(max_drop=1),
        rules(target="baseline"),
    ):
        assert not db.call("validation record", run=key, rules=bad)["success"], bad
    assert not ok(db, "validation list", project="p")["items"]


def test_bounds_and_tolerances(db):
    key = run(db)
    for rule in [
        rules(min=2.1, max=2.1),
        rules(target=2, abs_tol=0.1),
        rules(target=2, rel_tol=0.05),
        rules(target=2, abs_tol=0.01, rel_tol=0.05),
    ]:
        result = ok(db, "validate", run=key, rules=rule)
        assert result["passed"] and result["results"][-1]["value"] == 2.1
    result = ok(db, "validate", run=key, rules=rules(target=2, abs_tol=0.099))
    assert result["status"] == "fail" and result["results"][-1]["violations"] == [
        "target"
    ]
    assert ok(db, "validate", run=key, rules=rules(unit="m"))["status"] == "fail"
    assert (
        ok(db, "validate", run=key, rules=rules(metric="unknown"))["status"]
        == "inconclusive"
    )
    for unit in (None, "bogus"):
        assert (
            ok(db, "validate", run=run(db, unit=unit), rules=rules())["status"]
            == "inconclusive"
        )
    assert (
        ok(db, "validate", run=run(db, status="failed"), rules=rules())["status"]
        == "fail"
    )
    assert (
        ok(db, "validate", run=run(db, status=None), rules=rules())["status"]
        == "inconclusive"
    )
    warning = rules(max=1, severity="warning")
    assert ok(db, "validate", run=key, rules=warning)["status"] == "warning"
    assert not ok(db, "validate", run=key, rules=warning, strict=True)["passed"]


def test_baseline_and_replay(db):
    key = run(db)
    base = run(db, 2, "bar")
    spec = rules(max_rise=0.1, max_drop=0, target="baseline", rel_tol=0.05)
    assert not db.call("validate", run=key, rules=spec, baseline="accepted")["success"]
    ok(db, "note add", run=base, kind="baseline", text="Reference", review="accepted")
    report = ok(db, "validation record", run=key, rules=spec, baseline="accepted")
    assert report["passed"] and report["baseline"] == base
    assert report["results"][-1]["delta"] == 0.1
    other = run(db, 1.9, "bar")
    ok(db, "note add", run=other, kind="baseline", text="New", review="accepted")
    replay = ok(db, "validation replay", report=report["id"], run=other)
    assert replay["baseline"] == base and replay["results"][-1]["violations"] == [
        "max_drop"
    ]
    ok(db, "project add", project="q", name="Other")
    foreign = run(db, project="q")
    for wrong in (foreign, key, run(db, status="failed")):
        assert not db.call("validate", run=key, rules=spec, baseline=wrong)["success"]
    assert not db.call("validation replay", report=report["id"], run=foreign)["success"]


def test_recording_and_evidence(db, tmp_path):
    key = run(db)
    ro = Client(workspace=tmp_path)
    fields = {
        "run": key,
        "rules": {"require_inputs": True, "require_outputs": True, **rules(min=2)},
    }
    assert ok(ro, "validate", **fields)["passed"]
    assert not ro.call("validation record", **fields)["success"]
    ok(db, "validation record", **fields, dry_run=True)
    assert not ok(ro, "validation list", run=key)["items"]
    report = ok(db, "validation record", **fields, request_id="one")
    assert ok(db, "validation record", **fields, request_id="one") == report
    assert ok(ro, "validation list", project="p")["items"][0]["id"] == report["id"]
    assert ok(ro, "note list", run=key)["items"][0]["review"] == "proposed"
    (tmp_path / "output").write_text("new")
    ok(db, "tag", target="output", mode="wip")
    replay = ok(ro, "validation replay", report=report["id"])
    assert not replay["passed"] and any(
        x.get("code") == "STALE_EVIDENCE" for x in replay["results"]
    )
    original = ok(ro, "validation show", report=report["id"])
    assert original["passed"] and original["author"] == "reviewer"
    assert ok(ro, "run show", run=key)["status"] == "success"
    empty = ok(db, "run start", project="p", tool="external")["id"]
    ok(db, "run finish", run=empty, status="success")
    assert (
        ok(ro, "validate", run=empty, rules={"require_outputs": True})["status"]
        == "inconclusive"
    )


def test_cli_gate(db, tmp_path):
    key = run(db)
    path = tmp_path / "rules.json"
    for spec, code in [(rules(), 0), (rules(max=2), 3), (rules(metric="missing"), 4)]:
        path.write_text(json.dumps(spec))
        result = CliRunner().invoke(
            app,
            [
                "--workspace",
                str(tmp_path),
                "validate",
                "--run",
                key,
                "--rules",
                str(path),
                "--json",
            ],
        )
        assert result.exit_code == code, result.output
        assert json.loads(result.output)["success"]


def test_missing_reference_cannot_hide_known_failure(db):
    reference = ok(db, "run start", project="p", tool="solver")["id"]
    ok(db, "run finish", run=reference, status="success")
    result = ok(
        db,
        "validate",
        run=run(db),
        rules=rules(target=1, max_drop=0),
        baseline=reference,
    )
    assert result["status"] == "fail"
    assert result["results"][-1]["violations"] == ["target"]
    assert result["results"][-1]["code"] == "MISSING_METRIC"
