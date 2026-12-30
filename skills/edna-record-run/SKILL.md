---
name: edna-record-run
description: Use when executing an engineering solver or calculation tracked by EDNA.
---

Verify inputs. Check `edna run find --manifest case.json` for equivalent settings, version and inputs. Confirm output availability and validation. Start a run with exact inputs before calculation. Capture metrics and units. Tag actual outputs, then finish the run with success, failed or cancelled status. Exclude secrets from every field.

Use `edna validate --run RUN_ID --rules rules.json --json` with the supplied engineering requirements. Inspect data.passed and the per-check evidence. Record a report with `validation record` when authorised. Cite its ID and distinguish the computed result from approval.
