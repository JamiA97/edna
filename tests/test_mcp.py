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
    (tmp_path / "rotor").write_text("geometry")

    async def scenario(profile):
        params = mcp.StdioServerParameters(
            command=sys.executable,
            args=[
                "-m",
                "eng_dna.cli",
                "--workspace",
                str(tmp_path),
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
                await session.initialize()
                names = {t.name for t in (await session.list_tools()).tools}
                discovery = await session.call_tool("edna_discover", {})
                assert discovery.structuredContent["data"]["profile"] == profile
                assert "edna_inspect" in names
                for tool in ("edna_brief", "edna_failures", "edna_precedent"):
                    assert tool in names
                    args = {"project": "p"}
                    if tool == "edna_precedent":
                        args["proposal"] = {"rpm": 100}
                    reply = await session.call_tool(tool, args)
                    assert reply.structuredContent["success"]
                assert ("edna_tag" in names) == (profile == "contributor")
                assert "edna_project_delete" not in names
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
