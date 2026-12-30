"""Read-only engineering memory views over existing notes and run snapshots."""

import json
from collections import defaultdict
from itertools import zip_longest
from sqlite3 import Connection

from . import coordination, records
from .queries import local, page
from .schemas import Problem


def _notes(conn, project, state="current"):
    args = {"project": project, "state": state, "limit": 500}
    while True:
        result = records.notes(conn, args)
        yield from result["items"]
        if result["next_offset"] is None:
            return
        args["offset"] = result["next_offset"]


def _negative(note):
    return note["review"] == "rejected" or note["kind"] in {
        "failure",
        "rejection",
        "inconclusive",
    }


def _attempts(conn, project, notes):
    linked = defaultdict(list)
    for note in notes:
        if note["run"]:
            linked[note["run"]].append(note)
    for row in conn.execute(
        """SELECT id FROM runs WHERE project=?
        ORDER BY COALESCE(finished,started) DESC,rowid DESC""",
        (project,),
    ):
        run = records.run_detail(conn, row["id"])
        run["notes"] = linked.pop(run["id"], [])
        yield run
    # Project notes may refer to a workspace run without a project.
    for key, items in linked.items():
        yield {**records.run_detail(conn, key), "notes": items}


def _contains(item, term):
    return term.casefold() in json.dumps(item, ensure_ascii=False).casefold()


def _failures(runs, notes, args):
    items = []
    for run in runs:
        reasons = [n for n in run["notes"] if _negative(n)]
        if reasons or run["status"] == "failed":
            items.append(
                {
                    "run": run["id"],
                    "outcome": run["status"],
                    "reasons": [n["text"] for n in reasons]
                    or ([run["validation"]] if run["validation"] else []),
                    "attempt": run,
                }
            )
    for note in notes:
        if not note["run"] and _negative(note):
            items.append(
                {
                    "run": None,
                    "outcome": note["kind"]
                    if note["review"] != "rejected"
                    else "rejected",
                    "reasons": [note["text"]],
                    "note": note,
                }
            )
    if "query" in args:
        items = [item for item in items if _contains(item, args["query"])]
    return _paginate(items, args)


def _paginate(items, args):
    start = args.get("offset", 0)
    return {"total": len(items), **page(items[start:], args)}


def _precedent(runs, proposal, args):
    wanted = proposal.get(
        "parameters",
        {k: v for k, v in proposal.items() if k not in ("project", "tool")},
    )
    if not isinstance(wanted, dict) or not wanted:
        raise ValueError("Supply non-empty proposal parameters")
    if "tool" in proposal and not isinstance(proposal["tool"], str):
        raise ValueError("Expected a tool name")
    matches = []
    for run in runs:
        if "tool" in proposal and proposal["tool"] != run["tool"]:
            continue
        prior = run["parameters"]
        shared = wanted.keys() & prior.keys()
        if not shared:
            continue
        same = sorted(
            k
            for k in shared
            if json.dumps(wanted[k], sort_keys=True)
            == json.dumps(prior[k], sort_keys=True)
        )
        differences = {
            k: {"previous": prior[k], "proposed": wanted[k]}
            for k in sorted(shared)
            if k not in same
        }
        matches.append(
            {
                "run": run["id"],
                "outcome": run["status"],
                "matched": same,
                "differences": differences,
                "unknown": sorted(wanted.keys() - shared),
                "additional": sorted(prior.keys() - shared),
                "relevance": len(same) / len(wanted),
                "attempt": run,
            }
        )
    matches.sort(
        key=lambda m: (-len(m["matched"]), len(m["unknown"]), len(m["additional"]))
    )
    return _paginate(matches, args)


def _activity(conn, project, session):
    """Resolve a checkpoint using project writes, including run completion."""
    if not session:
        return lambda key, timestamp: True
    refs = {
        row["ref"]
        for row in conn.execute(
            """SELECT id ref FROM memory WHERE project=? UNION SELECT id FROM runs WHERE project=?
        UNION SELECT a.dna_token FROM artefacts a JOIN artefact_projects p
        ON a.id=p.artefact_id WHERE p.project_id=?""",
            (project, project, project),
        )
    }
    latest = {}
    checkpoint = None
    for event in conn.execute(
        "SELECT id,session,details,created FROM audit ORDER BY id"
    ):
        details = json.loads(event["details"])
        if details.get("record", {}).get("project") == project and event["session"] == session:
            checkpoint = event
        for ref in [details.get("id"), details.get("dna"), *details.get("refs", [])]:
            if ref in refs:
                latest[ref] = event["id"]
                if event["session"] == session:
                    checkpoint = event
    if not checkpoint:
        raise Problem(
            "SESSION_NOT_FOUND",
            "No audited project activity for this session",
        )
    return lambda key, timestamp: (
        latest[key] > checkpoint["id"]
        if key in latest
        else timestamp > checkpoint["created"]
    )


def _sections(conn, project, notes, runs, args):
    sections = defaultdict(list)
    recent = _activity(conn, project, args.get("since"))
    names = {
        "objective": "objectives",
        "constraint": "constraints",
        "decision": "decisions",
        "validation": "validation",
        "hypothesis": "hypotheses",
        "question": "questions",
        "task": "tasks",
        "issue": "issues",
        "handover": "handovers",
        "baseline": "baseline",
        "fact": "facts",
    }
    baseline = None
    for note in notes:
        kind = note["kind"]
        section = names.get(kind, "observations")
        if _negative(note):
            section = "failures"
        elif (
            kind in ("decision", "objective", "constraint", "baseline", "fact")
            and note["review"] != "accepted"
        ):
            section = "proposals"
        if section == "baseline":
            if sections["baseline"]:
                continue
            baseline = note["run"]
        if section in (
            "observations",
            "validation",
            "handovers",
            "failures",
            "proposals",
        ) and not recent(note["id"], note["created"]):
            continue
        sections[section].append(note)
    for run in runs:
        summary = {
            k: run[k]
            for k in (
                "id",
                "tool",
                "status",
                "validation",
                "parameters",
                "metrics",
                "files",
                "author",
                "session",
                "started",
                "finished",
            )
        }
        if not summary["validation"]:
            del summary["validation"]
        if baseline == run["id"]:
            sections["baseline_result"].append(summary)
            if run["status"] == "success":
                continue
        if run["status"] == "running":
            sections["active_agents"].append(summary)
        elif recent(run["id"], run["finished"] or run["started"]):
            sections["failures" if run["status"] == "failed" else "results"].append(
                summary
            )
    for file in conn.execute(
        """SELECT a.dna_token dna,a.path,a.type,a.updated_at FROM artefacts a
        JOIN artefact_projects p ON p.artefact_id=a.id WHERE p.project_id=?
        ORDER BY a.updated_at DESC,a.id DESC""",
        (project,),
    ):
        if recent(file["dna"], file["updated_at"]):
            file["path"] = str(local(conn, file["path"]).relative_to(conn.root))
            sections["artefacts"].append(file)
    sections.update(coordination.briefing(conn, project))
    return sections


def _size(value):
    return len(json.dumps(value, ensure_ascii=False).encode())


def _brief(sections, args):
    budget = args.get("budget", 2000)
    focus = args.get("focus", "").casefold()
    order = "objectives constraints baseline baseline_result decisions work_queue workers reservations issues tasks questions hypotheses failures results validation artefacts handovers active_agents facts observations proposals".split()
    groups = [key for key in order if sections.get(key)]
    for key in groups:
        if focus:
            sections[key].sort(key=lambda item: not _contains(item, focus))
    queue = [
        (key, item)
        for layer in zip_longest(*(sections[k] for k in groups))
        for key, item in zip(groups, layer)
        if item is not None
    ]
    if focus:
        queue.sort(key=lambda pair: not (focus in pair[0] or _contains(pair[1], focus)))
    data = {
        "project": args["project"],
        "budget": budget,
        "estimated_tokens": budget,
        "omitted": {key: len(sections[key]) for key in groups},
        "sections": {},
    }
    if _size(data) > budget * 4:
        raise ValueError("Increase budget for project metadata")
    used = _size(data)
    for key, item in queue:
        bucket = data["sections"].get(key)
        overhead = 2 if bucket else _size({key: []})
        available = budget * 4 - used - overhead
        if available < 1:
            continue
        if _size(item) > available:
            item = {
                k: item[k]
                for k in (
                    "id",
                    "dna",
                    "kind",
                    "title",
                    "assignee",
                    "session",
                    "review",
                    "run",
                    "text",
                    "status",
                    "tool",
                    "author",
                )
                if item.get(k)
            }
            item["truncated"] = True
            if "text" in item:
                item["text"] = item["text"][
                    : max(0, (available - _size({**item, "text": ""})) // 4)
                ]
        length = _size(item)
        if length <= available:
            data["sections"].setdefault(key, []).append(item)
            data["omitted"][key] -= 1
            used += overhead + length
    data["estimated_tokens"] = (_size(data) + 3) // 4
    return data


def query(conn: Connection, name: str, args: dict) -> dict:
    """Resolve one project and build a reproducible view without changing records."""
    proposal = args.get("proposal", {})
    project = args.get("project", proposal.get("project"))
    if "project" in proposal and proposal["project"] != project:
        raise ValueError("Proposal and request projects differ")
    if project is None:
        projects = conn.execute("SELECT id FROM projects LIMIT 2").fetchall()
        if len(projects) != 1:
            raise ValueError("Specify a project")
        project = projects[0]["id"]
    if not isinstance(project, str):
        raise ValueError("Expected a project ID")
    records.project(conn, project)
    notes = list(_notes(conn, project))
    runs = _attempts(conn, project, notes)
    if name == "precedent":
        return {"project": project, **_precedent(runs, proposal, args)}
    if name == "failures":
        return {"project": project, **_failures(runs, notes, args)}
    return _brief(
        _sections(conn, project, notes, runs, args), {**args, "project": project}
    )
