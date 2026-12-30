"""Typer-based CLI entrypoints for EDNA.

The CLI is intentionally thin: it parses arguments, opens the database, and
delegates behaviour to ``operations`` or ``sync``. Docstrings capture the
intentional coupling between commands and the higher-level workflows they
trigger (tagging, lineage, export/import).
"""
from __future__ import annotations

import json
import tempfile
import webbrowser
from contextlib import contextmanager
from pathlib import Path
from typing import Optional, List

from contextvars import ContextVar
import typer

from . import __version__, artefacts, operations, sync
from .db import connect, ensure_schema, init_db, resolve_db_path

from .machine import Group

_database_option = ContextVar("database_option", default=None)

app = typer.Typer(cls=Group, help="Engineering Memory / Design Lineage CLI. Start with edna discover --json or edna agent --help. Use --json capabilities for agent commands including validate, validation, units, task, reserve, reservations, renew, release, conflicts, swarm, brief, failures, precedent, inspect, context, verify, impact, note, run and batch. Launch MCP with edna mcp serve.")
project_app = typer.Typer(help="Project management commands")
app.add_typer(project_app, name="project")


def _wrap_mermaid_html(mermaid_code: str, target_label: str) -> str:
    return f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <title>EDNA Lineage Graph</title>
  <style>
    :root {{
      color-scheme: light;
    }}
    html, body {{
      margin: 0;
      padding: 0;
      width: 100%;
      height: 100%;
      background: #f5f7fb;
      color: #0f172a;
      font-family: "Inter", "Segoe UI", system-ui, -apple-system, BlinkMacSystemFont, sans-serif;
      line-height: 1.5;
    }}
    .page {{
      box-sizing: border-box;
      max-width: 1200px;
      margin: 0 auto;
      padding: 1.5rem;
    }}
    .title {{
      font-size: 1.6rem;
      font-weight: 700;
      margin: 0;
      color: #0f172a;
    }}
    .subtitle {{
      margin: 0.1rem 0 1rem;
      color: #475569;
      font-size: 0.95rem;
    }}
    .graph {{
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 12px;
      padding: 1rem;
      box-shadow: 0 10px 30px rgba(15, 23, 42, 0.08);
      overflow-x: auto;
    }}
    pre.mermaid {{
      margin: 0;
      background: transparent;
    }}
    .legend {{
      margin-top: 1rem;
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem 1.25rem;
      align-items: center;
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 12px;
      padding: 0.75rem 1rem;
      box-shadow: 0 6px 16px rgba(15, 23, 42, 0.06);
      color: #334155;
      font-size: 0.95rem;
    }}
    .legend .label {{
      font-weight: 700;
      color: #0f172a;
      margin-right: 0.5rem;
    }}
    .legend-item {{
      display: inline-flex;
      align-items: center;
      gap: 0.4rem;
      white-space: nowrap;
    }}
    .swatch {{
      width: 14px;
      height: 14px;
      border-radius: 5px;
      border: 1px solid #cbd5e1;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.15);
    }}
    .swatch.geometry {{
      background: #e0ecff;
      border-color: #1d4ed8;
    }}
    .swatch.mesh {{
      background: #fff4e5;
      border-color: #c2410c;
    }}
    .swatch.results {{
      background: #e7f9ef;
      border-color: #15803d;
    }}
    .swatch.default {{
      background: #f8fafc;
      border-color: #1f2937;
    }}
    .swatch.target {{
      background: transparent;
      border: 2px solid #0f172a;
      width: 16px;
      height: 16px;
    }}
    .arrow {{
      font-weight: 700;
      color: #0f172a;
    }}
  </style>
  <script src="https://cdn.jsdelivr.net/npm/mermaid/dist/mermaid.min.js"></script>
  <script>
    mermaid.initialize({{ startOnLoad: true, securityLevel: "loose" }});
  </script>
</head>
<body>
  <div class="page">
    <div class="title">EDNA Lineage</div>
    <div class="subtitle">Target: {target_label}</div>
    <div class="graph">
      <pre class="mermaid">
{mermaid_code}
      </pre>
    </div>
    <div class="legend">
      <div class="label">Legend:</div>
      <div class="legend-item"><span class="arrow">→</span> derived_from</div>
      <div class="legend-item"><span class="swatch geometry"></span> geometry</div>
      <div class="legend-item"><span class="swatch mesh"></span> mesh</div>
      <div class="legend-item"><span class="swatch results"></span> results</div>
      <div class="legend-item"><span class="swatch default"></span> other</div>
      <div class="legend-item"><span class="swatch target"></span> selected target</div>
    </div>
  </div>
</body>
</html>
"""


def _version_callback(value: bool) -> None:
    """Eagerly print version when requested."""
    if value:
        typer.echo(f"edna {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    ctx: typer.Context,
    db: Optional[Path] = typer.Option(None, help="Path to eng_dna.db"),
    version: Optional[bool] = typer.Option(
        None,
        "--version",
        "-V",
        callback=_version_callback,
        is_eager=True,
        help="Show the installed EDNA version and exit.",
    ),
) -> None:
    """
    Configure shared CLI context.

    What:
        Stores the optional database override in the Typer context so commands
        can reuse consistent DB resolution rules.

    Parameters:
        ctx: Typer context object.
        db: Optional explicit path to the database file.

    Returns:
        None.

    Side Effects:
        None; prepares context only.
    """
    token = _database_option.set(db)
    ctx.call_on_close(lambda: _database_option.reset(token))


@app.command()
def init(path: Optional[Path] = typer.Option(None, "--path", help="Directory for eng_dna.db")) -> None:
    """
    Initialise a new EDNA database in the given directory or nearest default.

    Creates the file if missing and exits early when the target already exists.

    Parameters:
        path: Optional directory to place ``eng_dna.db``.

    Returns:
        None.

    Side Effects:
        Writes a SQLite database file and schema when needed.
    """
    target: Path
    if path:
        target = path.expanduser().resolve() / "eng_dna.db"
    else:
        target = resolve_db_path(require_exists=False)
    if target.exists():
        typer.echo(f"Database already exists at {target}")
        return
    init_db(target)
    typer.echo(f"Initialised database at {target}")


@app.command()
def tag(
    file: Path = typer.Argument(..., help="File to tag"),
    artefact_type: Optional[str] = typer.Option(None, "--type", help="Artefact type"),
    description: Optional[str] = typer.Option(None, "-d", "--description", help="Description"),
    tags: List[str] = typer.Option([], "--tag", help="Add tag (repeatable)"),
    projects: List[str] = typer.Option([], "--project", help="Assign to project"),
    force_overwrite: bool = typer.Option(False, "--force-overwrite", help="Overwrite hash instead of versioning"),
    mode: str = typer.Option(
        "snapshot",
        "--mode",
        help="Versioning mode: snapshot (new version on hash change) or wip (update in place; incompatible with --force-overwrite)",
    ),
) -> None:
    """
    Tag a file with EDNA metadata and optionally attach tags/projects.

    Delegates to ``operations.tag_file`` which encapsulates versioning rules and
    sidecar management.

    Parameters:
        file: Target file to tag.
        artefact_type: Optional type label.
        description: Optional description.
        tags: Repeated tag options.
        projects: Repeated project identifiers.
        force_overwrite: Overwrite stored hash instead of creating a version.
        mode: Versioning mode ('snapshot' or 'wip').

    Returns:
        None.

    Side Effects:
        May write sidecar, create/update DB records, and emit events.
    """
    mode_opt = mode.lower() if mode else "snapshot"
    if mode_opt not in {"snapshot", "wip"}:
        raise typer.BadParameter("Invalid --mode. Choose 'snapshot' or 'wip'.")
    if mode_opt == "wip" and force_overwrite:
        raise typer.BadParameter("--mode wip cannot be combined with --force-overwrite.")
    with _db() as conn:
        result = operations.tag_file(
            conn,
            file,
            artefact_type=artefact_type,
            description=description,
            tags=list(tags) or None,
            project_ids=list(projects) or None,
            force_overwrite=force_overwrite,
            mode=mode_opt,
        )
        _print_brief(result)


@app.command()
def show(
    target: str = typer.Argument(..., help="File path or DNA token"),
    force_overwrite: bool = typer.Option(False, "--force-overwrite", help="Overwrite hash on mismatch"),
) -> None:
    """
    Display metadata for an artefact referenced by path or DNA.

    Uses the resolver to repair missing sidecars/paths but never overwrites
    hashes in show mode.

    Parameters:
        target: File path, stored path, or DNA token.
        force_overwrite: Unsupported for show; validated for user feedback.

    Returns:
        None.

    Side Effects:
        May update sidecar/path metadata during resolution.
    """
    if force_overwrite:
        raise typer.BadParameter("--force-overwrite is not supported for 'show'; use 'edna tag' instead.")
    with _db() as conn:
        artefact = operations.show_target(conn, target, force_overwrite=force_overwrite)
        _print_artefact(conn, artefact)


@app.command()
def link(
    child: str = typer.Argument(..., help="Child file or DNA"),
    parents: List[str] = typer.Option([], "--from", help="Parent(s) to link from"),
    relation_type: str = typer.Option("derived_from", "--relation", help="Relation type"),
    reason: Optional[str] = typer.Option(None, "--reason", help="Reason for the link"),
) -> None:
    """
    Link a child artefact to one or more parents with a relation label.

    Parameters:
        child: Child file or DNA token.
        parents: Parent references to link from.
        relation_type: Relation label (e.g. derived_from).
        reason: Optional rationale to store alongside the edge.

    Returns:
        None.

    Side Effects:
        Writes lineage edges and events to the database.
    """
    with _db() as conn:
        child_art, _ = operations.resolve_target(conn, child)
        parent_arts = [operations.resolve_target(conn, parent)[0] for parent in parents]
        operations.link_artefacts(conn, child_art, parent_arts, relation_type, reason)
        typer.echo(
            f"Linked {child_art['dna_token']} to {[parent['dna_token'] for parent in parent_arts]}"
        )


@app.command()
def unlink(
    child: str = typer.Argument(..., help="Child file or DNA"),
    parents: List[str] = typer.Option([], "--from", help="Parent(s) to unlink from"),
    relation_type: Optional[str] = typer.Option("derived_from", "--relation", help="Relation type to remove"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview unlinking without DB changes"),
) -> None:
    """
    Remove lineage links between a child artefact and one or more parents.

    Parameters:
        child: Child file or DNA token.
        parents: Parent references to unlink from.
        relation_type: Optional relation filter (defaults to derived_from).
        dry_run: If True, only report what would be removed.

    Returns:
        None.

    Side Effects:
        Deletes lineage edges and records 'unlinked' events when not dry-running.
    """
    if not parents:
        raise typer.BadParameter("Provide at least one --from parent to unlink.")
    with _db() as conn:
        child_art, _ = operations.resolve_target(conn, child)
        parent_arts = [operations.resolve_target(conn, parent)[0] for parent in parents]
        removed = operations.unlink_artefacts(
            conn,
            child_art,
            parent_arts,
            relation_type=relation_type,
            dry_run=dry_run,
        )
        if not removed:
            typer.echo("No matching links to remove" if dry_run else "No matching links removed")
            return
        for parent, _, rel in removed:
            prefix = "Would unlink" if dry_run else "Unlinked"
            typer.echo(f"{prefix} {parent['dna_token']} -> {child_art['dna_token']} (relation={rel})")


@app.command()
def trace(target: str = typer.Argument(..., help="File or DNA")) -> None:
    """
    Print a simple ancestor trace for an artefact.

    Parameters:
        target: File path or DNA token to trace from.

    Returns:
        None.

    Side Effects:
        Reads lineage information; may trigger housekeeping when resolving files.
    """
    with _db() as conn:
        artefact, _ = operations.resolve_target(conn, target)
        for line in operations.trace_ancestors(conn, artefact):
            typer.echo(line)


@app.command()
def graph(
    target: str = typer.Argument(..., help="File path or DNA token"),
    fmt: str = typer.Option("mermaid", "--format", "-f", help="Output format: mermaid or dot"),
    scope: str = typer.Option("ancestors", "--scope", help="Scope: ancestors, descendants, or full"),
    direction: str = typer.Option(
        operations.MERMAID_DIRECTION_DEFAULT,
        "--direction",
        help="Graph direction: TB or LR (default LR)",
    ),
    view: bool = typer.Option(False, "--view", help="Open graph in a browser"),
) -> None:
    """
    Render a lineage graph rooted at a target artefact.

    Parameters:
        target: File path or DNA token.
        fmt: Output format ('mermaid' or 'dot').
        scope: Graph scope (ancestors/descendants/full).
        direction: Graph layout direction.
        view: Whether to open a rendered Mermaid graph in the browser.

    Returns:
        None.

    Side Effects:
        Reads lineage data; may repair sidecars when resolving the target file.
    """
    format_opt = fmt.lower()
    if format_opt not in {"mermaid", "dot"}:
        raise typer.BadParameter("Invalid --format. Choose 'mermaid' or 'dot'.")
    scope_opt = scope.lower()
    if scope_opt not in {"ancestors", "descendants", "full"}:
        raise typer.BadParameter("Invalid --scope. Choose 'ancestors', 'descendants', or 'full'.")
    direction_opt = direction.upper()
    if direction_opt not in {"TB", "LR"}:
        raise typer.BadParameter("Invalid --direction. Choose 'TB' or 'LR'.")
    if view and format_opt != "mermaid":
        raise typer.BadParameter("--view currently requires --format mermaid")

    with _db() as conn:
        artefact, _ = operations.resolve_target(conn, target)
        nodes, edges = operations.build_lineage_graph(conn, artefact, scope=scope_opt)
        target_label = Path(artefact["path"]).name if artefact.get("path") else artefact.get("dna_token", "unknown")
        if view:
            mermaid_code = operations.format_lineage_as_mermaid(
                nodes, edges, direction=direction_opt, target_id=artefact["id"]
            )
            html = _wrap_mermaid_html(mermaid_code, target_label)
            with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as fh:
                fh.write(html)
                temp_path = Path(fh.name)
            webbrowser.open(temp_path.as_uri())
            typer.echo(f"Opened lineage graph in browser: {temp_path}")
            return
        if format_opt == "mermaid":
            output = operations.format_lineage_as_mermaid(
                nodes, edges, direction=direction_opt, target_id=artefact["id"]
            )
        else:
            output = operations.format_lineage_as_dot(nodes, edges, direction=direction_opt)
        typer.echo(output)


@app.command()
def search(
    tags: List[str] = typer.Option([], "--tag", help="Filter by tag"),
    artefact_type: Optional[str] = typer.Option(None, "--type", help="Filter by type"),
    project_id: Optional[str] = typer.Option(None, "--project", help="Filter by project"),
) -> None:
    """
    Search artefacts by tags, type, and/or project membership.

    Parameters:
        tags: Repeatable tag filter.
        artefact_type: Optional type filter.
        project_id: Optional project filter.

    Returns:
        None.

    Side Effects:
        Database read only.
    """
    with _db() as conn:
        results = operations.search_artefacts(
            conn,
            tags=list(tags) or None,
            artefact_type=artefact_type,
            project_id=project_id,
        )
        if not results:
            typer.echo("No artefacts matched your query")
            return
        for artefact in results:
            typer.echo(f"{artefact['dna_token']} | {artefact['type'] or 'n/a'} | {artefact['path']}")


@app.command()
def rescan(root: Optional[Path] = typer.Argument(None, help="Root directory")) -> None:
    """
    Rescan a directory tree to repair sidecars and reconcile paths.

    Parameters:
        root: Optional root path (defaults to cwd).

    Returns:
        None.

    Side Effects:
        Walks the filesystem, hashes files, and may update DB metadata/events.
    """
    with _db() as conn:
        target = root.expanduser().resolve() if root else Path.cwd()
        failures = []
        tokens = operations.rescan_tree(conn, target, failures)
        for failure in failures:
            typer.echo(f"{failure['path']}: {failure['error']}", err=True)
        typer.echo(f"Updated {len(tokens)} artefacts while scanning {target}")
        if failures:
            raise typer.Exit(1)


@app.command()
def export(
    project_id: str = typer.Option(..., "--project", help="Project id to export"),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Output JSON file"),
) -> None:
    """
    Export a project's lineage closure as portable JSON.

    Parameters:
        project_id: Project identifier.
        output: Optional output file path.

    Returns:
        None.

    Side Effects:
        Reads database; writes JSON bundle to disk.
    """
    with _db() as conn:
        bundle = sync.export_project_lineage(conn, project_id)
    output_path = output or (Path.cwd() / f"edna_lineage_{project_id}.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as fh:
        json.dump(bundle, fh, indent=2)
        fh.write("\n")
    typer.echo(
        f"Exported lineage for project {project_id} to {output_path} "
        f"(artefacts: {len(bundle['artefacts'])}, edges: {len(bundle['edges'])}, events: {len(bundle['events'])})"
    )


@app.command(name="import")
def import_lineage(
    bundle_path: Path = typer.Argument(..., help="Path to lineage JSON bundle"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Do not modify database"),
) -> None:
    """
    Import a lineage bundle produced by ``edna export``.

    Parameters:
        bundle_path: Path to JSON bundle.
        dry_run: If True, validate without writing changes.

    Returns:
        None.

    Side Effects:
        Reads bundle from disk; may write to database unless dry-run.
    """
    try:
        data = json.loads(bundle_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:  # pragma: no cover - CLI entrypoint
        raise typer.BadParameter(f"Bundle not found at {bundle_path}") from exc
    except json.JSONDecodeError as exc:
        raise typer.BadParameter(f"Invalid lineage JSON: {exc}") from exc
    with _db() as conn:
        result = sync.import_lineage(conn, data, dry_run=dry_run)
    if dry_run:
        typer.echo("Dry run: no database changes applied.")
    typer.echo(f"Projects: {result['projects_new']} new, {result['projects_existing']} existing")
    typer.echo(f"Artefacts: {result['artefacts_new']} new, {result['artefacts_existing']} existing")
    typer.echo(f"Tags: {result['tags_inserted']} inserted, {result['tags_skipped']} skipped")
    typer.echo(f"Notes: {result['notes_inserted']} inserted, {result['notes_skipped']} skipped")
    typer.echo(f"Events: {result['events_inserted']} inserted, {result['events_skipped']} skipped")
    typer.echo(f"Edges: {result['edges_inserted']} inserted, {result['edges_skipped']} skipped")
    typer.echo(f"Artefact-project links: {result['links_inserted']} inserted, {result['links_skipped']} skipped")


@project_app.command("add")
def project_add(
    project_id: str = typer.Argument(..., help="Project id"),
    name: str = typer.Option(..., "--name", help="Project name"),
    description: Optional[str] = typer.Option(None, "--description", help="Description"),
) -> None:
    """
    Create a new project record.

    Parameters:
        project_id: Stable project identifier.
        name: Project name.
        description: Optional description.

    Returns:
        None.

    Side Effects:
        Inserts into the projects table.
    """
    with _db() as conn:
        project = artefacts.create_project(conn, project_id, name, description)
        typer.echo(f"Project {project['id']} created")


@project_app.command("list")
def project_list() -> None:
    """
    List all projects in the database.

    Returns:
        None.

    Side Effects:
        Database read only.
    """
    with _db() as conn:
        projects = artefacts.list_all_projects(conn)
        if not projects:
            typer.echo("No projects found")
            return
        for project in projects:
            typer.echo(f"{project['id']} | {project['name']}")


@project_app.command("show")
def project_show(project_id: str = typer.Argument(..., help="Project id")) -> None:
    """
    Display summary information for a project.

    Parameters:
        project_id: Project identifier.

    Returns:
        None.

    Side Effects:
        Reads project and artefact linkage information.
    """
    with _db() as conn:
        project = artefacts.get_project(conn, project_id)
        if not project:
            raise typer.BadParameter(f"Unknown project {project_id}")
        typer.echo(f"{project['id']}: {project['name']}")
        typer.echo(project.get("description") or "(no description)")
        files = artefacts.list_project_files(conn, project_id)
        typer.echo(f"Artefacts: {len(files)}")


@project_app.command("files")
def project_files(project_id: str = typer.Argument(..., help="Project id")) -> None:
    """
    List artefacts attached to a project.

    Parameters:
        project_id: Project identifier.

    Returns:
        None.

    Side Effects:
        Database read only.
    """
    with _db() as conn:
        files = artefacts.list_project_files(conn, project_id)
        if not files:
            typer.echo("No artefacts linked to this project")
            return
        for artefact in files:
            typer.echo(f"{artefact['dna_token']} | {artefact['path']}")


@project_app.command("delete")
def project_delete(
    project_id: str = typer.Argument(..., help="Project id"),
    purge_sidecars: bool = typer.Option(False, "--purge-sidecars", help="Delete sidecars for exclusive artefacts"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview deletions without changes"),
    force: bool = typer.Option(False, "--force", help="Required to perform deletion"),
) -> None:
    """
    Delete a project and detach its artefacts, optionally purging sidecars.

    Parameters:
        project_id: Identifier of the project to delete.
        purge_sidecars: Whether to delete .edna files for artefacts belonging only to this project.
        dry_run: If True, only report what would be deleted.
        force: Required to execute the deletion when not in dry-run mode.

    Returns:
        None.

    Side Effects:
        Deletes a project record and may remove sidecar files when permitted.
    """
    with _db() as conn:
        project = artefacts.get_project(conn, project_id)
        if not project:
            typer.echo(f"Unknown project {project_id}")
            raise typer.Exit(code=1)

        if dry_run:
            summary = operations.delete_project(conn, project_id, purge_sidecars=purge_sidecars, dry_run=True)
            typer.echo(f"Project: {project['id']} ({project['name']})")
            typer.echo(f"Artefacts linked: {summary['artefact_count']}")
            if purge_sidecars:
                typer.echo(f"Sidecars eligible for purge: {len(summary['sidecars_to_delete'])}")
                for sidecar in summary["sidecars_to_delete"]:
                    typer.echo(str(sidecar))
            raise typer.Exit(code=0)

        preview = operations.delete_project(conn, project_id, purge_sidecars=purge_sidecars, dry_run=True)
        if not force:
            typer.echo(f"This will delete project '{project_id}' and detach {preview['artefact_count']} artefacts.")
            if purge_sidecars:
                typer.echo(
                    f"It will also delete {len(preview['sidecars_to_delete'])} .edna sidecars for artefacts"
                    " belonging only to this project."
                )
            typer.echo("Re-run with --force to proceed.")
            raise typer.Exit(code=1)

        result = operations.delete_project(conn, project_id, purge_sidecars=purge_sidecars, dry_run=False)
        typer.echo(f"Deleted project {project['id']} ({project['name']})")
        typer.echo(f"Detached {result['artefact_count']} artefacts")
        if purge_sidecars:
            typer.echo(f"Deleted {len(result['deleted_sidecars'])} .edna sidecars")


def _print_artefact(conn, artefact: dict) -> None:
    """
    Render detailed artefact information for CLI output.

    Parameters:
        conn: Database connection for fetching tags/projects/events.
        artefact: Artefact row to display.

    Returns:
        None.

    Side Effects:
        Database reads for related data; writes to stdout.
    """
    typer.echo(f"DNA: {artefact['dna_token']}")
    typer.echo(f"Path: {artefact['path']}")
    typer.echo(f"Hash: {artefact['hash']}")
    typer.echo(f"Type: {artefact.get('type') or 'n/a'}")
    typer.echo(f"Description: {artefact.get('description') or 'n/a'}")
    tags = artefacts.list_tags(conn, artefact["id"])
    typer.echo(f"Tags: {', '.join(tags) if tags else 'n/a'}")
    projects = artefacts.list_projects(conn, artefact["id"])
    typer.echo("Projects: " + (", ".join([p["id"] for p in projects]) if projects else "n/a"))
    events = artefacts.list_events(conn, artefact["id"])
    for event in events[:5]:
        typer.echo(
            f"- {event['created_at']}: {event['event_type']}"
            + (f" ({event.get('description')})" if event.get("description") else "")
        )


def _print_brief(artefact: dict) -> None:
    """
    Render minimal artefact information for CLI output.

    Parameters:
        artefact: Artefact row to display.

    Returns:
        None.

    Side Effects:
        Writes to stdout.
    """
    typer.echo(f"DNA: {artefact['dna_token']}")
    typer.echo(f"Path: {artefact['path']}")
    typer.echo(f"Hash: {artefact['hash']}")


@contextmanager
def _db():
    """
    Context manager that resolves and opens the EDNA database.

    Applies schema migrations on open to guarantee tables exist before command
    logic executes.

    Yields:
        SQLite connection with schema ensured.

    Side Effects:
        May create database file and schema; closes connection on exit.
    """
    db_opt = _database_option.get()
    path = resolve_db_path(explicit_path=str(db_opt) if db_opt else None)
    conn = connect(path)
    ensure_schema(conn)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


if __name__ == "__main__":  # pragma: no cover
    app()
