"""Optional local MCP transport. The host fixes permissions at startup."""

import asyncio
import json
from urllib.parse import unquote, urlsplit

from .schemas import CATALOG, PROFILES, RESPONSE, schema

RESOURCES = {
    ("projects", ""): ("project show", "project"),
    ("projects", "context"): ("context", "project"),
    ("projects", "swarm"): ("swarm status", "project"),
    ("projects", "tasks"): ("task list", "project"),
    ("projects", "decisions"): ("decisions", "project"),
    ("artefacts", ""): ("inspect", "target"),
    ("artefacts", "lineage"): ("graph", "target"),
    ("runs", ""): ("run show", "run"),
    ("runs", "validations"): ("validation list", "run"),
    ("validations", ""): ("validation show", "report"),
}


def serve(client):
    """Start an MCP server on stdin/stdout using the optional SDK."""
    try:
        from mcp import types
        from mcp.server import Server
        from mcp.server.stdio import stdio_server
    except ImportError as exc:
        raise ImportError("Install eng-dna[mcp] to serve MCP") from exc
    server = Server("edna")
    tools = {
        "edna_" + name.replace(" ", "_"): name
        for name, spec in CATALOG.items()
        if spec[3] <= PROFILES.index(client.profile)
        and name
        not in {"init", "import", "export", "show", "schema", "capabilities", "trace"}
    }

    @server.list_tools()
    async def list_tools():
        result = []
        for key, name in tools.items():
            spec = schema(name)
            if client.profile != "maintainer":
                spec["properties"].pop("force_overwrite", None)
            result.append(
                types.Tool(
                    name=key,
                    description=spec["description"],
                    inputSchema=spec,
                    outputSchema=RESPONSE,
                    annotations=types.ToolAnnotations(
                        readOnlyHint=CATALOG[name][3] == 0,
                        destructiveHint=CATALOG[name][3] == 2 or name == "tag",
                        openWorldHint=False,
                    ),
                )
            )
        return result

    @server.call_tool()
    async def call_tool(name, arguments):
        data = await asyncio.to_thread(client.call, tools[name], **arguments)
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(data))],
            structuredContent=data,
            isError=not data["success"],
        )

    @server.list_resources()
    async def resources():
        return [
            types.Resource(
                uri="edna://workspace/status",
                name="EDNA workspace",
                mimeType="application/json",
            )
        ]

    @server.list_resource_templates()
    async def templates():
        return [
            types.ResourceTemplate(
                uriTemplate="edna://"
                + group
                + "/{id}"
                + ("/" + suffix if suffix else ""),
                name=op,
                mimeType="application/json",
            )
            for (group, suffix), (op, _) in RESOURCES.items()
        ]

    @server.read_resource()
    async def read(uri):
        parts = urlsplit(str(uri))
        if parts.netloc == "workspace" and parts.path == "/status":
            return json.dumps(client.call("status"))
        key, _, suffix = parts.path.lstrip("/").partition("/")
        op, field = RESOURCES[(parts.netloc, suffix)]
        return json.dumps(
            await asyncio.to_thread(client.call, op, **{field: unquote(key)})
        )

    async def main():
        async with stdio_server() as (reader, writer):
            await server.run(reader, writer, server.create_initialization_options())

    asyncio.run(main())
