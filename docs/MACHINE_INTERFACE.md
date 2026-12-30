# Machine contract 1.0

Run `edna --json capabilities` and `edna --json schema` to discover every operation, input type, required field, bound, enum and response envelope. Multiword names use spaces in Python and individual CLI words. Fields use underscores in Python and hyphens on the CLI. Repeat array options. The CLI maps parents to --from and projects to --project. Supply objects and batches inline as JSON or via a local JSON file. Use --json for compact output and to select machine behaviour on existing commands. New commands also accept --json after the command.

```python
from eng_dna.api import Client

client = Client(workspace="/work/study", profile="read-only", author="reviewer", session="review-1")
result = client.call("context", project="demo", detail="brief", limit=10)
if result["success"]:
    print(result["data"])
else:
    print(result["errors"])
```

The Python client and MCP default to read-only. Local CLI users default to maintainer. Profiles constrain EDNA operations within the process. A user with direct shell access retains their OS permissions. Use a dedicated workspace and database per trust boundary. By default the workspace is the database directory. CLI paths are relative to the working directory unless --workspace is supplied. Python, batch and manifest paths use the workspace. Set --db explicitly when EDNA_DB_PATH is configured.

Responses contain schema_version, operation, success, data, warnings and errors. Errors have code, message and retryable. Exit 2 indicates invalid arguments. Exit 1 indicates operational failure or a partially successful rescan. Check failures and warnings even when rescan returns data. Only DATABASE_BUSY suggests automatic retry. Resolve NOT_TRACKED, FILE_NOT_FOUND, PROJECT_NOT_FOUND, RUN_NOT_FOUND, HASH_MISMATCH, VERSION_CONFLICT, IDENTITY_CONFLICT, PERMISSION_DENIED and MIGRATION_REQUIRED before trying again.

Pages use limit (1–500, default 25), offset and next_offset. Graph depth ranges from 0 to 50. Context defaults to 5, 15 or 50 items per section for brief, standard or full. A context page can include complete individual notes and run details. Search combines tag, project, type, path (glob against stored path), query, since/until (SQLite timestamp), parent, child, run, parameter (key=value) and integrity. Integrity filters hash candidate files and can be expensive. Graph edges include parent, child, relation, reason and traversal depth. Impact distinguishes input_changed, input_matches and potential_dependency. A match covers that edge only.

## Writes and retries

Contributor operations include project add, tag, link, note add, run recording and batch. Maintainers can additionally initialise, rescan, import, remove links, force overwrite and remove projects. Export returns a bundle in memory or writes a new JSON file with maintainer access. Project deletion requires --force or --dry-run. Use --expected-dna and --expected-hash when tagging after inspection. The hash precondition compares the current file bytes.

Supply --request-id for replayable writes. Preserve arguments, author, session and workspace when retrying. Use --dry-run to simulate database changes, including in a batch. Preview IDs are temporary. Init and export have separate file semantics. A batch is a JSON array, for example

```json
[
  {"operation":"tag","arguments":{"target":"rotor.step","projects":["demo"]}},
  {"operation":"note add","arguments":{"target":"rotor.step","kind":"observation","text":"Baseline geometry"}}
]
```

Run `edna --json batch actions.json --request-id study-01`. All actions share one transaction. Nested batches and per-item request IDs or previews are rejected.

## Engineering validation

For `validate`, `validation record` and `validation replay`, exit 3 means a failed engineering check and exit 4 means an inconclusive result. Both can have `success=true`. Check `data.passed` before using a result. A recorded failure is a completed write. In a batch, inspect each returned report individually. Validation findings do not roll back other operations. See [rules and examples](../USAGE.md#engineering-validation-in-14).
