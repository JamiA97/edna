# EDNA 1.5.0 — Agent discovery and tool quality

- MCP discovery now lists callable tools for the host profile, groups them by engineering question and suggests a next step for initialized studies.
- The CLI, Python schemas and MCP tools share operation descriptions and field guidance. Each of the 41 read-only MCP tools includes an example request.
- Clients should omit redundant scope and kind arguments on fixed-direction and fixed-category MCP tools. Use graph and note list for customizable queries.
- Continuous integration checks schema documentation and examples, installs the wheel and runs a read-only compressor study through MCP. CodeQL and Dependabot check the repository regularly.
- Existing 1.4 workspaces need no database or sidecar migration. PyPI, MCP Registry and hosted demo updates are separate release steps.
