# M4 manual verification and evaluator walkthrough

First stop backend, back up the SQLite database. Use the M4 branch only once published or the local development workspace. Install pinned deps again, including websockets; npm ci installs the incremental hash dependency. Bootstrap preserves the existing local token. Automatic migration upgrades from 0004 to 0005.

## Start on Windows

From project root:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app.bootstrap
.\.venv\Scripts\python.exe -m app
```

Second terminal from root:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173, enter http://127.0.0.1:8000 and the local API_TOKEN from backend/.env. Do not share the token. The local provider works without an LLM key.

## Demonstrate chat (M4, not M5)

| Action | Expected result |
|---|---|
| Create a real task and note in M2 | SQLite persists them |
| Chat -> New chat -> send "Give me a local workspace briefing" | User message appears; local actual counts/task titles arrive in batches; Send changes to Stop |
| Stop after some text | Partial text retained, status Stopped; no more output |
| Continue | Text grows from the saved prefix, no duplicated text |
| Stop a second reply and Retry | Same job restarts output rather than creating a duplicate user message |
| Close chat/tab and reconnect | Existing conversation remains; job continued in backend |
| Temporarily stop backend mid-reply, restart | Persisted partial output and retry timing, no false Finished status |
| Paste Unicode and literal markup | Text displays safely and very long messages collapse |

## Queue

- Jobs -> Pause new jobs, create Low and High priority briefing jobs, resume queue. High ready job claims first; running <= Settings active max. Pause does not interrupt current work. Open Details to see actual local output.
- Cancel a running or queued job; the saved status no longer changes due to a stale worker.
- Retry actions and the 10/20/40/80 backoff/dead state are tested with a synthetic transient failure (no production fault-injection endpoint). For evaluator run test_retry_backoff_dead_list_and_recovery or test_worker_transient_failure_and_retry.
- Start another server process with the same database but a different port: expected startup error that another Lumi backend owns the database. Stop the first and retry.

## Scheduling

- Jobs -> Reminders -> New reminder; set a few minutes in the future, timezone Asia/Kolkata, once. See it in schedule list and Jobs after due time. Read queued reminder output.
- Make weekly/late, daily/merge and monthly/drop examples. Turn off an enabled schedule: no new future runs. Turn on again to apply catch-up policy. Morning briefings missed after noon are skipped.
- Create a daily briefing using the setting default 07:30 or your preferred time. Verify output in Jobs, not an external notification. The laptop must be on with backend running for timely execution.
- Unit test verifies three policies with an injected clock, and 23-hour DST transition.

## Uploads

Use a synthetic .txt file (for example, save several copies of dummy notes in a large file), not confidential information.

- Jobs -> Uploads -> Add file or drop. Backend records name, size and hash; progress updates as chunks are accepted.
- Pause during a transfer, then Resume and reselect the *same* file. New offsets continue; change the file and attempt resume: identity check fails.
- Restart backend and reselect file. Durable byte offset remains. Finish automatically creates validation job; after it completes upload becomes Ready. A 240 MiB declaration is supported, full-size transfer performance still needs target-machine testing.
- Try setup.exe or a PDF with no PDF signature. Extension is refused, or validation job moves to dead and upload to Blocked. No file is executed.
- Cancel unfinished upload or Remove a Ready item: staged chunk rows removed; original file unchanged. This is local logical deletion only; do not treat Ready as malware-free.
- Inspect /docs for authentic requests, retry same UUID+payload to demonstrate idempotency, attempt wrong byte offset, mismatched SHA, or unauthorized requests. Verify no token or file data in metadata logs.

## Automated checks

```powershell
cd backend
python -m pytest -q
python -m ruff check app migrations tests
python -m ruff format --check app migrations tests
```

```powershell
cd frontend
npm test
npm run lint
npm run build
```

Pre-publication verification: 59 backend tests and 41 frontend tests passed, plus Ruff, ESLint, TypeScript build and real loopback HTTP/WebSocket smoke (8 reply snapshots and 548,136 staged upload bytes). Tests include M1–M3 regressions, repeated calendar split, actual worker priorities/limited concurrency/retry/persistence, authenticated WebSocket stop/reconnect, durable chat, scheduler catch-up, upload resume/checksum/type/unsafe ZIP, process lock, and frontend API/behavior checks. Real loopback Uvicorn WebSocket smoke validates actual cumulative snapshots and assistant persistence. Full visual browser QA was blocked by unavailable Chromium and rejected browser download; run both desktop and narrow-screen widths, light/dark, keyboard focus and offline UI on target Windows. Native Windows handle/race checks and exact Python 3.12.10 remain pending. No supplied seed corpus is committed.

## Explain to the evaluator

1. Why a background job survives HTTP disconnect and application restart.
2. Why claim and state changes use BEGIN IMMEDIATE and a claim token.
3. Exponential retry vs terminal safety failure; why Stop is not merely closing the WebSocket.
4. WebSocket push vs HTTP polling; why cumulative snapshots avoid replay duplication.
5. Offset and SHA-256 verification, local staging vs M6 indexing, and what format validation does not prove.
6. Wall-clock schedule recurrence, DST and late/merge/drop, plus the OS process lock.
7. Why no LLM key/model cost is required in M4: the local provider reads actual workspace records; M5 will replace the provider boundary.
