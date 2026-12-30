# Local MCP

For automatic setup use `edna agent install --target all` in the study. Start with `edna_discover` to find the project IDs and available operations. See [discovery](DISCOVERY.md).

Install with `python -m pip install -e '.[mcp]'` in the checkout. Point a compatible client at the installed executable. Example host configuration

```json
{
  "mcpServers": {
    "edna": {
      "command": "/absolute/venv/bin/edna",
      "args": ["--workspace", "/absolute/study", "--db", "/absolute/study/eng_dna.db", "--profile", "read-only", "mcp", "serve"]
    }
  }
}
```

Use contributor for recording runs and notes. The server advertises tools according to the startup profile. Tool names follow the operation name with an edna_ prefix and spaces replaced by underscores. Use edna_brief with project and budget, edna_failures with project and edna_precedent with a proposal object. Pass JSON objects directly over MCP. Call edna_context, edna_inspect, edna_impact and edna_run_find to review a study. Use edna_note_add with kind handover to leave a handover. The host controls workspace, author, session and access. Initialisation and bundle transfers use the CLI.

Read edna://workspace/status, edna://projects/{id}, edna://projects/{id}/context, edna://projects/{id}/decisions, edna://artefacts/{id}, edna://artefacts/{id}/lineage and edna://runs/{id}. Use a DNA token for an artefact resource.

## Coordinated workers

For each authorised worker, configure a separate stdio server process with a unique session, for example `edna --workspace /absolute/study --profile contributor --author verifier --session verifier-01 mcp serve`. The installed default remains read-only.

Read `edna_swarm_status`, `edna_task_list`, `edna_conflicts`, `edna_reservations` and `edna_swarm_events` before scheduling work. Project resources include `edna://projects/{id}/swarm` and `edna://projects/{id}/tasks`. Pass project and title to `edna_task_create`. Use `edna_task_claim` with a task ID or `edna_task_next` with a project. Pass the returned id as task and lease as lease to `edna_task_heartbeat`, `edna_task_complete` or `edna_task_handoff`. The host controls identity. Use `edna_reserve`, `edna_renew` and `edna_release` for independent leases.

## Validation in 1.4

Use `edna_units_list`, `edna_units_check` and `edna_units_convert` for unit queries. Call `edna_validate` with a run ID and a rules object. Inspect `structuredContent.data.passed` after checking operation success. The server returns a normal tool result for a completed check that found engineering violations.

Contributors can use `edna_validation_record`. Read reports through `edna_validation_list`, `edna_validation_show`, `edna_validation_replay`, `edna://runs/{id}/validations` and `edna://validations/{id}`. Supply rules as JSON objects. File paths for rules are a CLI convenience only.

## Choosing tools in EDNA 1.5

Call `edna_discover` with `{}`. The MCP response limits `data.operations` to the current host profile. Use `data.mcp_tools` to translate operation names, such as `run list`, to exact callable names, such as `edna_run_list`. The CLI and Python catalogues also include local administration commands.

- Inspect `data.workspace` first. If setup or migration is required, ask the workspace owner to review `data.next` at the CLI. Otherwise use `data.next_tool` and select a matching project ID. Use `edna_project_list` for projects beyond the first 20.
- Use `data.workflows` as a menu. Choose individual steps appropriate to the request. Contributor routes can include writes such as claiming a task. Check the tool annotations and obtain authorization before modifying a study.
- Inspect `tools/list` for examples and field descriptions. Replace illustrative IDs, paths, thresholds and units with the values for your study. Directional tools infer scope and dedicated note readers infer kind. For configurable filters use `edna_graph` or `edna_note_list`.
- Read `errors[].code` and `retryable` on failure. For page results, continue with `offset` set to the last `next_offset` until null. Event streams use `after` and `cursor`.
