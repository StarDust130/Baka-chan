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

Admin APIs create drafts, validate configuration and publish immutable versions. Demo links bind a published version and policy. Each session loads the version and allowed tool manifest, initializes one model connection, and owns its own audio queues, state, task group and cancellation token. The browser never sees upstream API secrets.

Proposed REST contracts: `/api/v1/agents`, `/agents/{id}/versions`, `/agents/{id}/publish`, `/agents/{id}/demo-links`, `/sessions`, `/sessions/{id}`, `/sessions/{id}/events`; public `POST /api/v1/demo/{token}/sessions` returns a short-lived single-session credential; `WS /api/v1/sessions/{id}/audio` checks it. These are proposed routes, not implemented endpoints. Use a separate authenticated outbound call action and validated provider webhook. No public arbitrary dialing.

## Session lifecycle and data flow

1. Authenticate and authorize; reserve budget and concurrency atomically before starting an upstream connection. Reject expired links and disabled versions.
2. Load immutable configuration, small scoped knowledge, state schema, policy and tools. Resolve runtime variables. Record session and model capability snapshot.
3. Open provider connection, negotiate actual audio and event formats. Send customer audio; receive normalized transcripts, model audio, tool calls, usage, interruption and errors.
4. Execute permitted tools after argument and policy validation; serialize state updates for a session. Persist confirmed facts and side effects atomically with idempotency identifiers. Return authoritative tool result.
5. Gate eligibility/transfer/finalization statements where provider protocol allows; validate actual audio/transcript. A native S2S model may speak prematurely, so backend policy alone cannot guarantee spoken accuracy. Treat this as a release risk; use controlled turns or a supported response mechanism if required.
6. Stream audio to the selected transport, clear stale audio on interruption, send limited status events to authorized admin clients.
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

## Deployment intent

Heroku API process with explicit entrypoint, graceful shutdown and release migrations; Vercel frontend directly connects to public TLS backend; Supabase regional choice close to backend where feasible. Use separate dev/demo environments, auth, least privilege, explicit origin allowlist, HTTPS/WSS, secret rotation. Configure monitoring and spending limits. Confirm real hosting plans and quotas before deployment; no hosting or call capability has been validated in this documentation pass.
