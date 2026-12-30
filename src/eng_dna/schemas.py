"""Public operation catalogue used by every agent transport."""

VERSION = "1.0"
PROFILES = ("read-only", "contributor", "maintainer")
KINDS = "decision observation assumption constraint rationale issue task handover validation rejection proposal objective baseline fact hypothesis question failure inconclusive".split()
ENUMS = {
    "kind": KINDS,
    "status_filter": [
        "open",
        "claimed",
        "blocked",
        "completed",
        "failed",
        "cancelled",
        "ready",
    ],
    "state": ["all", "current", "superseded", "unresolved"],
    "mode": ["snapshot", "wip"],
    "scope": ["ancestors", "descendants", "full"],
    "detail": ["brief", "standard", "full"],
    "status": ["success", "failed", "cancelled"],
    "review": ["proposed", "reviewed", "accepted", "rejected"],
    "integrity": [
        "verified",
        "changed",
        "missing",
        "conflict",
        "unreadable",
        "historical",
    ],
}
ARRAYS = {"depends_on", "tag", "parents", "targets", "projects", "inputs", "outputs"}
FLAGS = {"strict", "force", "purge_sidecars", "force_overwrite"}
NUMBERS = {
    "ttl": (1, 86400),
    "priority": (0, 100),
    "after": (0, 9223372036854775807),
    "budget": (256, 100000),
    "limit": (1, 500),
    "offset": (0, 10000000),
    "depth": (0, 50),
}
CATALOG = {}
PAGE = "limit offset"
FOCUS = "target project"
FILTERS = "project tag type query path since until integrity parent child run parameter"


def register(name, description, required="", optional="", level=0):
    CATALOG[name] = (description, required.split(), optional.split(), level)


# Coordination operations share the same permissions and schemas across transports.
register(
    "task create",
    "Queue work with optional dependencies and exclusive resources.",
    "project title",
    "description priority depends_on assignee targets resource manifest",
    1,
)
register(
    "task list",
    "List tasks by priority, readiness or state.",
    "project",
    "status_filter assignee " + PAGE,
)
register("task show", "Inspect a task and its outstanding dependencies.", "task")
register(
    "task claim",
    "Atomically claim a ready task and reserve its resources.",
    "task",
    "ttl",
    1,
)
register(
    "task next",
    "Claim the highest priority available task for this worker.",
    "project",
    "ttl",
    1,
)
register(
    "task heartbeat",
    "Renew a claim and optionally record progress.",
    "task lease",
    "ttl text",
    1,
)
register(
    "task complete",
    "Finish a claim with an optional result, evidence or run.",
    "task lease",
    "text evidence run",
    1,
)
register("task release", "Return a claim to the queue.", "task lease", "text", 1)
register(
    "task handoff",
    "Return work to the queue for a named worker.",
    "task lease assignee text",
    "",
    1,
)
for action in ("block", "fail"):
    register(
        "task " + action,
        "Stop a claim and record the reason.",
        "task lease text",
        "evidence run",
        1,
    )
register("task reopen", "Requeue blocked or failed work.", "task", "assignee text", 1)
register("task cancel", "Cancel unclaimed work and record why.", "task text", "", 1)
register(
    "reserve",
    "Reserve files, a named resource or an exact calculation manifest.",
    "project",
    "target targets resource manifest ttl reason",
    1,
)
register(
    "conflicts",
    "Check overlapping work before reserving.",
    "project",
    "target targets resource manifest",
)
register(
    "reservations", "List current leases including task reservations.", "project", PAGE
)
register("renew", "Extend your standalone reservation in seconds.", "lease", "ttl", 1)
register("release", "End your standalone reservation.", "lease", "", 1)
register(
    "swarm heartbeat",
    "Advertise worker presence and current activity.",
    "project",
    "ttl text",
    1,
)
register(
    "swarm status",
    "Inspect task counts, active workers, reservations and blockers.",
    "project",
)
register(
    "swarm events",
    "Read project coordination events after an audit cursor.",
    "project",
    "after limit",
)


register(
    "discover",
    "Start here to identify a study, project IDs, run counts and available operations.",
)
register("capabilities", "List supported operations and access levels.")
register("schema", "Describe request and response formats.", "", "operation")
register("status", "Identify workspace, schema and access profile.")
register(
    "audit",
    "Read operation attribution and reconciliation failures.",
    "",
    "author_filter session_filter " + PAGE,
    0,
)
register("doctor", "Check database consistency and foreign keys.")
register("init", "Create a database or apply additive migrations.", "", "path", 2)
register("project add", "Create a project.", "project name", "description", 1)
register("project show", "Read project metadata.", "project")
register("project list", "List projects.", "", PAGE)
register("project files", "List project artefacts.", "project", PAGE)
register(
    "project delete",
    "Remove project membership. Explicit force required.",
    "project",
    "purge_sidecars force",
    2,
)
register(
    "tag",
    "Track a file or snapshot a revision.",
    "target",
    "type description tag projects mode force_overwrite expected_hash expected_dna",
    1,
)
register(
    "link",
    "Link a child to its recorded inputs.",
    "target parents",
    "relation reason expected_dna",
    1,
)
register(
    "unlink",
    "Remove specified lineage links.",
    "target parents",
    "relation expected_dna",
    2,
)
register("rescan", "Reconcile tracked files and report failures.", "", "root", 2)
register("export", "Export a project lineage bundle.", "project", "output")
register("import", "Merge a lineage bundle.", "path", "", 2)
register("batch", "Execute an atomic list of contributor actions.", "items", "", 1)
for name in ("show", "inspect"):
    register(
        name, "Inspect identity and compare on-disk content without repair.", "target"
    )
register(
    "search",
    "Filter artefacts by metadata, relationships and run parameters.",
    "",
    FILTERS + " " + PAGE,
)
register("verify", "Verify one target or project page.", "", FOCUS + " " + PAGE)
register(
    "context",
    "Assemble bounded engineering context for a target or project.",
    "",
    FOCUS + " depth detail " + PAGE,
)
register("history", "Read recorded events for an artefact.", "target", PAGE)
register("diff", "Compare two recorded artefacts.", "left right")
for name in ("trace", "graph", "dependencies", "dependants", "impact"):
    register(
        name,
        "Traverse recorded lineage with evidence and depth bounds.",
        "target",
        "depth scope " + PAGE,
    )
register(
    "note add",
    "Record attributed memory. Supply a target, project or run.",
    "kind text",
    "target targets project run evidence review supersedes",
    1,
)
register(
    "brief",
    "Build a project briefing. Prioritise a focus term, limit activity since a session and set an approximate token budget (default 2000).",
    "",
    "project budget focus since",
)
register(
    "failures",
    "Review failed runs, rejections and inconclusive evidence.",
    "project",
    "query " + PAGE,
)
register(
    "precedent",
    "Compare proposal parameters against recorded attempts. Supply a JSON object with parameters and optional project and tool.",
    "proposal",
    "project " + PAGE,
)
for name in ("note list", "issues", "decisions", "handover"):
    register(
        name,
        "Retrieve attributed memory, newest first.",
        "",
        "target project run kind query review state " + PAGE,
    )
register(
    "run start",
    "Capture exact inputs. Optional lease verifies a calculation reservation.",
    "tool",
    "project version parameters command cwd inputs lease",
    1,
)
for name in ("input", "output"):
    register(
        "run " + name,
        "Capture a verified " + name + " for an open run.",
        "run target",
        "",
        1,
    )
register(
    "run metric",
    "Record a numeric metric with optional unit.",
    "run name value",
    "unit",
    1,
)
register(
    "run finish",
    "Close an execution and record validation.",
    "run status",
    "validation outputs",
    1,
)
register("run show", "Retrieve a run with inputs, outputs and metrics.", "run")
register("run list", "List runs.", "", "project tool status " + PAGE)
register("run compare", "Compare parameters, metrics, units and files.", "left right")
register(
    "run find",
    "Find successful runs by exact manifest and check files.",
    "manifest",
    PAGE,
)


register("units list", "List supported unit symbols and base dimensions.")
register("units check", "Check dimensional compatibility of two units.", "unit to")
register("units convert", "Convert a reading to a compatible unit.", "value unit to")
register(
    "validate",
    "Check run evidence and metric rules. Pass rules as a JSON object or CLI file. Inspect data.status.",
    "run rules",
    "baseline strict",
)
register(
    "validation record",
    "Check a run and save an attributed validation report.",
    "run rules",
    "baseline strict",
    1,
)
register(
    "validation list",
    "List historical validation reports by project or run.",
    "",
    "project run " + PAGE,
)
register("validation show", "Read a saved engineering validation report.", "report")
register(
    "validation replay",
    "Repeat saved checks against current evidence or another run in the project.",
    "report",
    "run",
)

RULES = {
    "type": "object",
    "additionalProperties": False,
    "description": "Supply checks or require input/output evidence. Relative tolerance is a fraction. Regression allowances use the stated unit.",
    "properties": {
        "name": {"type": "string", "minLength": 1},
        "require_inputs": {"type": "boolean"},
        "require_outputs": {"type": "boolean"},
        "checks": {
            "type": "array",
            "maxItems": 100,
            "items": {
                "type": "object",
                "required": ["metric", "unit"],
                "additionalProperties": False,
                "properties": {
                    "metric": {"type": "string", "minLength": 1},
                    "unit": {"type": "string", "minLength": 1},
                    "severity": {"type": "string", "enum": ["warning", "error"]},
                    "min": {"type": "number"},
                    "max": {"type": "number"},
                    "target": {"oneOf": [{"type": "number"}, {"const": "baseline"}]},
                    **{
                        k: {"type": "number", "minimum": 0}
                        for k in ("abs_tol", "rel_tol", "max_drop", "max_rise")
                    },
                },
            },
        },
    },
}


def prop(key):
    if key == "rules":
        return RULES
    if key in ARRAYS:
        return {
            "type": "array",
            "items": {"type": "string", "minLength": 1},
            "minItems": 1,
            "maxItems": 500,
        }
    if key == "items":
        return {
            "type": "array",
            "items": {"type": "object"},
            "minItems": 1,
            "maxItems": 100,
        }
    if key in NUMBERS:
        low, high = NUMBERS[key]
        return {"type": "integer", "minimum": low, "maximum": high}
    if key in FLAGS or key == "dry_run":
        return {"type": "boolean"}
    if key in ("parameters", "manifest", "proposal"):
        return {"type": "object"}
    if key == "value":
        return {"type": "number"}
    field = {"type": "string", "minLength": 1}
    if key in ENUMS:
        field["enum"] = ENUMS[key]
    return field


def schema(name):
    description, required, optional, level = CATALOG[name]
    fields = required + optional
    if level and name != "init":
        fields += ["dry_run", "request_id"]
    if name == "run list":
        return {
            "type": "object",
            "description": description,
            "required": [],
            "properties": {
                **{k: prop(k) for k in fields},
                "status": {"type": "string", "enum": ENUMS["status"] + ["running"]},
            },
            "additionalProperties": False,
        }
    return {
        "type": "object",
        "description": description,
        "required": required,
        "properties": {k: prop(k) for k in fields},
        "additionalProperties": False,
    }


RESPONSE = {
    "type": "object",
    "required": [
        "schema_version",
        "operation",
        "success",
        "data",
        "warnings",
        "errors",
    ],
    "properties": {
        "schema_version": {"const": VERSION},
        "operation": {"type": "string"},
        "success": {"type": "boolean"},
        "data": {},
        "warnings": {"type": "array"},
        "errors": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["code", "message", "retryable"],
                "properties": {
                    "code": {"type": "string"},
                    "message": {"type": "string"},
                    "retryable": {"type": "boolean"},
                },
            },
        },
    },
}


class Problem(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def validate(name, args):
    if name not in CATALOG:
        raise ValueError(f"Unknown operation {name}")
    spec = schema(name)
    for key in spec["required"]:
        if key not in args:
            raise ValueError(f"Missing {key}")
    for key, value in args.items():
        field = spec["properties"].get(key)
        if not field:
            raise ValueError(f"Unknown field {key}")
        types = {
            "array": (list,),
            "integer": (int,),
            "number": (float, int),
            "string": (str,),
            "boolean": (bool,),
            "object": (dict,),
        }
        if type(value) not in types[field["type"]] or (
            isinstance(value, str) and not value.strip()
        ):
            raise ValueError(f"Invalid {key}")
        if isinstance(value, list):
            if not 1 <= len(value) <= field["maxItems"] or any(
                not isinstance(x, dict if key == "items" else str) or not x
                for x in value
            ):
                raise ValueError(f"Invalid {key} entries")
        if key in NUMBERS and not field["minimum"] <= value <= field["maximum"]:
            raise ValueError(f"Out of bounds: {key}")
        if key in ENUMS and value not in field["enum"]:
            raise ValueError(f"Invalid {key}. Expected {ENUMS[key]}")
