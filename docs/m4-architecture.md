# M4 — Live local chat, durable jobs, schedules and staged uploads

## Goal and scope

Implement both sides of design pages 32–35 and backend M4. The M3 feature branch is the base, since main is still M2. The M4 branch also includes both M3 review fixes. No LLM gateway or billed model usage is claimed: M5 is the model integration milestone. The local provider queries active task/note counts, active calendar event-record count and up to five actual open tasks. It labels its capabilities, even when asked an arbitrary question. Replies use persisted local text in paced batches; they are not model-generated answers.

## Request and worker lifecycle

```text
React + RTK Query -> HTTP middleware -> v1 router -> Pydantic -> service
                                                              |
                                                       BEGIN IMMEDIATE
                                                              |
                                                SQLite job + receipt + chat
                                                              |
                                claim once (priority, readiness, active capacity)
                                                              |
                                                     bounded thread pool
                                              checkpoint / retry / terminal state
                                                              |
             React WebSocket <- authenticated cumulative snapshots <- SQLite
             (poll fallback)
```

- Routers are in `app/api/routes/jobs.py` and `stream.py`; request and response definitions in `app/schemas/jobs.py`. Zod independently checks API replies in `frontend/src/features/jobs/jobsApi.ts`.
- A local worker owns one persistent SQLite file. OS file lock acquired before migration/startup and released on close prevents two Lumi backends from claiming/recovering the same queue. The marker file can remain; the OS lock, not its mere presence, determines ownership. In-memory DB is not supported by the running M4 app.
- Worker starts after migration and active settings are read. Active max_parallel_jobs is 4 by default, 1–16 configurable at restart. One upload validator at a time limits disk/IO. Batch-ready high-priority jobs precede normal/low; FIFO by readiness then ID. Already running lower-priority jobs are not preempted. No starvation guarantee for a continuous high-priority workload.
- State transitions are serialized with SQLite BEGIN IMMEDIATE, including claim count and queue pause. A per-claim UUID guards progress updates so old workers cannot overwrite a cancelled/retried run. Running jobs finish when the queue is paused; future claims wait. Cancellation invalidates the claim immediately and is cooperative at each checkpoint. Shutdown stops and recovers interrupted claims.
- Retry delays 10s, 20s, 40s, 80s (bounded at 300s); at most 5 attempts by default/configurable downward when creating briefing work. Last failure becomes dead. Manual Retry starts a fresh attempt budget; chat Continue preserves the prefix. Permanent safety validation failures do not retry.
- Job state/progress/error/output/checkpoint survive restart; claim recovery counts an interrupted attempt and schedules retry or dead. No remote workers or distributed scheduler. An exceptional failure persisting a job state may require restart/recovery.
- Metadata-only observability records claim run ID, status and duration (no prompt, token, file contents or arbitrary paths). Existing HTTP middleware remains active, API responses use bounded ranges and idempotency-key UUIDs. All writes return small durable receipts; compare payload fingerprints on replay.

## New SQLite tables (Alembic 0005)

| Table | Purpose |
|---|---|
| jobs | Work type, priority, state, readiness, attempts, progress, claim token, output, relations |
| queue_control | Singleton pause flag |
| job_schedules | Local first/next run, IANA zone, repeat and catch-up policy |
| uploads | File label, declared size and SHA-256, saved offset, stage and reason |
| upload_chunks | Upload ID + byte offset composite key, bounded bytes and SHA-256 |

Chat reuses M2 domain_records (conversations/messages) and domain_versions, with foreign keys from jobs. Creating a conversation/user message/job and receipt is atomic. Finishing a chat job writes exactly one assistant message in the same terminal transaction. Retention of expired conversations cascades associated jobs and redacts their receipt responses.

### Job states

```text
queued -> running -> succeeded
             | -> retry_wait -> running (attempts remain)
             | -> dead (exhausted/permanent)
             | -> cancelled (explicit stop)
dead/cancelled/retry_wait -> queued (permitted manual retry/continue)
```

## WebSocket protocol

URL: `ws://127.0.0.1:8000/api/v1/stream`. The browser sends one JSON authentication/subscription frame within 5 seconds:

```json
{"token":"<local token from backend/.env>","job_id":42}
```

The endpoint checks exact configured frontend Origin, constant-time bearer comparison, bounded authentication frame and at most 16 concurrent sockets. No token in URL or Redux. Server sends full JobView snapshots only when they change (roughly 150ms checks); ends when job is terminal. A new connection receives the latest persisted snapshot, not duplicated deltas. WebSocket disconnect does not cancel a job. HTTP polling at 1.5 seconds supports recovery; UI compares timestamps and replaces cumulative output. Stop explicitly POSTs a cancellation; Continue preserves the durable target/prefix, Retry starts output from zero. There is no LLM cost or token estimate in M4. Messages are rendered as text, bounded at 50,000 input characters and collapsed after 2,200 display characters; conversations paginate, newest 200 messages shown. Loading older conversation messages is a future enhancement.

## Schedules

First run must be offset-aware, zone must be IANA. Repeat once/daily/weekly/monthly; use local wall time across DST, clamp month day to the month's last valid date (retain the first-run anchor day). A spring-forward gap rolls forward by the gap. Explicitly choose late (enqueue missed work in bounded batches), merge (one newest due occurrence), or drop (skip if more than 60 seconds late). A morning daily briefing missed after local noon is dropped. The settings daily_briefing_time is a default for the new briefing form, not a change to already saved schedules. A disabled schedule keeps its next timestamp; enabling again applies the missed-run policy. Last run in schedule display means last queued scheduled instant; Jobs shows actual completion/output. This is a local reminder/briefing queue, not OS push notifications or email. The backend must be running for on-time execution; catching up occurs on startup.

## Resumable uploads

- Allow a plain filename and allowlisted extension: UTF-8 .txt/.md/.csv/.json/.log, PDF, DOCX/XLSX/PPTX or ZIP. Refuse executable/unsupported extensions. User explicitly selects or drops a file; the backend never reads arbitrary source paths.
- Limit 250 MiB/file, 512 MiB reserved staged bytes, 200 active staged files. Default 512 KiB chunk (all chunks except final must have full length). JSON base64 chunk + checksum requires API_MAX_BODY_BYTES >= 700000 (default 1 MiB). Rate limiting may require waiting before resuming. Incremental SHA-256 using pinned @noble/hashes in browser; small slices avoid large memory allocations.
- Each chunk is decoded and hash-checked, requires the exact saved offset; an identical retry returns stored offset without duplicating bytes. Overlap or gap, changed checksum, premature finish are rejected. Browser can reselect original file after reload/restart and verify identity (name, size, full SHA) before resuming from authoritative backend offset.
- Finish sets validating and enqueues a job in the same SQLite transaction. Worker verifies each chunk and the full SHA; a private automatically closed temporary file handle allows bounded-memory format checks. Text must be UTF-8/no NUL; PDF basic signature/end; Office/ZIP central-directory sanity, safe paths, no encrypted, linked, executable/macro-marked entries, archive count/expansion limits. Never extract, open/render or execute content. These are **format checks, not a malware scan**; ready means staged, not verified malware-free. M6 handles restricted ingestion/indexing.
- Cancel/remove deletes the chunk rows; the source file and granted folders are unchanged. This is logical deletion, not secure erasure of SQLite pages or OS temp storage (M8). A permanent unsafe format removes staged bytes, records a safe reason and dead job. Exhausted transient failures preserve staging for manual validation retry.
- Uploads are isolated from M3 folder grants. Private database and the lock/observability path are protected by M3 root restrictions. Back up the stopped SQLite file when transferring between computers.

## Versioned HTTP endpoints

All require Authorization Bearer and every POST a UUID Idempotency-Key.

| Method | Path under /api/v1 | Purpose |
|---|---|---|
| GET, POST | /jobs | Paginated queue/status and enqueue local briefing |
| GET | /jobs/{id} | Current durable job snapshot |
| POST | /jobs/pause | Pause/resume new claims |
| POST | /jobs/{id}/action | cancel/retry/continue |
| GET | /chat/conversations | Conversation list |
| GET | /chat/conversations/{id} | Saved messages and matching job snapshots |
| POST | /chat/send | Persist user message and queue reply |
| GET, POST | /schedules | Read/create schedules |
| POST | /schedules/{id}/active | Enable/disable |
| GET, POST | /uploads | List/init staging |
| GET | /uploads/{id} | Authoritative saved offset/state |
| POST | /uploads/{id}/chunk | Upload exact offset and checksummed bytes |
| POST | /uploads/{id}/action | pause/resume/finish/cancel |

Job/schedule/upload timestamps are Unix seconds, converted to local display in React (scheduler stores IANA zone for repeat math). Interactive HTTP explorer at /docs and schema at /openapi.json. Socket auth is documented here, not an OpenAPI HTTP operation.

## Frontend

- ChatPage: new/existing conversation, long-text expansion, Send -> Stop, saved partial reply, retry/continue, dropped/reconnect and no external model call.
- JobsPage: queue summary, filter/pagination, detail output/error/progress/tries, pause, retry, cancel; tabs for reminder and uploads. Schedule panel shows repeat/timezone/missed policy. Uploads panel safely hashes the selected file incrementally, verifies original on resume and drives chunk requests.
- Components use existing Lumi light/dark tokens, scoped SCSS, keyboard-operable controls, narrow layout, text-only replies. Lazily load Chat and Jobs routes to keep M1–M3 initial bundle smaller.
- Actual seed corpus unavailable; tests use fictional records and temp SQLite. Full desktop/mobile browser visual QA and Windows-target (Python 3.12.10) testing still needed; component tests and real loopback HTTP/WebSocket smoke are distinct.
