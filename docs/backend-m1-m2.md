# Backend M1/M2: implementation and evaluator guide

The newly supplied backend brief has now been aligned with the existing React code. See the [parallel milestone map](parallel-milestones.md), [M1 plan](plans/backend-m1.md) and [M2 plan](plans/backend-m2.md).

## Backend M1

Settings precedence highest to lowest: explicit startup arguments → environment variables → local .env → local config.toml → saved SQLite runtime values (where supported) → defaults. Copy config.example.toml to config.toml for non-secret settings. A pre-existing .env with PORT or DATABASE_URL overrides TOML, so comment those lines out if you want TOML to control them. The existing UI labels startup overrides as environment; it does not distinguish individual startup sources. Keep credentials in .env or environment variables, not TOML. Data path, port, retention policy and worker limits require restart or a new CLI invocation. Runtime request timeout and logging level changes use the existing settings API. Daily briefing execution begins at M4.

```powershell
python -m app --port 8000 --database-url "sqlite:///./data/lumi.db"
```

For every ordinary API request the ASGI middleware supplies an X-Request-ID and logs metadata (no request content). The same ID is the observability run ID. The shared recorder writes one JSON line per event to `<database-parent>/observability/<run-id>/events.jsonl`, including UTC timestamp, run ID, event, duration, status, and nullable cost. Startup and retention invocations also record events. Costs are null before M5; the log records only fixed route templates, not actual URL/query/body or secrets. Temporary databases keep test logs separate. No external logging/tracing provider. The per-run folders may accumulate; M10 will build inspection and reporting on this foundation.

## Backend M2

Revision 0003 upgrades the older 0002 schema in place. Existing tasks, notes, settings, note history and receipts remain intact. Legacy tasks have only their current version as the migration baseline; history from before it was recorded cannot be reconstructed. Future task mutations have the same immutable version history as notes.

| Storage | Responsibility |
|---|---|
| workspace_records | Existing tasks and notes |
| record_versions | All task/note snapshots from the recorded baseline |
| mutation_receipts | Workspace retry receipt, content redacted on expiry |
| workspace_identity | Monotonic ID allocation; expired IDs aren't reused |
| domain_records | Typed calendar, conversation, message, workflow and memory payloads |
| domain_versions | Version snapshots for the five new domain types |
| workspace_search | FTS5 title/content index, updated by database triggers |

DomainRecord uses a common lifecycle/version container with Pydantic-discriminated schemas, so future feature types can reuse the same version and retention mechanics. DomainService and DomainRepository are usable directly from Python without an HTTP request. The calendar event input stores offset-aware timestamps, a timezone name, recurrence and exception metadata; expansion, overlap and DST rules are M3. A workflow definition is stored, not executed before M9. Memory stores a source and confidence; no automatic learning yet. These new domain records are a backend foundation only, not live Calendar/Chat/Workflow UI features.

Records use optimistic concurrency: callers submit the expected version; the transaction starts before reading the current version. A stale write raises a conflict with the current record; the caller can compare and reapply/merge. Restore appends a new version. Domain messages have an actual foreign key to their conversation; messages cannot move to another conversation. A trashed conversation hides its messages from list/search; restoring it brings back children unless they were individually trashed. Permanent conversation deletion cascades its messages and version snapshots. A project label is not a parent FK; removing it from a record does not delete unrelated records. Incognito conversations are rejected from persistent storage; transient chat arrives in later milestones.

### Search

`GET /api/search?q=orchid&limit=50&offset=0` uses the same bearer token. It searches full task and note content and persisted chat messages by quoted Unicode word tokens, ranks via FTS5 BM25, and returns kind, ID, excerpt and message conversation ID. Trash is excluded. The existing per-list substring search remains unchanged because UI search may match fragments. Search terms are parameterized and quoted; raw FTS operators are not accepted. Full-text search requires SQLite FTS5, available in the tested Python runtime.

### Retention

Default grace period: 30 days since the last transition into Trash. Active and archived records are never expired by this policy. Stop the service and back up the database, then from backend:

```powershell
python -m app.retention
# only if the preview is what you expect:
python -m app.retention --apply
```

Optional `--days N` overrides the configured grace period for that invocation. Preview returns counts without deleting data; Apply recalculates eligible rows in an immediate SQLite transaction. It deletes records and dependent history, and redacts workspace response receipts while keeping reserved request keys; repeating a purged request returns HTTP 410. The policy is manual at M2; scheduled jobs come in M4. This is logical relational deletion, **not** forensic wiping of SQLite free pages, backups or files; M8 is responsible for verified privacy deletion. Metadata logs and receipt fingerprints remain. Downgrade utilities are for development and testing only: taking 0003 back to 0002 drops new domain records and FTS; back up first. An older 0002 binary doesn't know 0003 tombstones. Never downgrade a production database without a backup and migration review.

### Isolated seed demonstration

The provided guide lists actual seed folder names, but the original JSON/CSV/document files were not supplied. Avoid fabricating their contents. Generate a separate fictional SQLite demo database:

```powershell
python -m app.demo_backend --output data/demo.db
python -m app --database-url "sqlite:///./data/demo.db"
```

The generator refuses to overwrite any existing file. It creates tasks, notes, events, conversations/messages, a workflow and a memory record. Use the frontend task/note screens and the authenticated search API to demonstrate the demo. The original seed corpus should be supplied as local files before its schema-specific import is implemented. Stop the demo backend and run `python -m app` normally to return to the original data. The existing `python -m app.seed_workspace` command remains available for large task/note performance tests.

### Testing

```powershell
python -m pytest -q
python -m ruff check app migrations tests
python -m ruff format --check app migrations tests
```

Run frontend `npm test`, `npm run lint`, and `npm run build` after backend changes. Tests cover M1/M2 regressions, precedence, metadata-only logs, all domain kinds, conflict handling, snapshots, FTS updates, privacy/parent rules, safe retention and migration downgrade/re-upgrade on disposable databases.

### Learning checkpoints

- Explain why settings use source precedence rather than hard-coded constants.
- Trace a request from middleware to repository and back, including request ID and the corresponding run file.
- Explain why full-text FTS5 search differs from SQL substring search.
- Explain why conversation deletion cascades while project labels do not.
- Explain why version checks and receipt updates must be transactional.
- Explain why retention must not reuse record IDs or store the deleted record in retry receipts.
