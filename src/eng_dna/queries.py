"""Read-only, workspace-scoped engineering queries."""

from collections import deque
from pathlib import Path

from . import artefacts
from .identity import compute_file_hash
from .schemas import Problem
from .sidecar import get_sidecar_path, read_identity


def local(conn, value):
    path = (conn.root / Path(value)).resolve()
    if not path.is_relative_to(conn.root):
        raise PermissionError("Path outside workspace")
    return path


def resolve(conn, target):
    row = artefacts.lookup_by_dna(conn, target)
    if not row:
        path = local(conn, target)
        row = artefacts.lookup_by_path(conn, str(path))
        if not row and path.is_file() and not get_sidecar_path(path).is_symlink():
            marker = read_identity(path)
            if marker:
                row = artefacts.lookup_by_dna(conn, marker.dna_token)
                if row and local(conn, row["path"]).exists():
                    raise Problem("IDENTITY_CONFLICT", "Copied identity")
                if row:
                    row["path"] = str(path)
    if not row:
        raise Problem("NOT_TRACKED", f"No tracked artefact for {target}")
    local(conn, row["path"])
    return row


def summary(conn, row):
    path = local(conn, row["path"])
    return {
        "dna": row["dna_token"],
        "path": str(path.relative_to(conn.root)),
        **{
            k: row[k]
            for k in ("hash", "type", "description", "created_at", "updated_at")
        },
    }


def check(conn, row):
    path = local(conn, row["path"])
    try:
        if not path.is_file():
            return {"integrity": "missing"}
        if get_sidecar_path(path).is_symlink():
            return {"integrity": "conflict"}
        marker = read_identity(path)
        current = artefacts.lookup_by_path(conn, str(path))
        if current and current["id"] != row["id"]:
            return {"integrity": "historical"}
        digest = compute_file_hash(path)
        state = "verified" if digest == row["hash"] else "changed"
        if marker and marker.dna_token != row["dna_token"]:
            state = "conflict"
        return {
            "integrity": state,
            "observed_hash": digest,
            "sidecar": "missing_or_invalid"
            if not marker
            else "matching"
            if marker.file_hash == row["hash"] and marker.dna_token == row["dna_token"]
            else "stale",
        }
    except OSError as exc:
        return {"integrity": "unreadable", "error": str(exc)}


def inspect(conn, row):
    aid = row["id"]
    return {
        **summary(conn, row),
        **check(conn, row),
        "tags": artefacts.list_tags(conn, aid),
        "projects": [p["id"] for p in artefacts.list_projects(conn, aid)],
        "parent_count": conn.execute(
            "SELECT COUNT(*) n FROM edges WHERE child_id=?", (aid,)
        ).fetchone()["n"],
        "child_count": conn.execute(
            "SELECT COUNT(*) n FROM edges WHERE parent_id=?", (aid,)
        ).fetchone()["n"],
    }


def page(rows, args):
    limit = args.get("limit", 25)
    offset = args.get("offset", 0)
    return {
        "items": rows[:limit],
        "next_offset": offset + limit if len(rows) > limit else None,
    }


def select(conn, sql, params, args):
    rows = conn.execute(
        sql + " LIMIT ? OFFSET ?",
        [*params, args.get("limit", 25) + 1, args.get("offset", 0)],
    ).fetchall()
    return page(rows, args)


def search(conn, args, verify=False):
    conditions = ["1"]
    values = []

    def add(sql, *params):
        conditions.append(sql)
        values.extend(params)

    for key, expression in (
        ("type", "a.type=?"),
        ("since", "a.updated_at>=?"),
        ("until", "a.updated_at<=?"),
        ("path", "a.path GLOB ?"),
        (
            "project",
            "EXISTS(SELECT 1 FROM artefact_projects WHERE artefact_id=a.id AND project_id=?)",
        ),
    ):
        if key in args:
            add(expression, args[key])
    for tag in args.get("tag", []):
        add("EXISTS(SELECT 1 FROM tags WHERE artefact_id=a.id AND tag=?)", tag.lower())
    if "query" in args:
        pattern = "%" + args["query"] + "%"
        add(
            """(a.path LIKE ? OR a.description LIKE ? OR EXISTS(SELECT 1 FROM notes WHERE artefact_id=a.id AND note LIKE ?)
        OR EXISTS(SELECT 1 FROM memory_links l JOIN memory m ON l.memory=m.id WHERE l.dna=a.dna_token AND m.text LIKE ?))""",
            *[pattern] * 4,
        )
    for key, other in (("parent", "child"), ("child", "parent")):
        if key in args:
            add(
                f"EXISTS(SELECT 1 FROM edges WHERE {key}_id=? AND {other}_id=a.id)",
                resolve(conn, args[key])["id"],
            )
    if "run" in args or "parameter" in args:
        clause = "EXISTS(SELECT 1 FROM run_files f JOIN runs r ON r.id=f.run WHERE f.dna=a.dna_token"
        params = []
        if "run" in args:
            clause += " AND r.id=?"
            params.append(args["run"])
        if "parameter" in args:
            key, sep, value = args["parameter"].partition("=")
            if not sep:
                raise ValueError("Use key=value")
            clause += " AND EXISTS(SELECT 1 FROM json_each(r.parameters) WHERE key=? AND CAST(value AS TEXT)=?)"
            params.extend([key, value])
        add(clause + ")", *params)
    sql = (
        "SELECT a.* FROM artefacts a WHERE "
        + " AND ".join(conditions)
        + " ORDER BY a.id DESC"
    )
    if "integrity" not in args:
        result = select(conn, sql, values, args)
        result["items"] = [
            inspect(conn, r) if verify else summary(conn, r) for r in result["items"]
        ]
        return result
    rows = []
    skip = args.get("offset", 0)
    for row in conn.execute(sql, values):
        data = inspect(conn, row)
        if data["integrity"] == args["integrity"]:
            if skip:
                skip -= 1
                continue
            rows.append(data)
            if len(rows) > args.get("limit", 25):
                break
    return page(rows, args)


def history(conn, row, args):
    return select(
        conn,
        "SELECT event_type,description,metadata,created_at FROM events WHERE artefact_id=? ORDER BY id DESC",
        [row["id"]],
        args,
    )


def graph(conn, root, args, impact=False):
    scope = args.get("scope", "ancestors")
    depth = args.get("depth", 5)
    start = args.get("offset", 0)
    limit = args.get("limit", 25)
    queue = deque([(root, 0)])
    seen = {root["id"]}
    edges = []
    visited_edges = set()
    nodes = {}
    count = 0
    while queue:
        row, distance = queue.popleft()
        if distance >= depth:
            continue
        for down in (True, False):
            if scope != ("descendants" if down else "ancestors") and scope != "full":
                continue
            source, dest = ("parent", "child") if down else ("child", "parent")
            sql = f"""SELECT a.*, e.relation_type,e.reason,e.id edge_id FROM edges e
            JOIN artefacts a ON a.id=e.{dest}_id WHERE e.{source}_id=? ORDER BY e.id"""
            for neighbor in conn.execute(sql, (row["id"],)):
                if neighbor["edge_id"] in visited_edges:
                    continue
                visited_edges.add(neighbor["edge_id"])
                if neighbor["id"] not in seen:
                    seen.add(neighbor["id"])
                    queue.append((neighbor, distance + 1))
                if count < start:
                    count += 1
                    continue
                if len(edges) == limit:
                    return {
                        "nodes": list(nodes.values()),
                        "edges": edges,
                        "next_offset": start + limit,
                    }
                parent, child = (row, neighbor) if down else (neighbor, row)
                for node in (parent, child):
                    nodes[node["id"]] = summary(conn, node)
                edge = {
                    "parent": parent["dna_token"],
                    "child": child["dna_token"],
                    "relation": neighbor["relation_type"],
                    "reason": neighbor["reason"],
                    "depth": distance + 1,
                }
                if impact:
                    captured = conn.execute(
                        """SELECT i.hash,i.run FROM run_files i JOIN run_files o ON i.run=o.run
                    WHERE i.dna=? AND i.role='input' AND o.dna=? AND o.role='output' AND o.hash=? ORDER BY i.rowid DESC LIMIT 1""",
                        (edge["parent"], edge["child"], child["hash"]),
                    ).fetchone()
                    current = check(conn, parent)
                    edge["evidence"] = captured
                    edge["input_state"] = current["integrity"]
                    edge["assessment"] = "potential_dependency"
                    if captured and current.get("observed_hash"):
                        edge["assessment"] = (
                            "input_changed"
                            if captured["hash"] != current["observed_hash"]
                            else "input_matches"
                        )
                edges.append(edge)
    return {"nodes": list(nodes.values()), "edges": edges, "next_offset": None}
