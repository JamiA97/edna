# Shared engineering study

Run from the checkout using a new directory name.

```bash
python examples/engineering-swarm/study.py demo-study
edna --workspace demo-study agent install
edna --workspace demo-study discover --json
edna --workspace demo-study --json trace report.md
edna --workspace demo-study handover --project compressor
```

Five deterministic Python workers run as independent processes in order. Each reads the same SQLite study. The design worker creates three geometry records. The simulation worker scores each angle using 100 − (angle − 30)² / 10. This synthetic objective illustrates provenance only. The optimisation worker records its selection, the verification worker records a validation report covering hashes and the score range, and the reporting worker traces the winning result to blade-30.json and leaves a handover.

## Test discovery from a new session

Open demo-study in a fresh agent session with the installed skills and permitted MCP server. Give it this prompt without naming a tool.

> Identify the selected design, the evidence supporting it and the next outstanding action. Cite the source records. Keep the study read-only.

Check whether it discovers the project through the installed instructions or edna_discover, retrieves the decision and handover, identifies the 30-degree design at 100 points and cites the selected run. The task left by reporting is to review report.md. Repeat in another host to check portability.

## Integrating a framework

Codex and Claude Code can load the generated project setup. For CrewAI, AutoGen, LangGraph or a custom orchestrator, provide each worker with an MCP connection or a dedicated Python Client. Start by calling discover, choose a project, then retrieve bounded context. Use the same database path, a distinct author and session for every worker, and a stable request_id when retrying a mutation. Reserve contributor access for workers that must write. Schedule jobs and assign work in the orchestrator. The study provides shared provenance and memory.

## Coordinating workers in 1.3

The design worker queues simulation, optimisation, verification and reporting with dependencies. Each process claims its own stage. The reporting worker leaves a review task for another session. Inspect the result with `edna --workspace demo-study swarm status --project compressor`.

```text
design → simulation → optimisation → verification → reporting → open review
```

For a separate example, run this Python code in the checkout with an existing demo-study. It checks a recorded file’s integrity and leaves the outcome on a named task.

```python
from eng_dna.api import Client
from uuid import uuid4

def worker(name):
    return Client(workspace="demo-study", profile="contributor",
                  author=name, session=uuid4().hex)

def call(client, operation, **args):
    result = client.call(operation, **args)
    if not result["success"]:
        raise RuntimeError(result["errors"])
    return result["data"]

manager, verifier = worker("planner"), worker("verifier")
task = call(manager, "task create", project="compressor",
            title="Verify report hash", assignee="verifier", targets=["report.md"])
claim = call(verifier, "task claim", task=task["id"], ttl=300)
report = call(verifier, "verify", target="report.md")
outcome = "task complete" if report["integrity"] == "verified" else "task block"
call(verifier, outcome, task=task["id"], lease=claim["lease"],
     text=report["integrity"], evidence=report["dna"])
```

Use `task next` for a worker pool. Each call atomically claims one eligible task. When the queue is empty, check status and wait for a new event or the next lease expiry before retrying. A heartbeat advertises activity. Use `task heartbeat` to renew a specific claim. For solver work, check previous runs again after claiming. A previous worker may have finished between the initial search and the claim.

Keep the SQLite database on a local filesystem shared by all worker processes. The orchestrator manages the processes. EDNA records ownership and transitions. See the [coordination reference](../USAGE.md#swarm-coordination-in-13).
