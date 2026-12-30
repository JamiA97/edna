"""Stable Python entry point. Each request owns its connection."""

import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from . import __version__, artefacts, coordination, db, memory, operations, sync, units, validation
from . import queries as q
from . import records as rec
from .discovery import configured_database, discover
from .schemas import CATALOG, PROFILES, RESPONSE, VERSION, Problem, schema, validate


def response(name, data=None, error=None, warnings=None):
    return {
        "schema_version": VERSION,
        "operation": name,
        "success": error is None,
        "data": data,
        "warnings": warnings or [],
        "errors": [error] if error else [],
    }


def failure(name, exc):
    code = "INVALID_ARGUMENT"
    if isinstance(exc, Problem):
        code = exc.code
    elif isinstance(exc, PermissionError):
        code = "PERMISSION_DENIED"
    elif isinstance(exc, FileNotFoundError):
        code = "FILE_NOT_FOUND"
    elif isinstance(exc, operations.IdentityConflict):
        code = "IDENTITY_CONFLICT"
    elif isinstance(exc, sqlite3.IntegrityError):
        code = "CONFLICT"
    elif isinstance(exc, sqlite3.Error):
        code = (
            "DATABASE_BUSY"
            if any(s in str(exc) for s in ("locked", "busy"))
            else "DATABASE_ERROR"
        )
    elif isinstance(exc, OSError):
        code = "IO_ERROR"
    return response(
        name,
        error={"code": code, "message": str(exc), "retryable": code == "DATABASE_BUSY"},
    )


def read_connection(path):
    conn = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, factory=db.Connection)
    conn.row_factory = db._dict_factory
    conn.execute("PRAGMA query_only=ON")
    conn.execute("BEGIN")
    return conn


class Client:
    """Workspace-scoped API. Paths are relative to workspace, defaulting to DB directory."""

    def __init__(
        self,
        database=None,
        *,
        workspace=None,
        profile="read-only",
        author="agent",
        session=None,
    ):
        if profile not in PROFILES:
            raise ValueError("Unknown access profile")
        self.database = database
        self.root = Path(workspace).resolve() if workspace else None
        self.profile = profile
        self.author = author
        self.session = session

    def allowed(self, name, args):
        level = CATALOG[name][3]
        if args.get("force_overwrite") or args.get("output"):
            level = 2
        if PROFILES.index(self.profile) < level:
            raise PermissionError(f"{name} requires {PROFILES[level]} access")

    def call(self, name, /, **args):
        """Return a JSON-compatible envelope for both successes and expected errors."""
        try:
            validate(name, args)
            self.allowed(name, args)
            json.dumps(args, allow_nan=False)
            result = self._execute(name, args)
            return json.loads(json.dumps(result, default=str, allow_nan=False))
        except (
            OSError,
            sqlite3.Error,
            ValueError,
            KeyError,
            TypeError,
            OverflowError,
        ) as exc:
            return failure(name, exc)

    def _execute(self, name, args):
        if name.startswith("units "):
            return response(name, units.query(name, args))
        if name == "capabilities":
            return response(
                name,
                {
                    "version": __version__,
                    "profile": self.profile,
                    "operations": {
                        k: {"description": v[0], "profile": PROFILES[v[3]]}
                        for k, v in CATALOG.items()
                    },
                },
            )
        if name == "schema":
            names = [args["operation"]] if "operation" in args else CATALOG
            return response(
                name, {"requests": {k: schema(k) for k in names}, "response": RESPONSE}
            )
        configured = None if self.database else configured_database(self.root)
        path = configured or db.resolve_db_path(
            self.database,
            require_exists=name not in ("init", "discover"),
            start=self.root,
        )
        if (
            name in ("init", "discover")
            and self.root
            and not self.database
            and not configured
        ):
            path = (self.root / db.DB_FILENAME).resolve()
        if name not in ("init", "discover") and not path.exists():
            raise FileNotFoundError(path)
        if name == "init" and args.get("path"):
            path = ((self.root or Path.cwd()) / args["path"] / db.DB_FILENAME).resolve()
        root = self.root or path.parent
        if self.root and not path.is_relative_to(root):
            raise PermissionError("Database outside workspace")
        if name == "discover" and not path.exists():
            return response(name, discover(root, path, self.profile))
        if name == "init":
            db.init_db(path)
            return response(name, {"database": path})
        write = bool(CATALOG[name][3])
        with closing(db.connect(path) if write else read_connection(path)) as conn:
            conn.root = root
            conn.preview = args.pop("dry_run", False)
            key = args.pop("request_id", None)
            migrated = bool(
                conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='schema_migrations'"
                ).fetchone()
            )
            if migrated:
                version = conn.execute(
                    "SELECT max(version) version FROM schema_migrations"
                ).fetchone()["version"]
                if version and version > 1:
                    raise Problem(
                        "SCHEMA_TOO_NEW", "Upgrade EDNA to open this database"
                    )
                migrated = version == 1
            if name == "discover":
                return response(
                    name, discover(root, path, self.profile, conn, migrated)
                )
            if name == "status":
                return response(
                    name,
                    {
                        "database": path,
                        "workspace": root,
                        "profile": self.profile,
                        "migration_required": not migrated,
                        "version": __version__,
                    },
                )
            if name == "doctor":
                return response(
                    name,
                    {
                        "integrity": conn.execute("PRAGMA quick_check").fetchall(),
                        "foreign_keys": conn.execute(
                            "PRAGMA foreign_key_check"
                        ).fetchall(),
                        "migration_required": not migrated,
                    },
                )
            if not migrated:
                raise Problem(
                    "MIGRATION_REQUIRED", "Run edna --json init with maintainer access"
                )
            if not write:
                return response(name, self._dispatch(conn, name, args))
            with conn:
                fingerprint = hashlib.sha256(
                    json.dumps(
                        [name, args, self.author, self.session, str(root)],
                        sort_keys=True,
                    ).encode()
                ).hexdigest()
                if key and not conn.preview:
                    old = conn.execute(
                        "SELECT * FROM requests WHERE key=?", (key,)
                    ).fetchone()
                    if old:
                        if old["fingerprint"] != fingerprint:
                            raise Problem(
                                "VERSION_CONFLICT",
                                "Request ID used for different arguments",
                            )
                        return json.loads(old["response"])
                data = self._dispatch(conn, name, args)
                result = response(
                    name,
                    data,
                    warnings=["Preview only. Changes rolled back."]
                    if conn.preview
                    else [],
                )
                if name == "rescan" and data["failures"]:
                    result["warnings"].append("Some files failed reconciliation")
                details = {
                    "request_id": key,
                    "id": data.get("id"),
                    "dna": data.get("dna"),
                    "failures": data.get("failures"),
                }
                if name == "batch":
                    details["refs"] = [
                        ref for item in data["items"]
                        if (ref := item.get("id") or item.get("dna"))
                    ]
                conn.execute(
                    "INSERT INTO audit(operation,author,session,details) VALUES(?,?,?,?)",
                    (name, self.author, self.session, json.dumps(details)),
                )
                encoded = json.dumps(result, default=str, allow_nan=False)
                if key:
                    conn.execute(
                        "INSERT INTO requests VALUES(?,?,?)",
                        (key, fingerprint, encoded),
                    )
                return result

    def _dispatch(self, conn, name, a):
        if name == "audit":
            return q.select(
                conn,
                "SELECT * FROM audit WHERE (? IS NULL OR author=?) AND (? IS NULL OR session=?) ORDER BY id DESC",
                [a.get("author_filter")] * 2 + [a.get("session_filter")] * 2,
                a,
            )
        if name == "batch":
            results = []
            for item in a["items"]:
                op = item.get("operation")
                fields = item.get("arguments", {})
                if (
                    op not in CATALOG
                    or CATALOG[op][3] != 1
                    or op == "batch"
                    or not isinstance(fields, dict)
                    or {"request_id", "dry_run"} & fields.keys()
                ):
                    raise ValueError(
                        "Expected contributor actions with operation and arguments"
                    )
                validate(op, fields)
                self.allowed(op, fields)
                results.append(self._dispatch(conn, op, fields))
            return {"items": results}
        pid = a.get("project")
        target = a.get("target")
        if name == "project add":
            return artefacts.create_project(conn, pid, a["name"], a.get("description"))
        if pid:
            project = rec.project(conn, pid)
        if coordination.handles(name):
            return coordination.dispatch(conn, name, a, self.author, self.session)
        if name == "project show":
            return project
        if name == "project list":
            return q.select(conn, "SELECT * FROM projects ORDER BY id", [], a)
        if name == "project delete":
            if not conn.preview and not a.get("force"):
                raise ValueError("Explicit force required")
            return operations.delete_project(
                conn, pid, a.get("purge_sidecars", False), conn.preview
            )
        if name == "export":
            bundle = sync.export_project_lineage(conn, pid)
            if "output" in a:
                path = q.local(conn, a["output"])
                if path.exists() or path.suffix != ".json":
                    raise ValueError("Choose a new .json output")
                with path.open("x", encoding="utf-8") as stream:
                    json.dump(bundle, stream, indent=2)
                return {"output": path}
            return bundle
        if name == "import":
            bundle = json.loads(q.local(conn, a["path"]).read_text())
            try:
                return sync.import_lineage(conn, bundle)
            except (AttributeError, IndexError) as exc:
                raise ValueError("Invalid bundle structure") from exc
        if name == "rescan":
            failures = []
            root = q.local(conn, a.get("root", "."))
            if not root.is_dir():
                raise FileNotFoundError(root)
            tokens = operations.rescan_tree(conn, root, failures)
            return {"updated": tokens, "failures": failures}
        if name == "tag":
            path = q.local(conn, target)
            if not path.is_file():
                raise FileNotFoundError(path)
            if path.suffix == ".edna" or path == Path(
                conn.execute("PRAGMA database_list").fetchone()["file"]
            ):
                raise ValueError("Choose an engineering artefact")
            for key in a.get("projects", []):
                rec.project(conn, key)
            if (
                a.get("expected_hash")
                and q.compute_file_hash(path) != a["expected_hash"]
            ):
                raise Problem("VERSION_CONFLICT", "File changed since inspection")
            if a.get("expected_dna"):
                current = artefacts.lookup_by_path(conn, str(path))
                if not current or current["dna_token"] != a["expected_dna"]:
                    raise Problem(
                        "VERSION_CONFLICT", "Identity changed since inspection"
                    )
            row = operations.tag_file(
                conn,
                path,
                artefact_type=a.get("type"),
                description=a.get("description"),
                tags=a.get("tag"),
                project_ids=a.get("projects"),
                mode=a.get("mode", "snapshot"),
                force_overwrite=a.get("force_overwrite", False),
            )
            if q.compute_file_hash(path) != row["hash"]:
                raise Problem("VERSION_CONFLICT", "File changed while tagging")
            return q.summary(conn, row)
        if name in ("brief", "failures", "precedent"):
            return memory.query(conn, name, a)
        if name == "validate" or name.startswith("validation "):
            return validation.dispatch(conn, name, a, self.author, self.session)
        if name == "note add":
            return rec.add_note(conn, a, self.author, self.session)
        if name in ("note list", "decisions", "issues", "handover"):
            if name != "note list":
                a["kind"] = name.rstrip("s")
            return rec.notes(conn, a)
        if name == "run list":
            return rec.list_runs(conn, a)
        if name == "run show":
            return rec.run_detail(conn, a["run"])
        if name == "run find":
            return rec.find(conn, a)
        if name == "run compare":
            return rec.compare(
                rec.run_detail(conn, a["left"]), rec.run_detail(conn, a["right"])
            )
        if name == "run start" and "lease" in a:
            return coordination.start_run(conn, a, self.author, self.session)
        if name.startswith("run "):
            return rec.record_run(conn, name, a, self.author, self.session)
        if name == "diff":

            def snapshot(key):
                row = q.resolve(conn, a[key])
                return {
                    **q.inspect(conn, row),
                    "parents": q.graph(conn, row, {"depth": 1})["edges"],
                }

            return rec.compare(snapshot("left"), snapshot("right"))
        if name in ("search", "project files"):
            return q.search(conn, a)
        if name in ("context", "verify") and bool(target) == bool(pid):
            raise ValueError("Supply exactly one target or project")
        row = q.resolve(conn, target) if target else None
        if name == "verify" and pid:
            return q.search(conn, a, True)
        if name in ("inspect", "show", "verify"):
            return q.inspect(conn, row)
        if name == "history":
            return q.history(conn, row, a)
        if name in ("link", "unlink"):
            if a.get("expected_dna", row["dna_token"]) != row["dna_token"]:
                raise Problem("VERSION_CONFLICT", "Child identity changed")
            parents = [q.resolve(conn, t) for t in a["parents"]]
            relation = a.get("relation", "derived_from")
            if name == "link":
                if row["id"] in [r["id"] for r in parents]:
                    raise ValueError("Self link")
                operations.link_artefacts(conn, row, parents, relation, a.get("reason"))
                return {
                    "dna": row["dna_token"],
                    "parents": [r["dna_token"] for r in parents],
                }
            removed = operations.unlink_artefacts(
                conn, row, parents, relation, conn.preview
            )
            return {"removed": len(removed)}
        if name == "context":
            detail = a.get("detail", "standard")
            a.setdefault("limit", {"brief": 5, "standard": 15, "full": 50}[detail])
            data = (
                {"artefact": q.inspect(conn, row)}
                if row
                else {
                    "project": project,
                    "artefacts": q.search(conn, a, detail != "brief"),
                }
            )
            if row:
                data["lineage"] = q.graph(
                    conn,
                    row,
                    {"scope": "full", "depth": 1 if detail == "brief" else 2, **a},
                )
                if detail != "brief":
                    data["history"] = q.history(conn, row, a)
            data["memory"] = rec.notes(conn, a)
            data["runs"] = rec.list_runs(conn, a)
            if detail == "full":
                data["runs"]["items"] = [
                    rec.run_detail(conn, r["id"]) for r in data["runs"]["items"]
                ]
            return data
        scopes = {
            "dependants": "descendants",
            "impact": "descendants",
            "dependencies": "ancestors",
            "trace": "ancestors",
        }
        if name in scopes:
            a["scope"] = scopes[name]
        if name in ("dependencies", "dependants"):
            a.setdefault("depth", 1)
        return {"root": q.summary(conn, row), **q.graph(conn, row, a, name == "impact")}
