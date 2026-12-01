# 🗺️ Backend-first roadmap

## Status and priorities

- ✅ Phase 0: directory structure and dependency installation, author-reported. Remote tree contains manifests/lockfiles; runnable app/CI not verified.
- ⏳ Phase 1 onward: planned. Build one vertical slice at a time; review each gate before expanding.
-  MVP is a reliable LAP agent + shareable browser demo + original assignment evidence. Do not sacrifice this for platform breadth.
- **Critical early spikes:** before investing heavily, confirm actual EmpirioLabs tool-call/audio events, transcript support and cost with a bounded test; verify Exotel outbound AI streaming entitlement. Parallel to phase work only when authorized. If phone blocked, retain browser demo and disclose; confirm evaluator accepts browser recordings.

## Phase 1 — Backend foundation and agent definitions

Must: app startup/lifespan, config validation, structured logging, versioned routes, health, errors, Postgres driver and migration baseline, owner authorization foundation, draft/publish agent definition CRUD, immutable versions. Add dependency only as needed; tests without paid credentials.

Gate: clean startup, migration on test DB, valid/invalid definitions, unauthorized access rejected, published version unchanged after draft edit, CI/lint/type/test commands verified.

## Phase 2 — Generic runtime + LAP policy

Must: typed configuration and session state, lifecycle, event contracts, tool registry, idempotent state transitions and policy dispatch. Implement LAP schema, rules, prompt with all variables, safe terminal outcomes and synthetic callback action. Test text/normalized-event simulations independent of paid voice calls. Keep generic engine free of LAP imports.

Gate: all required fields, disqualification, amount cap, transfer, callback and handoff tests pass; out-of-order answers and corrections handled; missing/ambiguous fields cannot qualify. Second minimal definition or fixture proves reuse. Export full prompt and explain design.

## Phase 3 — Context and knowledge

Must: trusted prompt assembly, version-pinned knowledge text/FAQ, scoped lookup, compact confirmed-state context and explicit unknown answers. Record source metadata. Avoid repeated giant history.

Should: TXT/Markdown/PDF ingestion if core complete. Could: PostgreSQL full-text + pgvector after embedding provider and retrieval evaluation; do not delay demo for advanced RAG.

Gate: correct FAQ retrieval, no cross-agent leaks, no invented rates, bounded context; malicious document instructions do not grant authority. Test English and Hindi queries.

## Phase 4 — Realtime S2S integration

Must: EmpirioLabs provider adapter, capabilities, connection, audio events, transcripts, tool dispatch, turn controls, cancellation, bounded queues, timeouts, cost tracking, cleanup. Verify actual protocol, no speculative event names. Initial model Qwen; alternate model/voice configurable.

Gate: fake provider integration tests, real short consented English/Hindi test, validated tool round trip, no stale playback after interruption, actual usage measured, failure paths close resources. Critical spoken handoff gate tested; if unsafe, change response strategy before demo.

## Phase 5 — Browser channel and shareable demo backend

Must: session creation with ephemeral credentials, WebSocket transport and audio protocol, public expiring/revocable links, rate/concurrency/duration/spending caps, browser-only public access, consent and clear AI disclosure. Use a minimal development harness for microphone/playback integration; full UI comes later.

Gate: two isolated sessions, expired/revoked link rejection, budget exhaustion stops new work, audio playback/cancel behavior, structured session results persisted, no secrets delivered to client. Actual reviewer-ready page ships in frontend phase.

## Phase 6 — Exotel (conditional)

Must if entitlement verified: authenticated outbound calls to verified consenting numbers, signed/validated callbacks per actual provider docs, audio codec adaptation, shared runtime, playback cancellation, call status reconciliation. Reuse one assigned number. No public arbitrary dialing.

Should later: inbound routing. Dedicated numbers and WhatsApp are deferred.

Gate: one completed real telephone demo plus failed/hangup tests, no duplicate outbound action, no actual loan marketing. If blocked by KYC, account limitations or costs, document and keep browser fully working.

## Phase 7 — Hardening, persistence, deployment, evidence

Must: durable outcomes/transcripts, consented recordings to private storage, authorized demo export links, operational metrics, budget and timeouts, fake-provider load/failure tests, Heroku deployment smoke test, measured voice regressions. Prepare actual test report and final prompt, public approved recordings and transcripts.

Gate: no known critical policy/security failures in tested scenarios, no false success claims, stable bounded concurrency under measured load, deployment restart preserves data, logs safe, recordings verified accessible. Record limitations and remaining work.

## 🎨 Frontend — Coming soon

Separate design and roadmap after backend API/runtime contracts stabilize. Minimal reviewer-facing browser demo is a release MUST, not optional polish. Then admin agent builder, publish/share, session monitoring and histories. Vercel deploy and test the public demo on a clean browser before submission.

## Later improvements

Advanced hybrid RAG, richer tools/workflows, inbound calls, dedicated agent numbers, WhatsApp, campaigns, CRM integrations, analytics, horizontal scaling and billing. Add only after measuring needs. Feature cuts: advanced RAG first, rich admin UI next, optional telephony if blocked; preserve prompt, policy, voice demo, recordings and testing evidence.
