"""Discovery contracts, setup ownership and independent study processes."""

import json
import os
import subprocess
import sys
from pathlib import Path

from typer.testing import CliRunner

from eng_dna import __version__
from eng_dna.api import Client
from eng_dna.cli import app

ROOT = Path(__file__).resolve().parents[1]


def setup(path, *args, success=True):
    result = CliRunner().invoke(
        app, ["--json", "--workspace", str(path), "agent", *args]
    )
    assert (result.exit_code == 0) == success, (result.stdout, result.exception)
    return json.loads(result.stdout)


def test_discover_without_writes(tmp_path):
    client = Client(workspace=tmp_path)
    result = client.call("discover")["data"]
    assert not result["workspace"]["initialized"]
    assert "tag" not in result["operations"]
    assert not list(tmp_path.iterdir())
    setup(tmp_path, "init", "--dry-run")
    assert not list(tmp_path.iterdir())
    setup(tmp_path, "init")
    result = client.call("discover")["data"]
    assert (
        result["workspace"]["configured"] and not result["workspace"]["project_count"]
    )
    assert (
        result["version"]
        == json.loads((ROOT / "server.json").read_text())["version"]
        == __version__
    )


def test_merge_and_remove(tmp_path):
    guide = tmp_path / "AGENTS.md"
    guide.write_text("Preserve me\n")
    servers = tmp_path / ".mcp.json"
    other = {"mcpServers": {"custom": {"command": "local"}}}
    servers.write_text(json.dumps(other))
    setup(tmp_path, "init")
    assert "Preserve me" in guide.read_text()
    assert not setup(tmp_path, "install")["data"]["changes"]
    assert len(list((tmp_path / ".agents/skills").glob("*/SKILL.md"))) == 5
    assert len(list((tmp_path / ".claude/skills").glob("*/SKILL.md"))) == 5
    assert "read-only" in json.loads(servers.read_text())["mcpServers"]["edna"]["args"]
    setup(tmp_path, "remove", "--target", "codex")
    assert "discover" in guide.read_text()
    assert not (tmp_path / ".codex/config.toml").exists()
    setup(tmp_path, "remove")
    assert guide.read_text() == "Preserve me\n"
    assert json.loads(servers.read_text()) == other
    assert (tmp_path / "eng_dna.db").exists()


def test_conflicts_and_boundaries(tmp_path):
    (tmp_path / ".mcp.json").write_text("bad json")
    setup(tmp_path, "init", success=False)
    assert not (tmp_path / "AGENTS.md").exists()
    setup(tmp_path, "install", "--target", "codex")
    skill = tmp_path / ".agents/skills/edna/SKILL.md"
    skill.write_text("user edit")
    setup(tmp_path, "remove", success=False)
    assert skill.read_text() == "user edit"
    outside = tmp_path / "outside"
    outside.mkdir()
    workspace = tmp_path / "study"
    workspace.mkdir()
    (workspace / ".agents").symlink_to(outside, target_is_directory=True)
    setup(workspace, "init", success=False)
    assert not list(outside.iterdir())
    denied = CliRunner().invoke(app, ["--profile", "read-only", "agent", "install"])
    assert json.loads(denied.stdout)["errors"][0]["code"] == "PERMISSION_DENIED"


def test_global_skills(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    for action in ("install", "remove"):
        reply = CliRunner().invoke(app, ["agent", action, "--global"])
        assert reply.exit_code == 0, reply.stdout
        assert (tmp_path / ".agents/skills/edna/SKILL.md").exists() == (
            action == "install"
        )
        assert not (tmp_path / "eng_dna.db").exists()


def test_fresh_study(tmp_path):
    root = tmp_path / "example"
    env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join(str(Path(p).resolve()) for p in sys.path),
    }
    env.pop("EDNA_DB_PATH", None)
    subprocess.run(
        [sys.executable, str(ROOT / "examples/engineering-swarm/study.py"), str(root)],
        check=True,
        env=env,
    )
    setup(root, "install")
    guide = (root / "AGENTS.md").read_text()
    assert "discover --json" in guide
    result = subprocess.check_output(
        [sys.executable, "-m", "eng_dna.cli", "discover", "--json"], cwd=root, env=env
    )
    workspace = json.loads(result)["data"]["workspace"]
    assert workspace["tracked_artefacts"] == 7 and workspace["completed_runs"] == 3
    board = Client(workspace=root).call("swarm status", project="compressor")["data"]
    assert board["counts"] == {"completed": 4, "open": 1}
    assert len(board["ready"]) == 1
    assert "blade-30.json" in (root / "report.md").read_text()
    assert (
        Client(workspace=root).call("handover", project="compressor")["data"]["items"][
            0
        ]["author"]
        == "reporting"
    )
