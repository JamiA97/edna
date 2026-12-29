"""Nested units of work and recoverable sidecar updates."""

import os
import sqlite3
from functools import wraps
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import sidecar


def replace(path: Path, content: bytes) -> None:
    """Publish an intact file in one filesystem operation."""
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


class Connection(sqlite3.Connection):
    """Keep nested helper commits inside the caller's transaction."""

    preview = False
    root = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.frames = []
        self.undo = []

    def __enter__(self):
        depth = len(self.frames)
        if depth:
            self.execute(f"SAVEPOINT unit_{depth}")
        elif not self.in_transaction:
            self.execute("BEGIN IMMEDIATE")
        self.frames.append(len(self.undo))
        return self

    def __exit__(self, kind, value, tb):
        index = self.frames.pop()
        depth = len(self.frames)
        try:
            if kind or (not depth and self.preview):
                if depth:
                    self.execute(f"ROLLBACK TO unit_{depth}")
                else:
                    self.rollback()
                self.restore(index)
            if depth:
                self.execute(f"RELEASE unit_{depth}")
            elif not kind and not self.preview:
                self.commit()
                self.undo.clear()
        except BaseException:
            if not depth:
                self.rollback()
            self.restore(index)
            raise
        return False

    def restore(self, index):
        while len(self.undo) > index:
            path, old = self.undo.pop()
            if old is None:
                path.unlink(missing_ok=True)
            else:
                replace(path, old)

    def remember(self, path):
        if path.is_symlink() or (
            self.root and not path.resolve().is_relative_to(self.root)
        ):
            raise PermissionError(f"Unsafe sidecar path: {path}")
        if self.frames and not self.preview:
            self.undo.append((path, path.read_bytes() if path.exists() else None))


def atomic(function):
    """Give direct callers the same transaction boundaries as API callers."""

    @wraps(function)
    def wrapped(conn, *args, **kwargs):
        with conn:
            return function(conn, *args, **kwargs)

    return wrapped


def save_identity(conn, file_path, *args):
    conn.remember(sidecar.get_sidecar_path(file_path))
    if not conn.preview:
        sidecar.write_identity(file_path, *args)


MIGRATION = [
    "CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, applied TEXT DEFAULT CURRENT_TIMESTAMP)",
    """CREATE TABLE IF NOT EXISTS runs(
    id TEXT PRIMARY KEY, project TEXT REFERENCES projects(id) ON DELETE SET NULL,
    tool TEXT NOT NULL, version TEXT, parameters TEXT NOT NULL, command TEXT, cwd TEXT,
    author TEXT, session TEXT, status TEXT, started TEXT DEFAULT CURRENT_TIMESTAMP, finished TEXT,
    validation TEXT)""",
    """CREATE TABLE IF NOT EXISTS run_files(
    run TEXT REFERENCES runs(id) ON DELETE CASCADE, role TEXT, dna TEXT REFERENCES artefacts(dna_token),
    hash TEXT NOT NULL, PRIMARY KEY(run,role,dna))""",
    """CREATE TABLE IF NOT EXISTS metrics(run TEXT REFERENCES runs(id) ON DELETE CASCADE,
    name TEXT, value REAL, unit TEXT, PRIMARY KEY(run,name))""",
    """CREATE TABLE IF NOT EXISTS memory(
    id TEXT PRIMARY KEY, kind TEXT, text TEXT, project TEXT REFERENCES projects(id) ON DELETE SET NULL,
    run TEXT REFERENCES runs(id), evidence TEXT, review TEXT, supersedes TEXT REFERENCES memory(id),
    author TEXT, session TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS memory_links(
    memory TEXT REFERENCES memory(id) ON DELETE CASCADE,dna TEXT REFERENCES artefacts(dna_token),
    PRIMARY KEY(memory,dna))""",
    """CREATE TABLE IF NOT EXISTS requests(
    key TEXT PRIMARY KEY, fingerprint TEXT, response TEXT)""",
    """CREATE TABLE IF NOT EXISTS audit(
    id INTEGER PRIMARY KEY, operation TEXT, author TEXT, session TEXT, details TEXT,
    created TEXT DEFAULT CURRENT_TIMESTAMP)""",
    "CREATE INDEX IF NOT EXISTS artefact_paths ON artefacts(path)",
    "CREATE INDEX IF NOT EXISTS file_runs ON run_files(dna)",
    "CREATE INDEX IF NOT EXISTS memory_dna ON memory_links(dna)",
    "INSERT OR IGNORE INTO schema_migrations(version) VALUES (1)",
]
