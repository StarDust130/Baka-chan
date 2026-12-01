# 🗄️ Data model — PostgreSQL / Supabase

Logical schema proposal; implement with reviewed SQLAlchemy models and Alembic migrations. Use UUID identifiers, UTC timestamps, explicit foreign keys and constraints. Monetary values as integer INR or NUMERIC with units. Use JSONB for versioned configuration and flexible fields, not as a substitute for ownership and lifecycle columns.

| Entity | Key fields / relationships |
| --- | --- |
| owners | authenticated owner ID (Supabase Auth subject) |
| agents | owner_id, name, status, published_version_id |
| agent_versions | agent_id, version, immutable definition, policy key, knowledge revision, created_at; unique agent/version |
| knowledge_documents | owner_id, agent_id, revision, source/storage ref, ingestion state, content hash |
| knowledge_chunks | document_id, position, text, source metadata, search vector; embedding optional |
| demo_links | agent_version_id, token_hash, access mode, optional PIN hash, expiry, revoked_at, caps, usage counters |
| contacts | owner_id, synthetic/demo flag, minimal permitted identity/contact data |
| sessions | owner_id, agent_version_id, demo_link_id nullable, contact_id nullable, channel, lifecycle status, outcome, provider IDs, timestamps, usage/reservation |
| session_state | session_id unique, revision, typed structured facts serialized as JSONB, pending action |
| session_events | session_id, sequence, type, redacted payload, created_at; unique session/sequence |
| tool_executions | session_id, tool_call_id, status, request digest, result; unique session/tool_call_id |
| callbacks | session_id, idempotency key, type, requested_at/timezone, status; demo simulated |
| recordings | session_id, object key, consent status, duration, upload status, retention/deletion state |
| channel_bindings | agent_id/version routing, provider, channel, external number reference, enabled; one trial binding initially |
| evaluation_runs | version_id, model config, dataset version, metrics, report reference |

Store the original prompt/version and policy revision on each session by reference to immutable records. Do not mutate published versions. Owner deletion and record retention need explicit behavior; avoid cascading accidental loss of required audit evidence. Index owner/date, session/status, event sequence, version and retrieval scope. Never expose private storage object URLs without authorization.

## Consistency

Atomic transaction for policy-approved state update, tool result and any callback creation. Optimistic revision or row lock protects stale updates; unique idempotency key prevents duplicate effects. Reserve demo concurrency and spending before model connect using locked rows/atomic updates, reconcile actual usage on close; expire abandoned reservations conservatively. Enforce ownership in server queries and RLS where appropriate, especially any client-accessible data. Service-role key is backend only and bypasses RLS; do not rely on RLS to protect unchecked service queries.

## MVP sequence

Start with agent/version, session/state, event/tool execution, demo link, and callback tables. Add documents and recording metadata when implemented. Do not generate all tables before requirements. Use Postgres integration tests for Postgres-specific behavior; SQLite is optional for simple isolated tests, not a substitute for concurrency/RLS validation. Supabase DB driver, migration credentials and connection pooling must be configured and verified.
