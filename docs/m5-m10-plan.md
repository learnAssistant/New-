# Completion plan: M5–M10
M1–M4 are preserved. Each new capability shares the existing SQLite migration chain, authenticated API, queue and RTK Query. Keep inputs bounded; do not give model text direct access to files, network, or mutation tools.

| Milestone | Plan and acceptance | Decisions and risks |
|---|---|---|
| M5 | Persistent model catalog, explicit default, bounded retry/fallback, per-attempt token/cost ledger, assistant chat via durable jobs. Test mocked transport and missing keys. | Fixed provider endpoints, keys from environment only; user explicitly opts into provider calls by selecting a model assistant. Local briefing remains offline. |
| M6 | Index allowed files through the queue; content hashes, replace chunks atomically, live permission checks, retrieval and source passages. | Bounded UTF-8 formats first; local sparse vector similarity is not a neural embedding. Never index files that cannot be safely previewed. |
| M7 | Durable run steps, replay/branch, meeting/presentation/email artifacts, managed memory. | Model output is data, not executable instructions; no email sending. HTML generated with escaping and sandbox previews. |
| M8 | Safe action rules, approval timeout, dry-run, append-only hash chain, privacy and export. | Deny unknown actions; approvals bound to stored payload. Erase must never claim to remove external backups. |
| M9 | Explicit routing, user assistant catalog, bounded versioned workflows with simulations and progress. | No arbitrary script or remote MCP execution; only built-in operations. Limit loops and reject unsupported steps. |
| M10 | Local job lookup, usage reporting, measured quality cases, same-origin production build, checks and startup docs. | Forecast assumes recent rate; no automatic crash uploads. Offline tests avoid provider calls. |
