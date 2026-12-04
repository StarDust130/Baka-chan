
# 🗺️ Baka-chan — Development Roadmap

> One engine. Many agents. Endless conversations.

Baka-chan is an AI-native conversational platform for building, deploying and monitoring intelligent voice agents across browsers and telephone networks.

The platform is developed incrementally, prioritizing reliable engineering, natural conversations, controlled resource usage and excellent user experience.

---

## 📊 Development Progress

**Core milestones — 5/8 completed at MVP level**

`██████████░░░░░░` 62.5%

| Phase | Milestone | Status |
|---|---|---|
| 00 | 🏗️ Project Foundation | ✅ Completed |
| 01 | ⚙️ Backend Foundation | ✅ Completed |
| 02 | 🧠 Core Agent Engine | ✅ Completed |
| 03 | 📚 Knowledge & Context Engine | ✅ Completed (development baseline) |
| 04 | 🎙️ Realtime Voice Engine | ✅ MVP Completed |
| 05 | 🌐 Browser & Shareable Agents | 🚧 Partially Completed |
| 06 | 📞 Telephony Integration | 🔮 ONLY for Speacial Users |
| 07 | 🛡️ Reliability, Evaluation & Deployment | 🚧 Partially Completed |
| — | 🎨 Baka-chan Studio | 🚧 Active Development |

**Current focus:** Phase 06 — Inbound telephone conversations through Exotel using the existing Baka-chan voice engine.

### Live Deployment

- **Platform:** https://baka-chan.chandrashekhar.me
- **Live agent:** https://baka-chan.chandrashekhar.me/demo/loan-agent
- **Backend:** https://api-baka-chan.chandrashekhar.me
- **Frontend hosting:** Vercel
- **Backend hosting:** Heroku
- **Database and storage:** Supabase
- **Authentication:** Clerk

---

## 🎯 Engineering Philosophy

- Build for real problems, not hypothetical complexity.
- Start simple and introduce complexity only when necessary.
- Maintain one reusable agent engine across communication channels.
- Keep business logic independent of providers and transports.
- Let AI understand and communicate; let software enforce critical decisions.
- Design for predictable failures and controlled resource usage.
- Prioritize correctness, maintainability, security and user experience.
- Measure performance before optimizing.
- Preserve working functionality while introducing new capabilities.
- Complete, test, review and document every milestone.

---

# ⚙️ Backend Development

## ✅ Phase 00 — Project Foundation

**Goal:** Establish a clean, reproducible development environment.

- ✅ Monorepo structure
- ✅ Python and uv setup
- ✅ Backend dependencies
- ✅ Next.js frontend workspace
- ✅ Dependency lockfiles
- ✅ Git repository
- ✅ Modular directory structure

### Outcome

A structured foundation for independent backend and frontend development.

---

## ✅ Phase 01 — Backend Foundation

**Goal:** Establish the infrastructure required to create, configure and manage AI agents.

### Core Infrastructure

- ✅ FastAPI application and lifecycle management
- ✅ Typed environment configuration
- ✅ Structured logging and request identifiers
- ✅ Centralized exception handling
- ✅ Versioned REST APIs
- ✅ WebSocket error contracts
- ✅ Health and readiness endpoints
- ✅ Supabase PostgreSQL integration
- ✅ SQLAlchemy asynchronous database sessions
- ✅ Alembic migrations
- ✅ Database connection pooling and timeouts
- ✅ Clerk authentication
- ✅ Organization-based authorization
- ✅ Agent configuration schema
- ✅ Agent CRUD operations
- ✅ Draft and published agent versions
- ✅ Organization and resource isolation
- ✅ Unit and integration tests
- ✅ Backend CI and pre-commit checks

### Future Improvements

- [ ] Database connection monitoring
- [ ] Comprehensive frontend CI checks
- [ ] Automated dependency security reviews

### Completion Criteria

Authenticated users can create and manage independent agents. Published configurations remain immutable, database migrations work, and invalid operations are rejected correctly.

---

## ✅ Phase 02 — Core Agent Engine

**Goal:** Build a reusable intelligence layer independent of AI providers, business domains and communication channels.

### Core Capabilities

- ✅ Generic agent configuration
- ✅ Session orchestration
- ✅ Conversation lifecycle management
- ✅ Typed conversation state
- ✅ Structured information extraction
- ✅ Session event contracts
- ✅ Tool registry and execution
- ✅ Tool argument validation
- ✅ Tool permissions and allowlists
- ✅ Idempotent tool execution
- ✅ Business policy interface
- ✅ Deterministic state transitions
- ✅ Conversation completion conditions
- ✅ Session isolation
- ✅ Timeout and cancellation handling

### First Business Use Case — Aangan Capital LAP

**Agent:** Asha

- ✅ Customer identity confirmation
- ✅ Loan offer presentation
- ✅ Seven eligibility question groups
- ✅ Out-of-order information collection
- ✅ Correction and ambiguity handling
- ✅ Deterministic eligibility validation
- ✅ Loan amount limit enforcement
- ✅ Loan transfer request handling
- ✅ Callback request collection
- ✅ Validated human handoff decisions
- ✅ Hindi, Hinglish and English instructions
- ✅ Dynamic customer context
- ✅ Structured conversation outcomes

> Callback and handoff decisions are simulated in the demonstration. The platform does not issue actual loan approvals or automatically initiate real financial operations.

### Runtime Reusability

- ✅ Second agent definition demonstrating runtime reuse
- ✅ Configurable structured data collection
- ✅ Text-based development playground

### Completion Criteria

Business decisions are enforced by validated software policies rather than relying exclusively on model-generated responses.

New agent definitions can reuse the existing runtime without duplicating core intelligence.

---

## ✅ Phase 03 — Knowledge & Context Engine

**Goal:** Give agents accurate, relevant business knowledge without unnecessary context or latency.

### Core Capabilities

- ✅ Dynamic system prompt builder
- ✅ Agent identity and personality context
- ✅ Session-specific customer context
- ✅ Structured conversation memory
- ✅ Conversation history management
- ✅ Context size management
- ✅ Knowledge base creation and management
- ✅ Text-based knowledge ingestion
- ✅ PDF, Markdown and TXT ingestion
- ✅ Document chunking
- ✅ Embedding generation
- ✅ PostgreSQL full-text search
- ✅ pgvector semantic retrieval
- ✅ Hybrid retrieval
- ✅ Agent-scoped knowledge retrieval
- ✅ Knowledge search tool
- ✅ Source metadata tracking
- ✅ Version-pinned knowledge
- ✅ Unknown-answer handling
- ✅ Protection against untrusted document instructions
- ✅ Knowledge retrieval evaluations

### Production Follow-up

- [ ] Reliable production embedding model provisioning
- [ ] Verify retrieval quality in the deployed environment
- [ ] Measure embedding memory and CPU consumption

### Future Improvements

- [ ] Retrieval caching
- [ ] Conversation summarization
- [ ] Website knowledge ingestion
- [ ] Retrieval reranking
- [ ] Cross-session customer memory
- [ ] Automated knowledge synchronization

### Completion Criteria

Agents retrieve relevant information from their own knowledge bases, maintain compact context and never access another agent's private knowledge.

The development baseline is complete. Production semantic retrieval remains subject to embedding availability.

---

## ✅ Phase 04 — Realtime Voice Engine

**Goal:** Enable natural, low-latency speech-to-speech conversations using replaceable realtime AI providers.

**Status:** MVP implementation completed and exercised in local and deployed browser environments.

### Realtime Infrastructure

- ✅ Realtime provider interface
- ✅ EmpirioLabs WebSocket adapter
- ✅ Configurable model and voice selection
- ✅ Bidirectional audio streaming
- ✅ Browser microphone capture
- ✅ Realtime audio playback
- ✅ Audio format normalization
- ✅ Voice activity detection
- ✅ Session initialization
- ✅ Session authentication
- ✅ Automatic authentication renewal
- ✅ Realtime transcription
- ✅ Native function calling
- ✅ Validated tool-result delivery
- ✅ Bounded audio queues
- ✅ Connection heartbeat and timeouts
- ✅ Session cancellation and cleanup

### Conversation Experience

- ✅ Natural speech-to-speech interaction
- ✅ Hindi, Hinglish and English conversations
- ✅ Barge-in support
- ✅ Stale playback cancellation
- ✅ Silence handling
- ✅ Context-aware responses
- ✅ Business policy enforcement
- ✅ Conversation outcome generation
- ✅ Automatic call termination
- ✅ Playback acknowledgement before termination

### Persistence and Observability

- ✅ Conversation history
- ✅ Structured customer information
- ✅ Transcript persistence
- ✅ Conversation outcome persistence
- ✅ Browser call recording pipeline
- ✅ Response latency measurements
- ✅ Audio forwarding measurements
- ✅ Provider usage tracking
- ✅ Structured voice lifecycle logs

### Remaining Quality Improvements

- [ ] Improve multilingual transcription reliability
- [ ] Reduce repetitive responses and closing statements
- [ ] Expand physical-device interruption testing
- [ ] Measure end-to-end audible latency
- [ ] Expand provider failure and recovery evaluations
- [ ] Sustained concurrent-session testing
- [ ] Complete production recording acceptance tests

### Development Model

`qwen3-8-omni-flash-realtime`

### Completion Criteria

The agent conducts complete voice conversations, executes validated tools, handles interruptions, produces structured business outcomes and terminates safely.

The MVP is operational. Remaining quality and reliability improvements continue in Phase 07.

---

## 🚧 Phase 05 — Browser & Shareable Agents

**Goal:** Allow users to interact with published agents through controlled, shareable browser experiences.

### Current Browser MVP

- ✅ Browser voice transport
- ✅ Secure WebSocket session endpoint
- ✅ Clerk session authentication
- ✅ Browser audio protocol
- ✅ Published agent version resolution
- ✅ Dedicated shareable Asha demo page
- ✅ Model-supported voice selection
- ✅ Microphone permission handling
- ✅ Live voice conversation controls
- ✅ Session duration and resource limits
- ✅ Concurrent connection limits
- ✅ Restricted demonstration tools
- ✅ Customer consent and AI disclosure
- ✅ Conversation recording pipeline
- ✅ Structured session outcomes
- ✅ Production browser deployment

### Multi-Channel Demo Experience

- [ ] Browser Call and Phone Call selector
- [ ] Inbound phone calling instructions
- [ ] Configured telephone number display
- [ ] Click-to-call support on mobile
- [ ] Copy phone number action
- [ ] Restricted trial access instructions
- [ ] Telephony availability indicators
- [ ] Preserve existing browser call behavior

### Future Share-Link Management

- [ ] Generic shareable links for published agents
- [ ] Public and private access modes
- [ ] Anonymous sessions with scoped ephemeral credentials
- [ ] Link expiration
- [ ] Link revocation
- [ ] PIN-protected links
- [ ] Per-link usage limits
- [ ] Per-link spending limits
- [ ] Share-link analytics

### Completion Criteria

Authorized users can access published agents through browser or telephone channels without exposing private credentials, organization data or unrestricted tools.

Generic share-link management remains a separate future milestone.

---

## 🚧 Phase 06 — Telephony Integration

**Goal:** Connect existing Baka-chan agents to real telephone conversations without duplicating the intelligence layer.

**Implementation strategy:** Inbound first.

**Provider:** Exotel Voicebot / AgentStream.

### Architecture

Browser and telephone conversations use the same agent engine, tools, policies, knowledge and persistence layer.

    Browser WebSocket ──────┐
                            │
                            ▼
                     Voice Transport
                            ▲
                            │
    Exotel AgentStream ─────┘
                            │
                            ▼
                  Baka-chan Voice Engine
                            │
                ┌───────────┼───────────┐
                ▼           ▼           ▼
              Tools      Policies    Knowledge
                └───────────┼───────────┘
                            ▼
                  Conversation Persistence
                            │
                            ▼
                    Logs and Analytics

No new microservices, AI providers or databases are required for the initial implementation.

### Phase 6.0 — Exotel Connectivity Proof

**Goal:** Confirm that the current Exotel account supports external bidirectional voice streaming.

- ✅ Exotel trial account available
- ✅ Trial phone number available
- ✅ Voicebot applet available
- ✅ Custom WebSocket URL configuration available
- ✅ Implement secured temporary WebSocket test endpoint (disabled by default)
- ✅ Configure Voicebot test flow
- ✅ Connect authorized inbound test call
- ✅ Receive Exotel audio events
- ✅ Send audio back to the caller
- ✅ Validate documented PCM formats and playback mark handling in focused tests
- ✅ Verify negotiated audio format on a live call
- ✅ Verify playback acknowledgement behavior on a live call
- ✅ Verify stream termination and hangup on a live call

**Acceptance gate:** A real telephone call must successfully exchange audio in both directions before full integration proceeds. The local Cloudflare Tunnel call met the audio gate at 16 kHz with audible echo and 80 playback acknowledgements. Exotel reported `128kbps` as advisory metadata. See the [development log](DEVELOPMENT_LOG.md) for the measured byte counts.

If Exotel rejects streaming because of account restrictions, resolve provider permissions first.

### Phase 6.1 — Shared Voice Transport

**Goal:** Reuse the existing voice engine across browser and telephone channels.

- ✅ Review existing browser transport boundaries
- ✅ Extract minimal shared transport interface
- ✅ Standardize incoming audio events
- ✅ Standardize outgoing audio delivery
- ✅ Standardize playback cancellation
- ✅ Standardize playback completion
- ✅ Standardize transport disconnect events
- ✅ Separate transport identity from agent intelligence
- ✅ Verify browser protocol compatibility in automated tests
- ✅ Run browser regression tests
- ✅ Complete live browser acceptance with real audio, renewal and recording

Avoid speculative abstractions. Extract only the functionality needed by both transports.

### Phase 6.2 — Exotel Audio Adapter

**Goal:** Translate telephone audio into the existing realtime provider's audio protocol.

- ✅ Exotel WebSocket stream endpoint
- ✅ Provider connection authentication
- ✅ Stream initialization and metadata validation
- ✅ Exotel call and stream identifiers
- ✅ Incoming audio decoding
- ✅ Outgoing audio encoding
- ✅ Streaming PCM resampling where required
- ✅ Audio frame validation
- ✅ Bounded audio queues
- ✅ Backpressure handling
- ✅ Shared voice engine integration
- ✅ Observe inbound AI speech and successful customer verification on a live call
- ✅ Repeat live acceptance and verify smooth playback, interruptions and clean termination

The adapter accepts the verified 16 kHz Voicebot PCM profile. See the [local acceptance procedure](TESTING.md#phase-62-inbound-exotel-acceptance).

### Phase 6.3 — Telephone Conversation Lifecycle

**Goal:** Make telephone conversations natural and reliable.

- [x] Inbound-specific agent greeting
- [x] AI identity disclosure
- [x] Recording consent handling
- [x] Caller context initialization
- [x] Realtime speech detection
- [x] Barge-in and interruption handling
- [x] Provider playback cancellation
- [x] Playback acknowledgement correlation
- [x] Silence handling
- [x] Customer hangup detection
- [x] Automatic agent hangup
- [x] Maximum call duration
- [x] Connection timeout handling
- [x] Provider failure handling
- [x] Graceful terminal response playback
- [x] Session resource cleanup

Inbound callers begin at identity verification after their purpose is understood.

- [ ] Live acceptance of the inbound greeting and inactivity handling

### Phase 6.4 — Telephone Persistence & Recordings

**Goal:** Store telephone conversations alongside existing browser conversations.

- [x] Conversation channel field
- [x] Browser and phone channel values
- [x] Provider call identifier
- [x] Provider stream identifier
- [x] Masked caller phone number
- [x] Call direction
- [x] Call lifecycle status
- [x] Call start, connection and end timestamps
- [x] Structured conversation outcomes
- [x] Caller and agent transcripts
- [x] Customer information
- [x] Tool execution events
- [x] Response latency metrics
- [x] Consent-aware recording collection
- [x] Authorized provider recording retrieval
- [x] Private Supabase recording storage
- [x] Recording availability status
- [x] Idempotent callback processing
- [x] Duplicate conversation prevention
- [x] Organization and agent ownership enforcement
- [x] Backward-compatible database migrations

Phone recordings are collected through the telephone integration rather than browser MediaRecorder.

Raw caller identifiers and recording URLs must never be exposed publicly.

- [ ] Verify the live IVR branches, Exotel recording entitlement and private playback

### Phase 6.5 — Multi-Channel Demo UI

**Goal:** Extend the existing Asha demonstration without creating unnecessary new pages.

Existing route:

`/demo/loan-agent`

#### Browser Call

- ✅ Existing microphone-based voice experience
- ✅ Voice selection
- ✅ Start and end call controls
- ✅ Browser recording pipeline

#### Phone Call

- [x] Show a secondary phone option below the browser controls while the browser call is idle or finished
- [x] Display configured Exotel number
- [x] Click-to-call action
- [x] Copy number action
- [ ] Explain trial PIN requirements
- [ ] Clear inbound calling instructions
- [x] Mobile-friendly layout
- [ ] Feature availability and error states
- [ ] Recording disclosure
- [ ] Controlled tester access

The initial telephone experience will use inbound calls to minimize friction.

Trial PINs and personal verification details must not be published in the public demo.

### Phase 6.6 — Logs & Analytics Integration

**Goal:** Present both communication channels through the same monitoring experience.

#### Conversation Logs

- [ ] Browser / Phone channel indicator
- [ ] Channel filters
- [ ] Masked caller number
- [ ] Inbound call direction
- [ ] Telephone call status
- [ ] Phone conversation transcripts
- [ ] Phone recording playback
- [ ] Customer information and outcomes
- [ ] Technical provider metadata

#### Analytics

- [ ] Total conversations by channel
- [ ] Browser call count
- [ ] Telephone call count
- [ ] Completion rates by channel
- [ ] Average conversation duration
- [ ] Response latency by channel
- [ ] Business outcome distribution
- [ ] Recording availability
- [ ] Telephone connection failures
- [ ] Provider usage metrics when available

Reuse existing analytics components and metric definitions.

Do not invent unavailable measurements or treat server-side audio latency as actual audible telephone latency.

### Phase 6.7 — Security, Testing & Deployment

**Goal:** Release a controlled, reliable telephone demonstration.

- [ ] Provider webhook validation
- [ ] Authenticated stream initialization
- [ ] Short-lived stream authorization
- [ ] Replay protection
- [ ] Duplicate event handling
- [ ] Agent and organization routing validation
- [ ] Caller access controls
- [ ] Concurrent telephone call limits
- [ ] Maximum call duration enforcement
- [ ] Resource and spending limits
- [ ] Telephone feature flag
- [ ] Secure credential storage
- [ ] Sensitive information redaction
- [ ] Recording consent and privacy review
- [ ] Exotel adapter unit tests
- [ ] Simulated telephone integration tests
- [ ] Browser regression tests
- [ ] Real telephone acceptance tests
- [ ] Production database migrations
- [ ] Heroku deployment
- [ ] Vercel deployment
- [ ] Production smoke tests
- [ ] Documentation and known limitations

### Initial Release Constraints

- One telephone agent: Asha
- Inbound calls only
- One concurrent telephone session initially
- Configurable five-minute call duration limit initially
- Controlled tester access
- No unrestricted outbound calling
- No real financial approvals
- No automatic SMS campaigns
- No actual human call transfers

### Deferred Telephony Features

- [ ] Verified outbound calling
- [ ] Customer-requested callbacks
- [ ] Dedicated phone numbers
- [ ] Configurable agent-to-number assignment
- [ ] Dynamic number routing
- [ ] Human call transfers
- [ ] SMS integration
- [ ] Automated campaigns
- [ ] Multiple telephony providers
- [ ] Call queues

### Completion Criteria

An authorized caller can dial the configured telephone number, connect to Asha, conduct a natural conversation, receive a complete closing response and end the call safely.

The conversation, transcript, customer information, outcome and consented recording are stored and accessible through the authorized dashboard.

The existing browser experience must continue working without regression.

---

## 🚧 Phase 07 — Reliability, Evaluation & Deployment

**Goal:** Make the platform reliable, observable, secure and ready for increasingly realistic workloads.

This phase has already been partially implemented alongside Phase 04.

### Persistence

- ✅ Durable conversation sessions
- ✅ Conversation transcripts
- ✅ Structured customer information
- ✅ Tool execution records
- ✅ Conversation outcomes
- ✅ Callback request records
- ✅ Supabase Storage integration
- ✅ Private recording storage pipeline
- ✅ Authorized recording access
- ✅ Recording availability tracking
- [ ] Telephone recording persistence
- [ ] Complete production recording acceptance
- [ ] Recovery strategy for failed persistence
- [ ] Automated data retention and cleanup

### Evaluation

- ✅ Business rule unit tests
- ✅ Agent engine integration tests
- ✅ Provider fixture tests
- ✅ Browser regression tests
- ✅ Knowledge retrieval evaluations
- ✅ 85 scenario definitions for Asha voice evaluation
- [ ] Automated evaluation runner
- [ ] Expanded prompt regression coverage
- [ ] Hindi, Hinglish and English listening evaluations
- [ ] Adversarial conversation tests
- [ ] Speech recognition error scenarios
- [ ] Telephone transport evaluations
- ✅ Offline paired scoring for human-reviewed Asha audio observations
- [ ] Paired live baseline and candidate report

### Reliability

- ✅ Database failure handling
- ✅ WebSocket disconnection handling
- ✅ Bounded retry policies
- ✅ Graceful application shutdown
- ✅ Authentication renewal
- ✅ Session cleanup
- ✅ Bounded audio queues
- [ ] Sustained concurrent-session testing
- [ ] Load testing with simulated providers
- [ ] Resource usage monitoring
- [ ] Extended provider outage recovery
- [ ] Budget exhaustion testing
- [ ] Restart and persistence verification

### Security

- ✅ Clerk authentication
- ✅ Organization authorization
- ✅ Resource-level access control
- ✅ Secret management
- ✅ Private recording access
- ✅ Verified database TLS connections
- ✅ Secure WebSocket connections
- ✅ Tool permissions and validation
- [ ] Comprehensive security review
- [ ] Expanded cross-session isolation tests
- [ ] Expanded prompt injection testing
- [ ] Telephone endpoint abuse prevention
- [ ] Credential rotation verification
- [ ] Recording retention policies

### Observability

- ✅ Structured application events
- ✅ Request and session identifiers
- ✅ Error tracking
- ✅ Response latency metrics
- ✅ Audio forwarding metrics
- ✅ Tool execution records
- ✅ Provider token usage tracking
- ✅ Conversation outcome metrics
- ✅ Conversation analytics dashboard
- [ ] Telephone-specific metrics
- [ ] Resource utilization dashboards
- [ ] Monetary cost tracking where available
- [ ] Operational alerting

### Deployment

- ✅ Production environment configuration
- ✅ Heroku backend deployment
- ✅ Vercel frontend deployment
- ✅ Supabase production database
- ✅ Production database migrations
- ✅ Custom domains
- ✅ HTTPS and secure WebSockets
- ✅ Production Clerk authentication
- ✅ Database readiness checks
- ✅ GitHub Actions backend CI
- [ ] Production embedding model provisioning
- [ ] Automated deployment migration workflow
- [ ] Complete deployment smoke-test suite
- [ ] Docker configuration
- [ ] Backup and recovery verification
- [ ] Production performance benchmarks
- [ ] Final developer documentation

### Completion Criteria

The system passes critical business, security and reliability tests.

Concurrent sessions remain isolated, resource consumption is bounded, important data survives failures where supported, and operational problems are observable.

Performance, scalability and reliability claims must be supported by actual measurements.

---

# 🎨 Frontend — Baka-chan Studio

**Status:** Active development.

Baka-chan Studio provides a unified interface for configuring agents, interacting with them and reviewing conversation performance.

### Current Capabilities

- ✅ Landing page
- ✅ Authentication
- ✅ Workspace-based dashboard
- ✅ Agent management foundation
- ✅ Knowledge base management foundation
- ✅ Browser voice demonstration
- ✅ Shareable Asha demo page
- ✅ Conversation history
- ✅ Conversation details
- ✅ Transcript review
- ✅ Recording playback interface
- ✅ Customer information and outcomes
- ✅ Conversation analytics
- ✅ Response time visualization
- ✅ Operational measurements
- ✅ Light and dark themes
- ✅ Production deployment

### Current Frontend Focus

- [ ] Multi-channel demo experience
- [ ] Inbound phone calling UI
- [ ] Browser / Phone conversation filters
- [ ] Channel-specific analytics
- [ ] Telephone recording review
- [ ] Responsive telephone experience
- [ ] End-to-end frontend regression testing

### Future Capabilities

- [ ] Complete agent configuration experience
- [ ] Advanced prompt editor
- [ ] Tool configuration
- [ ] Generic share-link management
- [ ] Phone number management
- [ ] Messaging integration
- [ ] Live conversation monitoring
- [ ] Evaluation dashboard
- [ ] Usage and billing dashboard

**Deployment:** Next.js on Vercel.

---

# 🔬 Future Development

Features extending the platform beyond its initial voice-agent release.

| Feature | Description |
|---|---|
| 📞 Outbound Calling | Authorized AI-initiated telephone calls |
| 💬 SMS | Transactional messages and follow-ups |
| 💬 WhatsApp | Text conversations using the shared runtime |
| 🔀 Workflow Builder | Configurable business workflows |
| 🔌 Custom Integrations | External APIs, webhooks and CRM systems |
| 🧠 Advanced Memory | Persistent customer context |
| 📢 Campaigns | Scheduled and authorized communications |
| 📞 Number Management | Dedicated numbers and configurable routing |
| 👥 Multi-agent Systems | Specialized agents collaborating on tasks |
| 📊 Advanced Analytics | Conversation quality and business performance |
| ⚡ Horizontal Scaling | Distributed sessions and workers when required |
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

A successful demonstration does not automatically establish production-scale reliability.

---

# 🏁 Product Vision

Baka-chan aims to provide a reliable foundation for creating conversational AI agents that understand, communicate, remember and perform meaningful business actions.

Agents should operate across communication channels without requiring separate intelligence engines.

The architecture evolves with real requirements while preserving simplicity, modularity and engineering discipline.

**One engine. Any business. Every conversation.**
