# M1 manual tests and evaluation demo

Start both services using README. No LLM key needed. Never display your token in the demo.

| Test | Steps | Expected result |
|---|---|---|
| First run | Open frontend | Connect card with address, masked token field, privacy explanation |
| Wrong port | Enter 127.0.0.1:8001 and valid token | Rose unreachable message; start backend/check port/CORS steps |
| Invalid address | Enter https://example.com | Refused before any API call |
| Wrong token | Enter incorrect | Amber token rejected; instructions to copy token again |
| Whitespace | Paste correct token plus trailing space | Connects because whitespace is trimmed |
| Slow reply | Browser DevTools Network throttling with request taking over 8 seconds | Distinct slow response message; retry available |
| Cancel | During a slow connect, click Cancel connection | Cancels browser request; remains on Connect |
| Valid token | Connect with real local token | Settings route, grouped navigation, top status |
| LLM missing | Keep LLM_API_KEY empty | Amber missing key banner and fix instructions |
| Save | Change timeout to 45, click Save changes | Saved, persisted to SQLite, applies now |
| Invalid value | Enter timeout 0 or max jobs 17 | Inline validation; no invalid save |
| Discard | Change a setting, click Discard | Previous values restored |
| Restart settings | Set max jobs to 6, save, restart backend | Before restart: pending/active old value; after restart: active 6 |
| Environment override | Set REQUEST_TIMEOUT=20 in .env, restart | Shows env source, read-only value |
| Offline | Stop backend while Settings open | After health poll, offline banner, last data remains, saves disabled |
| Recovery | Restart backend, click Retry now or wait | Connected or LLM missing status returns |
| Change token | Stop backend, rotate token, restart | Token rejected banner; Update token opens Connect |
| Forget | Status menu > Forget token and disconnect | Back to Connect; token cleared |
| Appearance | Choose Dark, Light, System | Tokens update instantly; no outside font request |
| Local only | Open network panel, navigate settings | Only frontend assets and own backend requests |
| Keyboard | Use Tab and Ctrl+K | Visible focus; keyboard navigation to pages |
| Future pages | Click Tasks | Explicit milestone M2 unavailable state, no fabricated data |

## Explain it to evaluator

- Why RTK Query? A single cache and API lifecycle, no duplicate fetch code in components.
- Why token in memory? No persistent secret leak on disk, URL or Redux logs; refresh asks again.
- Why CORS and bearer authentication? CORS limits browser origins; bearer validates identity.
- Why middleware rather than duplicate logs in controllers? Every request gets consistent request context, timing and security headers.
- Why a repository? SQL details are isolated from settings business rules.
- Why distinguish timeout from offline? Different causes and recovery advice.
- Why show pending restart separately from value? Saved value does not necessarily equal the active runtime value.
- Why SQLite? Local file-based database, no server installation; session per request and explicit transactions.

## Verification performed

- Python 3.12.16 execution environment (target specified as 3.12.10 in .python-version), Node 24.24.0 (Node 22 LTS recommended), React 19.3.1.
- 14 backend tests passed, including token auth, secret-free logging, CORS, Host checks, settings validation/persistence/restart, environment override, SQLite settings.
- 15 frontend tests passed, including local-origin restrictions, all M1 API calls, timeout and cancellation, token rejection, unreachable backend, and token whitespace.
- Ruff check/format, ESLint and Vite/TypeScript production build passed.
- Actual Chromium walkthrough: valid/invalid token, wrong port, login, restart-pending setting, validation, dark/light switching, offline/recovery, forget token; no off-origin requests or runtime JavaScript errors. Also validated production preview.
- Remaining: a manual Windows 3.12.10 setup and full accessibility audit should be performed on the evaluation machine. No live LLM is necessary for M1.
