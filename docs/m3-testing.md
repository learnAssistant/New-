# M3 verification and evaluator walkthrough

Stop the backend and back up the SQLite file before first M3 startup. Alembic automatically applies 0004. The tests use synthetic records and temporary directories; the original assignment seed corpus was not provided. Install pinned requirements again (Windows uses tzdata fallback).

## Manual calendar checks

| Scenario | Action | Expected |
|---|---|---|
| Calendar views | Select Month, Week, Day and change Monday/Sunday week start | Custom grids adapt and query the backend for the visible range |
| Create | New event; give title, start/end, IANA timezone; save | Persistent event, no fake rows |
| Date phrase | Type next Friday 5pm, Interpret | Backend preview shown before using the interpreted time |
| Recurring phrase | Type every Monday 9am, Interpret, Use this time | Weekly rule added |
| Clash | Create 09:00–10:00 and 09:30–10:30 on same day | Both events display overlap |
| Overnight | Mar 6 23:30 Asia/Kolkata to Mar 7 06:10 Europe/Zurich, view in event zone | Event extends across date boundary and preserves arrival zone |
| DST | Weekly Monday 09:00 America/New_York beginning Mar 2 2026; view Asia/Kolkata | Mar 2 19:30 IST; Mar 9 18:30 IST |
| Clock change | Day view New York Mar 8 and Nov 1 2026 | 23 and 25 actual hours; nonexistent input rejected |
| One occurrence | Change one repeating date/title | Moved exception; other occurrences unaffected |
| Following | Edit from a later occurrence | Old series stops at selected original; new series starts with draft |
| All | Edit series base time | Whole series updated; existing exceptions re-anchored or request rejected if unmappable |
| Skip and restore | Skip one event; select another instance; expand exceptions and restore original | Skip disappears and original reappears |
| Stale version | Edit same event from separate tabs | 409; latest version must be reviewed before retry |
| Retry | Retry same UUID and exact payload in API explorer | Same committed response; no duplicate event or change hook |

## Manual file checks

Prepare two sibling directories, e.g. `C:\LumiDemo\workspace` and `C:\LumiDemo\workspace-old`; add a UTF-8 text file in each. Never use real private or secret data for the demo.

1. Files → Allow folder; type a display name and absolute allowed folder path. File browser shows only entries in the granted directory.
2. Navigate into a subdirectory and use breadcrumb to get back. Click a text file to see read-only preview. Binary/large files fail gracefully.
3. In API explorer, try `../workspace-old/private.txt` and an absolute path as relative path. Expect 403, no outside name/content returned.
4. If possible on your test OS, place a symlink/junction to the sibling. It must not appear or resolve via file endpoint. Test Windows manually; automated tests ran on Linux.
5. Revoke the folder; it disappears, no new file-list or preview request can use its grant. File remains on disk. Old grant retry returns 410.

## API checks

- Visit /docs and /openapi.json; compare /api/v1 and existing /api/health.
- Create/edit task and event, poll /api/v1/changes?after=0, then poll using returned next cursor.
- Try wrong bearer token (401), stale event version (409), oversized POST (413), malformed timestamp (422). Configure a low temporary rate limit and verify 429 + Retry-After, then restore configuration.
- Inspect run metadata under data/observability; confirm no token, file path, task text, or query data.
- Browser QA: use desktop and narrow views, light/dark theme, keyboard controls, month/week/day, and file preview. Headless Chromium was unavailable in the development environment, so these manual visual checks remain to perform on a computer with a working browser; component tests and live API smoke are separate.

## Automated commands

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

Tests cover M1/M2 regressions, recurrence across DST, overnight times, gap/fold, series editing, exception preservation, skip/restore, hooks, stale concurrent writes, duplicate keys, permission grants/revocation, symlink/traversal rejection, protected roots, docs and rate/body limits. Frontend tests cover date calculations, custom views, date phrase confirmation, API transport, file list and previews.
