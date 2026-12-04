# 🗄️ Data model — PostgreSQL / Supabase

Logical schema proposal; implement with reviewed SQLAlchemy models and Alembic migrations. Use UUID identifiers, UTC timestamps, explicit foreign keys and constraints. Monetary values as integer INR or NUMERIC with units. Use JSONB for versioned configuration and flexible fields, not as a substitute for ownership and lifecycle columns.

| Entity | Key fields / relationships |
| --- | --- |
| organizations | Clerk owns organization identities and membership. Phase 01 stores Clerk organization IDs directly on agent records. |
| agents | organization_id, optional creator Clerk user ID for audit, name, status, published_version_id |
| agent_versions | agent_id, version, immutable definition, policy key, knowledge revision, created_at; unique agent/version |
| knowledge_bases / knowledge_documents | Organization-scoped base, agent or base reference, revision, source/storage ref, ingestion state, content hash |
| knowledge_chunks | document_id, position, text, source metadata, search vector; embedding optional |
| demo_links | agent_version_id, token_hash, access mode, optional PIN hash, expiry, revoked_at, caps, usage counters |
| contacts | organization_id, synthetic/demo flag, minimal permitted identity/contact data |
| sessions | organization_id, agent_version_id, demo_link_id nullable, contact_id nullable, channel, lifecycle status, outcome, provider IDs, timestamps, usage/reservation |
| session_state | session_id unique, revision, typed structured facts serialized as JSONB, pending action |
| session_events | session_id, sequence, type, redacted payload, created_at; unique session/sequence |
| tool_executions | session_id, tool_call_id, status, request digest, result; unique session/tool_call_id |
| callbacks | session_id, idempotency key, type, requested_at/timezone, status; demo simulated |
| recordings | session_id, object key, consent status, duration, upload status, retention/deletion state |
| channel_bindings | agent_id/version routing, provider, channel, external number reference, enabled; one trial binding initially |
| evaluation_runs | version_id, model config, dataset version, metrics, report reference |
| tool_configurations | organization_id, agent/version reference, approved tool key and validated settings |
| transcripts / conversation_outcomes | organization_id, session reference, ordered entries or validated result |
| usage_records | organization_id, session reference, usage units, cost and reservation reconciliation |

All tenant-owned rows, including versions, knowledge, tools, contacts, sessions, recordings, transcripts, outcomes, demo links, usage and channel bindings, carry an organization identifier. Use composite foreign keys such as `(organization_id, agent_id)` where practical to prevent cross-organization references. Include organization scope in lookup indexes and uniqueness constraints where appropriate. User IDs identify actors for audit. Existing user-owned data needs an explicit, verified organization mapping before migration.

Store original prompt and policy revisions by immutable reference. Define organization deletion and retention explicitly to preserve required audit evidence. Authorize access before issuing signed URLs for private objects.

## Consistency

Use an atomic transaction for policy-approved state updates, tool results and callback creation. Use optimistic revisions or row locks against stale writes and unique idempotency keys against duplicates. Reserve demo concurrency and spending atomically before provider connection, reconcile on close and expire abandoned reservations. Scope every tenant query to the authorized organization. Use least-privilege database roles and consider RLS as defense in depth where appropriate.

## MVP sequence

Start with agent/version, session/state, event/tool execution, demo link, and callback tables. Add documents and recording metadata when implemented. Do not generate all tables before requirements. Use Postgres integration tests for Postgres-specific behavior; SQLite is optional for simple isolated tests, not a substitute for concurrency/RLS validation. Supabase DB driver, migration credentials and connection pooling must be configured and verified.

Phase 3 adds immutable `knowledge_revisions` keyed by organization, agent and content digest. Published definitions pin a digest. `knowledge_chunks` holds derived passage text and optional pgvector embeddings under the same composite scope plus provider/model and passage position. The composite foreign key prevents chunks from pointing into another agent's revision. Search uses that scope before ranking, and the original JSON revision can be used to rebuild derived data after a model change.

### Conversation persistence and recordings

Migration `0005_conversations` adds one private `baka_chan.conversations` row per authenticated voice session. Session UUIDs identify rows. Clerk string IDs and the authorized workspace scope identify owners. The demo uses a shared scope plus the verified owner ID. Agent snapshots can carry a built-in agent ID without a foreign key. Lifecycle status and termination reason are independent of the policy outcome. Bounded JSONB holds ordered transcripts, redacted tool and lifecycle events, validated facts and policy outcomes, and observed metrics.

Each authenticated session has one persistence worker. It coalesces dirty snapshots and normally flushes them five seconds apart. Transient failures increase the delay up to 30 seconds. The first transaction can create the row and write a snapshot. After the transport closes, finalization waits for any in-flight snapshot and writes the latest transcripts, facts, outcome, metrics, and terminal status in one transaction. It retries transient failures up to three total attempts. Writes are scoped to the admitted owner and workspace and update only active rows. Logs report the failing phase, elapsed time, attempt, and safe SQLSTATE when available.

An outage that exhausts finalization retries leaves the last committed snapshot. If admission also failed, there is no stored call. A later history or detail request marks unfinished calls stale after two hours. It marks an admitted recording failed if it is still pending when the call becomes stale or 15 minutes after a known end. A stale record has no verified end time or duration. Assistant text carries a delivery status. Playback receipts confirm delivery where available, while interrupted or unconfirmed text remains labeled accordingly. Transcript caps and partial capture are explicit.

#### Local setup

1. Configure the API database and Clerk as usual, then run `uv run --locked alembic upgrade head` in `apps/api`.
2. In Supabase, create a **private** bucket named `call-recordings` with a 32 MiB limit and permit `audio/webm`, `audio/ogg`, and `audio/mp4`. Browser clients do not need bucket policies or storage credentials.
3. Set API-only `SUPABASE_URL` and `SUPABASE_STORAGE_KEY` (the legacy service-role JWT) and restart the API. Without them, authenticated calls can still save conversation metadata. Starting a signed-in call after the pre-call disclosure grants consent. Recording starts automatically when the API authorizes it and the browser supports the recording format.
4. Use a Clerk bearer token for `GET /api/v1/conversations?limit=25&offset=0` and `GET /api/v1/conversations/{id}`. Playback is `GET /api/v1/conversations/{id}/recording`. The API signs the selected object for 120 seconds. The browser uploads via authenticated `PUT` to the same path after the call, using bounded retries and content-addressed object paths. The API requires a private bucket and verifies the returned object key or the existing object on duplicate attempts before confirming the database reference.

Keep the page open until the browser confirms the recording is saved. A call interrupted while the page is open can save a partial recording. Closing the page before upload completes may leave a failed recording. There is no automatic content deletion schedule in this phase.

The conversation review player requests a private signed URL only when the reviewer loads audio. It computes an amplitude waveform from decoded recording samples in the browser. The signed URL and any local object URL are scoped to the selected call and are released when the review closes or the account or workspace changes. A native media fallback preserves playback when a browser can play a format that Web Audio cannot decode or storage disallows a cross-origin download.

Transcript entries can display playback controls when they carry a verified `recording_start_ms` and `recording_end_ms` for the same recording. Current voice sessions store provider/server observation timestamps and delivery states. They do not store recording-clock boundaries for caller speech or the response-specific rendered sample boundaries for agent speech. Current and historical rows therefore show observed call-relative times. Any future timing capture must establish those boundaries against the saved recorder's audio clock before enabling synchronization on live data.

Migration `0006_phone_conversations` defaults existing rows to `browser`.
Phone rows store inbound direction, Exotel account, call and stream SIDs,
and at most the last four caller digits with a mask. The provider account
and call pair is unique. The dashboard owner is configured separately from
the caller and must present a matching Clerk user and organization claim.

Phone consent records the authenticated IVR branch as its source, the
server's stream admission time, and the configured disclosure version. The
timestamp is the observed branch admission, not the exact keypress time.
Unknown consent keeps recording unavailable. Pending imports store an
attempt count and a due time that also serves as a claim lease. Imported
audio uses the existing recording metadata. A disconnected or interrupted
call may carry a partial recording. Transcript delivery and recording
synchronization remain independent.
