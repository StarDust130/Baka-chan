# 🗺️ Baka-chan — Development Roadmap

> One engine. Many agents. Endless conversations.

Baka-chan is being built incrementally, starting with a reliable, extensible conversational AI engine before introducing the complete agent management experience.

---

## 📊 Development Progress

**Backend — 4/8 phases**

`████████░░░░░░░░` 50%

| Phase | Milestone | Status |
|---|---|---|
| 00 | 🏗️ Project Foundation | ✅ Completed |
| 01 | ⚙️ Backend Foundation | ✅ Completed |
| 02 | 🧠 Core Agent Engine | ✅ Completed (offline) |
| 03 | 📚 Knowledge & Context Engine | ✅ Completed (hybrid retrieval) |
| 04 | 🎙️ Realtime Voice Engine | 🚧 In Progress |
| 05 | 🌐 Browser & Shareable Agents | ⏳ Upcoming |
| 06 | 📞 Telephony Integration | ⏳ Upcoming |
| 07 | 🛡️ Reliability & Deployment | ⏳ Upcoming |
| — | 🎨 Baka-chan Studio | 🚧 In Progress|

**Current focus** — Phase 4 public Aangan voice acceptance in Brave.

---

## 🎯 Engineering Philosophy

- Build for real problems, not hypothetical complexity.
- Keep the core engine independent of providers and communication channels.
- Let AI understand and communicate; let software enforce critical decisions.
- Design for concurrent sessions, predictable failures and controlled resource usage.
- Prioritize correctness, maintainability, security and user experience.
- Measure performance before optimizing.
- Complete, test and review each phase before moving forward.

---

# ⚙️ Backend Development

## ✅ Phase 00 — Project Foundation

**Goal:** Establish a clean, reproducible development environment.

- ✅ Monorepo structure
- ✅ Python and uv setup
- ✅ Backend dependency installation
- ✅ Next.js and pnpm workspace setup
- ✅ Dependency lockfiles
- ✅ Git repository
- ✅ Module directory structure

**Outcome:** A structured foundation for backend and frontend development.

---

## ✅ Phase 01 — Backend Foundation

**Goal:** Establish the infrastructure required to create, configure and manage AI agents.

### Must have

- ✅ FastAPI application and lifecycle management
- ✅ Typed environment configuration
- ✅ Structured logging and request identifiers
- ✅ Centralized exception handling
- ✅ Versioned REST APIs
- ✅ Health and readiness endpoints
- ✅ Supabase PostgreSQL connection support, exercised against local PostgreSQL
- ✅ SQLAlchemy async database sessions
- ✅ Alembic migrations
- ✅ Clerk session authentication and organization authorization
- ✅ Agent configuration schema
- ✅ Agent CRUD operations
- ✅ Draft and published agent versions
- ✅ Organization and resource isolation
- ✅ Unit and integration tests

### Required follow-up to the completed baseline

- ✅ Use Clerk B2B for administrative identity, workspaces, membership, invitations, roles and permissions.
- ✅ Scope agent and version data to the verified active organization, with database constraints and regression tests.
- ✅ Validate enabled foundation settings at startup, document placeholders, and verify graceful cleanup and database readiness.
- ✅ Add readable local Structlog output, production JSON and async request correlation. Feature-specific lifecycle events land with their features.
- ✅ Add typed foundation errors and safe HTTP responses.
- [ ] Define and apply the WebSocket error contract when the transport lands.
- ✅ Verify pooled database timeouts, rollback and cleanup under failures and cancellation.
- ✅ Add and document reproducible pre-commit hooks and backend CI checks.
- [ ] Add frontend lint and build checks when the app is runnable.

### Good to have

- ✅ OpenAPI documentation improvements
- [ ] Database connection monitoring
- ✅ Automated CI workflow

### Completion criteria

The backend starts reliably, authenticated users can create and manage independent agents, invalid requests are handled correctly, database migrations work, and published agent configurations remain immutable.

The backend was verified against hosted development PostgreSQL and signed Clerk-style sessions. A live Clerk browser sign-in and a hosted CI run remain release checks. See the [development log](DEVELOPMENT_LOG.md) for test evidence.

---

## 🧠 Phase 02 — Core Agent Engine

**Goal:** Build Baka-chan's reusable intelligence layer, independent of AI providers, business domains and communication channels.

### Must have

- ✅ Generic agent configuration
- ✅ Session orchestrator
- ✅ Conversation lifecycle management
- ✅ Typed conversation state
- ✅ Structured information extraction
- ✅ Session event contracts
- ✅ Tool registry and execution
- ✅ Tool argument validation
- ✅ Tool permissions and allowlists
- ✅ Idempotent tool execution
- ✅ Business policy interface
- ✅ Conversation completion conditions
- ✅ Session isolation
- ✅ Timeout and cancellation handling
- ✅ Deterministic state transitions

### First business use case — Aangan Capital LAP

- ✅ Customer identity verification
- ✅ Loan offer presentation
- ✅ Seven eligibility question groups
- ✅ Out-of-order information collection
- ✅ Correction and ambiguity handling
- ✅ Deterministic eligibility validation
- ✅ Loan amount limit handling
- ✅ Loan transfer routing
- ✅ Callback scheduling
- ✅ Validated human handoff
- ✅ Natural Hindi and English system prompt
- ✅ All required dynamic prompt variables

### Good to have

- ✅ Second agent definition demonstrating runtime reuse
- ✅ Configurable structured data collection
- ✅ Text-based development playground

### Completion criteria

The core engine can execute complete conversations independently of voice infrastructure. Business rules pass deterministic tests, incomplete information cannot trigger successful qualification, and new agent definitions can reuse the existing runtime.

---

## 📚 Phase 03 — Knowledge & Context Engine

**Goal:** Give agents accurate, relevant business knowledge without unnecessary context or latency.

### Must have

- ✅ Dynamic system prompt builder
- ✅ Agent identity and personality context
- ✅ Session-specific customer context
- ✅ Structured conversation memory
- ✅ Conversation history management
- ✅ Context size management
- ✅ Knowledge base creation and management
- ✅ Text-based knowledge ingestion
- ✅ Agent-scoped knowledge retrieval
- ✅ Knowledge search tool
- ✅ Source metadata tracking
- ✅ Version-pinned knowledge
- ✅ Unknown-answer handling
- ✅ Protection against untrusted document instructions

### Good to have

- ✅ PDF, Markdown and TXT ingestion
- ✅ Document chunking
- ✅ Embedding generation
- ✅ PostgreSQL full-text search
- ✅ pgvector semantic search
- ✅ Hybrid retrieval
- [ ] Retrieval caching
- [ ] Conversation summarization

### Advanced

- [ ] Website knowledge ingestion
- [ ] Retrieval reranking
- [ ] Cross-session customer memory
- ✅ Knowledge retrieval evaluations
- [ ] Automated knowledge synchronization

### Completion criteria

Agents retrieve accurate, relevant information from their own knowledge bases, maintain compact conversation context, avoid fabricated answers and never access another agent's private knowledge.

---

## 🎙️ Phase 04 — Realtime Voice Engine

**Goal:** Enable fast, natural speech-to-speech conversations using replaceable realtime AI providers.

**Status — in progress.** Implementation, fixture checks and live acceptance have different evidence. See the [Phase 0–4 engineering audit](AUDIT_PHASES_0_4.md).

### Must have

| Item | Evidence and outstanding work |
| --- | --- |
| Realtime provider interface | Exercised by the real adapter and simulated provider. |
| EmpirioLabs WebSocket adapter | Live Qwen session initialized and exchanged audio over one connection. |
| Configurable model and voice selection | One supported model profile. The public demo offers its documented voices per call. |
| Provider capability detection | Known model aliases and negotiated settings checked at startup. No general discovery across models. |
| Bidirectional audio streaming | Confirmed on the public page in Brave with synthetic microphone speech. Physical human conversation remains an acceptance check. |
| Audio format normalization | Capture worklet emits mono 16 kHz PCM16 LE. Playback worklet consumes 24 kHz PCM16. Live provider recognized English. |
| Session initialization | Public greeting and ready event observed. Private authentication covered separately by fixtures. |
| Realtime transcription | English utterances handled. Automatic Hindi recognition produced an unsupported transcript in the baseline. |
| Function calling integration | Native Qwen function calls are correlated to the caller turn, validated by the backend and reducer, returned as function outputs and followed by one continuation in offline tests. |
| Validated tool-result delivery | Reducer, permission checks and provider tool-result path exercised by fixtures. See the audit for live outcomes. |
| Voice activity and turn detection | Three fixture utterances produced VAD events in the initial Brave call. |
| Barge-in and interruptions | Browser queue flush exercised. Physical overlap and acoustic stop time require listening. |
| Response cancellation | Local generation retirement is tested. Upstream Qwen cancellation depends on speech VAD. |
| Playback buffer management | Worklet acknowledges render consumption and clears stale generations. |
| Bounded audio queues | Browser upload/playback and provider limits have fixture coverage. Sustained live load remains open. |
| Silence handling | Qwen handles caller turn detection. A browser playback drain receipt starts the six-second silence interval. Provider progress and tool execution have separate deadlines. Real-device turn timing remains open. |
| Connection heartbeat | WebSocket ping interval and timeout configured upstream. Live heartbeat-loss recovery not measured. |
| Session timeout and cleanup | Per-session deadlines and resource disposal exercised by fixtures. |
| Usage and cost tracking | Token usage comes from the provider. Monetary cost is available only with explicit provider reporting. |
| Hindi, Hinglish and English voice testing | Partial live evidence. A fluent multilingual listening pass is outstanding. |

### Good to have

| Item | Status |
| --- | --- |
| Multiple model support | Deferred. This phase uses the selected Qwen model. |
| Voice customization | Per-call selection from the supported presets. |
| Latency breakdown | Backend provider timing and browser render/clear timing. Physical end-to-end measurements remain open. |
| Configurable speaking behaviour | Agent configuration supplies instructions. Wider tuning and natural delivery remain unverified. |
| Provider-specific recovery strategies | Late or missing response events, stale audio, empty replies and a missing terminal continuation have bounded handling. Extended outage and reconnect acceptance remains open. |

### Development model

`qwen3-8-omni-flash-realtime`

Models and voices remain configurable without modifying the core agent engine.

### Completion criteria

The agent can conduct natural voice conversations, execute validated tools, handle interruptions without stale audio playback, recover or terminate safely when connections fail, and produce measurable usage and latency data.

Critical spoken decisions must remain consistent with validated business policies.

---

## 🌐 Phase 05 — Browser & Shareable Agents

**Goal:** Allow anyone with authorized access to interact with a published agent through their browser.

### Must have

- [ ] Browser transport adapter
- [ ] WebSocket session endpoint
- [ ] Session authentication
- [ ] Ephemeral session credentials for public demos without Clerk sign-in
- [ ] Browser audio protocol
- [ ] Shareable agent links
- [ ] Published agent version resolution
- [ ] Public and private access modes
- [ ] Link expiration
- [ ] Link revocation
- [ ] Session duration limits
- [ ] Rate limiting
- [ ] Concurrent session limits
- [ ] Spending limits
- [ ] Restricted public-session tools
- [ ] Live transcript events
- [ ] Structured session outcomes
- [ ] Customer consent and AI disclosure
- [ ] Minimal browser development harness

### Good to have

- [ ] PIN-protected links
- [ ] Configurable demo usage limits
- [ ] Share-link analytics
- [ ] Custom welcome messages

### Completion criteria

Multiple users can independently interact with the same published agent. Shared links provide controlled access without exposing credentials, private information or unrestricted tools.

Expired, revoked and exhausted links must be rejected correctly.

---

## 📞 Phase 06 — Telephony Integration

**Goal:** Connect Baka-chan agents to real telephone conversations.

### Must have

- [ ] Generic telephony provider interface
- [ ] Exotel integration
- [ ] Agent-to-phone-number assignment
- [ ] Authorized outbound calling
- [ ] Call lifecycle management
- [ ] Provider webhook validation
- [ ] Bidirectional audio streaming
- [ ] Telephony audio codec conversion
- [ ] Audio playback cancellation
- [ ] Call status tracking
- [ ] Duplicate request prevention
- [ ] Failed-call handling
- [ ] Customer hangup handling
- [ ] Consent-aware call recording
- [ ] Shared agent runtime integration

### Good to have

- [ ] Inbound calling
- [ ] Configurable number routing
- [ ] Callback execution
- [ ] Call disposition tracking

### Advanced

- [ ] Multiple telephony providers
- [ ] Dedicated phone numbers per agent
- [ ] Call queues
- [ ] Campaign scheduling
- [ ] Human call transfer

### Completion criteria

Telephone conversations use the same intelligence, tools and policies as browser conversations. Calls are initiated only through authorized operations, provider callbacks are validated, and failed or interrupted calls terminate safely.

Telephony availability depends on provider capabilities and account permissions. Browser conversations remain independent.

---

## 🛡️ Phase 07 — Reliability, Evaluation & Deployment

**Goal:** Make the platform reliable, observable, secure and ready for real-world demonstrations.

### Persistence

- [ ] Durable conversation sessions
- [ ] Conversation transcripts
- [ ] Structured customer information
- [ ] Tool execution records
- [ ] Conversation outcomes
- [ ] Callback records
- [ ] Supabase Storage integration
- [ ] Private call recordings
- [ ] Authorized recording export links

### Evaluation

- [ ] Business rule unit tests
- [ ] Conversation evaluation dataset
- [ ] Automated evaluation runner
- [ ] Prompt regression tests
- [ ] Provider integration tests
- [ ] Hindi and English voice evaluations
- [ ] Adversarial conversation tests
- [ ] Speech recognition error scenarios
- [ ] Tool failure scenarios
- [ ] Evaluation reports

### Reliability

- [ ] Concurrent session testing
- [ ] Load testing with simulated providers
- [ ] Resource usage monitoring
- [ ] Database failure handling
- [ ] WebSocket disconnection handling
- [ ] Bounded retry policies
- [ ] Graceful shutdown
- [ ] Session cleanup verification
- [ ] Budget exhaustion handling

### Security

- [ ] Authentication and authorization review
- [ ] Cross-session isolation tests
- [ ] Prompt injection testing
- [ ] Secret management
- [ ] Sensitive information redaction
- [ ] Public endpoint abuse prevention
- [ ] Recording privacy and consent
- [ ] Resource-level access control

### Observability

- [ ] Structured application events
- [ ] Session correlation identifiers
- [ ] Error tracking
- [ ] Response latency metrics
- [ ] Tool execution metrics
- [ ] Model usage and costs
- [ ] Conversation outcome metrics

### Deployment

- [ ] Production environment configuration
- [ ] Docker configuration
- [ ] GitHub Actions CI
- [ ] Heroku backend deployment
- [ ] Supabase production database
- [ ] Production database migrations
- [ ] HTTPS and secure WebSockets
- [ ] Deployment smoke tests
- [ ] Restart and persistence verification
- [ ] Developer documentation
- [ ] Known limitations and measured performance

### Completion criteria

The system passes its critical business, security and reliability tests. Concurrent sessions remain isolated, resource consumption is bounded, important data survives service restarts, and failures are observable and recoverable where possible.

Performance and scalability claims must be supported by actual test results.

---

# 🎨 Frontend — Baka-chan Studio

> 🔜 Coming Soon

A dedicated frontend roadmap will be introduced once the backend contracts and core runtime are stable.

### Planned capabilities

- Agent management dashboard
- Agent creation and configuration
- Prompt editor
- Model and voice selection
- Knowledge base management
- Tool configuration
- Browser voice playground
- Shareable agent pages
- Telephone integration management
- Live conversation monitoring
- Call recordings and transcripts
- Customer information and outcomes
- Evaluation dashboard
- Usage and performance analytics

**Deployment:** Next.js on Vercel.

---

# 🔬 Future Development

Features that extend Baka-chan beyond its initial release.

| Feature | Description |
|---|---|
| 💬 WhatsApp | Text-based conversations using the shared runtime |
| 🔀 Workflow Builder | Configurable business workflows |
| 🔌 Custom Integrations | External APIs, webhooks and CRM tools |
| 🧠 Advanced Memory | Persistent customer context across conversations |
| 📢 Campaigns | Automated and scheduled outbound communication |
| 📞 Number Management | Dedicated phone numbers and inbound routing |
| 👥 Multi-agent Systems | Specialized agents collaborating on complex tasks |
| 📊 Advanced Analytics | Conversation quality and business performance |
| ⚡ Horizontal Scaling | Distributed sessions and background workers when required |
| 💳 Billing | Usage-based plans and resource quotas |

---

# 🧪 Development Lifecycle

Every phase follows the same engineering process:

**Understand → Design → Discuss → Implement → Test → Review → Document → Commit**

A feature is considered complete only when:

- Its requirements are satisfied.
- Its normal and exceptional paths are tested.
- Its security and failure boundaries are understood.
- Its implementation is maintainable.
- Its limitations are documented.
- Its integration does not break existing functionality.

---

# 🏁 Product Vision

Baka-chan aims to provide a reliable foundation for creating conversational AI agents that can understand, communicate, remember and perform meaningful business actions.

The architecture evolves with real requirements while preserving simplicity, modularity and engineering discipline.

**One platform. Any business. Every conversation.**
