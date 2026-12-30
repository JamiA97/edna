"""Cross-interface acceptance scenarios using disposable engineering projects."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from typer.testing import CliRunner

from eng_dna.api import Client
from eng_dna.cli import app
from eng_dna.schemas import CATALOG, RESPONSE, schema


def ok(client, op, **kw):
    result = client.call(op, **kw)
    assert result["success"], result
    return result["data"]


@pytest.fixture()
def study(tmp_path):
    client = Client(
        tmp_path / "eng_dna.db",
        profile="maintainer",
        author="engineer",
        session="study",
    )
    ok(client, "init")
    ok(client, "project add", project="p", name="Compressor")
    for target in ("rotor", "mesh", "results"):
        (tmp_path / target).write_text(target)
        ok(
            client,
            "tag",
            target=target,
            projects=["p"],
            type="geometry",
            tag=["baseline"],
        )
    return client


def test_integrity(study, tmp_path):
    first = ok(study, "inspect", target="rotor")
    (tmp_path / "copy").write_text("rotor")
    assert ok(study, "tag", target="copy")["dna"] != first["dna"]
    assert ok(study, "inspect", target="rotor")["dna"] == first["dna"]
    ok(study, "tag", target="rotor", type="cad")
    side = tmp_path / "rotor.edna"
    assert json.loads(side.read_text())["type"] == "cad"
    before = side.read_bytes()
    assert not study.call(
        "batch",
        items=[
            {"operation": "tag", "arguments": {"target": "rotor", "type": "other"}},
            {"operation": "tag", "arguments": {"target": "missing"}},
        ],
    )["success"]
    assert side.read_bytes() == before
    assert ok(study, "inspect", target="rotor")["type"] == "cad"
    ok(study, "tag", target="rotor", type="bad", dry_run=True)
    assert side.read_bytes() == before
    side.unlink()
    db = tmp_path / "eng_dna.db"
    before = db.read_bytes()
    assert ok(Client(db), "inspect", target="rotor")["sidecar"] == "missing_or_invalid"
    assert not side.exists() and before == db.read_bytes()
    assert not Client(db).call("tag", target="rotor")["success"]
    assert not study.call("tag", target="../outside")["success"]
    assert not study.call("tag", target="rotor", expected_hash="bad")["success"]


def test_run(study, tmp_path):
    args = dict(
        tool="solver",
        version="2",
        project="p",
        inputs=["rotor"],
        parameters={"speed": 12},
    )
    run = ok(study, "run start", **args)["id"]
    ok(study, "run metric", run=run, name="efficiency", value=0.8, unit="1")
    ok(study, "run finish", run=run, status="success", outputs=["mesh"])
    ok(study, "link", target="results", parents=["mesh"])
    assert ok(study, "run find", manifest=args)["items"][0]["outputs_available"]
    assert len(ok(study, "impact", target="rotor")["edges"]) == 2
    assert len(ok(study, "trace", target="results")["edges"]) == 2
    assert len(ok(study, "search", parameter="speed=12")["items"]) == 2
    ok(
        study,
        "note add",
        run=run,
        kind="decision",
        text="Use refined mesh",
        targets=["mesh", "rotor"],
    )
    ok(study, "note add", project="p", kind="handover", text="Review run")
    assert ok(study, "context", project="p")["memory"]["items"][0]["kind"] == "handover"
    assert ok(study, "decisions", target="mesh")["items"][0]["session"] == "study"
    assert ok(study, "search", query="refined")["items"]
    (tmp_path / "rotor").write_text("modified")
    assert (
        ok(study, "impact", target="rotor")["edges"][0]["assessment"] == "input_changed"
    )
    ok(study, "tag", target="rotor", mode="wip")
    assert not ok(study, "run find", manifest=args)["items"]
    bundle = ok(study, "export", project="p")
    (tmp_path / "bundle.json").write_text(json.dumps(bundle))
    dest = Client(tmp_path / "other.db", profile="maintainer")
    ok(dest, "init")
    for _ in range(2):
        ok(dest, "import", path="bundle.json")
    assert ok(dest, "run show", run=run) == ok(study, "run show", run=run)
    assert len(ok(dest, "note list")["items"]) == 2


def test_concurrent(study):
    def add(_):
        return ok(
            study, "note add", project="p", kind="issue", text="Check", request_id="key"
        )

    with ThreadPoolExecutor(6) as pool:
        assert len({r["id"] for r in pool.map(add, range(12))}) == 1
    assert not study.call(
        "note add", project="p", kind="issue", text="Different", request_id="key"
    )["success"]
    assert len(ok(study, "issues")["items"]) == 1


def test_cli(study, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    for command in [
        "--json context --project p",
        "verify rotor --json",
        "--json schema tag",
        "run start --tool solver --json",
        "--json project files p",
        "--json capabilities",
        "--json doctor",
        "--json search --tag baseline",
        "--json tag rotor --project p",
        "--json note add rotor --text hi --kind observation",
    ]:
        result = runner.invoke(app, command.split())
        assert result.exit_code == 0, (result.stdout, result.exception)
        assert json.loads(result.stdout)["success"]
    result = runner.invoke(app, ["--json", "tag"])
    assert result.exit_code == 2 and json.loads(result.stdout)["errors"]


def test_migration(study, tmp_path):
    db = tmp_path / "eng_dna.db"
    with sqlite3.connect(db) as conn:
        conn.execute("DROP TABLE schema_migrations")
    assert ok(study, "status")["migration_required"]
    ok(study, "init")
    ok(study, "init")
    assert len(ok(study, "search")["items"]) == 3


def test_contracts(study):
    js = pytest.importorskip("jsonschema")
    for name in CATALOG:
        js.Draft202012Validator.check_schema(schema(name))
        js.validate(study.call(name), RESPONSE)


def test_failed_project_and_sidecar_rollback(study, tmp_path):
    from eng_dna import db, operations

    path = tmp_path / "new.dat"
    path.write_text("unique")
    conn = db.connect(tmp_path / "eng_dna.db")
    try:
        with pytest.raises(ValueError):
            operations.tag_file(
                conn,
                path,
                artefact_type=None,
                description=None,
                tags=["partial"],
                project_ids=["missing"],
            )
        assert not conn.execute(
            "SELECT id FROM artefacts WHERE path=?", (str(path),)
        ).fetchone()
    finally:
        conn.close()
    (tmp_path / "new.dat.edna").mkdir()
    assert not study.call("tag", target="new.dat")["success"]
    assert not ok(study, "search", path="*new.dat")["items"]
    assert ok(study, "rescan")["failures"]


def test_graph_pagination_and_memory(study):
    ok(study, "link", target="mesh", parents=["rotor"])
    ok(study, "link", target="results", parents=["mesh"])
    first = ok(study, "graph", target="mesh", scope="full", limit=1)
    second = ok(
        study,
        "graph",
        target="mesh",
        scope="full",
        limit=1,
        offset=first["next_offset"],
    )
    assert second["next_offset"] is None
    assert first["edges"] != second["edges"]
    ok(study, "note add", kind="issue", text="Check mesh", target="mesh")
    assert (
        ok(study, "context", project="p")["memory"]["items"][0]["text"] == "Check mesh"
    )


def test_complete_study(study, tmp_path):
    run = ok(
        study, "run start", tool="solver", version="2", project="p", inputs=["rotor"]
    )["id"]
    ok(study, "run finish", run=run, outputs=["mesh"], status="success")
    ok(study, "link", target="results", parents=["mesh"])
    ok(
        study,
        "note add",
        project="p",
        text="Retain baseline",
        kind="decision",
        review="accepted",
    )
    ok(study, "note add", project="p", text="Review mesh", kind="handover")
    other = Client(tmp_path / "eng_dna.db")
    assert ok(other, "context", project="p")["runs"]["items"][0]["id"] == run
    assert ok(other, "handover", project="p")["items"][0]["text"] == "Review mesh"
    assert ok(other, "verify", target="mesh")["integrity"] == "verified"
    (tmp_path / "mesh").unlink()
    assert ok(other, "verify", target="mesh")["integrity"] == "missing"
    assert not ok(
        other,
        "run find",
        manifest={
            "tool": "solver",
            "version": "2",
            "inputs": ["rotor"],
            "parameters": {},
        },
    )["items"][0]["outputs_available"]


def test_knowledge_lifecycle(study):
    old = ok(study, "note add", project="p", kind="hypothesis", text="Test clearance")
    assert ok(study, "note list", state="unresolved")["items"][0]["id"] == old["id"]
    ok(study, "project add", project="q", name="Second")
    assert not study.call(
        "note add", project="q", kind="decision", text="No", supersedes=old["id"]
    )["success"]
    ok(
        study,
        "note add",
        project="p",
        kind="fact",
        text="Measured",
        review="accepted",
        supersedes=old["id"],
    )
    assert ok(study, "note list", state="superseded")["items"][0]["id"] == old["id"]
    assert not ok(study, "note list", state="unresolved")["items"]
    assert (
        ok(study, "note list", state="current", review="accepted")["items"][0]["kind"]
        == "fact"
    )
    assert not study.call("brief")["success"]
    assert "facts" not in ok(study, "brief", project="q")["sections"]


def test_failure_evidence_and_precedent(study, tmp_path):
    for rpm in (100, 200):
        run = ok(
            study,
            "run start",
            project="p",
            tool="solver",
            parameters={"rpm": rpm, "mesh": 1},
        )
        ok(study, "run finish", run=run["id"], status="failed")
    ok(
        study,
        "note add",
        run=run["id"],
        kind="failure",
        text="Diverged",
        evidence="log:4",
    )
    ok(study, "note add", project="p", kind="rejection", text="Over budget")
    failures = ok(study, "failures", project="p", limit=1)
    assert failures["total"] == 3 and failures["next_offset"] == 1
    assert ok(study, "failures", project="p", query="diverged")["items"][0][
        "reasons"
    ] == ["Diverged"]
    proposal = {"project": "p", "parameters": {"rpm": 200, "mesh": 2, "angle": 3}}
    path = tmp_path / "candidate.json"
    path.write_text(json.dumps(proposal))
    result = CliRunner().invoke(
        app,
        ["--workspace", str(tmp_path), "precedent", "--proposal", str(path), "--json"],
    )
    assert result.exit_code == 0, result.output
    best = json.loads(result.output)["data"]["items"][0]
    assert best["run"] == run["id"] and best["matched"] == ["rpm"]
    assert best["unknown"] == ["angle"] and best["differences"]["mesh"]["previous"] == 1
    assert best["attempt"]["notes"][0]["evidence"] == "log:4"
    assert not ok(study, "precedent", proposal={"other": 1})["items"]
    assert not study.call("precedent", proposal={})["success"]
    assert not study.call("precedent", proposal=proposal, project="x")["success"]


def test_session_brief(study, tmp_path):
    key = ok(study, "run start", tool="solver", project="p", inputs=["mesh"])["id"]
    ok(study, "run metric", run=key, name="eta", value=0.81, unit="1")
    ok(study, "run finish", run=key, status="success")
    ok(study, "note add", run=key, kind="baseline", review="accepted", text="Reference")
    ok(study, "note add", project="p", kind="observation", text="Old")
    later = Client(
        tmp_path / "eng_dna.db", profile="contributor", session="later", author="solver"
    )
    ok(
        later,
        "batch",
        items=[
            {
                "operation": "note add",
                "arguments": {"kind": "observation", "text": "New", "project": "p"},
            }
        ],
    )
    ok(later, "run start", project="p", tool="mesh")
    ok(later, "note add", project="p", kind="decision", text="Tentative")
    sections = ok(study, "brief", since="study")["sections"]
    assert sections["baseline_result"][0]["metrics"][0]["value"] == 0.81
    assert [i["text"] for i in sections["observations"]] == ["New"]
    assert sections["active_agents"][0]["author"] == "solver"
    assert "decisions" not in sections and sections["proposals"]
    assert "observations" not in ok(study, "brief", since="later")["sections"]
    assert (
        study.call("brief", since="missing")["errors"][0]["code"] == "SESSION_NOT_FOUND"
    )
    assert len(ok(study, "brief")["sections"]["artefacts"]) == 3


def test_budget_focus(study):
    for kind in (
        "constraint",
        "objective",
        "failure",
        "question",
        "validation",
        "issue",
    ):
        ok(
            study,
            "note add",
            project="p",
            kind=kind,
            text="测试🔥" * 2000,
            review="accepted",
        )
    for focus in ("failures", "validation", "geometry"):
        result = ok(study, "brief", project="p", budget=256, focus=focus)
        assert len(json.dumps(result, ensure_ascii=False).encode()) <= 256 * 4
        assert result["estimated_tokens"] <= 256 and sum(result["omitted"].values())
        assert next(iter(result["sections"])) == (
            "artefacts" if focus == "geometry" else focus
        )
    assert not study.call("brief", budget=255)["success"]
