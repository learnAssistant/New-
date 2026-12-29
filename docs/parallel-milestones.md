# Lumi: one integrated Python + React milestone track

The backend/agent and UI assignments have matching milestone numbers. They are **not two unrelated projects**. Complete the real backend capability, API/data contract, frontend integration, and tests in the same milestone branch. Each next step builds on both sides. The backend is local-only with SQLite and one token; React uses the authenticated API rather than placeholder or generated responses.

| Milestone | Backend / agent deliverable | Frontend deliverable | Current status |
|---|---|---|---|
| M1 | Config precedence, runtime settings, metadata-only observability, reproducible startup | Connection, status, shell, settings | Implemented |
| M2 | Durable records for tasks, notes, events, conversations/messages, workflows, memory; version history, FTS, retention | Tasks, notes, history, conflicts, pagination, virtualization | Implemented data foundation and task/note screens |
| M3 | Calendar/files services, recurrence + DST, workspace boundary, API versioning, hooks, limits, interactive local API docs | Calendar, files, boundary-aware operations | Pushed on M3 branch; inherited by M4 with review fixes |
| M4 | Persistent SQLite jobs, retries, concurrency limiter, stream/WebSocket progress, uploads and scheduling | Streaming, jobs, upload management | Merged in main |
| M5 | LangChain/LangGraph LLM gateway, BYOK, model registry, retry/fallback, costs, first agents | Chat, model selection, cost and error states | Integrated core; see completion guide for remaining gaps |
| M6 | Local document ingestion, hybrid retrieval, reranking, citations, access filtering | Knowledge/index management and source-backed answers | Integrated core; see completion guide for remaining gaps |
| M7 | LangGraph assistants, durable runs, checkpoints, memory provenance, reviews | Assistant runs, progress, compare/resume, memory | Integrated core; see completion guide for remaining gaps |
| M8 | Rule engine, approvals, dry run, tamper-evident audit, privacy/redaction, verified deletion | Safety, approvals, audit, privacy controls | Integrated core; see completion guide for remaining gaps |
| M9 | Routing/multi-agent coordination, workflow DSL, restricted local tools/MCP, triggers | Single entry point and workflow builder | Integrated core; see completion guide for remaining gaps |
| M10 | Monitoring/evaluation, cost forecasts, fault injection, security review, packaging and automated checks | Quality, accessibility, release/installation UX | Integrated core; see completion guide for remaining gaps |

## Development routine for every milestone

1. Read both milestone specifications and seed-data notes. Write a short plan with assumptions, risks and acceptance criteria before changing code.
2. Branch from latest accepted base (M4 inherits the published M3 branch until main is merged); implement migration/models, repository, service, and API contract. Write backend tests against temporary SQLite.
3. Implement React feature, RTK Query integration, error/empty/loading/offline states and UI tests. Do not fake backend functionality.
4. Run both suites, lint and build. Verify the milestone scenario end to end. Keep older milestones as regression tests.
5. Commit by responsibility; update README, architecture, design decisions and manual testing guide before merging. Never add .env, user databases or actual local seed/private input to Git.

## Seed data map

The supplied reference guide describes a fictional corpus but not all actual files. Put the original dataset in the ignored `seed-data/` folder, not in committed source or the working database. Inspect actual schemas before implementing import adapters. Select only the records needed for the scenario; preserve source IDs and provenance during import. Keep isolated test databases.

| Milestone | Folders/files to inspect locally |
|---|---|
| M1 | profile/, samples/ |
| M2 | notes/, tasks/, calendar/, conversations/ |
| M3 | calendar/, phrases/, files/ |
| M4 | inbox/, documents/, phrases/ |
| M5 | conversations/, profile/, feedback-samples.json |
| M6 | documents/, documents-catalog.json, files/ |
| M7 | meeting-transcripts/, mail/, brand/, conversations/ |
| M8 | documents-catalog.json, mail/, files/, selected sensitive document fixtures |
| M9 | inbox/, conversations/, feedback-samples.json, brand/ |
| M10 | exports, feedback-samples.json, integrated fixture corpus |

The local synthetic demo is unrelated to the original assignment corpus. It exists so the schema, search and lifecycle can be tested now. No real dataset content is committed.
