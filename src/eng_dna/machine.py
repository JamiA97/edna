"""CLI adapter generated from the same contracts as MCP."""

import argparse
import json
import sys
from pathlib import Path

from typer.core import TyperGroup

from .api import Client, failure, response
from .installer import configure, parse_agent
from .schemas import CATALOG, schema

POSITIONALS = {
    "schema": "operation",
    "validation show": "report",
    "validation replay": "report",
    "renew": "lease",
    "release": "lease",
    **{
        "task " + action: "task"
        for action in (
            "show",
            "claim",
            "heartbeat",
            "release",
            "block",
            "fail",
            "complete",
            "handoff",
            "reopen",
            "cancel",
        )
    },
    "project add": "project",
    "project show": "project",
    "project files": "project",
    "project delete": "project",
    "import": "path",
    "rescan": "root",
    "diff": "left right",
    "run compare": "left right",
    "run metric": "run name value",
    "run finish": "run",
    "run show": "run",
    "run input": "run target",
    "run output": "run target",
    "batch": "items",
}
LEGACY = {
    "init",
    "tag",
    "show",
    "link",
    "unlink",
    "trace",
    "graph",
    "search",
    "rescan",
    "export",
    "import",
    "project",
}
GLOBAL = ("--db", "--workspace", "--profile", "--author", "--session")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def document(value):
    return json.loads(
        value if value.lstrip().startswith(("{", "[")) else Path(value).read_text()
    )


def parse(argv):
    parser = Parser(prog="edna", allow_abbrev=False, add_help=False)
    for key in GLOBAL:
        parser.add_argument(key)
    parser.add_argument("--json", action="store_true")
    options, rest = parser.parse_known_args(argv)
    if not rest:
        raise ValueError("Choose an operation. Try edna capabilities")
    name = rest.pop(0)
    if name == "agent":
        setup = parse_agent(Parser, rest)
        return options, "agent " + setup.action, setup
    if name in ("task", "swarm", "units", "validation") and rest in (
        ["--help"],
        ["-h"],
    ):
        group = Parser(
            prog="edna " + name,
            formatter_class=argparse.RawDescriptionHelpFormatter,
            description="\n".join(
                f"{op.split()[1]:12} {spec[0]}"
                for op, spec in CATALOG.items()
                if op.startswith(name + " ")
            ),
            epilog="See each command's --help for fields.",
        )
        group.parse_args(rest)
    if (
        name
        in ("run", "project", "note", "mcp", "task", "swarm", "units", "validation")
        and rest
    ):
        name += " " + rest.pop(0)
    if name == "mcp serve" and not rest:
        return options, name, {}
    if name not in CATALOG:
        raise ValueError(f"Unknown operation {name}")
    spec = schema(name)
    command = Parser(
        prog="edna " + name,
        description=spec["description"],
        allow_abbrev=False,
        epilog=(
            'Example rules: {"checks":[{"metric":"efficiency","unit":"1","min":0.8}]}. '
            "Use --baseline accepted or a run ID for regression checks. "
            "--strict treats warnings as failures."
            if name in ("validate", "validation record")
            else None
        ),
    )
    positional = POSITIONALS.get(
        name, "target" if "target" in spec["properties"] else ""
    ).split()
    for key in dict.fromkeys(positional + list(spec["properties"])):
        field = spec["properties"][key]
        kwargs = {
            "default": argparse.SUPPRESS,
            "help": field["description"].replace("%", "%%"),
        }
        if key in positional:
            flags = [key]
            if key not in spec["required"]:
                kwargs["nargs"] = "?"
        else:
            flags = ["--" + key.replace("_", "-")]
            aliases = {
                "parents": "--from",
                "projects": "--project",
                "description": "-d",
                "output": "-o",
            }
            if key in aliases:
                flags.append(aliases[key])
            kwargs.update(dest=key, required=key in spec["required"])
        if field["type"] == "boolean":
            kwargs["action"] = "store_true"
        elif key in ("manifest", "parameters", "proposal", "rules", "items"):
            kwargs["type"] = document
        elif field["type"] == "array":
            kwargs["action"] = "append"
        elif field["type"] == "integer":
            kwargs["type"] = int
        elif field["type"] == "number":
            kwargs["type"] = float
        if "enum" in field:
            kwargs["choices"] = field["enum"]
        command.add_argument(*flags, **kwargs)
    return options, name, vars(command.parse_args(rest))


def run(argv):
    name = "parse"
    try:
        opts, name, fields = parse(argv)
        profile = opts.profile or ("read-only" if name == "mcp serve" else "maintainer")
        client = Client(
            opts.db,
            workspace=opts.workspace,
            profile=profile,
            author=opts.author or "cli",
            session=opts.session,
        )
        if name.startswith("agent "):
            result = response(name, configure(client, fields.action, fields))
        elif name == "mcp serve":
            from .mcp_server import serve

            serve(client)
            return 0
        elif not opts.workspace:
            for key in (
                "target",
                "parent",
                "child",
                "left",
                "right",
                "root",
                "path",
                "output",
                "cwd",
            ):
                if (
                    key in fields
                    and name != "run compare"
                    and not (name == "search" and key == "path")
                    and not fields[key].startswith("edna_")
                ):
                    fields[key] = str(Path(fields[key]).resolve())
            for key in ("parents", "targets", "inputs", "outputs"):
                if key in fields:
                    fields[key] = [
                        item if item.startswith("edna_") else str(Path(item).resolve())
                        for item in fields[key]
                    ]
        if not name.startswith("agent "):
            result = client.call(name, **fields)
    except (OSError, ValueError, ImportError) as exc:
        result = failure(name, exc)
    print(
        json.dumps(result, indent=None if "--json" in argv else 2, ensure_ascii=False)
    )
    if result["errors"]:
        return 2 if result["errors"][0]["code"] == "INVALID_ARGUMENT" else 1
    if (
        name in ("validate", "validation replay", "validation record")
        and not result["data"]["passed"]
    ):
        return 3 if result["data"]["status"] == "fail" else 4
    return 1 if name == "rescan" and result["data"]["failures"] else 0


class Group(TyperGroup):
    """Preserve Typer's human commands while routing agent requests before parsing."""

    def main(self, args=None, **kwargs):
        argv = list(sys.argv[1:] if args is None else args)
        words = argv[:]
        while words and words[0].split("=")[0] in GLOBAL:
            words = words[1:] if "=" in words[0] else words[2:]
        machine = any(arg.split("=")[0] in ("--json", *GLOBAL[1:]) for arg in argv)
        if machine or (
            words
            and words[0]
            in ({name.split()[0] for name in CATALOG} | {"mcp", "agent"}) - LEGACY
        ):
            status = run(argv)
            if kwargs.get("standalone_mode", True):
                raise SystemExit(status)
            return status
        return super().main(args=argv, **kwargs)
