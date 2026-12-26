# M1 API contract

Base origin: http://127.0.0.1:8000 (configurable port). All routes require Authorization: Bearer <token>. No query-string credentials. Send JSON with Content-Type: application/json.

| Method | Path | Result |
|---|---|---|
| GET | /api/health | name, version, status, llm_key_configured, request_timeout |
| GET | /api/settings | settings array: key, value, active_value, source, editable, requires_restart, restart_pending |
| PATCH | /api/settings | only changed, editable keys; returns current settings |

PATCH accepts request_timeout (integer 1–120), log_level (DEBUG/INFO/WARNING/ERROR), daily_briefing_time (HH:mm), max_parallel_jobs (integer 1–16). Unknown keys rejected; no secrets accepted or returned. Env overrides cannot be edited via API.

Error shape: `{"error":{"code":"INVALID_TOKEN","message":"The access token was rejected.","request_id":"...","fields":{}}}`. Status 401 wrong token, 409 read-only setting, 422 invalid input, 500 unexpected failure. X-Request-ID correlates server logs.
