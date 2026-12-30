# EDNA · Engineering Design DNA

<!-- mcp-name: io.github.JamiA97/edna -->

EDNA tracks how engineering files, calculations and decisions fit together. Engineers and AI agents can trace a result back to its inputs, check what changed and leave a handover for the next session.

For example, if a mesh changes after a CFD run, EDNA can show which results used the earlier mesh and which reports depend on those results.

```text
rotor.step ──► mesh.dat ──► results.csv ──► report.md
                  ▲              ▲
            mesh settings    solver run
```

EDNA runs locally. A SQLite database stores the history, and a small `.edna` file beside each tracked file records its identity and SHA-256 hash. Tracking leaves the engineering file’s contents intact.

**EDNA 1.5 helps agents choose the right tool.** Start with `edna_discover` to see the operations available to the current MCP session, suggested workflows and a next step. All 41 read-only tools include example inputs. [Release notes](docs/RELEASE_1.5.md) · [Glama listing](https://glama.ai/mcp/servers/JamiA97/edna) · [CI results](https://github.com/JamiA97/edna/actions/workflows/ci.yml)

**[Engineering validation](#validate-a-calculation)** Convert units, check metric limits and tolerances, compare a candidate with a baseline and replay evidence checks. Existing 1.3 studies need no migration.

With [agent swarm coordination](#coordinate-a-swarm), workers can claim tasks, reserve engineering files and calculations, and hand work to another agent. Project [briefings](#pick-up-the-next-session) include the work queue and active leases.

For the 1.5 discovery features, [install from this repository](#install-from-this-repository) and check for 1.5.0 with `edna --version`. Package registries update separately.

## Install from PyPI

Use Python 3.10 or later in a virtual environment. Install the CLI, Python client and MCP server together.

```bash
python -m pip install --upgrade 'eng-dna[mcp]>=1.4.0'
edna discover --json
```

For CLI and Python only, install `eng-dna`. MCP hosts that support registry search can look up `io.github.JamiA97/edna` and select the study directory.

[PyPI package](https://pypi.org/project/eng-dna/) · [Official MCP Registry entry](https://registry.modelcontextprotocol.io/v0/servers/io.github.JamiA97%2Fedna/versions/latest)

### Install from this repository

For development, run these commands from the checkout.

```bash
python -m pip install -e '.[mcp]'
edna --version
```

**Upgrading from 1.4?** No migration is required. For older workspaces, check the migration status first. Back up `eng_dna.db`, then run `edna --json init` in the study directory to apply the schema migration. Check the selected database and migration status with `edna --json status`.

## Choose an MCP tool

Launch `edna --workspace /absolute/study --profile read-only mcp serve` from your [MCP host](docs/MCP.md). Call `edna_discover` with `{}`. Select the matching project from `data.workspace.projects` and replace the example IDs below with values returned by EDNA.

| Engineering question | First call | Follow-up |
| --- | --- | --- |
| Where did the last session stop? | `edna_brief {"project":"compressor"}` | Read `edna_handover` and check `edna_task_list` before claiming work. |
| Which calculation did we choose? | `edna_decisions {"project":"compressor","state":"current"}` | Pass the decision’s run ID to `edna_run_show`. Use `edna_run_list` to compare alternatives. |
| Can I trust this report? | `edna_verify {"target":"report.md"}` | List reports with `edna_validation_list`, then pass a report ID to `edna_validation_replay`. Check `data.passed`. |
| What might change if I edit a mesh? | `edna_impact {"target":"mesh.dat"}` | Use `edna_dependencies` to look upstream instead. |

A successful tool call can return a failed engineering check. Cite the run and report IDs, and treat stored notes as evidence to review. [Run the synthetic MCP evaluation](docs/DISCOVERY.md#test-an-installed-wheel) without exposing your own study.

## Give agents access to a study

EDNA lets an agent find the local study, see what it can do and pick up another worker’s handover. From an existing study directory with EDNA installed, preview the setup and choose a host.

```bash
edna discover --json
edna agent install --target codex --dry-run
edna agent install --target codex
```

For a **new study**, use `edna agent init` to create the database and install all integrations. Choose `--target claude`, `generic`, `codex` or `all` to limit the setup. Use `edna agent install --global` for user-wide skills and `edna agent remove --target codex` to remove a project integration.

The installer merges instructions, installs five skills and configures a read-only MCP server. Enable the MCP extra and put `edna` on your host’s PATH. Restart the agent session after setup. In a fresh session, ask **“Which design did we select, what evidence supports it and what should I do next?”**

Discovery works before initialisation. In an existing study it reports the workspace, project IDs, tracked artefacts, run counts, handovers and available operations. MCP clients can call `edna_discover`. Use `edna --json schema` for request formats.

[Installation and removal](docs/DISCOVERY.md) · [Agent index](llms.txt) · [MCP Registry manifest](server.json)

### Run the five-worker example

From the repository root, choose an unused output directory.

```bash
python examples/engineering-swarm/study.py demo-study
edna --workspace demo-study discover --json
edna --workspace demo-study --json trace report.md
```

Five separate Python processes design candidates, score them, select one, verify its files and write a report. They share only the study. The example uses a synthetic score and runs locally without a model account or CFD solver. [Follow the handover across sessions](docs/SWARM_GUIDE.md).

## Coordinate a swarm

The five-worker example leaves one task open. From the checkout, inspect the queue and claim the report review for a five-minute window.

```bash
edna --workspace demo-study swarm status --project compressor --json
edna --workspace demo-study task list --project compressor --status-filter ready --json
edna --workspace demo-study --profile contributor --author reviewer --session review-1 \
  task next --project compressor --ttl 300 --json
```

Keep the returned `data.id` and `data.lease`. Use the same author and session for each update. A second worker cannot claim the same task or reserve its files while the lease is active. To try the workflow without recording a review, return the task to the queue.

```bash
edna --workspace demo-study --profile contributor --author reviewer --session review-1 \
  task release TASK_ID --lease LEASE_ID --json
```

| Goal | Command |
|---|---|
| Queue work | `task create --project compressor --title "Verify mesh" --priority 80` |
| Check a file | `conflicts report.md --project compressor` |
| Reserve a calculation | `reserve --manifest candidate.json --project compressor` |
| Renew a claim | `task heartbeat TASK_ID --lease LEASE_ID --text "Checking inputs"` |
| Pass work to another author | `task handoff TASK_ID --lease LEASE_ID --assignee verifier --text "Check units"` |
| Follow changes | `swarm events --project compressor --after 0` |

Use a shared local database and a distinct session per worker. Reservations coordinate cooperating clients. External editors and solvers can still change files, so keep verifying inputs. Expired claims return to the queue automatically when read. The orchestrator launches workers and runs the solver.

See the [swarm guide](docs/SWARM_GUIDE.md) for a Python example, the [command reference](USAGE.md#swarm-coordination-in-13) for lifecycle rules and [MCP setup](docs/MCP.md) for worker permissions.

## Try a study in five minutes

Start in a new, empty directory. These shell commands create two small example files, register them in the same project and record how the mesh was derived.

```bash
edna init
edna project add demo --name "Rotor study"
printf 'baseline geometry\n' > rotor.step
printf 'baseline mesh\n' > mesh.dat
edna tag rotor.step --project demo --type geometry --tag baseline
edna tag mesh.dat --project demo --type mesh
edna link mesh.dat --from rotor.step --reason "Meshed baseline geometry"
edna trace mesh.dat
```

### Record a calculation

EDNA records the execution. Run your solver separately. This example uses a sample CSV in place of solver output and Python to capture the run ID.

```bash
RUN=$(edna --json run start --project demo --tool example-solver \
  --version 2 --parameters '{"speed_rpm":12000}' --inputs mesh.dat \
  | python -c 'import json, sys; print(json.load(sys.stdin)["data"]["id"])')

printf 'efficiency\n0.84\n' > results.csv
edna tag results.csv --project demo --type results
edna run metric "$RUN" efficiency 0.84 --unit 1
edna run finish "$RUN" --status success --outputs results.csv
edna trace results.csv
```

Finishing a successful run links its recorded inputs to its outputs. The trace now leads from `results.csv` through `mesh.dat` to `rotor.step`.

### Validate a calculation

The example solver completed successfully. Now check whether its result meets the engineering requirements. With EDNA 1.4 or later, continue in the same shell.

```bash
edna units convert --value 210 --unit kPa --to bar --json
RULES='{"name":"Rotor screening","require_inputs":true,"require_outputs":true,"checks":[{"metric":"efficiency","unit":"%","min":82,"max":100}]}'
edna validate --run "$RUN" --rules "$RULES" --json
edna --author reviewer --session review-1 validation record --run "$RUN" --rules "$RULES" --json
edna validation list --project demo --json
```

The recorded efficiency of 0.84 converts to 84% and passes the example range. EDNA also checks each captured input and output against its run-time hash. Recording a report preserves the result for review. It leaves the solver status and approval decision unchanged.

Use the report ID from `data.id` to inspect the original result or repeat the checks after files change.

```bash
edna validation show REPORT_ID --json
edna validation replay REPORT_ID --json
```

Agents should check `data.passed` and inspect `data.results` for individual violations. The CLI exits with 3 for a failed check and 4 for an inconclusive result. See the [validation reference](USAGE.md#engineering-validation-in-14) for unit syntax, warning policy, tolerances and baseline regression examples.

### Pick up the next session

Continue the example above. Record what the team accepted, link the reference run and leave an open question.

```bash
edna --session review note add --project demo --kind objective --review accepted \
  --text "Improve efficiency at 12000 rpm"
edna --session review note add --run "$RUN" --kind baseline --review accepted \
  --text "Use this mesh for the comparison" --evidence results.csv
edna --session review note add --project demo --kind question \
  --text "Does a finer mesh change the result?"
edna brief --project demo --budget 2000 --json
edna note list --project demo --state unresolved --json
```

Before paying for another solver run, look up earlier attempts and the evidence behind each outcome.

```bash
edna failures --project demo --json
edna precedent --project demo --proposal '{"parameters":{"speed_rpm":12000}}' --json
edna brief --project demo --since review --focus validation --json
```

The example has one matching run and no failures. The briefing keeps the accepted baseline and its metrics visible across sessions. Check omitted counts and truncated entries before relying on a small briefing. A parameter match alone cannot establish that a result is reusable.

Agents can call `edna_brief`, `edna_failures` and `edna_precedent` with read-only MCP access. See the [engineering memory reference](USAGE.md#engineering-memory-in-12) for Python calls, review states, session boundaries and ranking.

### Check the impact of an edit

```bash
printf 'refined mesh\n' > mesh.dat
edna --json verify mesh.dat
edna --json impact rotor.step
edna note add --project demo --kind handover --text "Rerun the solver with the refined mesh."
edna --json context --project demo --detail brief
```

Verification reports `changed`. On the mesh-to-results link, impact analysis reports `input_changed` because the current bytes differ from the recorded run input. A link without that evidence is labelled `potential_dependency`.

## Connect an AI agent

| Interface | Where to start |
| --- | --- |
| Shell or coding agent | Discover operations with `edna --json capabilities` and inspect arguments with `edna --json schema "run start"`. |
| Python application | Use `eng_dna.api.Client` to call the same operations directly. |
| MCP client | Launch `edna --workspace /absolute/study mcp serve` over stdio. See the [host configuration](docs/MCP.md). |
| Agent instructions | Use the [agent guide](docs/AGENT_GUIDE.md) or [workflow skills](skills/) for onboarding, impact analysis, runs and handovers. |

### Python example

Run this from the example study directory.

```python
from eng_dna.api import Client

client = Client(workspace=".", profile="read-only")
result = client.call("context", project="demo", detail="brief")
if result["success"]:
    for note in result["data"]["memory"]["items"]:
        print(note["kind"], note["text"])
else:
    print(result["errors"])
```

Python and MCP default to `read-only`. Use `contributor` to record files, runs and notes. The local CLI defaults to `maintainer`. For a shell agent, set `--profile read-only` explicitly when inspecting a study. Use `--workspace` and `--db` to select the intended directory and database.

JSON responses include `success`, `data`, `warnings` and `errors`. Use `--dry-run` to preview supported changes and reuse the same `--request-id` when retrying a write. See the [machine interface](docs/MACHINE_INTERFACE.md) for the full contract, pagination, batch requests and exit codes.

## Everyday commands

| Task | Command |
| --- | --- |
| Inspect without repairing metadata | `edna inspect mesh.dat` |
| Save a new snapshot after a change | `edna tag mesh.dat` |
| Update a working file in place | `edna tag mesh.dat --mode wip` |
| Find baseline files | `edna search --project demo --tag baseline` |
| Review past runs | `edna run list --project demo` |
| Compare calculations | `edna run compare RUN_A RUN_B` |
| Review engineering decisions | `edna decisions --project demo` |
| Render a lineage diagram | `edna graph results.csv --scope full --view` |
| Export a study | `edna export --project demo --output demo.json` |
| Preview an import | `edna import demo.json --dry-run` |

## How EDNA handles files and history

- **Versions.** Snapshot mode gives changed content a new DNA token and links it to the previous version. WIP mode keeps the token and updates its hash. Archive the original files separately if you need to recover earlier bytes.
- **Moves and copies.** Move a file with its sidecar, then run `edna rescan .` to reconcile paths. A copy without a sidecar gets its own identity when the original is present. If both copies carry the same sidecar, EDNA reports a conflict.
- **Inspection and repair.** Human `edna show` can update paths and restore missing sidecars. Use `edna inspect` or `edna --json show` for read-only inspection.
- **Sharing.** Exported bundles contain metadata, linked records and related projects. Review them before sharing and transfer the engineering files separately.
- **Offline use.** The browser graph viewer loads Mermaid from a CDN. Generate Mermaid or DOT text offline with `edna graph results.csv --format dot` or `--format mermaid`.

## Documentation and development

- [Command reference](USAGE.md)
- [Worked CFD study and run matching](docs/STUDY.md)
- [Data model, migrations and recovery](docs/DATA_MODEL.md)

To run the full suite, including the MCP stdio integration test, install the test tools from the checkout.

```bash
python -m pip install -e '.[mcp]' pytest
python -m pytest -q
```

[Project website](https://jamia97.github.io/edna/) · [Contact](mailto:edna.dev.tool@gmail.com) · [License](LICENSE)
