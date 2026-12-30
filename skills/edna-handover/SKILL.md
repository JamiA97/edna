---
name: edna-handover
description: Use when resuming or handing over an EDNA study.
---

Read `edna handover --project ID` and `edna issues --project ID`. Check superseded records. At the end use `edna note add --project ID --kind handover --text TEXT` with evidence, run IDs, outcomes and pending work. Include the session identifier and author in global options.

For claimed work, use `edna task handoff TASK --lease LEASE --assignee AUTHOR --text TEXT` with the owning author and session. The recipient claims a fresh lease. Inspect `edna swarm events --project ID` for recent transitions.
