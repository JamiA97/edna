"""Public operation catalogue used by every agent transport."""

from .parameters import describe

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


def register(name, description, required="", optional="", level=0):
    CATALOG[name] = (description, required.split(), optional.split(), level)


register(
    "task create",
    "Queue a project task for a worker, optionally assigning an author, prerequisites and exclusive resources. Returns an open task ID. Resources are reserved only when the task is claimed.",
    "project title",
    "description priority depends_on assignee targets resource manifest",
    1,
)
register(
    "task list",
    "Find assigned, blocked or ready work in a project before choosing a task. Returns tasks by descending priority with waiting_for IDs, conflicts and readiness. Use task show for one ID.",
    "project",
    "status_filter assignee limit offset",
    0,
)
register(
    "task show",
    "Inspect one task ID from the queue to see its assignment, progress, dependencies, conflicting leases and current readiness. Check again after a stale lease before resuming work.",
    "task",
    "",
    0,
)
register(
    "task claim",
    "Claim a specific open task and reserve its resources atomically for this author and session. Returns a lease and expiry. Unmet prerequisites, conflicting work or a different assignee prevent a claim.",
    "task",
    "ttl",
    1,
)
register(
    "task next",
    "Claim the highest-priority ready project task available to this worker. Returns the task and a new lease or NO_READY_TASK. Use task list to browse without acquiring work.",
    "project",
    "ttl",
    1,
)
register(
    "task heartbeat",
    "Renew your current task claim before expiry and optionally update progress. Returns the new expiry. Stop work if ownership has changed. A worker heartbeat alone does not extend a claim.",
    "task lease",
    "ttl text",
    1,
)
register(
    "task complete",
    "Close a claimed task and free its resources after work finishes. Returns the completed task with any supplied result, evidence or project run. Completion unblocks dependants when all prerequisites are met.",
    "task lease",
    "text evidence run",
    1,
)
register(
    "task release",
    "Return a claimed task to the open queue and free its resources while keeping its assignment. Returns the updated task. Use handoff to name a different worker.",
    "task lease",
    "text",
    1,
)
register(
    "task handoff",
    "Transfer unfinished work to a named author with instructions. Releases the current lease and returns the reassigned open task. The recipient must claim it before continuing.",
    "task lease assignee text",
    "",
    1,
)
register(
    "task block",
    "Mark a claim blocked when external input or a prerequisite is missing. Records the reason and optional evidence, frees resources and returns the task. Reopen once the blocker is resolved.",
    "task lease text",
    "evidence run",
    1,
)
register(
    "task fail",
    "Mark a claimed task failed after an unsuccessful attempt. Records the reason and optional run, releases resources and returns the task. Record the solver outcome separately.",
    "task lease text",
    "evidence run",
    1,
)
register(
    "task reopen",
    "Return a failed or blocked task to the queue for another attempt. Optionally select a new author. Returns an open task requiring a fresh claim. Completed and cancelled tasks are terminal.",
    "task",
    "assignee text",
    1,
)
register(
    "task cancel",
    "Permanently cancel open, failed or blocked work with a reason. Returns the cancelled task. Release any live claim first. Cancellation leaves dependent tasks waiting.",
    "task text",
    "",
    1,
)
register(
    "reserve",
    "Acquire a standalone lease for tracked files, a named resource or a calculation manifest in one transaction. Returns a lease and expiry or RESERVATION_CONFLICT. A lease does not start a solver.",
    "project",
    "target targets resource manifest ttl reason",
    1,
)
register(
    "conflicts",
    "Check whether proposed files, a named resource or a calculation overlap active leases before scheduling work. Returns availability, owners and expiry times. A successful check grants no reservation.",
    "project",
    "target targets resource manifest",
    0,
)
register(
    "reservations",
    "List active standalone and task leases for one project to identify workers using shared resources. Returns a page of owners, resource keys and expiries. Expired leases are excluded.",
    "project",
    "limit offset",
    0,
)
register(
    "renew",
    "Extend your live standalone reservation before it expires. Returns the updated lease and expiry. Use task heartbeat for a task claim. Expired reservations require a new lease.",
    "lease",
    "ttl",
    1,
)
register(
    "release",
    "End your live standalone reservation when work stops. Returns the released record and frees its resources. Use task release for claimed tasks. External processes continue running.",
    "lease",
    "",
    1,
)
register(
    "swarm heartbeat",
    "Advertise this author's session and optional activity to other project workers. Returns a presence record with expiry. Renew task claims and reservations independently.",
    "project",
    "ttl text",
    1,
)
register(
    "swarm status",
    "Check a project's live coordination state before scheduling workers. Returns worker sessions, task counts, ready and blocked IDs, reservations and expiries. Presence reflects leases rather than process health.",
    "project",
    "",
    0,
)
register(
    "swarm events",
    "Poll project coordination changes after a previous audit cursor. Returns ordered task and lease events, cursor and has_more. Check swarm status separately for time-based expiry.",
    "project",
    "after limit",
    0,
)
register(
    "discover",
    "Start here to identify the local study before choosing tools. Returns EDNA version, access profile, available operations, initialization state, up to 20 project IDs and run counts. Works without a database.",
    "",
    "",
    0,
)
register(
    "capabilities",
    "Inspect the complete CLI and Python operation catalogue and minimum access profiles before choosing a command. Returns the installed version and operation descriptions. Use discover for workspace availability.",
    "",
    "",
    0,
)
register(
    "schema",
    "Retrieve JSON request schemas and the response envelope for one operation or the full catalogue. Use before constructing a Python call or batch to check required fields, types and limits.",
    "",
    "operation",
    0,
)
register(
    "status",
    "Confirm the selected workspace, database path, profile, EDNA version and migration state before work. Use discover to locate projects or doctor to check database health.",
    "",
    "",
    0,
)
register(
    "audit",
    "Investigate who performed a local write or reported a reconciliation failure. Returns newest-first audit entries filtered by author or session. Use history for events affecting one engineering file.",
    "",
    "author_filter session_filter limit offset",
    0,
)
register(
    "doctor",
    "Diagnose a study database before attempting recovery. Returns SQLite quick-check results, foreign-key violations and migration status. File content checks require verify.",
    "",
    "",
    0,
)
register(
    "init",
    "Create a study database or apply supported additive migrations to an existing one. Returns the resolved database path. Back up existing studies before migration.",
    "",
    "path",
    2,
)
register(
    "project add",
    "Register a project ID, display name and optional description in the current study. Returns the project record. Choose a new ID after checking existing projects.",
    "project name",
    "description",
    1,
)
register(
    "project show",
    "Look up one project by its exact ID to confirm its name, description and creation metadata. Use project files for membership or brief for engineering decisions and outstanding work.",
    "project",
    "",
    0,
)
register(
    "project list",
    "Enumerate projects in the selected study, ordered by ID. Returns a page of IDs, names and project metadata. Use when discovery truncates the list or before selecting a project for a briefing.",
    "",
    "limit offset",
    0,
)
register(
    "project files",
    "Browse tracked files belonging to one project, newest records first. Returns paged paths, DNA tokens and stored hashes. Use search for tag or type filters and verify to check current bytes.",
    "project",
    "limit offset",
    0,
)
register(
    "project delete",
    "Remove a project and its memberships, optionally purging eligible sidecars. Preview counts and affected paths with dry_run before using force. Engineering files remain on disk.",
    "project",
    "purge_sidecars force",
    2,
)
register(
    "tag",
    "Register an existing workspace file or capture its changed contents. Writes identity metadata and a sidecar, returning the DNA token and hash. Snapshot mode preserves history while wip updates the existing identity.",
    "target",
    "type description tag projects mode force_overwrite expected_hash expected_dna",
    1,
)
register(
    "link",
    "Record provenance from existing parent files to a tracked child. Returns the child DNA and parent tokens. Use a reason to explain the relationship and inspect the graph before adding edges.",
    "target parents",
    "relation reason expected_dna",
    1,
)
register(
    "unlink",
    "Remove matching lineage edges between the child and specified parents while retaining the files. Returns a removal count. Preview with dry_run before correcting provenance.",
    "target parents",
    "relation expected_dna",
    2,
)
register(
    "rescan",
    "Reconcile moved files and sidecars below a workspace directory. Updates study records and returns updated identities and per-file failures. Inspect failures even when other files were recovered.",
    "",
    "root",
    2,
)
register(
    "export",
    "Collect the connected lineage bundle for a project, including shared records. Returns JSON or writes a new output file with maintainer access. Review the bundle before sharing.",
    "project",
    "output",
    0,
)
register(
    "import",
    "Merge a JSON lineage bundle into the local study and return import counts. Preview with dry_run and check paths after moving a study between machines.",
    "path",
    "",
    2,
)
register(
    "batch",
    "Apply ordered contributor operations in a single transaction. Returns one result per item. An operation error rolls back the batch, while a completed validation with failed checks remains a result.",
    "items",
    "",
    1,
)
register(
    "show",
    "Read one tracked file's metadata and disk integrity through the CLI alias for inspect. Returns identity, tags, memberships and relationship counts without repairing sidecars.",
    "target",
    "",
    0,
)
register(
    "inspect",
    "Examine one tracked file by path or DNA before editing. Returns identity, recorded and observed integrity, sidecar state when available, tags, project IDs and edge counts. Use context to add run history.",
    "target",
    "",
    0,
)
register(
    "search",
    "Find tracked engineering files when a path or DNA is unknown. Combine project, tag, type, relationship and run filters. Returns newest-first matching records. An integrity filter also checks disk contents.",
    "",
    "project tag type query path since until integrity parent child run parameter limit offset",
    0,
)
register(
    "verify",
    "Check current file bytes against recorded hashes before reuse. Supply exactly one target or project. Returns one inspection or a page with integrity states. A matching hash alone does not establish engineering acceptance.",
    "",
    "target project limit offset",
    0,
)
register(
    "context",
    "Investigate one file or project with linked notes and runs. Supply exactly one target or project. Returns lineage for a file or a file page for a project. Choose brief detail to reduce payload or full for run metrics.",
    "",
    "target project depth detail limit offset",
    0,
)
register(
    "history",
    "Trace how one artefact was created, moved or revised. Returns newest-first file events with timestamps, descriptions and metadata. Use graph to follow relationships across files.",
    "target",
    "limit offset",
    0,
)
register(
    "diff",
    "Compare two tracked artefacts before choosing a revision. Returns only differing inspection fields and parent relationships as left and right values. File bodies are not compared line by line.",
    "left right",
    "",
    0,
)
register(
    "trace",
    "Trace a recorded artefact upstream through its parents. Returns nodes and edges with reasons for the requested page. Use graph for other traversal directions.",
    "target",
    "depth scope limit offset",
    0,
)
register(
    "graph",
    "Explore recorded lineage around one file. Returns the root, nodes and directed edges with relation, reason and depth. Choose full scope for both directions or impact to assess downstream input changes.",
    "target",
    "depth scope limit offset",
    0,
)
register(
    "dependencies",
    "Find upstream inputs used to produce a file. Returns parent nodes and edges one hop by default. Increase depth for earlier ancestors. Use dependants to follow outputs instead.",
    "target",
    "depth scope limit offset",
    0,
)
register(
    "dependants",
    "Find downstream artefacts that use a tracked file. Returns child nodes and edges one hop by default. Use impact when you also need run evidence and changed-input assessments.",
    "target",
    "depth scope limit offset",
    0,
)
register(
    "impact",
    "Assess downstream risk before changing an input. Returns descendant edges with captured run evidence and input_matches, input_changed or potential_dependency assessments. Each assessment applies to its edge only.",
    "target",
    "depth scope limit offset",
    0,
)
register(
    "note add",
    "Append an attributed engineering note to a project, run or tracked file. Returns a memo ID and linked DNA tokens. Superseding a note retains its history and immediately replaces its current status.",
    "kind text",
    "target targets project run evidence review supersedes",
    1,
)
register(
    "brief",
    "Prepare a bounded project summary before resuming engineering work. Returns decisions, baseline results, issues, queued tasks and omitted counts where available. Use context for paged detail and check truncated entries.",
    "",
    "project budget focus since",
    0,
)
register(
    "failures",
    "Review unsuccessful attempts before repeating an experiment. Returns failed runs and current rejection, failure or inconclusive notes grouped by attempt, with recorded reasons and evidence where available.",
    "project",
    "query limit offset",
    0,
)
register(
    "precedent",
    "Compare proposed parameters with prior runs sharing at least one parameter key. Returns exact matches, differences, unknown keys and outcomes ranked by matching fraction. Use run find for verified input matching.",
    "proposal",
    "project limit offset",
    0,
)
register(
    "note list",
    "Search attributed engineering notes across kinds, newest first. Returns a page of text, authors, review states, evidence and supersession flags. Filter by project, run or file to narrow the investigation.",
    "",
    "target project run kind query review state limit offset",
    0,
)
register(
    "issues",
    "Find recorded engineering problems before starting work. Returns newest-first issue notes with authors, evidence and review states. Choose unresolved for open questions recorded as issues. Task blockers appear on the task board.",
    "",
    "target project run kind query review state limit offset",
    0,
)
register(
    "decisions",
    "Recover design decisions and their supporting evidence for a project, run or file. Returns newest-first decision notes including older revisions by default. Filter to current and accepted for decisions still in force.",
    "",
    "target project run kind query review state limit offset",
    0,
)
register(
    "handover",
    "Resume a previous worker's session by reading handover notes for a project, run or file. Returns newest-first instructions, attribution, evidence and supersession flags. Choose current to skip replaced notes. Reading does not claim work.",
    "",
    "target project run kind query review state limit offset",
    0,
)
register(
    "run start",
    "Open a running execution record and capture verified input versions. Returns a run ID for metrics and outputs. The external solver must be launched separately. An optional calculation lease guards one matching start.",
    "tool",
    "project version parameters command cwd inputs lease",
    1,
)
register(
    "run input",
    "Attach a verified tracked input to an open run before execution. Returns the updated run with the captured DNA and hash. A changed version of an already captured input causes a conflict.",
    "run target",
    "",
    1,
)
register(
    "run output",
    "Attach a verified result file to an open run. Returns the updated execution with output DNA and hash. Successful run completion links recorded inputs to outputs.",
    "run target",
    "",
    1,
)
register(
    "run metric",
    "Record a numeric measurement and optional unit on an open run. Reusing a metric name replaces its previous reading. Returns updated run details. Specify a unit for later engineering checks.",
    "run name value",
    "unit",
    1,
)
register(
    "run finish",
    "Close an open execution with its outcome and optional verified outputs. Success creates lineage from captured inputs to outputs. Returns final run details. Engineering acceptance requires separate validation.",
    "run status",
    "validation outputs",
    1,
)
register(
    "run show",
    "Retrieve one execution by run ID after listing or matching runs. Returns tool settings, parameters, status, captured file hashes, metrics, units and any validation text. Use verify to check present file contents.",
    "run",
    "",
    0,
)
register(
    "run list",
    "Find simulation and calculation attempts by project, tool or status, newest first. Returns a page of run IDs, tool versions, outcomes and timestamps. Use run show for inputs, metrics and outputs.",
    "",
    "project tool status limit offset",
    0,
)
register(
    "run compare",
    "Compare two execution IDs to investigate changes between attempts. Returns only differing fields as left and right values, including parameters, metrics and file records. Use validate for unit-aware limits.",
    "left right",
    "",
    0,
)
register(
    "run find",
    "Check whether a successful calculation can be reused before launching a solver. Matches exact settings and verified input identities and hashes. Returns run IDs, output availability and validation text. Use precedent for partial matches.",
    "manifest",
    "limit offset",
    0,
)
register(
    "units list",
    "Discover accepted case-sensitive unit symbols before converting values or defining validation rules. Returns base dimension vectors, scales and offsets. Works without a study.",
    "",
    "",
    0,
)
register(
    "units check",
    "Test whether two units have compatible dimensions before comparing measurements. Returns compatible and both unit definitions. Matching dimensions alone cannot establish physical meaning.",
    "unit to",
    "",
    0,
)
register(
    "units convert",
    "Convert one finite measurement between compatible engineering units, including absolute temperatures. Returns the converted value and target unit. Incompatible dimensions produce DIMENSION_MISMATCH.",
    "value unit to",
    "",
    0,
)
register(
    "validate",
    "Check one run against metric limits, tolerances and current file evidence without saving a report. Inspect data.passed and results even on successful calls. Use validation record to preserve findings.",
    "run rules",
    "baseline strict",
    0,
)
register(
    "validation record",
    "Evaluate a run and save an attributed report as a proposed validation note, including failures. Returns the report ID, rules and findings. Check passed separately from operation success.",
    "run rules",
    "baseline strict",
    1,
)
register(
    "validation list",
    "Locate saved engineering reports by project or run, newest first. Returns a page of report IDs, authors, timestamps, rule hashes and statuses. Use validation show for recorded evidence.",
    "",
    "project run limit offset",
    0,
)
register(
    "validation show",
    "Retrieve a historical validation report by memo ID. Returns saved rules, reference run, recorded findings and attribution. Use validation replay to check current evidence against those rules.",
    "report",
    "",
    0,
)
register(
    "validation replay",
    "Repeat a saved evaluation on current file evidence or another run from the same project. Returns fresh findings and previous status while preserving the original report, reference run and strictness.",
    "report",
    "run",
    0,
)

RULES = {
    "type": "object",
    "additionalProperties": False,
    "description": "Supply checks or require input/output evidence. Relative tolerance is a fraction. Regression allowances use the stated unit.",
    "properties": {
        "name": {
            "description": "Optional label for this rule set.",
            "type": "string",
            "minLength": 1,
        },
        "require_inputs": {
            "description": "Require recorded inputs and check their file integrity.",
            "type": "boolean",
        },
        "require_outputs": {
            "description": "Require recorded outputs and check their file integrity.",
            "type": "boolean",
        },
        "checks": {
            "description": "Metric limits, tolerance bands or changes from a reference run.",
            "type": "array",
            "maxItems": 100,
            "items": {
                "type": "object",
                "required": ["metric", "unit"],
                "additionalProperties": False,
                "properties": {
                    "metric": {
                        "description": "Exact recorded metric name, such as efficiency.",
                        "type": "string",
                        "minLength": 1,
                    },
                    "unit": {
                        "description": "Unit in which limits and absolute tolerances are expressed.",
                        "type": "string",
                        "minLength": 1,
                    },
                    "severity": {
                        "description": "Report a warning or an error (default). Strict mode promotes warnings.",
                        "type": "string",
                        "enum": ["warning", "error"],
                    },
                    "min": {"description": "Inclusive lower bound.", "type": "number"},
                    "max": {"description": "Inclusive upper bound.", "type": "number"},
                    "target": {
                        "description": "Numeric reference value or baseline for a run comparison. Include a tolerance.",
                        "oneOf": [{"type": "number"}, {"const": "baseline"}],
                    },
                    **{
                        k: {
                            "type": "number",
                            "minimum": 0,
                            "description": {
                                "abs_tol": "Absolute tolerance around target in the check unit.",
                                "rel_tol": "Fractional tolerance around target, e.g. 0.02 for two percent.",
                                "max_drop": "Maximum decrease from baseline in the check unit.",
                                "max_rise": "Maximum increase from baseline in the check unit.",
                            }[k],
                        }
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
    properties = {k: describe(name, k, prop(k)) for k in fields}
    if name == "run list":
        properties["status"]["enum"].append("running")
    return {
        "type": "object",
        "description": description,
        "required": required.copy(),
        "properties": properties,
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
        "schema_version": {
            "description": "Version of the EDNA response format.",
            "const": VERSION,
        },
        "operation": {
            "description": "Space-separated EDNA operation name.",
            "type": "string",
        },
        "success": {
            "description": "Whether the call succeeded. Check data.passed separately for validation.",
            "type": "boolean",
        },
        "data": {
            "description": "Operation result. For lists use the returned paging metadata.",
        },
        "warnings": {"description": "Advisories for the caller.", "type": "array"},
        "errors": {
            "description": "Failures with stable codes and retry guidance.",
            "type": "array",
            "items": {
                "type": "object",
                "required": ["code", "message", "retryable"],
                "properties": {
                    "code": {
                        "description": "Machine-readable error identifier.",
                        "type": "string",
                    },
                    "message": {
                        "description": "Explanation of the failure.",
                        "type": "string",
                    },
                    "retryable": {
                        "description": "Whether retrying may succeed.",
                        "type": "boolean",
                    },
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
