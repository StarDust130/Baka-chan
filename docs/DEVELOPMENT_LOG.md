# 🛠️ Development log

## Dashboard placeholder refresh

- Simplified the placeholder after visual feedback: removed the eyebrow, badge and card, and placed the heading and centered empty state inside the dashboard content wrapper. Web typecheck and lint passed; browser tests 27 passed; API tests 143 passed and 22 skipped. Authenticated visual review remains outstanding.

- Refreshed the shared dashboard placeholder card with a status badge, responsive illustration treatment and page-specific heading. Existing descriptions and actions remain intact.
- Checks: web typecheck and lint passed; browser tests 27 passed; API tests 143 passed and 22 skipped. Visual review in an authenticated browser remains outstanding.

Record factual work only. Append entries with date, phase, purpose, changes, decisions, commands/results, human review if actually performed, and blockers. Never fabricate implementation history or test evidence.

## 2026-12-05 — Telephone voice reliability

- Purpose: remove confirmed telephone-only failures in input forwarding, refusal interpretation and the call deadline while preserving the working browser path, database work and Exotel transport.
- Confirmed causes: every queued input frame was written to Qwen separately, so a slow provider write built an eight-second backlog and ended with `input_backpressure`. The telephone route created the demo session with the browser's 30-minute deadline while the outer Exotel timeout was five minutes, so no graceful farewell ran. A terminal `end_session(declined)` or `offer_response(false)` could be accepted from a negative screening answer because nothing checked the latest caller turn.
- Input path: the single ordered writer now coalesces only frames already waiting, up to 10 frames or 32 KB per provider append, and never waits to fill a batch. Normal conversation stays an immediate single write. Provider writes remain one ordered stream; queue delay, newest-frame delay, batch shape and slow writes are logged separately. Sustained failure still terminates with `provider_timeout`; a temporary slowdown drains without replay or reordering. Queues are drained on termination.
- Intent safeguard: on telephone sessions only, a decline (`end_session(reason="declined")`, `offer_response(false)` or `accept_cap(false)`) requires explicit refusal, opt-out or goodbye evidence from the caller's completed transcript. A bare negative, missing transcript or unrelated answer returns `intent_unclear`, accepts no fact, keeps the state unchanged and requests one focused spoken clarification. A late transcript whose item ID differs from the VAD item is attached to the completed current turn. Browser behaviour is unchanged.
- Deadline: `aangan_session` accepts an explicit session budget. The telephone route derives it from `EXOTEL_MAX_CALL_DURATION_SECONDS` after socket admission, subtracts elapsed admission time plus the playback-ack grace and a one-second margin, so admission, persistence, provider setup and conversation share one deadline that still leaves room for the goodbye. Telephone sessions now run the deadline task, use a telephone-specific farewell, close the engine as `timeout` and request an Exotel playback mark for the farewell. Confirmed playback ends immediately; a missing mark waits a bounded three seconds, reports `closing_audio_unconfirmed` and still releases the call. The receipt wait is inbound-only, so browser closing timing is unchanged.
- Continuity and language: accepted LAP tool results now return the authoritative next step for `offer`, `confirm_cap` and `ask:*` stages instead of a generic acknowledgement. Dynamic continuations state that confirmed fields must not be asked again, and Hinglish sessions keep an explicit requirement for Devanagari Hindi, respectful आप and feminine grammar unless the caller requested another language.
- Diagnostics: admission logs now separate socket accept, stream admission, session setup and persistence. Reply-progress warnings include active response age and whether audio had started, distinguishing a missing reply from an active generation stall. A provider write slower than 250 ms logs `voice.provider_write_slow` with `lock_wait_ms` and `send_ms` separately, so shared-writer contention is distinguishable from socket congestion; queue delay, newest-frame delay and batch shape are logged by the forwarder.
- Checks: `ruff format --check`, `ruff check` and `pyright` passed. The full API suite ran in this environment as 248 passed and 28 skipped with 78% statement coverage; the skipped tests require `TEST_DATABASE_URL` and no PostgreSQL server is installed here, so database-backed agent, conversation, recording, retrieval and Exotel-persistence tests were not executed during this verification. Targeted voice coverage includes normal writes, a blocked first write with a queued burst, temporary slow writes, sustained write failure, queue cleanup, explicit and missing-transcript refusals, final-question handoff, telephone deadlines, confirmed farewell playback and bounded unconfirmed playback. Web typecheck, ESLint, 30 Chromium tests and the production build passed.
- Measurements: the simulated 30-frame input burst with 20 ms provider writes is coalesced into at most four ordered appends instead of 30; the test asserts fewer writes than frames and exact byte order. First-audio and reply timing were already instrumented; no live provider measurements were taken. Startup now logs `socket_accept_ms`, `stream_admission_ms`, `session_setup_ms` and `persistence_ms`, but no live provider or carrier sample is available to justify parallelising startup, so no startup reordering was introduced.
- Limitations: no paid provider request, real phone call or deployment was performed. Live Qwen latency, Indian carrier jitter, Exotel mark timing and spoken Hinglish quality remain unverified. The safeguard affects only telephone declines; active provider-response stalls still end in bounded termination because this Qwen profile cannot cancel a response safely. No commit, push or deployment was performed.

## 2026-12-05 — Telephone voice reliability follow-up

- Purpose: correct the safeguard, batching and ready-stage issues found in the previous telephone change without touching the browser path, database work or business policy.
- Intent: a terminal decline is now read against the question being answered. Explicit opt-outs and loan/offer refusals still count at every stage; a bare "no"/"नहीं" counts at `offer` and `confirm_cap`; the same word answering an eligibility question never does. Refusal phrases are targeted at the loan/offer/call, so "I don't want a callback" is not treated as a refusal.
- Transcripts: the fallback that attached an unmatched transcript to the current turn is removed. Only a transcript whose item matches the caller turn is evidence, so no other turn's words can authorize or block termination; unmatched ones remain conversation context.
- Batching: only telephone sessions coalesce queued frames, the byte limit is checked before a frame is appended (a frame that would exceed it is held for the next write and never dropped), and the browser keeps one frame per write. Order and `queued_input_bytes` accounting are unchanged.
- Language: an explicit caller request (`speak in English`, `english mein`, `हिंदी में`, etc.) is stored for the session and restated in every dynamic continuation and in the deadline farewell; the default remains Hinglish and no language is guessed from single words.
- Ready stage: the final-questions explanation is requested once, tracked to its playback receipt, and only an acknowledged playback counts as delivered. A telephone handoff is blocked once when the explanation was interrupted or never heard, then allowed; delivered explanations are not injected again and continuations say not to repeat them.
- Provider stalls: unchanged bounded termination; no cancellation event was added.
- Checks: `ruff format --check`, `ruff check` and `pyright` passed. The full API suite ran as 258 passed and 28 skipped with 79% statement coverage; the skips still require `TEST_DATABASE_URL`, and no PostgreSQL server is installed here, so database-backed tests were not executed. New tests cover offer and cap short negatives, unrelated negatives, mismatched transcripts, byte-limit batching, browser frame-by-frame writes, explicit language retention and both delivered and interrupted final explanations. No commit, push, deployment, live provider request or real call was performed.

## 2026-12-05 — PostgreSQL and dashboard read-path optimization

- Purpose: reduce cross-region PostgreSQL work and dashboard navigation latency while preserving the modular monolith, API contracts, tenant isolation, recording consent and voice behavior.
- Connections: removed the unconditional pre-ping and per-transaction `set_config` timeouts. The hosted Supabase Session Pooler (`aws-0-ap-south-1.pooler.supabase.com:5432`) was tested directly: startup-packet `options` were silently ignored and `SHOW` returned Supabase's 2 minute statement and 0 lock defaults. The fallback applies both timeouts once per physical connection with `set_config` and commits before checkout. `SHOW` returned the configured values after a fresh connect, after returning the connection to the pool and after a terminated backend reconnected; `pg_sleep(1)` failed with SQLSTATE 57014. `pool_recycle` bounds connection age, and only connections idle for 30 seconds receive a checkout `SELECT 1`. Settings `DB_POOL_RECYCLE_SECONDS` and `DB_PRE_PING_IDLE_SECONDS` were documented. `DB_POOL_SIZE` and overflow bounds are unchanged.
- Stale sessions: GET history and details no longer update rows. A bounded lifecycle task closes up to 100 stale sessions and 100 stale browser recordings per batch every five minutes, with one bounded pass at startup. Scoped Exotel recovery still uses `mark_stale`.
- Agents overview: replaced three sequential statements with one statement. Versions are aggregated as correlated JSONB, usage uses a window count over all active agents, and version ordering is restored in Python before serialization.
- History: page rows and totals now share one statement, including out-of-range empty pages. Search, filters, ordering, totals, pagination and owner scope are unchanged. An optional owner-scoped `organization_id` filter supports the dashboard demo lookup.
- Analytics: the response shape is unchanged, but metrics are projected to `response_observations`, `persistence_failed_attempts` and `average_response_latency_ms`. Response observations retain only the three fields rendered by the UI.
- Transport and frontend: enabled gzip for responses over 1 KB. Added a bounded user/org/session/API-keyed resource cache with request deduplication, stale-while-revalidate, manual refresh, access-loss clearing and mutation invalidation. Conversation logs, analytics and Studio use it; dashboard home now requests recent calls and the latest demo call in parallel instead of a sequential second search.
- Index: added partial index `ix_conversations_browser_recording_pending` on `(ended_at) WHERE channel = 'browser' AND recording_status = 'pending'`. Local `EXPLAIN (ANALYZE, BUFFERS)` reduced the stale recording scan from about 928 buffers and 3.65 ms to 1 buffer and 0.07 ms with no matching rows.
- Checks: `ruff format --check`, `ruff check` and `pyright` passed. The full API suite passed 260 tests with 85% statement coverage against a disposable migrated PostgreSQL database, including simulated browser, Exotel and voice runs. Alembic upgraded, downgraded and re-upgraded `0007_conversation_maintenance` on the disposable database. Web typecheck, ESLint, 30 Chromium tests and the production build passed. A forced-refresh regression test failed before the cache fix with a third request after one manual refresh; it passes after the fix.
- Benchmarks: local synthetic dataset of 3,080 conversations and 12 agents, 30 samples. Health 0.86 ms with 0 SQL; agents overview 13.57 ms with 1 SQL (formerly 3 queries plus pre-ping); conversation history 12.54 ms with 1 SQL (formerly 5 statements); analytics 60.58 ms with 1 SQL and 651,376 bytes (26,325 gzip bytes); details 5.58 ms with 1 SQL. Through a local 120 ms one-way delay proxy: agents 441 ms, history 380 ms, analytics 899 ms (previously about 1.44 s) and details 372 ms (previously 864 ms). A cached dashboard fixture render measured a 16.9 ms median across five samples with no network request; this excludes Next.js route transition cost.
- Limitations: the synthetic dataset and local delay proxy do not represent Heroku-to-Mumbai latency. The hosted Supabase Session Pooler accepted the per-connection timeout fallback, but endpoint targets remain unverified on the hosted stack. With the default 30 second idle threshold, an administratively killed recent connection failed the first checkout and recovered on the next; `DB_PRE_PING_IDLE_SECONDS=0` recovered immediately at the cost of a checkout round trip. The benchmark table is small and not a production capacity test. No commit, push or deployment was performed.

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

## 2026-12-02 — Phase 4 voice playground

Added an organization-scoped voice WebSocket, Qwen realtime tool proposals, server-selected speech and streaming synthesis, and a browser audio worklet with session diagnostics. The English support probe exercised a pinned FAQ and correctly withheld an unsupported Saturday answer even though retrieval found a related passage. The first live LAP attempt streamed part of the greeting before a provider synthesis disconnect. The phase remains in progress pending language and audio acceptance. See the [Phase 0–4 audit](AUDIT_PHASES_0_4.md).

The sequential full suite passed 79 tests with 84% coverage, and five Chromium worklet tests passed. The live LAP retry reached the offer and first eligibility question. The callback guard now treats equivalent spoken and numeric time spellings the same, and a live retry reached the simulated callback outcome. The two measured English support replies took 3.69–4.64 s from provider VAD end to the first audio sent by the API.

## 2026-12-02 — Phase 0–4 audit and native Qwen

The playground now has two entry points. The packaged Aangan agent uses the same session engine as a published custom agent. Added Clerk lease renewal with a strict principal match. Fixed a same-evidence correction that could leave a conflicting fact confirmed. The native voice path uses one Qwen realtime WebSocket and checks the completed audio transcript before releasing PCM. Search-only turns and clear Aangan decisions skip the extra proposal generation. Added frontend CI. Live synthetic runs and remaining acceptance risks are recorded in the [audit report](AUDIT_PHASES_0_4.md).

## 2026-12-03 — Loan demo integration

Fast-forwarded main to include the new UI and connected `/demo/loan-agent` to the authenticated Aangan voice session. Removed the old playground controls, kept the shared audio transport, and selected automatic language detection. Interrupted or unverified replies now recover with a bounded retry or a visible notice. In a short synthetic live Qwen session the greeting and two English turns produced verified audio, with 2,513 ms and 1,621 ms from detected speech end to first API audio. This is not a human listening test. The full backend suite passed 102 tests, and 10 browser fixture tests passed. See the manual guide for setup and remaining acceptance.

## 2026-12-03 — Public Aangan conversation recovery

The guest demo now starts the packaged Aangan agent without Clerk. Each worker caps public starts and simultaneous calls. Private endpoints retain Clerk authentication. The public socket sends audio and sanitized call events. Development diagnostics show detected speech, completed turns and time to browser render.

Live traces confirmed that microphone packets reached Qwen and VAD closed turns. “Yes, I am interested” was transcribed correctly but fell outside the offer confirmation phrases, while one unhinted Hindi sample was transcribed in Chinese. The verification gate also withheld a clarification after Qwen changed its wording. Added stage-specific explicit consent and shorter repeat prompts. Unsupported inputs cannot advance loan state.

The final actual public page run used Chromium with synthetic microphone audio and live Qwen. One utterance interrupted the greeting and the same socket delivered three complete replies. Browser event-to-render latency was 2,545 ms, 1,726 ms and 3,542 ms. This excludes sound-device latency and does not verify human Hindi or Hinglish conversations. Backend tests passed 104 cases, and browser fixture tests passed 10.

## Public Aangan conversation retest

Brave with synthetic spoken answers and live Qwen completed an 11-turn English LAP call, including explicit cap acceptance and validated handoff. Stage-specific identity cues and directly validated numeric replies fixed two observed progression failures. Median fixture end to browser render was 4.54 s. A separate interruption led to a confirmed demo callback. Automatic Hinglish recognition failed and requested clarification. Physical pronunciation and acoustic timing remain open.

## Public Aangan checklist audio delivery

The adapter now streams native audio for checklist questions after the applicable tool result. Opening, offer, cap and terminal statements retain transcript verification. Rejected audio shows the intended message in the browser without another generation. A short Brave session with synthetic microphone speech and live Qwen rendered two checklist replies. Provider speech-stop notification to worklet render took 1.61–1.72 s. The microphone fixture end to worklet render took 2.85–2.94 s. A separate attempt showed the text fallback after a checked offer reply failed verification.

## Public voice demo prompt and language choice

Asha’s runtime prompt now uses the pending field and confirmed state for conversational checklist replies. Explicit short language choices update the active call without a tool proposal. The demo shows playback status instead of spoken text. Focused tests cover language switching while preserving identity state. Live delivery and latency for this prompt await microphone verification.

## Public Aangan playback and idle handling

The first PCM packet bypasses the playback pacing delay. Streamed replies preserve Qwen’s final audio transcript internally after forwarding the PCM. Supported explicit language requests retain their preference on the same session. The API waits for the estimated playback end and then allows 12 seconds for speech. It issues one audible follow-up and closes with a distinct silence reason after a second unanswered interval. An audio failure shows a playback notice and does not start that timer.

Live Qwen through Brave rendered the idle follow-up 13.4 seconds after the greeting finished, then rendered the farewell. The qualification attempt rendered audio through the ₹75 lakh cap. The synthetic cap response was transcribed as an unrecognized fragment and the cap stayed unconfirmed. Three checklist replies reached browser render about 3 seconds after the synthetic source ended.

## 2026-12-03 — Native Qwen speech-to-speech transport

Replaced the mandatory text-proposal, approved-wording and transcript-verification voice pipeline with Qwen native speech-to-speech. `server_vad` now creates ordinary replies automatically; normalized PCM is forwarded to the browser immediately. Qwen function calls are correlated to the caller turn, checked against the latest transcript, permissions, revision and reducer evidence rules, returned as a `function_call_output`, and followed by one continuation. The validated result carries the stage, outcome, confirmed and missing fields and a safe next question. Tool-driven eligibility and terminal statements are spoken only after the backend result. The opening, ordinary replies and offer questions are no longer withheld for a matching transcript.

The prompt now contains the offer facts, voice style, stage and tool guidance so ordinary questions need no retrieval. Silence uses Qwen `idle_timeout_ms` at 12 seconds: one natural check-in, then a short goodbye and a `silence` end reason. Interruption marks the playing response stale, drops late PCM and emits `output_finished`; Qwen cancellation remains speech-driven. A browser interrupt additionally clears local playback. Late caller transcripts can apply a deterministic decision only while their turn is current, and a response whose start event is missing is recovered from its audio or completion event. Repeated successful replies without audio emit an `audio_unavailable` notice and end with a `failure` reason, distinct from caller silence. A local terminal watchdog and provider usage limits bound the session.

Commands and actual results: Ruff lint, Ruff format check and Pyright passed for the changed source and tests. `uv run pytest -q` from `apps/api` passed 92 tests and skipped 14 PostgreSQL-marked tests because `TEST_DATABASE_URL` is not configured; the focused voice engine suite passed 26 tests. No paid provider call was made for this revision and no human listening review was performed. Real microphone, Hindi/Hinglish recognition, acoustic interruption timing, provider echo cancellation and sustained load remain acceptance checks. Phase 4 stays in progress until the browser microphone test passes.

## 2026-12-03 — Phase 4 final reliability

The previous voice prompt asked about identity and language together. Decision tools also required a model-generated quote that could differ from the server transcript. The opening now asks one identity question, and the current turn's final transcript independently supports or rejects the typed proposal. Function outputs report the actual stage and revision, confirmed values, missing or tentative fields, rejection reason and next step. Rejected turns receive a clarification response, and late results from interrupted turns cannot advance the next turn. The eligibility reducer and simulation limits are unchanged.

The public demo now allows up to 30 minutes, warns at about one minute remaining and reserves the final 12 seconds for Asha's goodbye and bounded playback drain. Voice usage limits, turn limits, expiry, provider errors and browser offline status surface separately. Brief upload stalls drop new microphone frames at the existing queue cap and resume when it clears.

The focused API run passed 54 tests and skipped one PostgreSQL-marked test. The full API run passed all 115 tests against a disposable local PostgreSQL 16 instance with pgvector and cached embeddings. Alembic upgrade, Ruff lint and format and Pyright passed. Chromium passed 13 browser fixtures using the installed executable. The reported real-microphone failure log was unavailable in the workspace. Earlier local voice logs predate the reported failure. The reproduction and fix were verified with fixtures, with no paid provider call. Human listening is still required to confirm that Qwen follows the new tool continuations and completes the timed goodbye.

## 2026-12-03 — Step 1 voice acceptance follow-up

The microphone limiter used a monotonic token bucket, but replenished it at exactly the nominal 32,000 bytes per second. It now admits 33,600 bytes per second with a 64,000-byte burst, validates each PCM frame before forwarding, and uses the existing session deadline for the cumulative bound. Offline timing simulation covers 30 minutes at 2% clock drift with 600 ms batches and rejects sustained flooding. The latest four-minute failure log was unavailable, so the exact drift and scheduling pattern of that call is unknown.

A bare decision answer now needs a matching question from the preceding audible assistant response and its current caller turn. Assistant transcripts supply this evidence only for contextual business answers and do not delay PCM playback. An absent or unclear question can require clarification. Explicit spoken language preferences persist through instruction updates. The built-in public demo starts in Hinglish and leaves ASR in automatic detection. Explicit English and Hindi starting modes retain their existing `en` and `hi` hints. EmpirioLabs' language documentation lists those values for its Qwen ASR presets. Physical recognition and question attribution still need microphone acceptance.

The existing retry controls now show separate messages for browser offline status, upload instability, provider disconnection, microphone access failure and demo expiry.

Focused API Pytest passed 61 tests and skipped one PostgreSQL-marked case. Full API Pytest passed all 122 against disposable PostgreSQL 16 with pgvector. The Chromium browser suite passed all 13. Ruff, Pyright, ESLint, TypeScript and diff checks passed. No paid provider call or human listening test was run.

## 2026-12-03 — Model-led voice simplification

The shared runner applies typed model tool calls to the completed caller turn and the existing policy reducer. It no longer waits for a transcript, matches spoken phrases, or derives actions from ASR. The model owns interpretation, conversational clarification and language preference. Confirmation, cap consent and handoff remain explicit policy steps. The provider adapter negotiates semantic VAD and the runner requests a continuation once the tool result and response completion arrive. The 30-minute deadline, final playback drain, microphone limiter and connection messages remain in place.

Focused Pytest passed 53 tests with one PostgreSQL skip. The full run passed all 110 tests against disposable PostgreSQL and pgvector. Ruff lint and format, Pyright and diff checks passed. Phrase-matching fixtures were replaced by structured acceptance, stage and transcript-independence regressions. No paid call or microphone listening test was run.

## 2026-12-03 — Stalled replies and connection status

A response could hold the session open while the runner waited for audio or completion events. A 12-second provider progress deadline now bounds that wait. The runner can retry an empty reply after the provider confirms it ended, within the existing retry cap. A reply that remains pending ends with a provider timeout so a second response cannot overlap it. After playback, 15 seconds without caller speech or pending work triggers one natural check-in. Caller speech cancels the wait. The call deadline and farewell drain still apply.

The public prompt retains Hinglish until a customer asks for English or confirms the preference. The browser samples round-trip time against the voice WebSocket every five seconds. Two consecutive slow or missing samples mark the connection unstable. The probe bypasses model inference, so a delayed model reply uses its own message.

The full backend suite passed all 114 tests against disposable PostgreSQL and pgvector. Chromium passed all 14 browser fixtures. The reported 29-second cancellation could not be matched to a local log, and this revision made no paid provider call.

## 2026-12-03 — Restore the qualification-tested voice baseline

Restored the baseline response lifecycle, terminal watchdog and tool continuation rules. Removed the subsequent general stall deadline and cancellation retry. The public demo now requests one contextual follow-up per silence period, six seconds after a matching browser playback drain receipt. Caller speech, new output and demo expiry cancel the wait. The prompt retains everyday Hinglish until the caller requests or confirms English. The existing browser-to-API round-trip probes drive a compact, accessible green, yellow or red signal icon.

Focused Pytest passed 51 tests with one PostgreSQL skip. Full Pytest passed all 113 against disposable PostgreSQL with pgvector, and Chromium passed all 14 browser fixtures. Ruff, Pyright, ESLint, TypeScript, Prettier and diff checks passed. No live microphone test or paid provider call was made.

## 2026-12-03 — Sales handling and first-reply reliability

The LAP policy records confirmed unemployment or no current income as ineligible. A clear refusal is declined. Repeated diversion without a confirmed refusal or disqualifying fact is incomplete. The prompt covers feminine Hinglish, one clarification for an unusual answer, and an opportunity for a relevant question during a welcome wrap-up. A confirmed terminal outcome still receives the bounded farewell and playback drain.

The reported 38-second trace was unavailable. Two older synthetic calls showed about 2.9 and 3.7 seconds from source speech end to browser render, including 0.9–1.0 seconds before VAD stop. Those figures are from an earlier revision. Current diagnostics track VAD stop to provider PCM, provider response creation to first PCM, adapter PCM receipt to browser send, tool execution and result delivery, browser packet-to-render time, and estimated audible time using the browser's reported device latency. WebSocket round-trip health stays separate. First PCM now precedes the diagnostics message. Browser preroll, PCM pacing and VAD were preserved.

The runner bounds a required first reply at 12 seconds. It can retry a provider-confirmed empty cancellation once without replaying a completed tool. It reports a provider timeout if upstream remains open without first audio. The optional follow-up after caller silence keeps its separate timing. The multi-turn qualification fixture covers cancellation after a saved tool result, successful handoff and farewell playback. Live listening is needed to assess the 1–2 second target.

Focused Pytest passed 84 tests with one PostgreSQL skip. Full Pytest passed all 125 against disposable PostgreSQL with pgvector. Chromium passed all 14 fixtures. Ruff, Pyright, ESLint, TypeScript, Prettier and diff checks passed. No paid provider or physical microphone test was run.

## 2026-12-03 — Phase 4 Part 1 voice runtime

The audio sender owns browser pacing and uses a bounded queue. The first frame of an idle playback stream goes out immediately. An eight-second synthetic PCM burst can be interrupted and cleared without waiting for playback, and a tool result can return while that burst is queued. The completion marker follows the last PCM packet. The queue reports an explicit backpressure failure at its cap.

Caller speech retires old playback and uses EmpirioLabs Qwen's documented speech-driven interruption. The browser interrupt clears playback immediately and discards later packets for the retired response. EmpirioLabs rejects explicit `response.cancel` and conversation truncation for this model. This revision retains semantic VAD and the existing wire formats. [EmpirioLabs Realtime Voice API](https://docs.empiriolabs.ai/realtime)

The persistent prompt uses stable guidance. Tool results and continuations carry validated state, and the continuation skips facts already confirmed. Asha can give one short acknowledgement during slow lookups. Genuine silence uses the six-second browser drain timer. A separate 12-second progress deadline bounds both missing first audio and mid-stream provider stalls. Tool execution retains its eight-second deadline. Native speech remains prompt-guided, so audible eligibility and qualification claims need listening acceptance.

Ran `uv run --locked pytest -q tests/unit/test_voice_engine.py tests/integration/test_voice_route.py` and `uv run --locked pytest -q` against disposable PostgreSQL with pgvector after `alembic upgrade head`. Focused Pytest passed 63 and full Pytest passed 132, with zero skips or failures. Both runs reported the existing Starlette TestClient deprecation warning. Ruff format and lint, Pyright and `git diff --check` passed. The default Playwright command could not find its pinned Chromium. The same 14 browser fixtures passed using `CHROMIUM_EXECUTABLE` with the locally installed headless Chromium.

The acceptance gate is a real browser microphone call. Measure ordinary and tool-based latency, interrupt during audible playback, confirm natural Hinglish and language retention, and listen for repeated questions and wording before and after qualification or disqualification. No live provider session or physical microphone acceptance was run for this change.

### Provider comparison and session budget

An authorized synthetic test compared turn detection on the actual EmpirioLabs Qwen endpoint. The first harness connection replayed buffered silence in a burst and hit the local microphone rate limit before caller speech. With realtime framing, `semantic_vad_ec` accepted the configuration but emitted no speech-start or commit for the 1.29-second synthetic identity answer. `server_vad` detected and committed the same answer. All 496 microphone frames in that run reached the adapter's upstream send path. Identity verification was accepted, and the model presented the offer without another introduction. The adapter now uses `server_vad` with the provider's default timing. A commit can recover a missing speech-start event.

The live server VAD run measured 1 ms to send the identity tool result, 313 ms from continuation start to first generated PCM, 1,805 ms from provider speech stop to first PCM, and 0 ms ingress-to-send at millisecond resolution. Including the pause before provider speech stop, fixture end to first PCM was 3,210 ms. The harness ended while the offer drained and did not verify a later Hinglish turn or acoustic barge-in. The opening and first tool-backed turn used 12,524 reported tokens across three responses. That sample explains why input context can accumulate quickly. It does not establish the budget needed for 30 minutes. The configurable default is now 300,000 tokens. Reaching the limit stops new audio input and continuations and preserves queued playback before closure.

Added regressions for commit recovery, sending tool results and requesting continuations independently of browser telemetry, and draining playback when the token cap is reached. The focused API suite passed 65 and the full API suite passed 134 after the disposable PostgreSQL migration, with zero failures or skips. Ruff format and lint, Pyright and the whitespace check passed. Physical microphone acceptance and sustained session usage remain open.

All 14 Chromium browser fixtures passed with the installed headless Chromium selected through `CHROMIUM_EXECUTABLE`.

## 2026-12-03 — Refusal guidance

Aligned the voice prompt on calling end_session for a clear refusal or request to end at any stage. Added guidance for unrealistic loan amounts and questions about an unknown minimum. Simulated end_session calls at identity, offer and screening stages were accepted and closed after goodbye audio. The reported rejection payload was unavailable, so its exact cause remains unverified. Focused voice tests passed 48 and the full backend suite passed 137 against disposable PostgreSQL. Real microphone acceptance remains pending.

### 2026-12-03 — Authenticated loan demo

The loan demo page remains public, but Start Call now sends signed-out users through Clerk and returns them to the demo. The authenticated demo WebSocket verifies a Clerk user and session before provider setup, applies the existing demo limits, and retains the verified user ID in memory. It obtains a display name from verified claims or a bounded Clerk user lookup; when no safe name is available it uses “the account holder”. No session persistence was added. Token renewal cannot switch users or sessions. The anonymous public voice endpoint remains available for existing integrations; restricting that separate endpoint is outside this change.

Checks: API `pytest -q`: 131 passed, 14 skipped (PostgreSQL not configured); Ruff passed; Pyright passed. Web typecheck passed. Browser tests using installed Brave: 12 passed, 2 failed; demo fixtures still target the previous anonymous UI and lack the new Clerk client fixture. Web lint reports two existing orb ref-mutation errors in the unfinished UI. No live Clerk or paid provider calls were made.

### 2026-12-03 — Demo sign-in confirmation

Signed-out callers now see a lock on Start call and a mascot confirmation dialog before the existing Clerk redirect. Signed-in calls use the existing voice path. A temporary simulated-browser check passed both dialog confirmation/Escape and authenticated connection (2 passed). Web typecheck passed. API full suite: 131 passed, 14 skipped without PostgreSQL. The existing full browser suite retains two failures in fixtures for the older anonymous demo UI.

### 2026-12-03 — Voice authentication renewal

The browser bypasses Clerk's token cache at setup and on every WebSocket renewal request, including requests before readiness. Retries for token retrieval errors are bounded. The server requests renewal 25 seconds before expiry, verifies tokens alongside audio ingress, and asks again after a short delay when Clerk verification is unavailable or a verified token does not extend the lease. Each lease permits three requests. Only a verified later expiry for the same principal extends it. Structured renewal events contain status and expiry timestamps without credentials.

Focused checks passed (31 API tests, one PostgreSQL-dependent skip, and two Brave tests). The full API suite passed (135 passed, 14 PostgreSQL-dependent skips), along with Ruff and Pyright. A live three-minute Clerk call was unavailable because the browser access host did not provide an authenticated session.

Frontend typecheck passed. Full Brave suite: 13 passed, two existing anonymous-demo fixtures timed out waiting for Start call.

### 2026-12-03 — Step 3 conversation persistence and recordings

Authenticated calls now write owner-scoped session records with bounded transcript and event snapshots, validated outcomes, and observed usage and latency. Audio recording is opt-in and mixes the existing microphone and rendered playback in the browser. The authenticated recording API uses private Supabase Storage and keeps recording status separate from call status. The anonymous demo remains available and does not create saved conversations.

Applied migration `0005_conversations` to a disposable PostgreSQL 16 / pgvector database. `alembic check`, Ruff, Pyright and frontend typecheck passed. The full API suite had 155 passes and one failure: the existing bilingual retrieval test requires FastEmbed weights that were absent locally. The full Brave suite had 18 passes, including MediaRecorder playback decoded for both speakers, mute, interrupted output, token renewal, partial upload retry, and unsupported capture. Storage requests were simulated. A live Clerk/Qwen call and playback from a hosted Supabase bucket were not exercised. Setup and limitations are in `DATA_MODEL.md`.

### 2026-12-03 — Realtime voice and recording regression

Compared pre-Step 3, Step 3 with recording disabled, and Step 3 with recording active on the same simulated PCM schedule. All three rendered all 300 ms in order but inserted a 38 ms gap after the same roughly 75 ms chunk delay. The revised worklet rendered the same sequence with a 16.7 ms gap and kept receive-to-render at 32 ms. No unexpected interruption occurred. The browser fixture isolates playback and recorder overhead from persistence and real provider behavior. Provider and browser telemetry now expose separate phase timings. The 11 ms and 9580 ms values supplied for a shared turn cannot be retrospectively assigned to response purposes with the old telemetry.

Configured Supabase PostgreSQL reported revision `0005_conversations`, TLS, and a direct IPv6 endpoint. A read-only cold-connection probe reproduced a timeout during checkout under the former two-second boundary. Persistence now coalesces writes, commits a terminal snapshot atomically, and records failed phases. An isolated PostgreSQL regression exercised live WebSocket audio while admission was held. The pinned multilingual FastEmbed model is provisioned locally, and the bilingual retrieval test passed.

Created the missing private hosted `call-recordings` bucket. A synthetic WebM sent through the local recording API with an isolated database and test identity returned 200 twice, retained the expected object reference, downloaded byte-for-byte through signed playback, and returned 404 for another owner. The synthetic object was removed. Browser recording tests additionally exercised two-speaker audio, mute, interruption, renewal, missing MediaRecorder, and upload retries. Hosted storage smoke did not use a live Clerk or Qwen session.

Backend: 159 passed in isolated PostgreSQL with the pinned model. Chromium: 23 passed. Ruff, format check, Pyright, frontend typecheck, and diff whitespace check passed. Live acoustic quality and provider timing remain to be checked with the steps in `TESTING.md`.

### 2026-12-04 — Require sign-in for Asha calls

The public Asha page now waits for Clerk and opens a confirmation dialog for signed-out visitors. Call startup uses the authenticated socket only, and the legacy anonymous Asha socket rejects connections before provider setup. The sign-in action uses the existing demo return route.

Isolated PostgreSQL suite: 157 passed. Ruff, Ruff formatting, Pyright and frontend typechecking passed. Frontend lint reported two existing dashboard warnings and zero errors. The Chromium suite passed the sign-in gate, authenticated voice and recording checks. The jitter benchmark reported an extra 2 ms gap in a different variant on the full run and focused rerun. Live Clerk sign-in was not exercised.

### 2026-12-04 — Conversation quality: policy farewells

The realtime driver now preserves accepted outcomes while allowing one farewell retry for empty or tool-only replies. Automatic policy shutdown waits for a matching browser drain receipt or closes with an unconfirmed goodbye notice at the deadline. Manual hangup remains immediate. Simulated provider tests cover tool-only recovery, silent exhaustion, manual hangup, and acknowledgement for decline, disqualification, and handoff.

Backend: 160 passed on disposable PostgreSQL. Ruff, formatting, Pyright and frontend typecheck passed. Chromium: 21 passed, with the existing jitter benchmark and its active-recording subtest failing on an extra 2 ms underrun. Live EmpirioLabs farewell behavior was not verified.

### 2026-12-04 — Conversation review and Analytics V2

The review workspace uses an owner-scoped history projection, server-side search and filters, and a small identity-scoped detail cache. The recording waveform is decoded on user request. Transcript synchronization requires explicit recording-relative cues and keeps historical transcript completion timestamps separate. The current capture pipeline does not supply those cues, so the synchronization test uses known offsets. Signed-in demo users can open their own review pages without selecting a workspace. Post-call links appear after the API confirms the conversation's terminal save.

Analytics uses one bounded owner-scoped request. New voice telemetry retains observed per-turn backend audio latency and ingress-to-send time. Persistence tracking describes saved calls and cannot count unsaved rows. Failed writes, missing metrics and incomplete coverage are identified separately. Two transparent GIFs and static PNG alternatives represent recording review and analytics.

A local HTTPX ASGI harness used disposable PostgreSQL, a fixture Clerk signing key and seven warm repetitions after disposing the pool for a cold sample. The historical analytics waterfall replayed one list and 24 details in groups of four. The optimized request returned nearby rows from both seed runs, so payload sizes and timing samples are directional, not a matched load test.

| Path | Previous cold / warm median | Updated cold / warm median |
| --- | --- | --- |
| History | 76.47 / 25.83 ms | 51.01 / 9.65 ms |
| Detail | 109.47 / 13.51 ms | 22.28 / 8.81 ms |
| Analytics | 298.96 / 221.00 ms | 19.98 / 7.32 ms |

Example warm history phases from Server-Timing were 0.35 ms Clerk verification, 1.78 ms database initialization, 2.94 ms reconciliation, 1.50 ms query, and 0.27 ms response model preparation. Database initialization includes checkout, connection health and transaction setup. The test excludes production network transit, remote Clerk key fetch, Supabase pooler timing and full browser rendering. The history EXPLAIN probe with sequential scans disabled confirmed the existing owner/start index can serve the descending query (0.038 ms execution on the seed data). This is an index compatibility check on a small table. The old analytics requests transferred 47,670 bytes and the new request 51,108 bytes with more seeded rows. The new projection excludes transcripts, facts and execution events. No pool or transaction safety setting was changed.

The jitter fixture now schedules arrivals on the audio clock to avoid Node and Chromium clock drift. It retains all original gap and audio continuity assertions. Recovery holds a small reserve after a verified underrun so brief scheduling drift does not immediately starve playback again. The focused run preserved all 300 ms at the probe, with one 19.33 ms gap in each recording mode.

Final local checks: 161 backend tests and 26 Chromium tests passed, including both jitter regression assertions, owner isolation, the saved call notification, audio decoding, authorized download byte equality, and measured versus historical analytics. Ruff lint and formatting, Pyright, ESLint, frontend typecheck, and the Next.js production build passed.

### 2026-12-04 — Live demo regression follow-up

Removed the conflicting prompt sentence that told Asha a natural goodbye did not end the call, while the higher-priority rule required `end_session` for that same goodbye. The Hinglish guidance now consistently requires Devanagari for Hindi words, English speech for amounts and durations, English business terms, and feminine grammar. The built-in terminal continuation already disables tool execution and waits for the matching browser playback drain; the simulated voice-engine and Chromium tests continue to cover that lifecycle.

The demo page, Conversation Logs, and Analytics now all depend on `NEXT_PUBLIC_BAKA_API_URL`; the demo no longer substitutes a localhost URL. API client errors distinguish missing configuration, an unreachable backend, collection/analytics endpoint 404s, authorization failures, and missing individual conversations. Local probes confirmed `/api/v1/health` and `/api/v1/ready` return 200, the migration is `0005_conversations`, and both registered conversation routes return the expected 401 without a Clerk token. The authenticated rows and analytics payload could not be checked without a live Clerk browser session. No live Qwen call was made, so generated Hindi/Hinglish pronunciation and a real-call farewell remain unverified.

Focused voice tests: 52 passed before the final prompt example correction. Full backend suite: 140 passed, 22 PostgreSQL-marked tests skipped, one existing Starlette/httpx deprecation warning. Chromium: 27 passed serially. An earlier unrestricted rerun hit three timing flakes; the serial rerun passed all tests. Ruff lint/format, Pyright, ESLint, frontend typecheck, and Next.js production build passed. Browser access through the local UI automation host was unavailable, and no paid provider call was made.

### Voice reliability follow-up

The Hinglish demo now sends the initial Hindi ASR hint separately from the agent's speaking instructions. Failed transcription events mark capture incomplete. Text that appears inconsistent with English or Hindi is saved with an uncertainty marker and excluded from the backend's remembered dialogue. Provider language is retained when present. The hint's effect on mixed speech still needs an audio comparison on EmpirioLabs.

The driver retains a required tool continuation while another provider reply is outstanding. When that reply finishes, the driver can resume the continuation without replaying the tool. Confirmed failures without audio use the bounded empty reply recovery. A request whose status is unknown gets a short grace period and a browser notice. A genuine disconnect still ends the session.

Persistence timings now distinguish driver connect, pool acquisition including pre-ping, transaction timeout setup, snapshot preparation, SQL and commit. These timings do not separate network transit from pool health checks. Local configuration points to a direct Supabase endpoint via Psycopg. Hosted latency improvements have not been measured.

A single disposable PostgreSQL probe measured 13.77 ms for a cold driver connection, 5.67 ms for the remaining pool acquisition and 1.27 ms for transaction setup. Warm acquisition and transaction setup measured 0.57 ms and 0.95 ms. These local samples validate the timing boundaries. They do not reproduce the hosted delay.

The full backend suite passed 165 tests with disposable PostgreSQL at migration head. Chromium passed 27 tests. Ruff, Pyright, ESLint, frontend typecheck and the production build passed. Live Qwen accuracy, mid-call ASR language updates and hosted checkout latency still need provider and environment verification.
### Demo identity follow-up

Reviewed the existing Clerk demo admission, sign-in return path, session ownership, and prompt name injection. The name validator now accepts Unicode combining marks used in Hindi names and rejects control characters and non-name characters; the voice prompt identifies the name as data. Existing voice and persistence changes were retained. The authenticated demo call requirement differs from the original anonymous demo requirement; see DECISIONS.md.

Focused voice route checks: 8 passed, 2 PostgreSQL-dependent skipped. Full backend suite: 143 passed, 22 PostgreSQL-dependent skipped; one existing Starlette deprecation warning. Browser suite: 27 passed. Ruff lint and format checks passed for changed Python files. A live Clerk sign-in, paid provider conversation, database save and recording upload were not exercised.
# Landing navigation and mobile drawer

- Follow-up: simplified the mobile drawer trigger and removed its opacity transition to avoid a misleading focused X and a potentially invisible drawer. TypeScript and lint passed; browser tests 27 passed; API tests 143 passed and 22 skipped. Mobile device verification remains outstanding.

- Updated landing navigation to show a dashboard link for signed-in users and retain sign-in links for signed-out users. Kept the dashboard mobile drawer mounted and removed backdrop blur to reduce opening work.
- Checks: web TypeScript and ESLint passed; browser suite 27 passed; API suite 143 passed, 22 skipped. The navigation changes still need a manual mobile and signed-in browser check.


## Phase 6.0 — Exotel connectivity proof (2026-12-04)

Added an isolated, disabled-by-default Voicebot WebSocket echo route. It checks Basic credentials and account/stream metadata, accepts documented raw 16-bit PCM at the configured sample rate, bounds session duration and process-local concurrency, echoes buffered audio and tracks playback marks. It does not use the voice engine, persist audio, call a model or place calls. Incoming 320-byte multiples are allowed because Exotel describes approximately 100 ms input frames while its 3,200-byte minimum is inconsistent with 8 kHz 100 ms PCM; outgoing chunks meet the published minimum. Trailing audio smaller than 3,200 bytes is discarded on termination.

Checks from `apps/api`: focused telephony and voice regression tests: 91 passed, 4 skipped; full `pytest -q`: 151 passed, 22 skipped; Ruff lint and format checks passed; Pyright reported zero errors. The skips include tests requiring a configured PostgreSQL test database. The initial focused run failed because an integer Literal did not parse the existing environment string; this was corrected and the checks above rerun. A Starlette TestClient deprecation warning remains.

No deployment, Exotel API call, outbound call or telephone test was performed. AgentStream entitlement and live bidirectional audio are unverified. Authentication uses shared credentials; caller metadata has no independently verified signature, so it cannot establish an approved-caller identity. Restrict the provider flow to approved callers where available. The one-connection lock is per process; use one Heroku web dyno and one worker for this test. The application checks message size after the ASGI server receives a frame, so the server/proxy transport limit also matters. Exotel documents Voicebot WSS Basic authentication and protocol at https://support.exotel.com/support/solutions/articles/3000108630-working-with-the-stream-and-voicebot-applet and https://developer.exotel.com/docs/agentstream/websocket-protocol.

### Phase 6.0 live initialization diagnostics

A user-reported live call reached the local endpoint via Cloudflare Tunnel and passed WebSocket authentication, but was rejected before audio; the original logs did not identify which initialization check failed. Compared the parser with Exotel's published AgentStream protocol. Its connected/start examples do not establish a mismatch, so no protocol or authentication checks were relaxed. Added named rejection reasons, individual start-validation failures, allowlisted metadata field names and safe format classifications, plus account SID match status. Unknown field names and values are not logged, to avoid exposing untrusted content. Account comparison now handles non-ASCII input safely. Added regression tests for multi-field failures and log sanitization. Live metadata and a subsequent telephone result remain outstanding.

Checks from `apps/api`: focused Exotel and voice tests 93 passed, 4 skipped; full suite 153 passed, 22 skipped; Ruff lint and format checks passed; Pyright zero errors. A Starlette TestClient deprecation warning remains. No provider call or deployment was made during this change.

### Phase 6.0 — Exotel PCM metadata correction

A live initialization reported matching account SID and 16 kHz, but rejected encoding and bit rate. Exotel's protocol example specifies `audio/x-raw` / `16`, while its Voicebot example specifies `raw` / `128` at 8 kHz and describes raw/slin PCM. The test route now accepts those documented PCM aliases and treats `16` as the documented bit-depth representation or validates kbps as sample rate × 16 / 1000. Numeric and decimal-string representations are supported; unknown codecs and inconsistent rates remain rejected. Development diagnostics expose bounded numeric format metadata and recognized codec names only. Actual live metadata values were not included in the report, so a new call is needed to confirm the fix.

Checks from `apps/api`: Exotel integration tests 21 passed; full suite 164 passed, 22 skipped; Ruff lint and format checks passed; Pyright zero errors. Starlette TestClient reported its existing deprecation warning. No live call or deployment was performed during this change.

### Phase 6.0 — AgentStream transport metadata

Reviewed the Exotel echo server, Pipecat serializer, Exotel StreamKit example and AgentStream protocol. StreamKit shows `encoding=base64` and `bit_rate=128kbps` at 8 kHz; the protocol describes the underlying media as mono PCM16. The endpoint now accepts that transport label and a rate-matched `kbps` suffix, retains the documented PCM aliases, and rejects inconsistent rates. Incoming PCM is checked for 16-bit sample alignment rather than an assumed 320-byte packet boundary; output remains buffered to the documented chunk sizing. Temporary format metadata diagnostics were removed; sanitized rejection reasons remain. The 16 kHz `256kbps` case is an inference from PCM16 and is regression-tested, not yet confirmed by a live call.

Checks from `apps/api`: Exotel tests 25 passed; full suite 168 passed, 22 skipped; Ruff lint and format checks passed; Pyright zero errors. The existing Starlette TestClient deprecation warning remains. No telephone call or deployment was made during this change; bidirectional audio remains unverified.

### Phase 6.0 — Successful live Exotel echo (2026-12-04)

The supplied results from an inbound Voicebot call through Cloudflare Tunnel
show successful WebSocket authentication and account and stream validation.
Exotel reported 16,000 Hz and `bit_rate="128kbps"`. The endpoint received
264,960 bytes and returned 262,400 bytes. Exotel sent 80 playback
acknowledgements, and the tester confirmed audible echo. The final echo route
treats bitrate as advisory, superseding the rejection behavior described in
earlier entries. Phase 6.1 left the echo route intact and updated its tests to
require successful echo and a sanitized warning for the observed metadata.

## Phase 6.1 — Shared voice transport (2026-12-04)

The browser route now wraps its existing authenticated and public sockets in
`BrowserTransport`. The shared runtime consumes ordered PCM and normalized
control events via `VoiceTransport`. The adapter serializes the existing
browser messages and handles ping locally. Clerk renewal, session admission,
recording metadata, public-output filtering and final persistence remain
route-owned. The runtime still controls generation, queue bounds, pacing,
tools, policies and capture. It waits for the matching receipt during normal
policy termination and ignores stale receipts. Demo and usage limit cutoff
timing retains its existing bounded estimates.

Added coverage for a stale receipt during closing playback, concurrent session
isolation, ordered input, transport disconnect, cancellation, and write errors
and timeouts. Existing tests cover output ordering, playback clearing,
backpressure, renewal and persistence. The initial backend baseline was
interrupted after 112 passes, 4 database skips and one failure. The failure
expected bitrate in the start rejection diagnostics. A later stale assertion
waited for the echo socket to reject an advisory bitrate value.

Live browser acceptance remains open. This phase made no live AI or telephone
calls and performed no deployment. See the [browser acceptance
procedure](TESTING.md#phase-61-manual-browser-acceptance) and the [Exotel adapter
boundary](AGENT_RUNTIME.md#phase-62-boundary).

Checks used a disposable pgvector PostgreSQL container migrated with
`alembic upgrade head` and locally cached embedding weights. Focused backend
regressions passed 125 tests, including all 25 Exotel echo cases. The final full
`pytest -q -o faulthandler_timeout=30` run passed 194 with zero failures and
zero skips. `pnpm --filter @baka-chan/web test:browser` passed 27 before and
27 after with zero failures or skips. `ruff check .`, `ruff format --check .`,
`pyright`, and `git diff --check` passed. Pyright reported zero errors and
warnings. Pytest reported the existing Starlette TestClient deprecation
warning. The temporary database was stopped after verification.

## Phase 6.2 — Inbound Exotel AI adapter (2026-12-04)

Added the opt-in Voicebot route and a 16 kHz PCM transport feeding the
existing Empirio and synthetic Asha runtime. The route verifies Basic
credentials before accepting and validates account, call, stream and audio
metadata before provider startup. The live echo result establishes that
128kbps is advisory for the verified 16 kHz profile. The developer also
reported a successful manual browser conversation following Phase 6.1.

The sample converter carries up to two signed 24 kHz samples across model
chunks. It averages each group of three input samples into two 16 kHz
samples. Output uses 100 ms packets, with silence padding on the final
partial packet. Packet marks cap unconfirmed playback, and a separate mark
binds each runtime receipt to the end of its media. Clear discards local
audio and pending marks before sending the wire command. The single
process-local slot is shared with the echo endpoint.

The endpoint limits the initial Exotel handshake to five seconds. Existing
Empirio connect and protocol step deadlines bound provider startup. The
shared runtime starts consuming caller events after provider initialization.
A caller who hangs up during initialization can occupy the slot until a
provider startup deadline or until the runtime receives the disconnect.

Focused Exotel tests passed 33 cases, including the existing echo tests.
The full backend suite passed 201 tests with zero skips using disposable
pgvector PostgreSQL and cached embedding weights. Ruff lint, Ruff format
check and Pyright passed. The existing Starlette TestClient deprecation
warning remains. Live telephone AI acceptance is pending. The
[local test procedure](TESTING.md#phase-62-inbound-exotel-acceptance)
covers caller admission, audio quality, interruptions, terminal playback
and hangup cleanup.

The browser regression suite passed all 27 tests on rerun. The first run
passed 26 and failed the conversation history test when Chromium returned an
empty image `currentSrc` during the viewport change. No browser files changed.
`git diff --check` passed, and the test database container was stopped.

### Phase 6.2 — Startup audio rate accounting

A live call authenticated and initialized Qwen in approximately 4.2 seconds,
then exceeded the input rate allowance while consuming buffered telephone
audio. Exotel now reads and rate-checks audio during provider startup and
discards those early frames. The same session-owned meter continues after
startup, preserving the existing sustained, rolling-window and peak limits.
Startup disconnects and invalid audio cancel provider setup. Telephone speech
before provider readiness is discarded.

Focused voice and Exotel tests passed 93 cases. The full backend suite passed
182 with 22 PostgreSQL-dependent skips. Ruff and Pyright passed. The real-call
retest remains pending.

### Phase 6.2 — Telephone playback flow control

The supplied live call played the 8.72-second opening, verified the customer
and generated a continuation before ending with `exotel_playback_backpressure`.
The old adapter rejected the next packet immediately at 12 pending marks,
even when some marks represented response completion and reserved zero audio.
The logs identify the failure path but do not show individual mark timing.

The runtime still schedules playback with its existing 350 ms lead. The
Exotel adapter separately counts outstanding 100 ms packets and bounds all
mark records. The output worker waits up to three seconds for capacity
before taking the write lock. The receiver can acknowledge playback during
that wait, and an interruption can invalidate old marks and release capacity.
The runtime rechecks the response after the wait. Terminal playback still
requires its matching receipt. An unconfirmed closing now appears as such
in the telephone close reason. The Empirio adapter records cancellation and
history truncation as unsupported by the current provider protocol.

The old 13-packet no-ack test reproduced the immediate rejection. A new
offline peer withholds marks to fill the window, then releases them in
batches and confirms all 175 packets from 17.44 seconds of synthesized PCM.
This exercises acknowledgement batching and the existing tail flush. It does
not measure handset lag or reproduce Exotel's exact mark cadence. The
no-ack case now exercises the bounded wait. Repeat the approved live call,
interrupt Asha after the opening, verify the customer, listen to the next
reply and confirm the final sentence completes before the call closes.

Focused regressions passed 123 with four database skips. With disposable
PostgreSQL, the full backend suite passed 205 with zero skips. The browser
suite passed 27. Ruff, formatting, Pyright and whitespace checks passed.
The backend reported the existing Starlette TestClient deprecation warning.
The disposable database was stopped.

### Phase 6.2.1 — Voice startup timing

The supplied live baseline was 1,445 ms for the provider WebSocket, 805 ms
for session creation, 1,528 ms for configuration, and 1,624 ms for the
opening response and delivery. The sum is 5,402 ms. The provider setup
alone was 3,778 ms, already above the 1–2 second target.

The Empirio beta adapter opens one session, validates `session.created`,
sends one `session.update`, and validates `session.updated` before
requesting the opening. The inspected documentation establishes no safe
early-update sequence for this configuration. The opening uses the
existing response instructions and tools. No measured evidence warrants
trimming that payload or reusing a provider session.

The browser shows connecting immediately, and microphone permission,
fresh token acquisition, audio context resume and worklet loading already
overlap. A cross-origin preconnect hint now lets the browser prepare DNS
and transport during that work. Browser adoption and WebSocket connection
reuse vary, so the hint's real benefit needs a deployed measurement.
Authentication and the provider connection still begin on explicit call
start. The browser now records the first audio render time, and Exotel
records when the first telephone packet is written. A rendered frame is
measured in Chromium. A telephone packet write is a server-side measure.

Exotel's Greeting applet plays before Voicebot. It would add a step to
first Asha audio, and the reviewed documentation did not identify an
applet setting to overlap a connection announcement with provider setup.
Deployment routing may contribute to the 1,445 ms handshake. Its share
is unmeasured. Compare the existing provider connection, created,
configured, and first-audio timings from the same deployment together
with the new client render and telephone packet metrics before claiming
a gain. No live after measurement was made in this phase.

[EmpirioLabs Realtime API](https://docs.empiriolabs.ai/realtime)
[Exotel Greeting applet](https://developer.exotel.com/docs/voice-v1/applets/greeting)

Verification passed 183 backend tests with 22 database-dependent skips and
27 Chromium tests with zero skips. The browser regression checks both the
immediate connecting state and a single startup render metric. Ruff lint,
Ruff formatting, Pyright and `git diff --check` passed.

Live telephone follow-up on 2026-12-04 measured 1,480 ms to connect to
Empirio, 815 ms to receive session creation, and 1,233 ms for configuration.
Provider setup took 3,529 ms in total. The opening took 1,664 ms to reach
the API, and the first telephone packet was sent 5,197 ms after admission.
The opening audio ingress-to-send measure was 2 ms. These are server-side
timestamps. They do not include the time before stream admission or between
the API send and handset playback.

The earlier 5,402 ms baseline and this 5,197 ms result are individual
observations. This run does not establish a reproducible speed-up, and
the browser preconnect hint does not operate on the telephone path.
The largest opportunity is provider startup, including the network path
from the API host. The provider documentation lists a single realtime
hostname. A host-to-host benchmark or provider-confirmed faster startup
sequence is needed to justify a deployment or protocol change.

## Phases 6.3 and 6.4 — Telephone lifecycle and saved calls

Phone calls now give a concise inbound Asha greeting and ask what brought
the caller to the demo. Caller metadata never advances the identity stage.
The runtime starts the phone inactivity wait after acknowledged playback,
issues one contextual follow-up, then ends after a second acknowledged
wait if the caller remains silent. The recorded Voicebot branch uses a
separate credential and disclosure version. Normal Voicebot calls have
unknown consent and cannot queue a recording import.

The existing conversation capture now receives phone events under an
explicit Clerk owner and workspace binding. PostgreSQL reserves each
bound provider call before inference, preserves partial conversations, and
prevents duplicate provider call rows. The dashboard adds phone metadata,
server-side channel filters and the same private player. Migration testing
inserted a row at `0005_conversations` and confirmed it read as browser
after upgrading to `0006_phone_conversations`.

The import worker requests signed MP3 URLs from authenticated Bulk Call
Details and verifies the returned call identity. Passthru hints cannot
authorize, supply a download URL or reset a retry. The worker claims rows
with a PostgreSQL lease and uploads outside the call and database
transaction. Tests cover source and owner checks, private download
validation, a retry across worker invocations, and duplicate admission.
The actual account's secure recording entitlement, IVR branch configuration,
and live playback remain to be verified.

Verification used disposable PostgreSQL and simulated providers. The full
backend suite passed 218 tests with zero skips, Chromium passed 27 with zero
skips, and frontend typechecking, the Next.js production build, Ruff,
Pyright and `git diff --check` passed. The Starlette TestClient deprecation
warning remains. Initial runs exposed a mock missing a SQL result and a
test caller hanging up before provider readiness. The final runs used a
SQL result in the mock and synchronized the caller hangup to test partial
transcript persistence after readiness.

Files changed in these two phases:
- `apps/api/.env.example`
- `apps/api/Procfile`
- `apps/api/src/baka_chan/api/routes/conversations.py`
- `apps/api/src/baka_chan/api/routes/exotel.py`
- `apps/api/src/baka_chan/api/routes/exotel_transport.py`
- `apps/api/src/baka_chan/api/routes/exotel_voice.py`
- `apps/api/src/baka_chan/api/routes/voice.py`
- `apps/api/src/baka_chan/core/config.py`
- `apps/api/src/baka_chan/engine/session.py`
- `apps/api/src/baka_chan/main.py`
- `apps/api/src/baka_chan/persistence/conversations.py`
- `apps/api/src/baka_chan/persistence/models.py`
- `apps/api/src/baka_chan/policies/prompt.py`
- `apps/api/src/baka_chan/voice/conversation.py`
- `apps/api/src/baka_chan/voice/empirio.py`
- `apps/api/tests/integration/test_conversations.py`
- `apps/api/tests/integration/test_exotel_voice.py`
- `apps/api/tests/unit/test_voice_capture.py`
- `apps/api/tests/unit/test_voice_engine.py`
- `apps/web/src/features/dashboard/analytics/analytics-api.ts`
- `apps/web/src/features/dashboard/analytics/analytics-dashboard.tsx`
- `apps/web/src/features/dashboard/conversations/conversation-api.ts`
- `apps/web/src/features/dashboard/conversations/conversation-logs.css`
- `apps/web/src/features/dashboard/conversations/conversation-logs.tsx`
- `docs/ARCHITECTURE.md`
- `docs/DATA_MODEL.md`
- `docs/DEVELOPMENT_LOG.md`
- `docs/ROADMAP.md`
- `docs/SECURITY.md`
- `docs/TESTING.md`
- `apps/api/migrations/versions/0006_phone_conversations.py`
- `apps/api/src/baka_chan/persistence/exotel_recordings.py`
- `apps/api/tests/unit/test_exotel_recording_import.py`

### Monitoring pages and secondary phone calling

Conversation review now leads with call history and the selected recording
and transcript. Page totals, advanced filters and technical fields can be
expanded as needed. Analytics keeps measured KPIs and charts in view and
places operational measurements in a disclosure. Empty reports use the
existing illustrated assets and link to the voice demo.

The Asha demo displays the configured telephone number below the browser
controls, with dial and copy actions. The phone section fades and collapses
while a browser call is connecting, active or ending. Its controls are inert
while hidden. The existing `NEXT_PUBLIC_AANGAN_DEMO_PHONE` setting supplies
the number.

The redesign passed 27 Chromium regressions and 218 backend tests with
disposable PostgreSQL. Frontend typechecking, the production build and
`git diff --check` passed. The browser regression checks dialing and copying
the configured number, collapse during a call, restoration after the call,
and mobile analytics with no matching data.

### Expandable monitoring and phone demo follow-up

Conversation reviews open inside full-width call cards. Direct links still
open the requested call, including one outside the current page of results.
The list uses the dashboard scroll surface. Both Coming Soon panels retain
their original GIFs and reduced-motion stills. Analytics loading shows KPI
and chart placeholders. The local web environment uses the configured
Exotel phone number via `NEXT_PUBLIC_AANGAN_DEMO_PHONE`. The demo shows
an unavailable state if that setting is absent.

All 27 Chromium tests, frontend typechecking and the production build
passed. The generated loan demo HTML contained the configured dial link.

### Conversation Logs table and review Sheet

Conversation Logs now uses a compact table with search, filters and
pagination. Its four KPI cards use totals from the history endpoint over
the full authorized, filtered result set. The API aggregates call and
completed counts, measured duration and available or partial recordings
using the same conditions as the page query. Missing durations remain
unavailable. This adds one aggregate query and requires no migration.

Call reviews open in a 780px native modal Sheet that fills the viewport on
mobile. The Sheet keeps the waveform player and groups detail into
Transcript, Customer, Performance and Events. Its latency chart shows
recorded per-turn observations when available. Direct links, masked caller
details and the Coming Soon animation remain available.

TypeScript, ESLint, the production build and all 27 Chromium tests passed.
The Conversation Logs regression covered desktop, laptop and mobile
layouts, long transcripts, sticky controls, keyboard focus, rapid call
switching and workspace isolation. Ruff and Pyright passed for the changed
API files. All 218 API tests passed against disposable PostgreSQL 16 with
pgvector, with one existing Starlette deprecation warning. No hosted
account or real call was used for these checks.

### Conversation log summary and scrolling

Restored the dashboard scrollbar on conversation logs. When an older API response lacks aggregate totals, the summary now displays labeled current-page totals. Aggregate totals remain preferred when available. Verified with web typecheck and lint, API pytest (194 passed, 24 skipped), and browser tests (27 passed).

### Conversation outcome and scrolling layout

Added colored emoji indicators to call outcomes and moved the conversation page scrollbar to the workspace edge while keeping its content centered. Web typecheck and lint passed, browser tests passed (27), and API tests passed (194 passed, 24 skipped).

### Remove demo phone option

Removed the public demo phone option, its number configuration and copy interaction. The browser voice call remains available. Web typecheck and lint passed, browser tests passed (27), and API tests passed (194 passed, 24 skipped).

### Asha reliability audit

Reviewed shared voice progress, LAP state validation, silence handling, and terminal playback for both transports. Recorded findings and the proposed implementation and evaluation phase in ASHA_RELIABILITY_AUDIT.md. This phase was a static audit. No regression suites or live calls were run.

### Asha conversation recovery implementation

The shared voice runtime tracks unchanged screening stages and confirmed facts per completed caller turn. After a bounded streak and matching playback receipt it asks the native model to reconsider missed actions. Continued stagnation can close through the policy as incomplete. Both channels now check in after silence, then play a brief closing and wait for its receipt or timeout. Added 40 multilingual evaluation scenarios and a scorer for reviewed runs.

Ruff, Pyright, web lint, and web typecheck passed. The API suite passed all 220 tests against a disposable local pgvector database, and Chromium passed all 27 tests. Scenario integrity and scorer arithmetic passed a local smoke check. Live model behavior, telephone listening, and baseline latency and usage comparisons remain unmeasured.

### Asha conversational quality and paired audio evaluation

The default LAP voice prompt now resolves to V3. Against committed baseline
`01e2ed5` the rendered Hinglish system instructions dropped from 1,686 to 613
words outbound and from 1,770 to 702 inbound. These counts exclude the provider's
separate tool schemas. V3 prioritizes intent, established language and concise
delivery. The backend continues to own eligibility and actions. Readiness no
longer prompts for an extra final question when there is none outstanding.

Superseded the count-based screening recovery above. Several legitimate caller
questions can leave validated state unchanged. Actual silence still triggers
one check-in and a playback-aware inactivity close on both transports. Once
a LAP business proposal is visible the runner withholds unsent audio from that
response, preserving streaming for ordinary conversation. PCM already sent and
claims made without a tool proposal remain subject to live review.

Expanded the evaluation corpus to 85 scenarios and added paired audio scoring
with the seven-dimension rubric, critical gates, and latency and usage summaries.
Added a capped, channel-specific listening plan to TESTING.md. Scenario integrity
and scorer arithmetic, pairing validation, and critical-gate exit behavior passed
on synthetic observations. No paid runs, real calls, or measured live comparison
results were produced.

Alembic migrated a disposable PostgreSQL 16 database with pgvector. The full API
suite passed all 221 tests with one existing Starlette deprecation warning.
Chromium passed all 27 tests. Both transports' inactivity receipt behavior was
exercised in the shared runtime tests.
Ruff lint and format checks, Pyright, ESLint and TypeScript all passed.

### Asha termination and audio delivery follow-up

The active V3 prompt now explicitly calls end_session with declined for a clear
refusal, opt-out or goodbye at any stage. It also asks the model to act on clear
answers, use established context and maintain natural feminine Hinglish. The
available cancelled-session log contains no corresponding utterance or tool
events, so it cannot establish why that particular model turn missed termination.
A browser End command and task cancellation can both produce cancelled.

Fixed a playback race introduced by gating business-tool responses. A proposal
before the first PCM write is gated, including while playback-start notification
is in flight. Once nonterminal audio is sent, the rest of that response drains
in order before the validated continuation. A terminal outcome still gates
unsent older audio and waits for its closing receipt or bounded fallback. Audio
already sent before a tool proposal cannot be recalled or validated retroactively.

The targeted voice engine suite passed 62 tests. The full API suite passed 224
tests against disposable PostgreSQL 16 with pgvector, with one Starlette
deprecation warning. Chromium passed 27 browser tests. Ruff lint and format,
Pyright, web ESLint and TypeScript checks passed. No paid provider or telephone
calls were made. Live recognition, naturalness and actual device playback remain
to be verified with authorized provider usage.

### Asha conversation control simplification

Inspected the effective Empirio session configuration. Server VAD creates native
responses, automatic tool choice is enabled, and each tool result is sent as a
function_call_output tied to its call ID. The realtime provider retains its
conversation history. The local eight-message context is not replayed into voice
turns. Provider retention and actual speech behavior require live verification.

Normal successful tool continuations now let the model use that history and the
authoritative result without a stage-specific prompt or prescribed next question.
Tool outputs retain stage, revision, confirmed and missing facts, and outcome.
Rejected proposals retain bounded correction guidance. Terminal, empty-audio,
silence and offer-repair paths remain explicit and bounded. Silence closing no
longer receives an active-stage question alongside its goodbye instruction.

The full API suite passed 224 tests with one Starlette deprecation warning
against disposable PostgreSQL 16 with pgvector. The targeted voice suite passed
62 tests after adding a wire-level check that tool output precedes a continuation
without an instruction override.

A paired model comparison was attempted with an authorized $0.010 limit and a
short output ceiling. Empirio rejected the first WebSocket handshake with HTTP
402, before any response. No behavioral comparison or token usage was produced.
The real-model result remains unverified.

## 2026-12-04 — Asha collection repair and termination hardening

Goal: fix seven observed runtime gaps without adding another model, classifier,
orchestration layer or hardcoded script. The changes keep validation, idempotency,
revision checks, tenant/session isolation and consent rules intact.

Changed:
- `engine/session.py`: field-level issues, partial apply, independent-evidence
  confirmation/conflict rules, explicit-correction replacement, and broader
  terminal reasons (`wrong_person`, `customer_hangup`, `completed` with aliases).
- `policies/lap.py`: LAP amount, tenure, category, income and ownership
  normalization; precise field feedback; no guessed values.
- `policies/voice.py`: repair-aware stage guard and issue redaction in the voice
  state summary.
- `voice/conversation.py`: bounded repair categories, partial-field payloads,
  successful-tool tracking, provider-ordered terminal audio release, single
  terminal receipt, no duplicate continuation, terminal watchdog updates and
  failure guidance. Clarification/conflict turns force speech.
- `voice/empirio.py`: retain tool calls without `response_id`, associate them
  with the active response, flatten the `collect_information` schema, and
  validate requested tools against the provider acknowledgment.
- `policies/prompt.py`: active V3 now documents integer-rupee conversion,
  field-only technical repair, explicit customer hangup, and one goodbye with
  no follow-up question or tool call.
- Tests: added reducer, normalization, conflict, technical repair, missing
  `response_id`, flat-schema, held-terminal-audio ordering, hangup-alias and
  prompt contract coverage.

Observed failures and fixes:
- A partial collect initially rejected the whole proposal. It now applies valid
  fields and reports the rejected field; a second repair call confirms only the
  corrected field.
- A conflict initially re-asked or could advance with stale speech. It now marks
  the field unconfirmed, returns a clarification issue, forces
  `tool_choice="none"`, and names only the conflicting field.
- A terminal ordering test initially delivered a later goodbye chunk before an
  earlier held chunk when validation completed before `response.done`. Terminal
  audio is now held in provider order until the completion event; accepting the
  terminal tool after completion releases it immediately.
- Pyright exposed an unbound `guidance` value and an `object`-typed issues list;
  both were corrected. Ruff formatting was also applied after the test edits.

Commands and actual results (from `apps/api`):
- `uv run pytest -q` → 224 passed, 24 skipped, 1 existing Starlette
  `TestClient` deprecation warning, 17.66s.
- `uv run ruff check src tests` → All checks passed.
- `uv run ruff format --check src tests` → 57 files already formatted.
- `uv run pyright` → 0 errors, 0 warnings, 0 informations.

Limitations and blockers:
- These are deterministic and simulated-provider tests. No paid provider calls,
  telephone calls or live event captures were used, so actual Qwen tool-call
  ordering, spoken repair wording and acoustic termination remain unverified.
  Provider tool calls that omit both the response ID and an active response are
  still ignored rather than guessed.
- Web browser tests were not rerun because no web files changed in this phase.
  Recording upload, Exotel behavior and live Hindi/English naturalness remain
  pending authorized live verification.
