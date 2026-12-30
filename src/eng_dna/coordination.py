"""Cooperative local task board. The client's write transaction serialises claims."""

import hashlib
import json
import time
from collections import Counter
from sqlite3 import Connection
from uuid import uuid4

from . import queries, records
from .schemas import Problem

DEFAULT_TTL = 900


def handles(name: str) -> bool:
    """Identify operations implemented by the coordination layer."""
    return name.startswith(("task ", "swarm ")) or name in {
        "reserve",
        "reservations",
        "renew",
        "release",
        "conflicts",
    }


def _key(prefix):
    return prefix + "_" + uuid4().hex


def _resources(conn, project, args):
    keys = set()
    if "resource" in args:
        keys.add("resource:" + args["resource"].strip())
    for target in args.get("targets", []) + (
        [args["target"]] if "target" in args else []
    ):
        row = queries.resolve(conn, target)
        if not conn.execute(
            "SELECT 1 FROM artefact_projects WHERE project_id=? AND artefact_id=?",
            (project, row["id"]),
        ).fetchone():
            raise ValueError("Choose an artefact in the project")
        keys.add("file:" + queries.summary(conn, row)["path"])
    if "manifest" in args:
        manifest = args["manifest"]
        if manifest.get("project", project) != project:
            raise ValueError("Manifest project differs from reservation")
        required = {"tool", "version", "parameters", "inputs"}
        if not required <= manifest.keys() or manifest.keys() - required - {
            "project",
            "command",
            "cwd",
        }:
            raise ValueError(
                "Supply a run find manifest with tool, version, parameters and inputs"
            )
        if (
            not isinstance(manifest["parameters"], dict)
            or not isinstance(manifest["inputs"], list)
            or not manifest["inputs"]
        ):
            raise ValueError("Supply parameters and nonempty inputs")
        records.safe_settings(manifest)
        spec = {k: v for k, v in manifest.items() if k not in ("project", "inputs")}
        if any(
            not isinstance(v, str) or not v.strip()
            for k, v in spec.items()
            if k != "parameters"
        ):
            raise ValueError("Use nonempty strings for calculation metadata")
        if "cwd" in spec:
            spec["cwd"] = str(queries.local(conn, spec["cwd"]).relative_to(conn.root))
        spec["inputs"] = {}
        for target in manifest["inputs"]:
            if not isinstance(target, str):
                raise ValueError("Inputs must be paths or DNA tokens")
            row = queries.resolve(conn, target)
            if queries.check(conn, row)["integrity"] != "verified":
                raise Problem(
                    "HASH_MISMATCH", "Verify calculation inputs before reserving"
                )
            spec["inputs"][row["dna_token"]] = row["hash"]
        keys.add(
            "calculation:"
            + hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
        )
    return sorted(keys)


def _history(conn, after=0):
    for row in conn.execute(
        "SELECT id,details FROM audit WHERE operation='coordination' AND id>? ORDER BY id",
        (after,),
    ):
        yield {"cursor": row["id"], **json.loads(row["details"])}


def _load(conn, now):
    """Fold committed and same-batch events into current records."""
    items = {}
    for event in _history(conn):
        item = event["record"]
        if event["action"] == "reset":
            items = {k: v for k, v in items.items() if v["project"] != item["project"]}
            continue
        key = item["id"]
        if item["type"] == "worker":
            key = (item["project"], item["author"], item["session"])
        items[key] = item
    for item in items.values():
        if item["status"] != "released" and item.get("expires_at", now + 1) <= now:
            if item["type"] == "task":
                _clear(item)
                item.update(status="open", expired=True)
            else:
                item["status"] = "expired"
    return items


def _clear(item):
    for k in ("lease", "expires_at", "author", "session", "ttl", "started_run"):
        item.pop(k, None)


def _active(items):
    return [
        i for i in items.values() if i["status"] in ("claimed", "reserved", "online")
    ]


def _overlap(active, project, keys):
    hits = []
    for row in active:
        common = set(row.get("resources", [])).intersection(keys)
        if project != row["project"]:
            common = {k for k in common if k.startswith("file:")}
        if common:
            hits.append(
                {
                    "id": row["id"],
                    "project": row["project"],
                    "author": row["author"],
                    "session": row["session"],
                    "expires_at": row["expires_at"],
                    "resources": sorted(common),
                }
            )
    return hits


def _tasks(items, project):
    active = _active(items)
    tasks = []
    for row in items.values():
        if row["project"] != project or row["type"] != "task":
            continue
        waiting = [k for k in row["depends_on"] if items[k]["status"] != "completed"]
        conflicts = (
            _overlap(active, project, row["resources"])
            if row["status"] == "open"
            else []
        )
        tasks.append(
            {
                **row,
                "waiting_for": waiting,
                "conflicts": conflicts,
                "ready": row["status"] == "open" and not waiting and not conflicts,
            }
        )
    return sorted(tasks, key=lambda t: -t["priority"])


def _status(items, project, now):
    tasks = _tasks(items, project)
    rows = [i for i in _active(items) if i["project"] == project]
    workers = {}
    for row in rows:
        key = (row["author"], row["session"])
        worker = workers.setdefault(
            key, {"author": key[0], "session": key[1], "work": [], "expires_at": 0}
        )
        worker["expires_at"] = max(worker["expires_at"], row["expires_at"])
        if row["type"] == "worker":
            worker["activity"] = row.get("text")
        else:
            worker["work"].append(row["id"])
    return {
        "project": project,
        "now": now,
        "workers": list(workers.values()),
        "counts": dict(Counter(t["status"] for t in tasks)),
        "ready": [t["id"] for t in tasks if t["ready"]],
        "blocked": [
            t["id"]
            for t in tasks
            if t["status"] == "blocked" or (t["status"] == "open" and not t["ready"])
        ],
        "reservations": [r for r in rows if r["type"] != "worker"],
        "expired": [
            r["id"]
            for r in items.values()
            if r["project"] == project
            and (r.get("expired") or r["status"] == "expired")
        ],
    }


def briefing(conn: Connection, project: str) -> dict:
    """Return open coordination records for the bounded engineering briefing."""
    now = int(time.time())
    items = _load(conn, now)
    status = _status(items, project, now)
    return {
        "workers": status["workers"],
        "work_queue": [
            t
            for t in _tasks(items, project)
            if t["status"] not in ("completed", "cancelled")
        ],
        "reservations": [
            r for r in status["reservations"] if r["type"] == "reservation"
        ],
    }


def _page(rows, args):
    return {"total": len(rows), **queries.page(rows[args.get("offset", 0) :], args)}


def _events(conn, args):
    after = args.get("after", 0)
    limit = args.get("limit", 25)
    rows = []
    for e in _history(conn, after):
        if e["record"]["project"] != args["project"]:
            continue
        if e["action"] == "reset":
            rows.clear()
        elif len(rows) <= limit:
            rows.append(e)
    selected = rows[:limit]
    return {
        "items": selected,
        "cursor": selected[-1]["cursor"] if selected else after,
        "has_more": len(rows) > limit,
    }


def _grant(row, author, session, now, args):
    ttl = args.get("ttl", row.get("ttl", DEFAULT_TTL))
    row.update(author=author, session=session, ttl=ttl, expires_at=now + ttl)
    row.pop("expired", None)


def _owner(row, args, author, session):
    if not row.get("lease") or row["lease"] != args["lease"]:
        raise Problem(
            "STALE_LEASE", "Lease expired, released or replaced. Read current state."
        )
    if (row["author"], row["session"]) != (author, session):
        raise Problem(
            "NOT_OWNER", "Only the owning author and session may change this lease"
        )


def _task_change(conn, items, op, args, author, session, now):
    project = args.get("project")
    if op == "create":
        deps = list(dict.fromkeys(args.get("depends_on", [])))
        for key in deps:
            dep = items.get(key)
            if (
                not dep
                or dep["type"] != "task"
                or dep["project"] != project
                or dep["status"] == "cancelled"
            ):
                raise ValueError(
                    "Dependencies must be existing, non-cancelled project tasks"
                )
        return {
            "id": _key("task"),
            "type": "task",
            "project": project,
            "title": args["title"],
            "description": args.get("description"),
            "assignee": args.get("assignee"),
            "priority": args.get("priority", 50),
            "depends_on": deps,
            "status": "open",
            "resources": _resources(conn, project, args),
            **({"manifest": args["manifest"]} if "manifest" in args else {}),
            "created_by": author,
            "created_at": now,
        }
    if op == "next":
        chosen = next(
            (
                t
                for t in _tasks(items, project)
                if t["ready"] and t["assignee"] in (None, author)
            ),
            None,
        )
        if not chosen:
            raise Problem("NO_READY_TASK", "No ready work for this author")
        row = items[chosen["id"]]
        op = "claim"
    else:
        row = items.get(args["task"])
        if not row or row["type"] != "task":
            raise Problem("TASK_NOT_FOUND", "Unknown task")
        project = row["project"]
    if op == "claim":
        if row["status"] != "open":
            raise Problem("TASK_UNAVAILABLE", "Task is not open")
        if row["assignee"] not in (None, author):
            raise Problem("NOT_ASSIGNED", "Task assigned to another author")
        if any(items[k]["status"] != "completed" for k in row["depends_on"]):
            raise Problem("DEPENDENCY_PENDING", "Complete dependencies first")
        _check_free(items, project, row["resources"])
        row.update(status="claimed", lease=_key("lease"))
        _grant(row, author, session, now, args)
    elif op in ("reopen", "cancel"):
        allowed = (
            {"blocked", "failed"} if op == "reopen" else {"open", "blocked", "failed"}
        )
        if row["status"] not in allowed:
            raise Problem(
                "TASK_UNAVAILABLE", "Invalid transition from " + row["status"]
            )
        row["status"] = "open" if op == "reopen" else "cancelled"
        row.pop("expired", None)
        if "assignee" in args:
            row["assignee"] = args["assignee"]
    else:
        _owner(row, args, author, session)
        if op == "heartbeat":
            _grant(row, author, session, now, args)
        else:
            if row.get("started_run") and op in ("complete", "fail", "block"):
                if args.get("run", row["started_run"]) != row["started_run"]:
                    raise ValueError(
                        "Result must reference the run started with this claim"
                    )
                args = {**args, "run": row["started_run"]}
            if "run" in args:
                run = records.get_run(conn, args["run"])
                if run["project"] != project:
                    raise ValueError("Choose a run from this project")
            _clear(row)
            row["status"] = {
                "complete": "completed",
                "release": "open",
                "block": "blocked",
                "fail": "failed",
                "handoff": "open",
            }[op]
            if op == "handoff":
                row["assignee"] = args["assignee"]
            if op == "complete":
                row["completed_by"] = author
    if op not in ("claim", "heartbeat"):
        for key in ("text", "evidence", "run"):
            row.pop(key, None)
    for key in ("text", "evidence", "run"):
        if key in args:
            row[key] = args[key]
    return row


def _check_free(items, project, keys):
    hits = _overlap(_active(items), project, keys)
    if hits:
        raise Problem(
            "RESERVATION_CONFLICT",
            "Already reserved by " + hits[0]["author"] + " (" + hits[0]["id"] + ")",
        )


def dispatch(
    conn: Connection, name: str, args: dict, author: str, session: str | None
) -> dict:
    """Read or append an attributed snapshot inside the caller's transaction."""
    if name == "swarm events":
        return _events(conn, args)
    now = int(time.time())
    items = _load(conn, now)
    project = args.get("project")
    if name == "swarm status":
        return _status(items, project, now)
    if name == "reservations":
        return _page(
            [
                i
                for i in _active(items)
                if i["project"] == project and i["type"] != "worker"
            ],
            args,
        )
    if name == "task show":
        task = items.get(args["task"])
        if not task or task["type"] != "task":
            raise Problem("TASK_NOT_FOUND", "Unknown task")
        return next(t for t in _tasks(items, task["project"]) if t["id"] == task["id"])
    if name == "task list":
        rows = _tasks(items, project)
        if "assignee" in args:
            rows = [t for t in rows if t["assignee"] == args["assignee"]]
        if "status_filter" in args:
            state = args["status_filter"]
            rows = [
                t
                for t in rows
                if (t["ready"] if state == "ready" else t["status"] == state)
            ]
        return _page(rows, args)
    if name in ("conflicts", "reserve"):
        keys = _resources(conn, project, args)
        if not keys:
            raise ValueError("Choose target, resource or manifest")
        if name == "conflicts":
            hits = _overlap(_active(items), project, keys)
            return {"available": not hits, "conflicts": hits, "resources": keys}
    if not author or not author.strip() or not session or not session.strip():
        raise ValueError(
            "Set --author and a distinct --session for coordination writes"
        )
    if name.startswith("task "):
        row = _task_change(conn, items, name.split()[1], args, author, session, now)
    elif name == "swarm heartbeat":
        row = {
            "id": _key("worker"),
            "type": "worker",
            "project": project,
            "status": "online",
            "text": args.get("text"),
        }
        _grant(row, author, session, now, args)
    elif name == "reserve":
        _check_free(items, project, keys)
        lease = _key("lease")
        row = {
            "id": lease,
            "type": "reservation",
            "project": project,
            "lease": lease,
            "status": "reserved",
            "resources": keys,
            "reason": args.get("reason"),
        }
        _grant(row, author, session, now, args)
    else:
        row = items.get(args["lease"])
        if not row or row["type"] != "reservation" or row["status"] != "reserved":
            raise Problem(
                "STALE_LEASE", "No live standalone reservation for this lease"
            )
        _owner(row, args, author, session)
        if name == "renew":
            _grant(row, author, session, now, args)
        else:
            row["status"] = "released"
    _save(conn, name, author, session, row, now)
    return row


def _save(conn, name, author, session, row, now):
    row["updated_at"] = now
    event = {"action": name, "author": author, "session": session, "record": row}
    conn.execute(
        "INSERT INTO audit(operation,author,session,details) VALUES('coordination',?,?,?)",
        (author, session, json.dumps(event)),
    )


def start_run(conn: Connection, args: dict, author: str, session: str | None) -> dict:
    """Bind one exact calculation to a live lease in the run's transaction."""
    project = args.get("project")
    manifest = {k: v for k, v in args.items() if k != "lease"}
    keys = _resources(conn, project, {"manifest": manifest})
    now = int(time.time())
    row = next(
        (r for r in _active(_load(conn, now)) if r.get("lease") == args["lease"]), None
    )
    if not row:
        raise Problem("STALE_LEASE", "No current calculation reservation")
    _owner(row, args, author, session)
    if project != row["project"] or keys[0] not in row["resources"]:
        raise Problem(
            "VERSION_CONFLICT", "Run differs from the reserved project or manifest"
        )
    if row.get("started_run"):
        raise Problem(
            "RUN_ALREADY_STARTED", "Lease already used for " + row["started_run"]
        )
    run = records.record_run(conn, "run start", manifest, author, session)
    row["started_run"] = run["id"]
    _save(conn, "run start", author, session, row, now)
    return run
