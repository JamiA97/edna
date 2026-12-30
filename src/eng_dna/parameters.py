"""Descriptions and examples shared by the CLI, Python client and MCP schemas."""

from copy import deepcopy

FIELDS = {
    "after": "Exclusive audit cursor from the last swarm events response. Start at 0.",
    "assignee": "Exact worker author label, independent of its session ID.",
    "author_filter": "Only include writes attributed to this exact author label.",
    "baseline": "Successful reference run ID from this project or 'accepted' for the newest current accepted baseline. Supply only for regression rules.",
    "budget": "Approximate token allowance for the data object at four UTF-8 bytes per token. Defaults to 2000.",
    "child": "Path or DNA of an immediate child. Returns its recorded parents.",
    "command": "Recorded command summary for provenance. Omit credentials. EDNA never executes this string.",
    "cwd": "Working directory inside the workspace. Relative paths start at the workspace root.",
    "depends_on": "Existing task IDs in the same project. All must complete before this task can be claimed.",
    "depth": "Maximum number of lineage edges to follow from the root. Defaults to five.",
    "description": "Human-readable purpose or context for this record.",
    "detail": "Brief limits history, standard includes more evidence, full expands runs. Defaults to standard.",
    "dry_run": "Preview changes and roll them back. IDs from a preview are temporary.",
    "evidence": "Reference supporting the result, such as a run ID, report ID or log location.",
    "expected_dna": "Require this exact existing file identity to detect concurrent replacements.",
    "expected_hash": "Require this SHA-256 digest of current file bytes before tagging.",
    "focus": "Case-insensitive term to prioritise in section names and record text, such as geometry.",
    "force": "Confirm removal of the project and memberships after reviewing the dry run.",
    "force_overwrite": "Maintainer override to update an existing hash without a new snapshot. Defaults to false.",
    "inputs": "Tracked input paths or DNA tokens. EDNA verifies their current content before capture.",
    "integrity": "Restrict matches to this on-disk integrity state. Requires reading candidate files.",
    "items": "Ordered contributor operations with arguments. Nested batches and per-item retry or preview flags are forbidden.",
    "kind": "Engineering note category, such as decision, observation or validation.",
    "lease": "Active lease ID issued to this author and session. Stop if the lease has expired.",
    "left": "Path or DNA token of the first artefact in the comparison.",
    "limit": "Maximum records per page, default 25. Continue from next_offset when present.",
    "manifest": "Exact calculation settings and tracked inputs. Use the same units, names and values as the recorded calculation.",
    "mode": "Snapshot creates a new identity on change. Wip updates the existing identity. Defaults to snapshot.",
    "name": "Metric name, unique within this run. Repeating it overwrites its value.",
    "offset": "Zero-based page start. Use the previous next_offset, starting at 0.",
    "operation": "Space-separated operation name such as 'run list'. Omit for every schema.",
    "output": "New workspace JSON file to create with maintainer access. Omit to return the bundle.",
    "outputs": "Tracked result paths or DNA tokens to verify and capture when closing the run.",
    "parameter": "Exact top-level run parameter formatted as key=value, for example rpm=12000.",
    "parameters": "JSON object of named solver settings. Include units in names where needed and exclude secrets.",
    "parent": "Path or DNA of a direct parent. Returns its recorded children.",
    "parents": "Existing parent paths or DNA tokens that supply inputs to the child.",
    "path": "Workspace-relative path of the lineage bundle or directory.",
    "priority": "Queue priority from 0 to 100, highest first. Defaults to 50.",
    "project": "Exact project ID from discovery or project list, such as compressor. Omit only when optional.",
    "projects": "Existing project IDs to associate with this file.",
    "proposal": "Proposed settings as a flat map or a parameters object with optional project and tool. Supply at least one parameter.",
    "purge_sidecars": "Also remove matching sidecars exclusive to this project. Defaults to false.",
    "query": "Text fragment to match in engineering note text. SQL LIKE wildcards % and _ are supported.",
    "reason": "Short explanation of why this relationship or reservation is needed.",
    "relation": "Relationship label from parent to child. Defaults to derived_from.",
    "report": "Saved validation memo ID returned by validation record or validation list.",
    "request_id": "Unique retry key for this write. Reuse only with identical arguments, workspace, author and session.",
    "resource": "Project-local resource name to reserve exclusively, such as solver-seat-1.",
    "review": "Review stage of the note. An accepted note represents an explicit review decision.",
    "right": "Path or DNA token of the second artefact in the comparison.",
    "root": "Directory to scan within the workspace. Defaults to the workspace root.",
    "run": "Exact execution ID returned by run list or run start, including its run_ prefix.",
    "scope": "Direction relative to the root. Ancestors follows inputs, descendants follows outputs and full traverses both.",
    "session_filter": "Only include writes attributed to this exact session ID.",
    "since": "Inclusive lower bound on recorded file update time, UTC YYYY-MM-DD HH:MM:SS.",
    "state": "Note lifecycle filter. Defaults to all revisions. Current excludes superseded records.",
    "status": "Recorded solver outcome. Success creates lineage for captured files.",
    "status_filter": "Restrict to this task state. Ready means open with dependencies satisfied and resources available.",
    "strict": "Treat advisory warnings as failures. Defaults to false.",
    "supersedes": "Earlier memo ID in the same project to replace immediately while retaining its history.",
    "tag": "Lowercase-friendly file labels, such as baseline or mesh.",
    "target": "Tracked file path relative to the workspace or an exact edna_ DNA token for a specific revision.",
    "targets": "Tracked workspace paths or DNA tokens identifying the files involved.",
    "task": "Exact task ID from task list or a claim, including its task_ prefix.",
    "text": "Engineering note, progress update or explanation for the selected action. Exclude secrets.",
    "title": "Short task objective visible to the worker queue.",
    "to": "Case-sensitive destination unit, such as kPa. Use units list for supported symbols.",
    "tool": "Exact solver or executable name recorded on the run, such as toy-score.",
    "ttl": "Lease or presence duration in seconds. Starts at 900 by default. Work renewals retain the prior duration unless overridden.",
    "type": "Engineering file category such as geometry, mesh or report.",
    "unit": "Case-sensitive unit symbol for the value. Use 1 for a dimensionless fraction or % for percent.",
    "until": "Inclusive upper bound on recorded file update time, UTC YYYY-MM-DD HH:MM:SS.",
    "validation": "Optional solver verification summary saved with the execution. Separate from a structured report.",
    "value": "Finite numeric reading expressed in the specified unit.",
    "version": "Exact software version string used for this calculation.",
}

OVERRIDES = {
    ("project add", "name"): "Display name for the new engineering project.",
    ("project add", "project"): "New unique project ID to use in subsequent calls.",
    (
        "tag",
        "target",
    ): "Path of an existing engineering file to track inside the workspace.",
    (
        "search",
        "query",
    ): "SQL LIKE fragment across paths, descriptions and linked notes. % and _ act as wildcards.",
    (
        "search",
        "tag",
    ): "Require every supplied file label. Matching normalises labels to lowercase.",
    (
        "search",
        "path",
    ): "SQLite GLOB pattern against stored paths. Use */blade*.json for matching filenames.",
    (
        "failures",
        "query",
    ): "Case-insensitive substring anywhere in the returned attempt or note JSON.",
    (
        "brief",
        "since",
    ): "Session ID whose last audited project write marks the activity cutoff. Current decisions remain visible.",
    (
        "context",
        "limit",
    ): "Maximum items per section. Defaults to 5 for brief, 15 for standard and 50 for full.",
    (
        "context",
        "offset",
    ): "Zero-based offset shared across paged sections. Check each section's next_offset.",
    (
        "context",
        "depth",
    ): "File lineage hops. Defaults to one for brief and two otherwise. Ignored for project context.",
    (
        "run compare",
        "left",
    ): "Reference run ID from run list, used on the left side of differences.",
    (
        "run compare",
        "right",
    ): "Candidate run ID from run list, used on the right side of differences.",
    (
        "run list",
        "status",
    ): "Exact execution state to include. Omit for all outcomes and running attempts.",
    (
        "run start",
        "lease",
    ): "Optional live calculation lease. Requires matching project, settings and inputs. Permits one guarded start.",
    (
        "swarm events",
        "limit",
    ): "Maximum events to return, default 25. Pass cursor as after while has_more is true.",
    (
        "note add",
        "review",
    ): "Review stage to record. Defaults to proposed. Use accepted only with explicit approval.",
    (
        "units check",
        "unit",
    ): "Case-sensitive source unit or compound expression, such as kg*m/s^2.",
    (
        "units convert",
        "unit",
    ): "Case-sensitive source unit for the measurement, such as bar.",
    (
        "task list",
        "assignee",
    ): "Exact author assigned to the task. This may differ from the current lease holder.",
    (
        "task handoff",
        "assignee",
    ): "Author who should claim the work next using a fresh lease.",
}

EXAMPLES = {
    "project": "compressor",
    "target": "report.md",
    "parameter": "rpm=12000",
    "parameters": {"speed_rpm": 12000},
    "proposal": {"parameters": {"speed_rpm": 12000}},
    "manifest": {
        "tool": "solver",
        "version": "1",
        "parameters": {"rpm": 12000},
        "inputs": ["mesh.dat"],
    },
    "rules": {"checks": [{"metric": "efficiency", "unit": "%", "min": 82}]},
    "unit": "kPa",
    "to": "bar",
    "value": 210,
    "resource": "solver-seat-1",
}


def describe(operation: str, key: str, raw: dict) -> dict:
    """Return independent parameter documentation tailored to one operation."""
    field = deepcopy(raw)
    if key != "rules":
        field["description"] = OVERRIDES.get((operation, key), FIELDS[key])
    if key in EXAMPLES and (operation, key) != ("project add", "project"):
        field["examples"] = [deepcopy(EXAMPLES[key])]
    if key == "depth" and operation in ("dependencies", "dependants"):
        field["description"] = (
            "Number of hops from the target. Defaults to one for direct neighbours."
        )
    if key == "manifest":
        field.update(
            required=["tool", "version", "parameters", "inputs"],
            additionalProperties=False,
            properties={
                k: describe(
                    operation,
                    k,
                    {"type": "object"}
                    if k == "parameters"
                    else {
                        "type": "array",
                        "items": {"type": "string", "minLength": 1},
                        "minItems": 1,
                    }
                    if k == "inputs"
                    else {"type": "string", "minLength": 1},
                )
                for k in (
                    "tool",
                    "version",
                    "parameters",
                    "inputs",
                    "project",
                    "command",
                    "cwd",
                )
            },
        )
    if key == "items":
        field["items"] = {
            "type": "object",
            "required": ["operation"],
            "additionalProperties": False,
            "properties": {
                "operation": {
                    "type": "string",
                    "description": "Contributor operation name, for example note add.",
                },
                "arguments": {
                    "type": "object",
                    "description": "Arguments matching the operation's input schema.",
                },
            },
        }
    return field
