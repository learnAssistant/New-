# M1 architecture and decisions

## Layout

```text
backend/app/
  api/routes/          HTTP endpoints
  api/dependencies/    auth and request-scoped database session
  core/                typed environment config and errors
  db/                  SQLAlchemy base, engine, session factory
  models/              mapped database entities
  repositories/        SQL operations
  schemas/             validated API contracts
  services/            setting precedence, rules, persistence
  middleware/          ASGI request context, logging & security headers
  main.py              application factory and lifecycle
  bootstrap.py         local secret generation
  __main__.py          local server launcher
frontend/src/
  api/                 handwritten contracts, credentials, baseQuery, RTK Query
  app/                 store, router, Redux middleware
  components/          reusable UI icons and controls
  features/connection/ connection page and public state
  features/settings/   form and settings screen
  layouts/             navigation and shared status shell
  styles/              shared design tokens and base styles
  assets/fonts/        bundled Inter font and OFL licence
  tests/               offline unit/UI tests
```

## Request flow

1. The connect form validates and normalizes the loopback address. It trims whitespace from the token.
2. Credentials are held in a private in-memory module, not Redux, browser storage or URLs.
3. RTK Query calls the shared base query. Only known API paths on that approved origin are allowed. Authorization is attached, redirects disallowed, no cookies; AbortController handles timeouts and cancellation.
4. CORS allows the configured local frontend. Request middleware assigns a UUID, records method/route template/status/duration, adds security headers, and maps unhandled failures to safe JSON. It never reads or logs body, query, secret, or raw exception.
5. TrustedHost rejects other Host values. Bearer dependency compares token in constant time. Router validates Pydantic input.
6. Service applies validation and precedence; repository writes the settings transaction. SQLAlchemy creates a session per request.
7. The API returns typed data; client validates response shape, RTK Query caches server data, and Redux middleware updates the global health and timeout state. UI displays the appropriate banner.
8. The app polls health every 5 seconds while connected. Cached settings stay visible but saves disable when disconnected. Retrying or restoring the backend recovers the status; a rejected token can be forgotten and replaced.

## Decisions and tradeoffs

- Local HTTP is intentional: backend binds 127.0.0.1; frontend accepts explicit loopback host and port only. CORS and Host checks defend the local boundary; API token authenticates. This is not an internet-facing deployment.
- Reload clears token and connection by design; password visibility toggle is local. Only the nonsecret appearance preference goes into localStorage.
- SQLite is serverless and portable. Request-scoped sessions, enforced foreign keys, and busy timeout are configured. The first table initializes at startup; use Alembic before M2 database evolution.
- Environment variables and .env override persisted settings; overridden fields are read-only. API port/data folder are intentionally read-only and require changing .env and restarting.
- Request timeout changes regular client calls immediately. Log level changes backend request logging immediately. Daily briefing preference is saved now; executing briefings belongs to M4. Max background workers requires restart and reports the current startup value; actual workers belong to M4.
- All display data comes from the backend. Usage is not available until M5; future routes show explicit unavailable screens.
- CORS is not authentication. The bearer dependency protects every M1 API route.
- Pure ASGI middleware avoids response buffering so M4 streaming can use the same foundation.
- The production page uses a local-only CSP. During Vite development only, inline React Refresh code is allowed; external scripts/assets remain prohibited.
- Token cancellation and network timeout cannot undo a transaction already applied by the server. Save failure therefore says that the write could not be confirmed rather than asserting rollback.

## M2 extension

See [M2 architecture](m2-architecture.md) for the new workspace router, service/repository layers, SQLite migration chain, versioned writes, idempotency and React workspace feature. The M1 connection and settings layers remain shared.
