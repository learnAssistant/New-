# Lumi — Local Desktop Assistant

A local-only personal assistant with a Python FastAPI backend, SQLite persistence, and a React 19.3.1 / strict TypeScript interface.

## M1: app foundation and connection

- Connect with local backend address and API token (memory-only, not stored in Redux or browser storage).
- Central RTK Query API with loopback-origin validation, bearer authentication, timeout, cancellation, and friendly errors.
- Responsive design-token-based shell, grouped navigation, status menu, five-second health polling, and three problem banners.
- Runtime settings with server validation, SQLite persistence, source, restart status, and read-only environment overrides.
- Optional light/dark/system appearance, local Inter fonts, keyboard navigation.
- Automated tests without a live LLM or external network.

## M2: tasks, notes and history

- Create, edit, complete, archive, trash and restore tasks; capture, pin, edit, archive, trash and restore notes.
- Database-driven search, project/status filters, sorting and bounded pagination; windowed rows in React.
- Note autosave, immutable version snapshots, comparison, and restoring old versions as new versions.
- Optimistic concurrency checks with Keep mine, Take theirs and manual Combine choices.
- Duplicate-safe writes with request keys; unsaved drafts and outstanding requests retained within the current browser tab.
- Alembic migrations upgrade existing M1 SQLite databases without replacing settings.

Connection, settings, tasks, notes, calendar, files, local chat and jobs are functional; this branch adds M5–M10 integrated capabilities. See [completion guide and remaining gaps](docs/completion-guide.md).

## M3: calendar, files and versioned API

- Custom month/week/day views, configurable viewer timezone and week start.
- Offset-aware calendar backend, recurring events, scoped edits, skip/restore exceptions, clashes, date phrase preview and explicit DST handling.
- Explicit allowed local folders, read-only browser and safe bounded text previews; revoke permission without deleting files.
- Versioned local API under /api/v1; older M1/M2 URLs keep working. Local interactive explorer at http://127.0.0.1:8000/docs.
- Rate/body limits, idempotent writes, durable task/event change feed, request observability.

## M4: streaming chat, background jobs, schedules and uploads

- Persistent, prioritized job queue with pause, cancel, retry, dead list, startup recovery and bounded concurrency.
- Real local workspace briefings and Unicode-safe chat history; authenticated WebSocket sends persisted cumulative snapshots, so Stop, Continue and reconnect do not duplicate text. Local briefing does not call an LLM; model assistants use the explicit M5 provider selection.
- Reminder and daily briefing schedules with IANA zones, recurrence and visible late/merge/drop policies.
- Resumable document staging up to 250 MiB with 512 KiB checksummed chunks, incremental file hashing, pause/resume/reselect/cancel and validation jobs. Staging is separate from local folder indexing. No execution or external storage.
- M3 repeated series split regression fixed; Windows direct preview verifies hard-link count at its opened handle. Windows-native filesystem QA remains necessary.
- Alembic revision 0005 adds queue, schedule and staged upload tables. Run exactly one backend per persistent database; an OS-level lock prevents competing workers.

## Backend/agent assignment alignment

Backend M1/M2 now also include config-file/CLI precedence, local run observability, persistent calendar/chat/workflow/memory data foundations, full-text search, task history, and a dry-run-first retention policy. See the [backend M1/M2 guide](docs/backend-m1-m2.md) and the [integrated M1–M10 milestone map](docs/parallel-milestones.md). Calendar recurrence and read-only file services are implemented in M3; persistent jobs, local streaming, scheduling and staged uploads are implemented in M4. Model gateway and assistant runs are available in the integrated completion branch; the completion guide distinguishes implementation from remaining assignment gaps.

## M5–M10 integrated capabilities

- Configurable OpenAI/Gemini model catalog, retry/fallback gateway, assistant chat and exact usage ledger.
- Permission-checked, incremental local text indexing and evidence retrieval, retrieval evaluation.
- Queued meeting summaries, sandboxed presentations, email drafts, replay comparison and sourced memory.
- Task/calendar proposals, rules, dry-run, audit verification and primary database data controls.
- Versioned bounded workflow builder, simulation, approval gates and routing corrections.
- Production frontend served by FastAPI, one-command setup scripts and CI.

Read [completion guide](docs/completion-guide.md) for an evaluator walkthrough and specific remaining gaps against the full brief. Live LLM credentials are required only for model calls; tests are offline.

## One-command production launch

Run `./start-lumi.sh` (Linux/macOS) or `powershell -ExecutionPolicy Bypass -File .\start-lumi.ps1` (Windows) from the project root. Open **http://127.0.0.1:8000** and connect using the private token from backend/.env.

## Prerequisites

- Python **3.12.10** (project target; use a Python 3.12 patch on the development environment).
- Node.js **22.12+** (Node 22 LTS recommended), npm and Git.
- No separate SQLite installation: Python includes SQLite.
- Network needed for first dependency install, not runtime or tests.

## Windows: start on any computer

Open PowerShell:

```powershell
git clone https://github.com/learnAssistant/New-.git lumi
cd lumi
git switch main
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app.bootstrap
.\.venv\Scripts\python.exe -m app
```

The backend starts at **http://127.0.0.1:8000**. Bootstrap generates `backend/.env` if needed. Open that file privately and copy the API_TOKEN value (without surrounding quotes). Never share the token or commit the file.

Open a second PowerShell terminal from the Lumi root:

```powershell
cd frontend
npm ci
npm run dev
```

Open **http://localhost:5173** (do not change localhost to 127.0.0.1 for the frontend unless you also change FRONTEND_ORIGIN). Enter backend address `http://127.0.0.1:8000`, paste the token, and Connect. Settings opens. The LLM key warning is expected until LLM_API_KEY is configured; no external model requests are made in M1–M4. The M4 local chat works without a key.

If the backend port is busy, stop the other process or edit PORT in backend/.env, restart the backend, and enter the new port in Connect. If you have a different frontend origin, configure FRONTEND_ORIGIN in backend/.env and restart. Browser access is local only.

### Linux or macOS

```bash
git clone https://github.com/learnAssistant/New-.git lumi
cd lumi
git switch main
cd backend
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m app.bootstrap
.venv/bin/python -m app
```

In another terminal, from the root: `cd frontend && npm ci && npm run dev`.

### Updating an existing clone

Ensure working tree is clean or commit/stash your own changes first:

```powershell
git fetch origin
git switch main
git pull --ff-only origin main
```

Never copy `.venv` or `node_modules` between computers. Install from lock files. Never commit .env or SQLite data. A fresh database is created on startup if none exists. Before updating an existing installation, stop the backend and back up its SQLite database (default path: `backend/data/lumi.db`). On the next start Alembic upgrades the schema automatically. Stop the backend before transferring a SQLite database; do not copy a live database file by itself.

### Optional demo data

From the backend directory with the server stopped:

```powershell
.\.venv\Scripts\python.exe -m app.seed_workspace --tasks 1000 --notes 100
```

This adds clearly labelled synthetic records for demonstrating pagination and virtualization. Repeating the same command does not duplicate the records; it does not overwrite edits. A normal startup does not seed sample records.

## Test and build

From backend:
```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check app migrations tests
.\.venv\Scripts\python.exe -m ruff format --check app migrations tests
```

From frontend:
```powershell
npm test
npm run lint
npm run build
npm run preview
```

Preview uses the same approved local frontend origin. Stop the dev server first.

## Documentation

- [M4 architecture and API](docs/m4-architecture.md)
- [M4 manual testing and evaluator walkthrough](docs/m4-testing.md)
- [M3 architecture and v1 API](docs/m3-architecture.md)
- [M3 testing and evaluator walkthrough](docs/m3-testing.md)

- [Architecture and request lifecycle](docs/architecture.md)
- [M1 manual testing and evaluator walkthrough](docs/m1-testing.md)
- [API contract (M1)](docs/api-contract.md)
- [M2 architecture, API and learning guide](docs/m2-architecture.md)
- [M2 manual testing and evaluator walkthrough](docs/m2-testing.md)

M2 uses an Alembic migration chain; existing unversioned M1 installations are stamped at revision 0001 before applying revision 0002 and subsequent revisions (current head 0006). Background jobs, offline briefing and opt-in model calls are implemented. The configured timeout governs ordinary browser API calls; connection tests use an independent eight-second ceiling. A timeout/cancel stops waiting for an ordinary HTTP response, not an already committed server operation. The M4 Stop/Cancel controls explicitly update job state. Reinstall requirements and run npm ci after switching to M4.
