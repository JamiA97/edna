# Agent discovery

Install from the checkout with `python -m pip install -e '.[mcp]'`. Make the resulting `edna` executable available on the agent host's PATH. Run these commands in a study directory.

```bash
edna discover --json
edna agent init --dry-run
edna agent init
edna --json project add demo --name "Rotor study"
edna --json --profile read-only context --project demo
```

Use `agent init` to install the integrations and create or migrate the database. Back up existing databases before migration. `agent install` only sets up discovery files. With no options both commands select all targets. Use --workspace to choose a different directory. Supply the same absolute --db on setup, inspection and removal for a custom database. Default setup uses eng_dna.db directly in the chosen directory.

| Target | Project files |
| --- | --- |
| `--target codex` | AGENTS.md, .agents/skills, .codex/config.toml |
| `--target claude` | CLAUDE.md, .claude/skills, .mcp.json |
| `--target generic` | AGENTS.md, .agents/skills, .mcp.json |
| `--target all` | All three integrations with shared files deduplicated |

Agents read the generated instructions and skills when their host loads the workspace. Review project trust and approve MCP connections in the host as appropriate. Start a new session after installation. MCP tools default to read-only. The workspace configuration records absolute local paths. Generate it separately on each machine.

`.edna/workspace.json` identifies the database, `.edna/capabilities.json` describes the read-only catalogue at install time, and `.edna/policy.json` documents the generated MCP profile. The running process enforces its startup profile. The JSON discovery response reports live state. The CLI defaults to maintainer, so choose --profile read-only for shell access limited to queries.

## Update or remove

```bash
edna agent install --target codex --dry-run
edna agent install --target codex
edna agent remove --target codex --dry-run
edna agent remove --target codex
edna agent install --global
edna agent remove --global
```

Global mode installs skills in the user's .agents/skills and .claude/skills locations. Workspace databases and server bindings are project-specific. Keep the .edna installation record so EDNA can recognise files it owns. Removal preserves the database, engineering files, sidecars, unrelated instructions and other server entries. Edited managed files cause a conflict. Review the differences before retrying.

## Distribution

The repository contains server.json and a manual [Publish EDNA workflow](https://github.com/JamiA97/edna/actions/workflows/publish.yml). The PyPI publisher identity is owner JamiA97, repository edna, workflow publish.yml, environment pypi, project eng-dna. The workflow tests and builds the distributions, publishes via GitHub OIDC, then submits the matching PyPI version to the MCP Registry as io.github.JamiA97/edna. The README ownership marker must match that name. A push alone only updates the source repository.

## Test an installed wheel

From a checkout in a clean virtual environment, run the following commands.

```bash
python -m pip install build
python -m build
python -m pip install 'dist/eng_dna-1.5.0-py3-none-any.whl[mcp]'
python examples/engineering-swarm/check_mcp.py
```

Five synthetic workers create a temporary compressor study. A separate read-only stdio client discovers the project, reads its briefing, matches the decision to a successful run, replays its saved checks, reads the task board and handover, and verifies the report. Expect nine calls marked OK. The temporary study is removed when the check finishes.

For a hosted demo, first confirm that discovery shows the synthetic compressor project. Follow the same sequence with the returned IDs. Record the server version, tool count, failed steps and any missing evidence. A local pass measures protocol behavior. Measure directory visibility separately after the hosted build refreshes.
