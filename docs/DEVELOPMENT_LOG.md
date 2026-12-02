# 🛠️ Development log

Record factual work only. Append entries with date, phase, purpose, changes, decisions, commands/results, human review if actually performed, and blockers. Never fabricate implementation history or test evidence.

## 2026-12-01 — Phase 0 and product documentation

- Author reports local folder setup and dependency installation complete; screenshots show api/web source directory structure and root docs/evals/scripts directories.
- GitHub main tree inspected during documentation preparation: dependency manifests and lockfiles are committed; runnable source, docs and tests are not visible in that tree at inspection time. This does not prove local files are absent.
- Observed API manifest: Python >=3.12,<3.13; FastAPI, uvicorn, pydantic, pydantic-settings, websockets, HTTPX, structlog, SQLAlchemy, aiosqlite, Alembic; Ruff, Pyright and pytest tools. Root package manager pnpm 12.22.0. PostgreSQL driver is not yet declared in the inspected manifest; add a compatible driver in Phase 1.
- Product direction: general conversational platform with LAP reference agent; secure shareable browser demo is top priority. Supabase replaces SQLite for deployment. No dedicated number per agent for this release.
- Documentation drafted from conversation and observed manifests. No code changes, migrations, tests, deployments or real calls executed as part of documentation preparation. Repository not modified by this documentation pack.
- Outstanding: Phase 1 app foundation; provider protocol spike; Exotel entitlement; speech gating; actual cost/latency and Hindi voice quality; final assignment evaluation.

## 2026-12-01 — Phase 01 backend foundation

- Added an installable FastAPI app, typed settings, structured request logs and IDs, consistent error responses, explicit CORS, versioned agent routes, health and readiness.
- Added async SQLAlchemy with Psycopg and an Alembic migration for PostgreSQL. The private schema stores one draft per agent and immutable snapshots. The baseline used Supabase Auth with one validation request per protected operation and scoped agents to the verified user UUID. The Clerk decision below supersedes that design.
- Draft updates use optimistic revisions backed by row locks. Publishing snapshots the requested revision and supports retrying an already published revision. A PostgreSQL trigger blocks snapshot updates, deletes and truncation. Agent deletion archives the record and keeps its snapshots.
- An initial verification run exposed blank optional values in the local dotenv file. Settings now accept blank placeholders and migrations load only database settings. A regression test covers blank dotenv values.
- `uv sync --locked`, Ruff lint and format checks, and Pyright passed. Alembic upgraded, downgraded and re-upgraded a disposable PostgreSQL 16 database. `alembic check` reported no schema drift. Pytest passed 12 tests, including three PostgreSQL integration tests, with 86% statement coverage.
- A live local Uvicorn smoke test returned healthy and ready responses, rejected an unauthenticated agent request and served OpenAPI with bearer authentication. Added a GitHub Actions workflow for backend checks with a PostgreSQL service.
- Hosted Supabase connectivity, live access tokens and a hosted CI run remain unverified. Auth responses were simulated in tests. Phase 01 is ready for review before Phase 02.

## 2026-12-02 — Documentation and engineering standards

- Recorded Clerk B2B as the target for authentication, organizations and team permissions. Supabase remains the database, search and private storage provider. Public demos retain separate restricted session credentials.
- Expanded the Phase 01 follow-up to cover organization isolation, backend lifecycle and failure handling, structured logs, quality hooks and CI. Preserved phase statuses and prior test evidence.
- This was a documentation update. Implementation, dependency installation and test execution were outside its scope. Clerk migration, permission mapping and hosted verification remain pending.

## 2026-12-02 — Phase 01 engineering foundation

- Added readable development logs and JSON production logs using Structlog. Server-generated request IDs link responses, lifecycle and request events, and async diagnostics. HTTP errors expose safe messages and identifiers.
- Kept FastAPI lifespan ownership of shared resources and added typed PostgreSQL pool, connection, statement and lock settings. Liveness stays process-only. Readiness checks migrated database access independently of optional legacy auth configuration.
- Added one lockfile-backed pre-commit setup and installed the hook locally. Backend CI runs the same hooks plus Pyright, migrations and coverage against PostgreSQL. The hooks accept pnpm's multi-document YAML and use narrow allowlists for synthetic CI and test values. Secret verification runs offline.
- Locked install, Ruff lint and format, Pyright and all nine hooks passed. Both secret checks rejected synthetic examples. Alembic reported no schema drift. All 15 tests passed, including four PostgreSQL integration tests, with 85% statement coverage. A local Uvicorn smoke test returned healthy and ready statuses and a 404 for a missing route.
- Hosted GitHub Actions execution remains unverified. Clerk B2B, organization scoping and further agent management work remain pending.

## 2026-12-02 — Phase 01 Clerk and organization isolation

- Added Clerk SDK verification for v2 session tokens, with expected issuer, authorized browser origins and optional audience. Active members can read agents. Admins and holders of the Clerk `org:agents:manage` permission can write. Organization and membership administration stay in Clerk.
- Moved agent and published version access to the verified organization ID. PostgreSQL checks new rows and enforces that a snapshot and its agent share an organization. The migration preserves legacy user-owned records outside the organization API until a verified mapping is available.
- Verified that the development Clerk secret and issuer expose matching signing keys. Signed fixture tokens covered expiry, incorrect issuer and origin, missing organization, pending membership, role and custom permission checks. Browser sign-in with a live Clerk session remains a manual check.
- Migrated the configured Supabase development database to `0002_agent_organizations`. Verified liveness, database readiness and rejection of anonymous requests. The full suite passed 17 tests with 86% statement coverage using an isolated database on the same Supabase project. A migration rehearsal preserved an existing draft and snapshot. The temporary databases were removed after verification.
- Ruff, Pyright and all nine pre-commit hooks passed. Alembic found no schema drift and emitted a reflection warning for PostgreSQL's unvalidated check constraint. Hosted GitHub Actions execution remains unverified.

## Entry template

```text
Date / phase:
Goal:
Changed files:
Decision and reasoning:
Commands and actual results:
Observed failures and fixes:
Human review (if performed):
Remaining blockers:
Next gate:
```

## 2026-12-02 — Phase 02 offline core engine

Implemented session ownership, pinned definitions, a typed tool registry, permission and revision checks, replay protection, deadlines and cancellation in the engine package. Added the LAP policy, version 1 prompt, bilingual controlled turns, a support example and a synthetic cap-remediation scenario.

The full backend suite passed 36 tests against disposable PostgreSQL 16. Alembic found no schema changes and emitted the existing reflection warning. The Hindi scenario reached qualified at revision 5 after explicit cap acceptance. Tests exercise all eight missing-field handoff gates, disqualification boundaries, ambiguous answers, conflicting replay, rollback of invalid batches, permission denial and interrupted sessions. The offline checks validate proposed facts and outcomes. Live extraction, audio quality, restart recovery and external action delivery remain unverified.

## 2026-12-02 — Phase 03 curated knowledge and context

Migration 0003 adds immutable organization- and agent-scoped knowledge snapshots. Managers ingest named sources and pin a revision in the draft. Published versions support member search previews. Runtime searches use bounded text passages, strict word matching and explicit unknown results. Per-session context separates instructions from customer text, history, facts and source passages.

Verified migration and schema consistency against disposable PostgreSQL 16. Tests cover scoped publication and retrieval, version stability, Hindi word matching, missing answers, replay, history eviction and separation of document instructions. Embeddings, file parsing, semantic search and live model behavior remain outside the verified baseline.

## 2026-12-02 — Phase 03 hybrid retrieval extension

Added bounded TXT, Markdown and text PDF uploads, local embeddings, and migration 0004 for pgvector search material. PostgreSQL full-text rank and exact cosine rank are combined within the pinned organization, agent and knowledge revision. Existing revisions can be indexed by resubmitting identical content. The engine can use hybrid search through its async tool callback.

The first evaluation missed both ways of asking about customer-service hours at the initial 0.52 cosine cutoff. The revised 0.45 cutoff returned the expected first source for all four answerable English/Hindi queries and no sources for all three unknown queries, including an unrelated question, a close topical distractor and a question covered by another agent's document. This is a small synthetic regression set with pinned multilingual MiniLM weights. Ollama request and error handling were tested with a mocked local endpoint.

Against disposable PostgreSQL 16 with pgvector, `uv sync --locked`, Ruff lint and format, Pyright, Alembic upgrade and schema checks, and all pre-commit hooks passed. Pytest passed all 45 tests with 85% statement coverage. Alembic emitted the existing constraint reflection warning. Hosted CI and the development Supabase migration were not run.

## Local frontend playground for Phases 1–3

Added a Next.js page that uses Clerk sign-in and organization switching. It requests a fresh organization session token for each protected FastAPI call and clears the working view on organization changes. The page exposes agent drafts, publishing, revision uploads and retrieval, with response bodies, status, request IDs and browser timing. Phase 2 conversation testing uses the existing offline harness.

The production build served the playground loading shell. Local API checks confirmed an allowed CORS preflight from localhost:3000 and a 401 response to anonymous agent access. Live Clerk sign-in and authenticated writes require an interactive development account.


## 2026-12-02 — Phases 1–3 engineering audit

Restored readiness validation for missing tables and columns. Moved FastEmbed loading into process startup with explicit weight provisioning. Added publish-time policy validation, tightened evidence and replay rules, bounded uploads, and reduced database statement round trips. The playground now distinguishes transport and session errors and requires saving editor changes before publishing.

On disposable PostgreSQL, all 55 tests passed with 86% statement coverage. Local HTTP passed a 16-request signed fixture workflow. The first upload fell from 1,057.2 ms to 32.7 ms with weights on disk. See the [audit report](AUDIT_PHASES_1_3.md) for before and after measurements, tested failure paths and manual checks before Phase 4.
