# 🏗️ Architecture

## Decision: modular monolith, backend first

FastAPI on Heroku owns application logic; Next.js on Vercel is a client. Supabase PostgreSQL is durable storage, Supabase Storage holds private audio/documents. EmpirioLabs is the speech-to-speech provider. Exotel is a phone transport, not the agent brain. Start with one process and one deployment; scale after measuring. No claims of unlimited concurrency or verified production readiness.

```mermaid
flowchart LR
    B[Browser] <-->|WebSocket| T[Transport adapters]
    P[Exotel] <-->|Provider protocol| T
    T <--> S[Session orchestrator]
    S <--> M[Realtime model adapter]
    M <--> E[EmpirioLabs]
    S --> C[Context builder]
    S --> V[Policy + tools]
    C --> K[Knowledge service]
    V --> D[(PostgreSQL)]
    S --> D
    S --> O[Recording storage]
    A[Admin REST API] --> D
```

## Boundaries

| Module | Responsibility | Must not own |
| --- | --- | --- |
| api | HTTP routes, WS handshake, authentication, validation | Eligibility rules or provider protocol |
| agents | Agent definition, publication and version resolution | Live audio state |
| engine | Session lifecycle, state, normalized events, orchestration, policy dispatch | Exotel or LAP-specific imports |
| providers | Realtime connection, capabilities, normalized events | Customer DB policy |
| transports | Browser/telephone authentication, frames and playback | Model selection, business logic |
| audio | Codec/resample, bounded buffers, recording tap | Business decisions |
| tools | Allowlisted typed action handlers, idempotency | Arbitrary code or unchecked network access |
| knowledge | Ingestion, scoped retrieval and provenance | Instructions with higher authority than system policy |
| persistence | Transactions, queries, migrations | Model reasoning |
| observability | Correlated events, safe logs and metrics | Secrets or unredacted PII in logs |

Suggested dependency direction: API/transports/providers/persistence depend on narrow domain contracts; runtime receives injected adapters. No core-to-FastAPI dependency. LAP policy implements a policy interface, registered by the application. Keep actual files proportional to behavior.

## Control plane vs session data plane

Admin APIs create drafts, validate configuration and publish immutable versions. Demo links bind a published version and policy. Each session loads the version and allowed tool manifest, opens one realtime model connection, and owns its audio buffers, tasks and authoritative state. The browser never sees upstream API secrets.

Phase 01 implements draft, publication and version routes in the private `baka_chan` schema. Agents and versions use the verified Clerk organization ID as their tenant key. The migration preserves legacy user-owned records outside the organization API until a verified mapping is available.

Clerk owns authentication, workspaces, membership, invitations, roles, permissions and sessions. FastAPI uses Clerk's official verification mechanism to resolve the user and active organization from verified claims, then checks membership and resource permissions before running organization-scoped queries. Frontend-provided organization IDs must be checked against that authorization context. Supabase provides PostgreSQL, full-text search, pgvector and private storage for documents and recordings. [Clerk session verification](https://clerk.com/docs/guides/sessions/manual-jwt-verification)

Future routes cover demo links, sessions, events and audio. A public demo start would issue a short-lived credential scoped to one session, which the audio WebSocket would verify. Outbound calls require a separate authenticated action and a validated provider webhook.

## Backend foundation

- Typed Pydantic settings validate environment and enabled integrations at startup. Provide safe local defaults and documented `.env.example` placeholders. FastAPI lifespan owns shared HTTP and database resources and releases them on shutdown or cancellation.
- Keep request middleware small. Correlate operations with request IDs, measure duration, log each HTTP completion once and configure explicit CORS. Keep liveness process-only and readiness dependency-aware. Public probes expose minimal status.
- Centralize typed application errors and map them to safe REST responses and WebSocket error events with appropriate close behavior. Keep diagnostic context in internal logs.
- Use async SQLAlchemy sessions with bounded pooling, connection and operation timeouts, explicit transactions, rollback and cleanup. Use Alembic, tenant-aware relationships, constraints and indexes.
- Keep `main.py` as the composition point, `core/config.py` for settings, `api/dependencies.py` and `api/errors.py` for HTTP boundaries, and `persistence/database.py` for database resources. Extract focused `core/logging.py`, `exceptions.py`, `security.py`, `lifespan.py` or `middleware/request_id.py` and `request_logging.py` when their responsibilities justify separate files. Avoid generic utility modules and speculative wrappers.

Use Structlog with readable development output and JSON in production. Include timestamp, level, event, component, duration and error type as relevant. Include request, organization, agent and session IDs only when relevant to the operation. Propagate correlation to async tasks. Log application startup/shutdown, request completion, database/auth failures and agent creation/publication. As runtime features land, log session lifecycle and cancellation, provider connections and failures, tool execution and budget limits. Use consistent event names such as `application.started`, `agent.created`, `provider.connection_failed` and `session.completed`. Keep high-frequency audio loops quiet.

Map validation, auth, authorization, missing resources, conflicts, rate limits, database and provider outages, timeouts and session failures to suitable statuses or session events. The target HTTP envelope is `{"error":{"code":"AGENT_NOT_FOUND","message":"The requested agent does not exist.","request_id":"req_123"}}`. Return safe messages and exclude stack traces, credentials and raw provider responses.

## Session lifecycle and data flow

1. Authenticate and authorize; reserve budget and concurrency atomically before starting an upstream connection. Reject expired links and disabled versions.
2. Load immutable configuration, small scoped knowledge, state schema, policy and tools. Resolve runtime variables. Record session and model capability snapshot.
3. Open one provider connection and check its audio capabilities. Stream customer audio continuously. Normalize provider events for the session runner. The provider handles turn detection, interruptions, language, and natural conversation.
4. Forward provider audio through a bounded sender as it arrives, with browser playback pacing independent of tools and control events. Clear browser playback and discard queued stale audio on interruption.
5. Execute typed proposals after permission, argument and policy validation. Serialize session state updates and enforce idempotency. Return the authoritative result promptly, including current confirmed facts and the outcome. Request a continuation once the provider reply ends and the tool results are ready.
6. Keep spoken eligibility and finalization wording guided by backend state and tool results. Verify the wording in live calls. A provider transcript supports diagnosis and conversation history.
7. On completion, hangup, timeout or failure, cancel tasks, close provider and transport, persist final outcome and usage, release reservation; upload consented recordings before marking available.

## Reliability and scaling

- One async task group per session, with bounded ingress/egress queues and backpressure. Drop stale generated audio on cancellation; fail or close if incoming audio cannot be processed safely. Never silently drop customer answers.
- Explicit connection, tool, idle and total session timeouts. Retry only safe transient operations with bounded backoff. Never blindly redial or re-execute side effects.
- Use stable session/response/tool IDs, ordered state revisions and stale-event rejection. Distinguish generation complete from playback complete.
- Do not resume an interrupted provider session unless the API supports it and state/audio consistency is proven; otherwise finalize honestly and allow a new test.
- Short DB transactions and bounded connection pool. Configure Supabase pooler/driver compatibility; use appropriate direct/session connection for migrations. No DB transactions held during model/network calls.
- In-memory state is session-local, durable progress in PostgreSQL. For multiple dynos, shared quota and idempotency live in DB, not process memory. WS connections stay on the accepting process; do not promise transparent live migration. Add pub/sub only if cross-dyno live dashboard requires it.
- Heroku filesystem is ephemeral. Stream or stage bounded temporary recordings and upload to private object storage; reconcile incomplete uploads. Heartbeats and proxy timeout behavior must be tested against current provider/hosting docs.
- Measure active sessions, first-audio latency (end of customer turn to first audible response), tool p95, queue saturation, disconnects, token cost and outcome accuracy. Load test with fake providers before paid concurrency tests.
- Start with structured logs, correlation IDs, health checks and basic operational metrics. Evaluate Sentry, OpenTelemetry and distributed tracing, Prometheus/Grafana, centralized logs and dashboards as operational needs emerge. Defer Redis, Kafka, Kubernetes, microservices and distributed workers until measurements justify them.

## Deployment intent

Heroku API process with explicit entrypoint, graceful shutdown and release migrations; Vercel frontend directly connects to public TLS backend; Supabase regional choice close to backend where feasible. Use separate dev/demo environments, auth, least privilege, explicit origin allowlist, HTTPS/WSS, secret rotation. Configure monitoring and spending limits. Confirm real hosting plans and quotas before deployment; no hosting or call capability has been validated in this documentation pass.

### Inbound telephone history and recording import

Exotel and browser transports share the voice runtime. The inbound phone
context prompts for why the caller contacted Asha before the simulated loan
flow starts. Both transports use the same policy engine and recording
playback receipts. Phone inactivity begins after acknowledged playback, with
one contextual follow-up before the runtime can end the silent session.

With a configured dashboard owner, the Exotel route reserves a conversation
row before opening the AI connection. The existing capture worker saves
snapshots and final outcomes. A lifespan task claims consented, ended phone
rows in PostgreSQL and imports recordings independently of the call. A
durable lease, bounded attempts, and content-addressed Storage uploads allow
recovery after process interruption. Browser and phone history, analytics,
and signed playback use the same owner-scoped API and dashboard.
