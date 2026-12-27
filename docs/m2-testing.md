# M2 manual testing and evaluator walkthrough

Start both servers as described in the root README, connect using the local API token, and use disposable test records. Do not share the token. Use a separate test database if you want to preserve your normal data.

## Functional checklist

| Scenario | Action | Expected |
|---|---|---|
| Empty list | Open Tasks or Notes on an empty database | Clear empty state and new-record action |
| Create task | New task, set title, description, project, high priority, due date; Save | One persisted task with its fields and version 1 |
| Validation | Try to save a task with a blank title | Inline validation; no record created |
| Complete task | Select task, set status Done, save; open Done filter | Task appears in Done; open count changes |
| Search | Enter part of the title or note text | Results match; request shows q in Network tab |
| Filters | Choose project and a status view | Only matching records appear |
| Sort and page | Seed synthetic records, set 25 rows, change sort and page | Correct order and range; response contains only the page |
| Note edit | Create a note, edit body, wait at least 900 ms plus request duration | Autosave indicator updates; refresh shows saved text |
| History | Edit note again, open History and select an older version | Earlier text and comparison appear |
| Restore history | Restore older note version | Restored text is current; new version appended, old versions still available |
| Archive | Archive a saved task/note, open Archive | Removed from active list, visible in Archive |
| Trash | Move record to Trash; open Trash | Removed from active list; visible in Trash |
| Restore record | Select archived/trashed record and restore | Returns to active list |
| Reload draft | Edit a record without saving, refresh the same tab | Recovered draft available (notes may already have autosaved) |
| Offline | Stop backend with a record selected, edit, attempt save | Error/stale status and draft retained; no fake success |
| Reconnect | Restart backend, then retry pending write | Only one successful mutation; list catches up |
| Theme | Switch between light and dark settings | Readable workspace controls, status and editor |
| Responsive | Narrow browser viewport | Controls and editor remain reachable; table columns adapt |

## Demonstrate a conflict

1. Open the same task in two browser tabs (connect both tabs).
2. Before saving tab A, edit the task in tab B without saving.
3. Save in tab A. Before tab B refreshes its detail, save the stale draft in tab B. A poll can also show that the record changed elsewhere.
4. Tab B should show a conflict on stale save. Inspect the HTTP 409 in Network. The newer saved data remains intact.
5. Try Take theirs, Keep mine, and Combine on separate conflicts. Combine lets you review both texts before committing. Save again using the latest version.
6. Refresh and compare the saved result; no silent overwrite should occur.

Tasks are useful for the two-tab demonstration because they require manual save. Notes autosave after a short pause, so use fast edits or separate API calls to reproduce the stale version.

## Demonstrate duplicate-safe retries

In the backend automated tests (`tests/test_m2.py`), inspect the tests that issue the identical POST twice with the same UUID idempotency key, including simultaneous requests. They verify one created record, the same original response twice, and rejection if the same key is used with different input. In the UI an uncertain write can be retried with the original key and body, rather than issuing a new create.

## Demonstrate a large list

Stop the server, run the optional seed command in README with 1,000 tasks and 100 notes, and restart. Search and filter, choose 200 rows per page and scroll. Network responses are bounded by page size; only nearby rows mount in the viewport. The frontend tests exercise the range calculation with 10,000 rows. Demo records are synthetic, persistent, and visibly labelled; a second identical seed command does not duplicate them.

## Automated verification

From backend: `python -m pytest -q`, `python -m ruff check app migrations tests`, `python -m ruff format --check app migrations tests`.

From frontend: `npm test`, `npm run lint`, `npm run build`.

The suites cover M1 regression, M1 SQLite migration, query filtering, auth, validation, duplicate keys, concurrent saves, history, record states, draft recovery, autosave, retry behavior, conflict handling, comparison and virtual row range. Tests use temporary databases and mocked frontend requests; they do not need a real LLM.
