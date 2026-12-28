# M3 — Calendar, allowed folders and versioned local API

## Request flow

React calendar/file modules use RTK Query's shared authenticated transport. FastAPI adds request context, CORS/host checks, local request limits and token dependencies. Routers parse Pydantic request/response contracts; service functions implement business rules; SQLAlchemy stores records and grants in SQLite. No external calendar service, file provider, or LLM is involved.

## Calendar model and time

Revision 0004 keeps M2's `domain_records` event container and `domain_versions` snapshots. Event payloads have offset-aware start/end, IANA start zone, optional arrival/end zone, all-day flag, recurrence rule, skipped original timestamps, moved occurrence overrides and optional series cutoff. Existing M2 event payloads gain defaults for these fields when read. Calendar writes are optimistic and serialized under SQLite BEGIN IMMEDIATE; the receipt is committed with the event/version/change hook.

- The backend converts local wall time with Python zoneinfo. A nonexistent spring-forward input is rejected; select first or second occurrence of ambiguous fall-back time. Generated occurrences in nonexistent local time are skipped. Repeats stay at their event-zone wall time as the UTC offset changes.
- Supported rule subset: FREQ=DAILY/WEEKLY/MONTHLY, INTERVAL, weekly BYDAY, COUNT or UNTIL. Monthly repeats skip impossible dates. Rule expansion is bounded (65-day read range, at most 5,000 returned occurrences, 150-year series horizon). This is not a complete RFC 5545 parser.
- An overnight event can use different zones for departure and arrival. Start/end order is checked in UTC. All-day events use midnight boundaries in the same zone. Intervals use inclusive start/exclusive end: two events touching at an endpoint do not clash.
- Edit one keeps series data and stores a replacement keyed to the original UTC occurrence. Skip hides just that occurrence; Restore original removes the exception. Edit this and following atomically cuts the old series and creates the new one. Existing earlier exceptions stay put, future exceptions remap by occurrence ordinal; the selected occurrence becomes the new anchor. Edit all preserves existing exceptions or remaps their identity by ordinal while preserving explicit moved replacement times. A rule that cannot keep existing exceptions is rejected instead of discarding them. Old snapshots remain immutable.
- The local date parser recognizes ISO local date/time, today/tomorrow, weekday/next weekday, and e.g. every Monday 9am. A preview shows the interpreted timestamp before applying it. It is deterministic, English-only, uses the provided reference instant, and does not attempt arbitrary natural language. No live model needed.
- Calendar UI owns its own month/week/day grid, week-start preference, event editor, clash labels and exception management. One date helper uses Intl parts to compute the viewer-zone dates and real elapsed day boundaries. A 23- or 25-hour day is displayed using its actual duration; overnight events are visible on both days. Event editor displays both viewer and event zone.

## File boundary

Folder grants are durable rows with ID, path, label, active state and version. A user enters the absolute directory on the backend machine and explicitly gives permission. Revoke disables the grant without deleting files. All later file capabilities must start from a live grant ID and validated relative path; no arbitrary path endpoints.

- File service in `app/services/files.py`: no parent traversal, absolute path, alternate data stream, UNC/network path, symlink, junction/reparse point, special file, selected sensitive names (such as .env and .git), or application-private database/logs/config path. POSIX also rejects multi-linked file previews; the corresponding Windows direct-preview check still needs to be completed. The root itself cannot be a filesystem root or an ancestor of protected app data.
- POSIX reads and enumeration anchor to directory descriptors with O_NOFOLLOW at each step. Windows path components are checked for reparse points; the preview verifies the opened handle's canonical path before reading. Windows directory enumeration has before/after checks, not a fully race-proof handle-based directory enumeration; test on Windows before making a production security claim.
- Read-only listing (100 returned entries per page by default, maximum 200), bounded 64 KiB UTF-8 preview for common text extensions. Larger/binary files display unavailable status. Folder grants do not authorize file writes yet; M4 handles validated resumable uploads. Revocation is effective for new requests, not an operation already authorized and in progress.

## API and limits

Versioned paths: `/api/v1`. M1/M2 legacy `/api` paths remain aliases to the same services. New work uses v1. Keep legacy paths until clients migrate; announce before removal in a future major version. All feature APIs require one local Bearer token. Writes that change records/grants require UUID Idempotency-Key; same key/same payload replays committed response, mismatch returns 409. A stale version returns 409. Request body limit defaults to 1 MiB, per-process sliding-window limit 600 requests per minute (options/CORS preflight exempt). Set `API_MAX_BODY_BYTES` and `API_RATE_LIMIT` as startup configuration. API rejects excess with 413 or 429 (Retry-After: 60); no unlimited buffering.

| Method | v1 path | Purpose |
|---|---|---|
| GET | /calendar/events?start=...&end=... | Expand recurring events in offset-aware range and mark clashes |
| POST | /calendar/events | Create |
| GET, PATCH | /calendar/events/{id} | Read and edit series/occurrence |
| POST | /calendar/events/{id}/state | Archive/trash/restore series |
| POST | /calendar/events/{id}/occurrence | Skip/restore original occurrence |
| POST | /calendar/parse-date | Preview date phrase |
| GET, POST | /files/folders | List and grant folders |
| POST | /files/folders/{id}/revoke | Revoke with expected version |
| GET | /files/folders/{id}/entries?path=... | List safe relative directory |
| GET | /files/folders/{id}/preview?path=... | Read bounded text preview |
| GET | /changes?after=0&limit=100 | Poll task/event change hook feed |

Existing system, task/note and search APIs are also exposed under /api/v1. Interactive local API explorer: **http://127.0.0.1:8000/docs**. It uses no CDN, lets you enter the local token in memory and call the v1 endpoints; read /openapi.json to inspect schemas. The endpoint list is public local metadata; data endpoints require auth.

## Event hooks

SQLite triggers append task/event insert/update/delete metadata to `change_events` in the same transaction as the change. Replaying a request key does not emit an extra hook; failed transactions produce none. A local script polls the authenticated cursor API and remembers `next` as its checkpoint. This is a durable pull-style hook, not a webhook to the internet. Request middleware records run ID, route template, timestamp, status and duration; rate/body errors also obtain a request ID. No paths, bodies or secrets are logged.

## Pre-merge review findings

The current feature branch is a review snapshot, not a production-ready release. All 45 backend and 31 frontend automated tests passed, but these items remain open:

- Splitting an already shortened recurring series again can produce occurrences beyond its previous cutoff, duplicating future events. Preserve that cutoff and add a regression test.
- Windows direct preview requires additional hard-link checks at the opened file handle; directory enumeration is not fully race-proof. Complete these checks and verify on Windows before granting access to sensitive directories.
- Full desktop/narrow-screen browser visual QA and testing on the target Python 3.12.10/Windows machine remain pending. The original seed corpus was not supplied; tests use synthetic data.

## Learning checklist

1. Explain why a local wall time needs an IANA zone, not just an offset.
2. Explain why UTC determines overlap but local-wall arithmetic generates recurrence.
3. Demonstrate this one, this and following, all, skip and restore.
4. Explain why directory prefix strings are insufficient to enforce access.
5. Trace a grant ID through repository/session and descriptor-based read.
6. Explain why API rate and body middleware runs before handlers.
7. Show change hook cursor and idempotent retry in local explorer.
