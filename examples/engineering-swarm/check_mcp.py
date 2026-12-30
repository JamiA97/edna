"""Run a read-only MCP evaluation against the installed wheel's synthetic study."""

import asyncio
import subprocess
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def check(root):
    params = StdioServerParameters(
        command=sys.executable,
        args=[
            "-m",
            "eng_dna.cli",
            "--workspace",
            str(root),
            "--profile",
            "read-only",
            "mcp",
            "serve",
        ],
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()
        tools = (await session.list_tools()).tools
        assert tools and all(t.annotations.readOnlyHint for t in tools)

        async def call(tool, **args):
            result = await session.call_tool(tool, args)
            assert not result.isError, result.content
            print(tool, "OK")
            return result.structuredContent["data"]

        discovery = await call("edna_discover")
        assert set(discovery["mcp_tools"].values()) == {t.name for t in tools}
        project = discovery["workspace"]["projects"][0]["id"]
        assert await call(discovery["next_tool"], project=project)
        runs = await call("edna_run_list", project=project, status="success")
        decision = (await call("edna_decisions", project=project))["items"][0]
        assert decision["run"] in {r["id"] for r in runs["items"]}
        reports = await call("edna_validation_list", run=decision["run"])
        assert (await call("edna_validation_replay", report=reports["items"][0]["id"]))[
            "passed"
        ]
        assert (await call("edna_task_list", project=project))["items"]
        note = (await call("edna_handover", project=project))["items"][0]
        assert "report.md" in note["text"]
        assert (await call("edna_verify", target="report.md"))[
            "integrity"
        ] == "verified"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "study"
        study = Path(sys.prefix) / "share/edna/docs/study.py"
        subprocess.run([sys.executable, str(study), str(root)], check=True)
        asyncio.run(asyncio.wait_for(check(root), timeout=60))
