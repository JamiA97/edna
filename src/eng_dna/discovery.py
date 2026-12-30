"""Inspect a study and advertise interfaces without reading engineering files."""

from importlib.util import find_spec
import json
import os
from pathlib import Path

from . import __version__
from .schemas import CATALOG, PROFILES

FEATURES = [
    "artefact_identity",
    "lineage_tracking",
    "dependency_analysis",
    "execution_provenance",
    "engineering_memory",
    "engineering_validation",
    "dimensional_checks",
    "baseline_regressions",
    "task_board",
    "work_reservations",
    "swarm_coordination",
    "project_briefings",
    "failure_history",
    "precedent_search",
    "agent_discovery",
]


def describe(profile):
    """Return the local catalogue with only operations available to this profile."""
    return {
        "name": "EDNA",
        "version": __version__,
        "purpose": "Engineering provenance, run history and shared handovers",
        "interfaces": ["cli", "json", "python"] + (["mcp"] if find_spec("mcp") else []),
        "capabilities": FEATURES,
        "profile": profile,
        "operations": [
            name for name, spec in CATALOG.items() if spec[3] <= PROFILES.index(profile)
        ],
        "schema_command": "edna --json schema",
    }


def discover(root, path, profile, conn=None, migrated=False):
    """Return bounded counts and project identifiers, even before initialisation."""
    data = describe(profile)
    workspace = {
        "root": str(root),
        "database": str(path),
        "initialized": conn is not None,
        "migration_required": conn is not None and not migrated,
        "configured": (root / ".edna/workspace.json").is_file(),
    }
    data["workspace"] = workspace
    if conn is None:
        data["next"] = "edna agent init --dry-run"
    elif not migrated:
        data["next"] = "edna --json init"
    else:
        workspace.update(
            conn.execute("""
            SELECT (SELECT count(*) FROM artefacts) tracked_artefacts,
                   (SELECT count(*) FROM projects) project_count,
                   (SELECT count(*) FROM runs WHERE status='success') completed_runs,
                   (SELECT count(*) FROM runs WHERE status='running') running_runs,
                   (SELECT count(*) FROM memory WHERE kind='handover') handovers
        """).fetchone()
        )
        workspace["projects"] = conn.execute(
            "SELECT id,name FROM projects ORDER BY id LIMIT 20"
        ).fetchall()
        data["next"] = "edna --json project list"
    return data


def configured_database(root):
    """Resolve an installed workspace when no explicit database is selected."""
    if os.environ.get("EDNA_DB_PATH"):
        return None
    start = root or Path.cwd()
    for directory in [start] if root else [start, *start.parents]:
        manifest = directory / ".edna/workspace.json"
        if manifest.is_file():
            if manifest.is_symlink() or manifest.parent.is_symlink():
                raise PermissionError("Unsafe workspace manifest")
            settings = json.loads(manifest.read_text())
            if not isinstance(settings, dict) or not isinstance(
                settings.get("database"), str
            ):
                raise ValueError("Invalid EDNA workspace manifest")
            path = (directory / settings["database"]).resolve()
            if not path.is_relative_to(directory):
                raise PermissionError("Database outside workspace")
            return path
        if (directory / "eng_dna.db").exists():
            break
    return None
