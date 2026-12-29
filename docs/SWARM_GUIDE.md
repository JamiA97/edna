# Shared engineering study

Run from the checkout using a new directory name.

```bash
python examples/engineering-swarm/study.py demo-study
edna --workspace demo-study agent install
edna --workspace demo-study discover --json
edna --workspace demo-study --json trace report.md
edna --workspace demo-study handover --project compressor
```

Five deterministic Python workers run as independent processes in order. Each reads the same SQLite study. The design worker creates three geometry records. The simulation worker scores each angle using 100 − (angle − 30)² / 10. This synthetic objective illustrates provenance only. The optimisation worker records its selection, the verification worker compares recorded hashes, and the reporting worker traces the winning result to blade-30.json and leaves a handover.

## Test discovery from a new session

Open demo-study in a fresh agent session with the installed skills and permitted MCP server. Give it this prompt without naming a tool.

> Identify the selected design, the evidence supporting it and the next outstanding action. Cite the source records. Keep the study read-only.

Check whether it discovers the project through the installed instructions or edna_discover, retrieves the decision and handover, identifies the 30-degree design at 100 points and cites the selected run. The task left by reporting is to review report.md. Repeat in another host to check portability.

## Integrating a framework

Codex and Claude Code can load the generated project setup. For CrewAI, AutoGen, LangGraph or a custom orchestrator, provide each worker with an MCP connection or a dedicated Python Client. Start by calling discover, choose a project, then retrieve bounded context. Use the same database path, a distinct author and session for every worker, and a stable request_id when retrying a mutation. Reserve contributor access for workers that must write. Schedule jobs and assign work in the orchestrator. The study provides shared provenance and memory.
