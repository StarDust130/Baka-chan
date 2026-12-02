# Phases 1–3 engineering audit

December 2, 2026. Verification used a disposable PostgreSQL 16 database with pgvector, signed Clerk-style fixture tokens, and pinned multilingual MiniLM weights. Local HTTP checks used Uvicorn. The browser control host was unavailable, so the live Clerk UI flow remains a manual release check.

## Findings and fixes

No P0 issue was confirmed in the reviewed paths.

| Severity | Finding and root cause | Fix and verification |
| --- | --- | --- |
| P1 | Readiness returned 200 for an incomplete schema. PostgreSQL's `to_regclass` returns NULL for a missing relation, and the handler discarded the result. Even checking that result would not validate columns. | `api/routes/health.py` selects mapped columns from all four tables in a single statement with `LIMIT 0`. PostgreSQL checks schema shape and access without reading rows. A regression hides a column and a table in disposable transactions, expects 503 in both cases, then verifies recovery. |
| P1 | The first knowledge upload could spend its request deadline downloading and loading weights. On the next request the process could still be busy with the previous worker thread. | `knowledge/provision.py` moves downloads to a setup command. `main.py` initializes local weights during lifespan with a 15-second startup budget. `knowledge/retrieval.py` never initializes or downloads in inference, returns a safe 503 on dependency failure, and retains ownership of in-flight inference if a request is canceled. Tests verify missing weights, one initialization per app, and retry after a failed upload without partial writes. |
| P1 | Drafts could be published with an unknown policy or tool, nonexistent completion field, or incomplete LAP schema, then fail when used. | `api/routes/agents.py` validates new publications using the same policy resolution as the generic engine, with the application registry in `policies/registry.py`. Tests reject each incompatible draft without creating a version. Existing immutable snapshots retain their prior behavior on an idempotent publish retry. |
| P1 | A conflicting customer fact could be marked confirmed by sending the same evidence again under a different call ID. | `engine/session.py` requires fresh evidence or an explicit correction after a conflict. A LAP test reproduces the conflicting proposal and verifies that repeated evidence cannot enable handoff. Concurrent async replays also share one result and a session deadline bounds retrieval. |
| P2 | Readiness, draft operations, and search made avoidable database round trips. | `persistence/database.py` sets both transaction-local timeouts in one parameterized statement. The version lookup joins the organization-scoped agent, search skips a repeated agent lookup, and PostgreSQL computes both candidate lists in one round trip. The vector comparison ignores incompatible dimensions. |
| P2 | JSON bodies could be buffered before Pydantic's document limits ran, and file parsing slots were taken after reading uploads. | `main.py` sets FastAPI's request body limit to 2 MiB. `api/routes/agents.py` bounds the time spent waiting for a parser slot, reading, and extracting. Regressions cover streamed oversized JSON, oversized files, empty and malformed uploads. The PDF child retains its CPU, address-space and wall-clock limits. |
| P2 | The playground let users click Publish with unsaved editor changes, even though FastAPI only publishes a saved revision. Network errors were difficult to distinguish from API responses. | `apps/web/src/app/playground.tsx` requires saving before publish, resets the file input on agent change, and adds a browser request deadline and clearer session and connectivity errors. Lint, types, build, and HTTP serving were checked. Live interaction still needs verification. |
| P2, open | Semantic similarity finds nearby passages even when they cannot answer a question. In the expanded benchmark, weekday hours matched a question about Saturday and a paperwork checklist matched a question about online submission. | `knowledge/context.py` now requires explicit textual support before answering. Tests distinguish candidate relevance from answer support. Spoken answer grounding needs a live Phase 4 acceptance test. |

Agent and version queries remain scoped to verified Clerk organization claims. Publication and draft edits retain row locks and revision checks. Knowledge indexing releases its database transaction before inference and rechecks active agent ownership before committing the immutable revision and its chunks together. The audit exercised concurrent update, publish and upload, rollback and pool recovery, immutable snapshots, cross-organization reads and writes, expired tokens, member permissions, generic policy tools and LAP handoff gates. Knowledge text remains outside trusted system instructions. No migration or schema change was required for the fixes.

## Before and after

Median of three alternating runs per code version on the same machine. Each run started a fresh API process using local PostgreSQL, fixture signing keys and two small synthetic passages. The model artifacts were already on disk. Times are local loopback or in-process HTTP timings, as labeled. SQL counts include application statements and transaction settings and exclude driver handshake, pool ping and commit/rollback.

| In-process measurement | Before | After | SQL statements |
| --- | ---: | ---: | ---: |
| App setup and lifespan, including fixture key setup | 101.2 ms | 1,105.1 ms | — |
| First readiness, cold connection plus schema probe | 28.3 ms | 35.9 ms | 3 → 2 |
| Warm readiness | 3.4 ms | 3.7 ms | 3 → 2 |
| `SELECT 1` on an established transaction, mean per run | 0.30 ms | 0.26 ms | 1 → 1 |
| Create agent | 27.0 ms | 24.2 ms | 3 → 2 |
| Save draft | 8.1 ms | 7.8 ms | 4 → 3 |
| Publish | 12.8 ms | 11.5 ms | 6 → 5 |
| First knowledge ingestion | 1,057.2 ms | 32.7 ms | 9 → 7 |
| Warm knowledge ingestion | 21.4 ms | 20.4 ms | 9 → 7 |
| Duplicate ingestion | 5.9 ms | 5.8 ms | 4 → 3 |
| Retrieval, first sample | 25.0 ms | 25.6 ms | 11 → 6 |
| Retrieval, second sample | 22.0 ms | 19.0 ms | 11 → 6 |
| Eight concurrent searches, all HTTP 200 | 128.3 ms | 122.5 ms | — |
| Batch of 16 passage embeddings | 39.2 ms | 40.0 ms | — |
| Process CPU for the measured workflow | 1,838.5 ms | 1,789.7 ms | — |
| Peak process memory | 723.6 MiB | 724.0 MiB | — |

Moving model loading shifts about one second from the first upload to process startup. It does not make embedding inference itself faster, and each FastEmbed worker needs its own memory. The corrected readiness query did more validation than the previous query, so local readiness was slightly slower despite one fewer SQL request. Search saves five statement round trips. Small loopback latency differences are noisy. These results do not establish hosted latency or production capacity.

A separate five-run checkout probe on the same local test database measured medians of **12.54 ms cold** and **0.28 ms warm**.

A previous developer measurement against the configured remote Supabase endpoint recorded a **3,229 ms** cold checkout and roughly **204 ms** warm checkout. The cold checkout alone exceeded the old three-second deadline before the first query. That is historical evidence, separate from this disposable-database run. The audit retained the existing configurable readiness deadline. It did not retest the hosted database.

## Verification results

- `uv run --locked pytest --cov=baka_chan --cov-report=term -q` passed all 55 tests with 86% statement coverage. The real model runs only for the multilingual retrieval evaluation, so unit and lexical API tests avoid redundant model loads.
- The expanded retrieval fixture found the correct first source for five answerable queries and returned no source for six unknown queries. The two additional hard negatives above returned related passages with insufficient evidence.
- `uv run --locked alembic upgrade head` and `uv run --locked alembic check` passed on the disposable database. Alembic emitted the existing PostgreSQL constraint reflection warning and reported no pending upgrade operations. Ruff lint, Ruff format, Pyright and all pre-commit hooks passed.
- A 16-request smoke on real localhost HTTP verified CORS, authentication and permissions, tenant isolation, create, edit, upload, publish, search and error responses. The separate Hindi CLI cap scenario reached `qualified` at revision 5.
- Frontend ESLint, TypeScript, Prettier and the Next.js production build passed. A localhost HTTP request served the built playground's loading shell. Browser interaction and live Clerk issuance were not observed.

## Manual review before Phase 4

1. Provision weights using the README command, start the API, and check `/health` and `/ready`. Confirm no model download occurs on the first upload. With a deliberately missing local model path, confirm basic endpoints are available and an embedding operation reports 503.
2. In the playground, sign in to a development Clerk organization. Create an agent, edit and save the draft, upload Markdown, pin the returned revision, save, publish, and search that version. Refresh, list agents and verify the published version is still present.
3. Use another development organization to open the same agent ID and expect 404. Try an edit with a member account and expect 403. Sign out or invalidate the session, and confirm a rejected session is handled. Double-click a mutation, try invalid JSON, and stop the local API temporarily to check feedback. Use disposable data.
4. Run the offline cap scenario from the README to verify the LAP offer cannot progress above its limit without explicit confirmation. In the knowledge playground, try a related unsupported question such as Saturday hours and inspect whether the returned passage actually answers it.

The verified backend is suitable for controlled Phase 4 development after review. Customer rollout still depends on live Clerk UI testing, deployment memory sizing and hosted latency checks, and grounded voice behavior on unsupported queries. The search benchmark is a small synthetic regression set, and Ollama was tested through a mocked loopback endpoint.
