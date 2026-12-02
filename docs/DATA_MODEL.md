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
