# Milestone 2 — Tasks, notes and versioned writes

## How to read the implementation

Start in `frontend/src/features/workspace/WorkspacePage.tsx` (list and filters). Follow the request through `workspaceApi.ts` (RTK Query endpoints), `src/api/baseQuery.ts` (authenticated local-only transport), then read the Python files below. For writes, start in `RecordEditor.tsx` and `useRecordEditor.ts`.

| Layer | Backend file | Responsibility |
|---|---|---|
| Router | app/api/routes/workspace.py | HTTP endpoints, auth, request schema |
| Schema | app/schemas/workspace.py | Pydantic input constraints and response contracts |
| Service | app/services/workspace.py | Business rules, idempotency, version checks and transactions |
| Repository | app/repositories/workspace.py | SQLAlchemy queries, filters, sorting, paging |
| Model | app/models/workspace.py | SQLite table mappings, constraints and indexes |
| Migration | migrations/versions/ | Reproducible schema transitions |

Request flow: React event → RTK Query endpoint → base query (Bearer token, timeout, local address, request key) → FastAPI dependency/router → service → repository → SQLite → JSON → RTK Query cache invalidation → UI. Middleware handles connectivity errors; the editor handles conflicts and validation without treating them as network failures.

## Data design

- `workspace_records`: task or note, title, body, project, lifecycle state, task attributes or note pin, timestamps and current version.
- `record_versions`: immutable note snapshots identified by (record_id, version). Restoring an old snapshot appends a new version rather than rewriting old history.
- `mutation_receipts`: UUID request key, hash of operation and payload, and the original successful response. Stored in the same transaction as the record and history.

For SQLite writes, the service starts a `BEGIN IMMEDIATE` transaction. It checks an existing request receipt before checking the expected version. A repeated request with the same key and payload returns its original result; reusing the key with different data returns a conflict. A new request with an outdated version returns HTTP 409 with the latest record. No changes are written in either error case. The write lock makes version checking, updating and receipt creation atomic even with concurrent requests.

This is optimistic concurrency control, not last-write-wins. A stale client must explicitly use the current version for its next save. Keep mine uses the local draft; Take theirs replaces it; Combine proposes both texts for manual review. Other fields remain editable before saving. Combination is not an automatic semantic merge.

## API

Every endpoint requires the M1 bearer token. Mutations additionally require a UUID in the `Idempotency-Key` header.

| Method | Path | Purpose |
|---|---|---|
| GET | /api/workspace/{kind} | Filtered, sorted page of tasks or notes |
| POST | /api/workspace/{kind} | Create record (201) |
| GET | /api/workspace/{kind}/{id} | Full record |
| PATCH | /api/workspace/{kind}/{id} | Edit with expected_version |
| POST | /api/workspace/{kind}/{id}/state | Change state with expected_version |
| GET | /api/workspace/notes/{id}/versions | Immutable version list |
| POST | /api/workspace/notes/{id}/versions/{version}/restore | Restore history with expected_version |

Kind is `tasks` or `notes`. List accepts `view`, `q`, `project`, `sort`, `page`, `page_size` (1–200), and `today` (client's local date). Exact allowed fields and enums are in the schema; A CDN-free local API explorer was added in M3 at /docs; v1 APIs retain the original M1/M2 routes as compatibility aliases. List results provide counts, total, projects and bounded previews; detail returns full content. Validation returns 422; missing records 404; stale versions and request-key mismatch 409.

## Why both pagination and virtualization?

The database searches and returns only the requested page. React then mounts only the rows near the visible viewport, including a small overscan. This reduces response size and DOM work independently. Search is debounced by 250 ms. Note edits autosave after 900 ms; newly created records save explicitly. RTK Query invalidates changed lists/details/history, and polling can discover external changes.

## Scope and trade-offs

Single-user local SQLite, not multi-user cloud synchronization. Task due dates are local wall-clock values (calendar/timezone work belongs to a later milestone). Draft storage is per browser tab via sessionStorage; it is not a permanent offline database and closing the tab or blocked storage may lose unsaved edits. Archive/trash are reversible states. The backend M2 alignment adds a manual preview/apply retention policy; automatic scheduling and broader storage management remain later milestones. The bounded line comparison falls back to a simpler comparison for large notes. No external services or LLM calls are added.

## Explain this in the evaluation

1. What is the difference between a Pydantic schema and a SQLAlchemy model?
2. Why put version checks in a transaction rather than compare only on the frontend?
3. Why is retrying a POST unsafe without the same request key?
4. Why does restoring note version 1 create version 3 or later?
5. Why keep server data in RTK Query but an unsaved draft in editor state?
6. How do server pagination and UI virtualization solve different performance problems?
7. Why use Alembic instead of deleting and recreating the database when a schema changes?

Use the manual testing guide to demonstrate your answers with actual data and the browser Network tab.

For the additional backend M1/M2 brief, see [backend M1/M2 alignment](backend-m1-m2.md).
