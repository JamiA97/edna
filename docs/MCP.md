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
