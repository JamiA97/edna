"""Swarm integration and contention tests using independent client connections."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from typer.testing import CliRunner

from eng_dna import coordination
from eng_dna.api import Client
from eng_dna.cli import app


def call(client, op, **kw):
    reply = client.call(op, **kw)
    assert reply["success"], reply
    return reply["data"]


def error(client, op, **kw):
    return client.call(op, **kw)["errors"][0]["code"]


@pytest.fixture
def team(tmp_path):
    manager = Client(
        workspace=tmp_path, profile="maintainer", author="manager", session="m1"
    )
    call(manager, "init")
    for project in ("p", "q"):
        call(manager, "project add", project=project, name=project)
    for name in ("blade", "mesh"):
        (tmp_path / name).write_text(name)
        call(manager, "tag", target=name, projects=["p", "q"])
    return [manager] + [
        Client(
            workspace=tmp_path, profile="contributor", author=f"w{i}", session=f"s{i}"
        )
        for i in range(6)
    ]


def test_concurrent_claim(team):
    task = call(team[0], "task create", project="p", title="Design", targets=["blade"])
    with ThreadPoolExecutor(6) as pool:
        replies = list(
            pool.map(lambda c: c.call("task claim", task=task["id"]), team[1:])
        )
    assert sum(r["success"] for r in replies) == 1
    assert {r["errors"][0]["code"] for r in replies if not r["success"]} == {
        "TASK_UNAVAILABLE"
    }
    assert call(team[0], "swarm status", project="p")["counts"] == {"claimed": 1}
    assert (
        error(team[0], "reserve", project="q", target="blade") == "RESERVATION_CONFLICT"
    )


def test_racing_reservations_and_expiry(team, monkeypatch, tmp_path):
    clock = [100]
    monkeypatch.setattr(
        coordination, "time", type("Clock", (), {"time": lambda: clock[0]})
    )
    dna = call(team[0], "inspect", target="blade")["dna"]
    with ThreadPoolExecutor(6) as pool:
        replies = list(
            pool.map(
                lambda c: c.call("reserve", project="p", targets=[dna, "mesh"], ttl=10),
                team[1:],
            )
        )
    assert sum(r["success"] for r in replies) == 1
    idx = next(i for i, r in enumerate(replies) if r["success"])
    owner = team[idx + 1]
    lease = replies[idx]["data"]["lease"]
    assert not call(team[0], "conflicts", project="q", target="blade")["available"]
    other = Client(
        workspace=tmp_path, profile="contributor", author=owner.author, session="other"
    )
    assert error(other, "release", lease=lease) == "NOT_OWNER"
    clock[0] = 109
    assert call(owner, "renew", lease=lease)["expires_at"] == 119
    clock[0] = 119
    assert error(owner, "renew", lease=lease) == "STALE_LEASE"
    assert not call(owner, "reservations", project="p")["items"]
    assert lease in call(owner, "swarm status", project="p")["expired"]
    assert call(owner, "conflicts", project="q", target="mesh")["available"]


def test_tasks_and_handoff(team):
    manager, a, b = team[:3]
    first = call(
        manager, "task create", project="p", title="A", priority=70, targets=["mesh"]
    )["id"]
    second = call(
        manager, "task create", project="p", title="B", priority=90, depends_on=[first]
    )["id"]
    assert (
        error(manager, "task create", project="q", title="X", depends_on=[first])
        == "INVALID_ARGUMENT"
    )
    assert error(b, "task claim", task=second) == "DEPENDENCY_PENDING"
    busy = call(a, "task next", project="p", request_id="retry")
    assert busy == call(a, "task next", project="p", request_id="retry")
    assert busy["id"] == first and error(b, "task next", project="p") == "NO_READY_TASK"
    assert error(b, "task complete", task=first, lease=busy["lease"]) == "NOT_OWNER"
    call(a, "task heartbeat", task=first, lease=busy["lease"], text="halfway")
    call(
        a,
        "task handoff",
        task=first,
        lease=busy["lease"],
        assignee=b.author,
        text="Check mesh",
    )
    assert error(a, "task claim", task=first) == "NOT_ASSIGNED"
    fresh = call(b, "task next", project="p")
    assert fresh["text"] == "Check mesh"
    assert error(a, "task complete", task=first, lease=busy["lease"]) == "STALE_LEASE"
    call(b, "task complete", task=first, lease=fresh["lease"], evidence="mesh report")
    assert (
        call(manager, "task list", project="p", status_filter="ready")["items"][0]["id"]
        == second
    )
    claim = call(a, "task next", project="p")
    call(a, "task block", task=second, lease=claim["lease"], text="missing data")
    assert call(manager, "swarm status", project="p")["blocked"] == [second]
    call(manager, "task reopen", task=second)
    claim = call(a, "task next", project="p")
    call(a, "task fail", task=second, lease=claim["lease"], text="diverged")
    call(manager, "task cancel", task=second, text="superseded")
    assert error(manager, "task reopen", task=second) == "TASK_UNAVAILABLE"


def test_claim_recovery(team, monkeypatch):
    a, b = team[:2]
    now = [30]
    monkeypatch.setattr(
        coordination, "time", type("Clock", (), {"time": lambda: now[0]})
    )
    task = call(a, "task create", project="p", title="Test", resource="rig")["id"]
    old = call(a, "task claim", task=task, ttl=3)
    now[0] += 4
    assert call(b, "task show", task=task)["ready"]
    new = call(a, "task next", project="p")
    assert old["lease"] != new["lease"]
    assert error(a, "task complete", task=task, lease=old["lease"]) == "STALE_LEASE"
    call(a, "task release", task=task, lease=new["lease"])
    assert call(b, "task claim", task=task)["author"] == b.author


def test_manifest_guard(team, tmp_path):
    a, b = team[:2]
    spec = dict(
        tool="solver", version="1", inputs=["blade", "mesh"], parameters={"rpm": 200}
    )
    lease = call(a, "reserve", manifest=spec, project="p")["lease"]
    dna = call(b, "inspect", target="mesh")["dna"]
    assert (
        error(b, "reserve", project="p", manifest={**spec, "inputs": [dna, "blade"]})
        == "RESERVATION_CONFLICT"
    )
    assert error(b, "run start", project="p", lease=lease, **spec) == "NOT_OWNER"
    assert (
        error(a, "run start", project="p", lease=lease, **{**spec, "version": "2"})
        == "VERSION_CONFLICT"
    )
    assert not call(a, "run list", project="p")["items"]
    run = call(a, "run start", project="p", lease=lease, **spec)
    assert (
        error(a, "run start", project="p", lease=lease, **spec) == "RUN_ALREADY_STARTED"
    )
    call(a, "run finish", run=run["id"], status="success")
    call(a, "release", lease=lease)
    assert call(b, "conflicts", project="p", manifest=spec)["available"]
    (tmp_path / "blade").write_text("changed")
    assert error(b, "reserve", project="p", manifest=spec) == "HASH_MISMATCH"


def test_atomicity_events_and_project_reuse(team, tmp_path):
    a, b = team[:2]
    reader = Client(workspace=tmp_path)
    assert error(reader, "reserve", resource="gpu", project="p") == "PERMISSION_DENIED"
    assert (
        error(
            Client(workspace=tmp_path, profile="contributor"),
            "swarm heartbeat",
            project="p",
        )
        == "INVALID_ARGUMENT"
    )
    item = {"operation": "reserve", "arguments": {"project": "p", "resource": "gpu"}}
    assert error(b, "batch", items=[item, item]) == "RESERVATION_CONFLICT"
    call(a, "reserve", resource="gpu", project="p", dry_run=True)
    assert not call(reader, "swarm events", project="p")["items"]
    call(a, "swarm heartbeat", project="p", text="planning")
    call(b, "task create", project="p", title="Test")
    call(b, "reserve", project="p", resource="solver")
    first = call(reader, "swarm events", project="p", limit=1)
    assert first["has_more"]
    assert [
        e["action"]
        for e in call(reader, "swarm events", project="p", after=first["cursor"])[
            "items"
        ]
    ] == ["task create", "reserve"]
    assert not call(reader, "swarm events", project="q")["items"]
    sections = call(reader, "brief", project="p", since=b.session)["sections"]
    assert {"workers", "work_queue", "reservations"} <= sections.keys()
    call(a, "project delete", project="p", force=True)
    call(a, "project add", project="p", name="New")
    assert not call(a, "swarm events", project="p")["items"]
    assert not call(a, "swarm status", project="p")["counts"]


def test_cli(team, tmp_path):
    def run(*args):
        result = CliRunner().invoke(
            app,
            [
                "--workspace",
                str(tmp_path),
                "--author",
                "agent",
                "--session",
                "agent1",
                *args,
                "--json",
            ],
        )
        assert result.exit_code == 0, result.output
        return json.loads(result.output)["data"]

    task = run(
        "task", "create", "--project", "p", "--title", "Solve", "--targets", "mesh"
    )
    lease = run("task", "claim", task["id"], "--ttl", "120")["lease"]
    assert run("swarm", "status", "--project", "p")["workers"]
    run("task", "complete", task["id"], "--lease", lease)
    lease = run("reserve", "mesh", "--project", "p")["lease"]
    run("release", lease)


def test_task_priority_and_calculation(team):
    manager, a, b = team[:3]
    spec = dict(tool="solver", version="1", inputs=["mesh"], parameters={"angle": 20})
    low = call(manager, "task create", project="p", title="Analysis", priority=1)
    high = call(
        manager, "task create", project="p", title="Solve", manifest=spec, priority=99
    )
    blocked = call(manager, "task create", project="p", title="Repeat", manifest=spec)
    first = call(a, "task next", project="p")
    assert first["id"] == high["id"]
    assert call(b, "task show", task=blocked["id"])["conflicts"][0]["id"] == high["id"]
    assert call(b, "task next", project="p")["id"] == low["id"]
    run = call(a, "run start", project="p", lease=first["lease"], **first["manifest"])
    call(a, "run finish", run=run["id"], status="success")
    assert (
        call(a, "task complete", task=first["id"], lease=first["lease"])["run"]
        == run["id"]
    )
    assert call(b, "task show", task=blocked["id"])["ready"]
