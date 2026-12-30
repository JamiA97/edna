# Engineering records

SQLite holds artefacts, tags, events, notes, projects, memberships and edges. Adjacent .edna JSON files carry the current DNA, hash, type and path. Snapshot changes create child records. WIP changes retain the identifier. Historical content must be archived separately to recover the original bytes.

Migration 1 adds runs, run_files, metrics, memory, memory_links, requests, audit and schema_migrations. Sessions are recorded alongside authors. Parameters are stored as sorted JSON. A run captures input and output hashes. Successful completion records direct input-to-output edges. Failed or cancelled runs retain their recorded files without generating those edges.

Memory is append-oriented. Use supersedes with an earlier record ID to correct a statement and review to distinguish proposed, reviewed, accepted and rejected records. Evidence is supplied by the caller. Author labels are self-reported.

The lineage bundle retains its original format with optional provenance tables. Exports follow connected relationships, including shared artefacts, linked records and related projects. Review the bundle before sharing. Imports preserve local paths on existing DNA and insert missing records. New paths are recorded as exported. Moving a study to another machine may require path reconciliation. Requests and the local audit log stay local.

Writers use SQLite transactions and nested savepoints. EDNA publishes each sidecar by atomic replacement and restores previous bytes on handled rollback. SQLite and the filesystem have separate crash boundaries. After an abrupt interruption, inspect the database and verify files before reconciliation. Retain backups before migrating or purging.

Coordination in 1.3 stores local task, lease and worker snapshots in the existing audit log. Writers read current state and append the next snapshot in one immediate transaction. Expiry uses the local clock. Deleting a project records a reset so reusing its ID starts with an empty board. Retain the audit log with the database. Loading board state scans the local coordination history, so long-lived studies with frequent heartbeats can take longer to query.

Validation reports use the existing validation note kind. The evidence field contains a JSON snapshot identified by `edna.validation.v1`. Reports retain a SHA-256 digest of the rules, the evaluator version, resolved run IDs and the observed readings and hashes. The digest identifies the rules. It does not authenticate the author or certify the result.
