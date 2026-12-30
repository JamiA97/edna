# edna CLI usage

## Quickstart

```
# Initialise the workspace database
$ edna init
```

## Practical examples

Tagging diverse files:

```
$ edna tag cad/wing.sldprt --type cad --project aero --tag baseline --description "Initial loft"
$ edna tag cfd/run1.jou --type cfd --project aero --tag mesh-v1
$ edna tag reports/loads.md --type report --tag review --project aero
$ edna tag scripts/cleanup.py --type script --tag util
```

Creating derived artefacts and linking parents:

```
# Post-processing script produces a CSV derived from the CFD journal output
$ edna tag results/run1_pressures.csv --type data --tag post --project aero
$ edna link results/run1_pressures.csv --from cfd/run1.jou --relation derived_from --reason "post-processing"
```

Unlinking mistaken lineage:

```
# Create a derived artefact and link it
$ edna tag results/run1_pressures.csv --type data --tag post --project aero
$ edna link results/run1_pressures.csv --from cfd/run1.jou --relation derived_from --reason "post-processing"

# If the link was made in error, remove it
$ edna unlink results/run1_pressures.csv --from cfd/run1.jou --relation derived_from

# Preview what would be unlinked without changing the DB
$ edna unlink results/run1_pressures.csv --from cfd/run1.jou --relation derived_from --dry-run
```

`unlink` removes edges from the lineage graph while recording an `unlinked` event on the child for auditability.

Showing artefacts by DNA token:

```
$ edna show edna_c13baf1c2c9a4c3f9d81a3b0d6b2123a
DNA: edna_c13baf1c...
Path: /workspace/cfd/run1.jou
...
```

Full example: modify a file → automatic version creation:

```
# Tag the original report
$ edna tag reports/day1.md --type report --tag baseline

# Edit the file in an editor, then retag
$ edna tag reports/day1.md --type report --tag revised
# Output shows a new DNA token; EDNA linked it to the original as a new version

# Iterating quickly without version spam (work-in-progress mode)
$ edna tag scripts/cleanup.py --type script --mode wip
# ...edit and save multiple times...
$ edna tag scripts/cleanup.py --type script --mode wip
# When the draft is meaningful again, capture a snapshot
$ edna tag scripts/cleanup.py --type script --mode snapshot
```

Full example: move a file → EDNA updates path:

```
$ mv results/run1_pressures.csv archive/run1_pressures.csv
$ edna show archive/run1_pressures.csv
# EDNA normalises the new path, logs a move event, and rewrites the sidecar
```

Searching across tags, types, and projects:

```
# Narrow by tag + project
$ edna search --tag baseline --project aero

# Narrow by type across projects
$ edna search --type cad
```

“Day in the life” – designer iterating a geometry:

```
$ edna init
$ edna project add aero --name "Wing Study"
$ edna tag cad/wing.sldprt --type cad --tag v1 --project aero
$ edna tag cfd/mesh.jou --type cfd --project aero --tag v1
$ edna link cfd/mesh.jou --from cad/wing.sldprt --relation derived_from --reason "meshing"
# Designer tweaks geometry
$ edna tag cad/wing.sldprt --type cad --tag v2
# Version automatically created; retag CFD input and link again
$ edna tag cfd/mesh.jou --type cfd --tag v2 --force-overwrite
$ edna link cfd/mesh.jou --from cad/wing.sldprt --relation derived_from --reason "meshing update"
$ edna graph cad/wing.sldprt --scope full --direction LR > lineage.mmd
```

## Project deletion (dangerous)

Delete a project and detach its artefacts:

```bash
# Preview (no changes)
edna project delete demo --dry-run

# Delete the project and detach artefacts (requires --force)
edna project delete demo --force
```

Optionally delete .edna sidecars for artefacts that belong only to this project:

```bash
# Preview which sidecars would be removed
edna project delete demo --purge-sidecars --dry-run

# Actually delete the project and the exclusive sidecars
edna project delete demo --purge-sidecars --force
```

Notes:

Artefacts are not deleted; they remain in the database.

Sidecars are only purged for artefacts that are not linked to any other project.

## Pathology cases and recovery

```
# Missing sidecar → automatic recreation on show/tag/rescan
$ rm reports/day1.md.edna
$ edna show reports/day1.md  # sidecar is rewritten and a restoration event is logged

# Retagging same content → same DNA (hash match, no new version)
$ edna tag reports/day1.md --tag review

# Forcing a hash overwrite (replace content but keep DNA)
$ edna tag reports/day1.md --force-overwrite --description "hotfix without new version"

# Work-in-progress saves keep the same DNA but log wip events (no new edges)
$ edna tag reports/day1.md --mode wip
# --mode wip already updates the current artefact; do not combine with --force-overwrite

# Corrupted sidecar (invalid JSON) → EDNA ignores it and rehydrates from DB/hash
$ printf '{bad json' > reports/day1.md.edna
$ edna show reports/day1.md  # repairs sidecar using DB data
```

## Lineage diagram (conceptual)

```
Projects: [aero]

edna_parent1 ---- derived_from ----> edna_childA
     |                                   |
     | linked (relation=notes)           | derived_from
     v                                   v
  events (created, moved, versioned)  edna_childB

Tags hang off artefacts; edges capture parent → child lineage.
```

## Export, trace, and graph

```
# Trace a file's ancestors (cycle-safe)
$ edna trace results/new.csv

# Visual lineage export
$ edna graph results/new.csv > lineage.mmd              # Mermaid (default)
$ edna graph results/new.csv --format dot --scope full \\
    --direction LR > lineage.dot                       # Graphviz DOT
$ edna graph results/new.csv --scope full --direction LR --view
    # Opens an interactive Mermaid view in your browser

Mermaid output stays readable in Markdown. Example for a simple CAD → mesh → results chain:

```mermaid
flowchart LR
    classDef default fill:#f8fafc,stroke:#1f2937,stroke-width:1.2px,color:#0f172a,rx:8px,ry:8px;
    classDef geometry fill:#e0ecff,stroke:#1d4ed8,stroke-width:1.5px,color:#0b1b34,rx:8px,ry:8px;
    classDef mesh fill:#fff4e5,stroke:#c2410c,stroke-width:1.5px,color:#7c2d12,rx:8px,ry:8px;
    classDef results fill:#e7f9ef,stroke:#15803d,stroke-width:1.5px,color:#064e2e,rx:8px,ry:8px;
    classDef target stroke:#0f172a,stroke-width:2.2px;
    n_1["wing.sldprt\n[geometry]\nID: aa11bb22"]
    n_2["wing_mesh.fem\n[mesh]\nID: bb22cc33"]
    n_3["wing_results.csv\n[results]\nID: cc33dd44"]
    n_1 --> n_2
    n_2 --> n_3
    class n_1 geometry target
    class n_2 mesh
    class n_3 results
```

# Export/import lineage bundles (portable JSON)
$ edna export --project demo --output edna_lineage_demo.json
$ edna import edna_lineage_demo.json --dry-run
$ edna import edna_lineage_demo.json
```

## Project management

```
$ edna project add demo --name "Demo Build"
$ edna project list
$ edna project show demo
$ edna project files demo
```

## Rescanning and repair

```
# Rescan a tree to repair sidecars, update paths, and detect missing files
$ edna rescan ./workspace
```

## FAQ

- Why do DNA tokens never change?  
  DNA tokens are immutable identifiers; new content produces a new DNA token linked to its parent so history stays auditable.
- Why is embedding metadata disabled?  
  Embedded markers would modify source files and skew hashes; EDNA keeps EMBED_ENABLED=False until hashing can ignore the marker or use canonical content.
- How does EDNA behave when files are moved?  
  On show/tag/rescan, EDNA normalises the new path, updates the database, rewrites the sidecar, and logs a `moved` event without changing the DNA.
- How do I quickly see the lineage graph?  
  Use `edna graph <file> --view` to generate a temporary HTML file with a Mermaid diagram and open it in your default browser. By default this uses an online Mermaid.js CDN, so you need basic internet access for the rendering script to load.
- How does EDNA detect versions?  
  A hash mismatch triggers versioning unless `--force-overwrite` is provided; the new artefact gets its own DNA and a derived_from edge back to the previous one.

## EDNA 1.0 agent commands

Use `edna --json capabilities` for the catalogue, `edna schema --json` for all input schemas and `edna --json schema "note add"` for an individual command. Global options include `--workspace DIR`, `--db FILE`, `--profile read-only|contributor|maintainer`, `--author NAME` and `--session ID`.

| Task | Example |
| --- | --- |
| Inspect without repairs | `edna --json inspect rotor.step` |
| Verify a page of files | `edna verify --project demo --limit 10 --json` |
| Gather history | `edna history rotor.step --json` |
| Get a briefing | `edna context rotor.step --depth 2 --detail standard --json` |
| Find inputs and consumers | `edna dependencies mesh.dat`, `edna dependants rotor.step` |
| Assess impact | `edna impact rotor.step --depth 4` |
| Compare snapshots | `edna diff DNA_A DNA_B` |
| Record an observation | `edna note add rotor.step --kind observation --text "Check tip gap"` |
| Read stored information | `edna note list rotor.step`, `edna issues --project demo`, `edna decisions --project demo`, `edna handover --project demo` |
| Track calculations | `edna run start --tool solver --version 2 --inputs rotor.step` |
| Add files | `edna run input RUN mesh.dat`, `edna run output RUN report.csv` |
| Record values | `edna run metric RUN efficiency 0.84 --unit 1` |
| Finish | `edna run finish RUN --status success --validation "Residuals checked"` |
| Review | `edna run list`, `edna run show RUN`, `edna run compare RUN_A RUN_B`, `edna run find --manifest case.json` |
| Diagnose | `edna status`, `edna doctor`, `edna audit --session-filter study` |
| Batch | `edna batch actions.json --dry-run` |
| MCP | `edna --workspace /absolute/study mcp serve` |

Human `show` can repair metadata. JSON `show` and `inspect` are read-only. A bare copy gets a separate identity when the original exists. A copied sidecar with a live original raises a conflict. Review both paths before deciding which sidecar belongs to the file. A rescan reports reconciliation failures and exits with status 1 if any occurred.

See the [full interface](docs/MACHINE_INTERFACE.md) and [worked study](docs/STUDY.md).

## EDNA 1.1 discovery

- `edna discover --json` reports workspace readiness, current capabilities, projects and run counts without creating files.
- `edna agent init` creates or migrates the study and installs discovery files.
- `edna agent install` and `edna agent remove` manage local integrations. Add `--global` for user skills only.
- All three setup commands support `--dry-run` and `--target codex|claude|generic|all`. They require maintainer access and are CLI-only.

[Setup details](docs/DISCOVERY.md) and [multi-agent demo](docs/SWARM_GUIDE.md).

## Engineering memory in 1.2

These queries work with the existing 1.1 database. Run them from the study directory. Use `--project ID` to select a project. For `brief` and `precedent`, EDNA can infer the project when the database contains exactly one.

### Project briefing

```bash
edna brief --project demo --budget 2000 --json
edna brief --project demo --focus geometry --json
edna brief --project demo --since design-review --focus failures --json
```

- `--budget` accepts 256 to 100000 estimated tokens and defaults to 2000. EDNA budgets four UTF-8 bytes per token for the JSON data object, excluding the response envelope. Model token counts vary. Check `omitted` per section and `truncated` on individual entries. Retrieve full records via `note list`, `run show` or `inspect`.
- `--focus` prioritises a case-insensitive substring of section names or record JSON. Try `validation`, `geometry` or `failures`. Other sections can fill remaining space.
- `--since SESSION_ID` limits activity to changes after the session’s last audited project note, run or artefact write. Use distinct session IDs for separate shifts. Current objectives, constraints, baseline, decisions, facts, questions, hypotheses, tasks, issues and running work remain visible. Unknown sessions return `SESSION_NOT_FOUND`. Earlier batches without audited IDs can only be dated to the second and cannot establish a checkpoint alone.
- The newest current accepted baseline supplies the reference run when linked. Attach it with `note add --kind baseline --run RUN_ID --review accepted --text "Reference design"`. Review states are recorded by contributors. Running records identify authors under `active_agents` and can be stale. Use `verify` to check the current file contents.

### Knowledge and corrections

```bash
edna --session design-review note add --project demo --kind question --text "Is the mesh converged?"
edna note list --project demo --state unresolved --kind hypothesis
edna note list --project demo --state current --review accepted
edna decisions --project demo --state superseded
```

New note kinds include `objective`, `baseline`, `fact`, `hypothesis`, `question`, `failure` and `inconclusive`. Existing kinds include `constraint`, `observation`, `assumption`, `decision`, `rationale`, `validation`, `rejection`, `proposal`, `issue`, `task` and `handover`. Supply `--text` and a project, run or target. Add `--evidence` for a citation. Reviews default to `proposed` and also support `reviewed`, `accepted` and `rejected`.

Use `--supersedes MEMO_ID` when adding a replacement in the same project. The earlier note stays in history. A replacement takes effect immediately even if proposed. Use a separate proposal while an accepted decision remains in force. The read commands `note list`, `decisions`, `issues` and `handover` support `--review` and `--state all|current|superseded|unresolved`. The default includes history. Unresolved means a current proposed or reviewed hypothesis, question, issue or task.

### Failed attempts and precedent

```bash
edna note add --run RUN_ID --kind failure --text "Residuals diverged" --evidence "solver.log line 314"
edna failures --project demo --query diverged --json
edna precedent --project demo --proposal '{"parameters":{"speed_rpm":12000}}' --json
edna precedent --proposal candidate.json --limit 5 --offset 0 --json
```

Both queries return `total`, `items` and `next_offset`. The default page contains up to 25 items. Use `--limit` from 1 to 500 and pass the next offset to continue.

`failures` groups failed runs and current failure, rejection, inconclusive or rejected notes by run. Standalone notes appear separately. An empty reasons list means no explanation was recorded. A successful solver run can still have a rejected design. The optional query matches a case-insensitive substring of the result JSON.

`precedent` accepts an inline JSON object or file, for example `{"project":"demo","tool":"example-solver","parameters":{"speed_rpm":12000}}`. A flat parameter map also works. Project and tool are reserved at the top level. Tool restricts the search to that exact name. EDNA includes runs sharing at least one parameter key, including running and failed attempts. It ranks by the fraction of proposed keys with exactly equal JSON values, then fewer unknown and additional keys, then recency for project runs. Differences show both values. Check the attached attempt for metrics, validation, notes and file hashes. EDNA performs no unit conversion or engineering equivalence checks. Standalone notes have no run parameters and remain searchable through notes and failures.

The Python calls are `client.call("brief", project="demo", budget=2000)`, `client.call("failures", project="demo")` and `client.call("precedent", project="demo", proposal={"speed_rpm":12000})`. MCP exposes `edna_brief`, `edna_failures` and `edna_precedent` in all profiles. Pass proposal objects directly in Python and MCP.

## Swarm coordination in 1.3

Run commands in a shared study or select it with `--workspace DIR`. For writes use `edna --profile contributor --author NAME --session ID` followed by the operation. Give every worker its own session. The host sets these values for MCP. Read operations support all profiles. All commands support `--json`. Inspect arguments with `edna schema "task create"`.

### Tasks

| Command | Behaviour |
|---|---|
| `task create --project P --title TEXT` | Add work. Optional `--description`, `--assignee AUTHOR`, `--priority 0..100` (default 50), repeated `--depends-on TASK`, repeated `--targets FILE`, `--resource NAME` and `--manifest JSON_OR_FILE`. |
| `task list --project P` | Filter with `--assignee` or `--status-filter open\|claimed\|blocked\|failed\|completed\|cancelled\|ready`. Inspect `waiting_for` and `conflicts`. |
| `task show TASK` | Read the current task, assignment, progress and prerequisites. |
| `task claim TASK` | Claim an open task and reserve its resources in one transaction. |
| `task next --project P` | Claim the highest priority ready task available to this author. Ties use creation order. Returns `NO_READY_TASK` when none qualify. |
| `task heartbeat TASK --lease L` | Renew the claim, optionally with `--text PROGRESS`. |
| `task complete TASK --lease L` | Finish work with optional `--text`, `--run` and `--evidence`. |
| `task block TASK --lease L --text REASON` or `task fail TASK --lease L --text REASON` | Stop work and release resources. Optional `--run` and `--evidence`. |
| `task release TASK --lease L` | Requeue work with its current assignment and optional `--text`. |
| `task handoff TASK --lease L --assignee NAME --text TEXT` | Release resources and requeue for the named author. The recipient obtains a new lease by claiming. |
| `task reopen TASK` | Requeue failed or blocked work. Optionally change `--assignee` or supply `--text`. |
| `task cancel TASK --text REASON` | Cancel open, blocked or failed work. Completed and cancelled tasks are terminal. |

Dependencies must already exist in the project. Only completion satisfies a prerequisite. Cancelling a prerequisite leaves dependants waiting. Cancel and replace affected work if plans change. The ready filter indicates satisfied dependencies and available resources. Assignment is checked separately when claiming. A `note add --kind task` entry remains an engineering note. Queue actionable work explicitly.

### Reservations and calculations

```bash
edna conflicts mesh.dat --project demo
edna --author solver --session s1 reserve mesh.dat --project demo --ttl 600 --reason "Remesh"
edna reservations --project demo
edna --author solver --session s1 renew LEASE_ID --ttl 600
edna --author solver --session s1 release LEASE_ID
```

For `reserve` and `conflicts`, supply a tracked project file or DNA token, repeated `--targets`, a project-local `--resource NAME`, a calculation `--manifest`, or a combination. File reservations use workspace-relative paths across projects, including snapshots sharing a path. A conflict check is advisory. Only a successful reservation or task claim grants a lease. Concurrent claims for overlapping resources return `RESERVATION_CONFLICT`. Use `renew` and `release` for standalone leases and task commands for task leases.

A calculation manifest uses the `run find` format. Supply `tool`, string `version`, `parameters` and nonempty `inputs`. Optional fields are `project`, `command` and `cwd`. Run `run find` first to look for reusable outputs. Example from the demo study

```bash
edna --author solver --session s1 reserve --project demo \
  --manifest '{"tool":"solver","version":"1","parameters":{"rpm":12000},"inputs":["mesh.dat"]}'
edna --author solver --session s1 run start --project demo --lease LEASE_ID \
  --tool solver --version 1 --parameters '{"rpm":12000}' --inputs mesh.dat
```

The calculation key compares exact settings and verified input DNA tokens and hashes, independent of input order. Use the same workspace, project and fields for both calls. A calculation lease permits one guarded start. Renew during execution, record the run outcome and release the reservation or complete the task. A task retains the linked run on completion, blocking or failure. A reservation alone never schedules a calculation. Unguarded runs and external file edits remain possible.

### Expiry, retries and monitoring

- `--ttl` sets a lifetime of 1 to 86400 seconds on claims, `task next`, reservations, renewals and heartbeats. The default is 900. Renewal of work keeps the previous duration unless overridden. Times are Unix seconds. Renew well before `expires_at`.
- The current author, session and lease must all match. Stop work on `NOT_OWNER` or `STALE_LEASE`. Expiry releases resources and reopens claims on the next read. It cannot stop an external process. Check for a still-running solver before reassigning work.
- Use one `--request-id` per intended write and reuse it only for identical retries. Replays return the original response even after expiry. Check current ownership before resuming. Dry runs and failed batches leave no claims behind.
- `swarm heartbeat --project P [--text ACTIVITY]` advertises presence independently of claims. Renew each claim separately. `swarm status --project P` shows worker sessions, counts, ready and blocked IDs, reservations and expiry. `brief` includes current workers, the work queue and standalone reservations within its budget.
- `swarm events --project P --after 0 --limit 25` reads explicit transitions in audit order. Pass the returned `cursor` as the next `--after`. Continue while `has_more` is true. Cursor gaps are normal. Expiration is computed from time, so poll status too. Task lists and reservations accept `--limit` and `--offset`.
- Coordination uses the local SQLite audit history. Back up the full database to retain it. Exported lineage bundles omit local assignments and leases. Author and session labels are self-reported. Use a trusted workspace.

## Engineering validation in 1.4

### Unit checks

These commands work without a study database.

```bash
edna units list --json
edna units check --unit 'kg*m/s^2' --to N --json
edna units convert --value 210 --unit kPa --to bar --json
edna units convert --value 32 --unit degF --to degC --json
```

`units check` returns `data.compatible` and both dimension vectors. `units convert` rejects incompatible dimensions. Use the exact, case-sensitive symbols in `units list`. Products and quotients use `*` and `/` from left to right. Powers use `^` and a nonzero integer from −12 to 12. Write `J/kg/K` for joules per kilogram per kelvin. Parentheses, implicit multiplication and arbitrary prefixes are unsupported.

Use `1` for dimensionless values, `%` for percentages and `K` for temperature differences. Celsius and Fahrenheit symbols represent absolute temperatures and must stand alone. EDNA treats rpm as revolutions per minute with 60 rpm equal to 1 Hz. Angles have a separate dimension. Matching dimensions alone cannot establish physical meaning, gauge references or whether two measurements use the same convention.

### Check a run

```bash
edna validate --run RUN_ID --rules rules.json --json
edna validate --run RUN_ID --rules '{"checks":[{"metric":"pressure","unit":"bar","target":2,"abs_tol":0.1}]}' --strict --json
```

Pass a JSON file or inline object. Use up to 100 checks. Include at least one check or set a file requirement to true. This example uses illustrative values. Choose limits from your project's requirements.

```json
{
  "name": "Compressor screening",
  "require_inputs": true,
  "require_outputs": true,
  "checks": [
    {"metric": "efficiency", "unit": "%", "min": 82, "max": 100},
    {"metric": "pressure", "unit": "bar", "target": 2, "abs_tol": 0.1, "rel_tol": 0.02},
    {"metric": "mass_flow", "unit": "kg/s", "min": 5, "severity": "warning"}
  ]
}
```

- Every check names a metric and a unit. With only those two fields EDNA checks presence and dimensional compatibility. The original value stays in `observed`. The converted value appears in `value`.
- All bounds are inclusive. A numeric target requires an exact match unless a tolerance is supplied. The allowed error is the larger of `abs_tol` and `abs(target) * rel_tol`. Relative tolerances use fractions, so 0.02 means 2%. Use an absolute tolerance for zero targets or offset temperatures.
- EDNA checks every captured input and output against the recorded DNA and content hash. The two file requirements additionally require at least one captured file of each specified role. For baseline comparisons the same requirements apply to both runs.
- An unsuccessful closed run, incompatible dimensions, a violated limit or stale file evidence fails validation. An open run, absent required role, missing metric, missing unit or unrecognised recorded unit leaves the check inconclusive. Invalid rules produce an operation error. Each report includes the checks, original measurements, per-check results and counts.
- A metric with `severity` set to `warning` reports problems as advisory. `--strict` makes warnings fail the overall check. Execution and file checks always apply. Failed checks take precedence over inconclusive checks.

### Baselines and regression limits

```bash
edna validate --run CANDIDATE_ID --baseline accepted \
  --rules '{"checks":[{"metric":"efficiency","unit":"%","max_drop":0.5}]}' --json
edna validate --run CANDIDATE_ID --baseline REFERENCE_ID \
  --rules '{"checks":[{"metric":"pressure","unit":"kPa","target":"baseline","rel_tol":0.02}]}' --json
```

Supply `--baseline` when using `max_drop`, `max_rise` or `"target":"baseline"`. The reference must be a different successful run from the same project. `accepted` resolves the newest current accepted baseline note and requires its linked run. For example, use `edna note add --run REFERENCE_ID --kind baseline --review accepted --text "Design reference"` to designate a reference.

The signed delta is the candidate minus the baseline in the specified unit. Drop and rise limits are nonnegative amounts in that unit. For efficiency expressed in percent, a change from 84% to 83.5% is a drop of 0.5 percentage points. The first example allows that change. Confirm the runs represent comparable operating conditions before drawing conclusions.

### Record and replay

```bash
edna --author verifier --session check-1 validation record --run RUN_ID --rules rules.json --json
edna validation list --project demo --limit 25 --offset 0 --json
edna validation list --run RUN_ID --json
edna validation show REPORT_ID --json
edna validation replay REPORT_ID --json
edna validation replay REPORT_ID --run OTHER_RUN_ID --json
```

Only `validation record` writes. It accepts the validation options plus `--dry-run` and `--request-id` and requires contributor access. It saves the result, including failed or inconclusive checks, as a proposed validation note. The note ID is the report ID. Reports carry the EDNA version, rules, rules hash, resolved baseline, thresholds and evidence. `validation show` retrieves the historical record. `validation replay` runs the saved checks again with the current EDNA evaluator and current file evidence, keeping the original reference run and strictness. It never edits the original. Use a separate review decision for approval.

| Result | CLI exit for validate, record or replay | data.passed |
|---|---:|---|
| pass or advisory warning | 0 | true |
| fail | 3 | false |
| inconclusive | 4 | false |

Always inspect the response envelope. `success` indicates whether the operation executed. A failed engineering check can have `success=true`. Listing and showing reports use ordinary read-command exits. For Python, call `client.call("validate", run=run_id, rules=rules)` with a dictionary. MCP accepts the same fields in `edna_validate`.

## Agent discovery in 1.5

Use `edna --json run list --help` for field descriptions or `edna --json schema` for machine-readable inputs. For MCP, start with `edna_discover` and choose a tool from `data.workflows`. Read-only schemas include sample requests. Replace sample IDs with project, run and report IDs returned by the current workspace. See the [MCP guide](docs/MCP.md#choosing-tools-in-edna-15).
