"""Exercise the actual stdio boundary using an optional reference client."""

import asyncio
import os
import sys
from pathlib import Path

import pytest

from eng_dna.api import Client


def test_stdio(tmp_path):
    mcp = pytest.importorskip("mcp")
    from mcp.client.stdio import stdio_client

    client = Client(tmp_path / "eng_dna.db", profile="maintainer")
    assert client.call("init")["success"]
    assert client.call("project add", project="p", name="Demo")["success"]
    run = client.call("run start", project="p", tool="solver")["data"]["id"]
    assert client.call("run metric", run=run, name="p", value=1, unit="bar")["success"]
    assert client.call("run finish", run=run, status="success")["success"]
    (tmp_path / "rotor").write_text("geometry")

    async def scenario(profile):
        params = mcp.StdioServerParameters(
            command=sys.executable,
            args=[
                "-m",
                "eng_dna.cli",
                "--workspace",
                str(tmp_path),
                "--session",
                "mcp-1",
                "--author",
                "worker",
                "--profile",
                profile,
                "mcp",
                "serve",
            ],
            env={
                "PYTHONPATH": os.pathsep.join(str(Path(x).resolve()) for x in sys.path),
                "PYTHONDONTWRITEBYTECODE": "1",
            },
        )
        async with stdio_client(params) as streams:
            async with mcp.ClientSession(*streams) as session:
                info = await session.initialize()
                assert "edna_discover" in info.instructions
                names = {t.name for t in (await session.list_tools()).tools}
                discovery = await session.call_tool("edna_discover", {})
                assert discovery.structuredContent["data"]["profile"] == profile
                data = discovery.structuredContent["data"]
                assert set(data["mcp_tools"].values()) == names
                assert data["next_tool"] == "edna_brief"
                assert "edna_inspect" in names
                assert {
                    "edna_validate",
                    "edna_units_check",
                    "edna_validation_replay",
                } <= names
                assert ("edna_validation_record" in names) == (profile == "contributor")
                args = {
                    "run": run,
                    "rules": {"checks": [{"metric": "p", "unit": "kPa", "min": 100}]},
                }
                result = await session.call_tool("edna_validate", args)
                assert result.structuredContent["data"]["passed"]
                if profile == "contributor":
                    report = await session.call_tool("edna_validation_record", args)
                    key = report.structuredContent["data"]["id"]
                    assert (
                        await session.read_resource(f"edna://validations/{key}")
                    ).contents
                assert (
                    await session.read_resource(f"edna://runs/{run}/validations")
                ).contents
                for tool in ("edna_brief", "edna_failures", "edna_precedent"):
                    assert tool in names
                    args = {"project": "p"}
                    if tool == "edna_precedent":
                        args["proposal"] = {"rpm": 100}
                    reply = await session.call_tool(tool, args)
                    assert reply.structuredContent["success"]
                assert ("edna_tag" in names) == (profile == "contributor")
                assert "edna_project_delete" not in names
                assert {
                    "edna_swarm_status",
                    "edna_conflicts",
                    "edna_task_list",
                } <= names
                assert ("edna_task_claim" in names) == (profile == "contributor")
                if profile == "contributor":
                    created = await session.call_tool(
                        "edna_task_create", {"project": "p", "title": "Review"}
                    )
                    task = created.structuredContent["data"]["id"]
                    claim = await session.call_tool("edna_task_claim", {"task": task})
                    result = await session.call_tool(
                        "edna_task_complete",
                        {
                            "task": task,
                            "lease": claim.structuredContent["data"]["lease"],
                        },
                    )
                    assert result.structuredContent["success"]
                board = await session.call_tool("edna_swarm_status", {"project": "p"})
                assert board.structuredContent["data"]["counts"] == {"completed": 1}
                assert (await session.read_resource("edna://projects/p/tasks")).contents
                assert (await session.list_resource_templates()).resourceTemplates
                assert (await session.read_resource("edna://workspace/status")).contents
                if profile == "contributor":
                    result = await session.call_tool("edna_tag", {"target": "rotor"})
                    assert result.structuredContent["success"]
                result = await session.call_tool("edna_inspect", {"target": "rotor"})
                assert result.structuredContent["data"]["integrity"] == "verified"
                missing = await session.call_tool("edna_inspect", {"target": "unknown"})
                assert missing.isError

    for profile in ("contributor", "read-only"):
        asyncio.run(asyncio.wait_for(scenario(profile), timeout=30))
