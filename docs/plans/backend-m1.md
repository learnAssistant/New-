# Backend M1: foundation — alignment plan

**Goal:** Bring the already completed React M1 and local API foundation into alignment with the newly supplied backend brief without breaking the existing frontend.

**Before coding:** Compare current settings precedence, local database path, runtime changes, authentication and safe request logging with the backend requirements. The missing feature is one structured observability component shared by future work; add it now rather than instrument each future agent independently. Add optional non-secret TOML configuration and a CLI startup override path.

**Assumptions and gaps:** One local user, one process by default; no internet except future LLM requests. An explicitly configured startup override is read-only in the UI (the existing contract labels this source environment). Default/DB settings can be updated without restart where supported; networking, data path and worker limits require restart. Do not log request content, tokens, identifiers supplied by users, file paths or model prompts. A request has a generated run ID and an event file in the selected local data folder. Later jobs and models use the same recorder.

**Risks:** Invalid config revealing credentials on startup, unsafe logging, settings regression, concurrent log writes, writes to real data in tests. Use typed validation, an allowlisted event schema, generated identifiers, locked appends, temporary test directories.

**Done when:** Existing M1/M2 tests pass; startup precedence and invalid config tested; safe data location and runtime settings documented; completed and failed requests have machine-readable local run records with timestamp, duration, status and nullable cost. No data or secrets committed.
