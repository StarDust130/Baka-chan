# 🧭 Product requirements — Baka-chan

Status: agreed vision; implementation pending. First release is a constrained interview demonstration, not an authorized production lending service.

## Problem and audience

Businesses need conversational automation that is natural, configurable and capable of completing tasks rather than merely answering questions. Reliability, traceability and low setup friction matter more than feature count.

Primary persona: a business operator/admin who configures agents and reviews outcomes. Secondary persona: an invited tester or customer who speaks with an agent. First reviewers: SalesAgents AI's hiring team.

Each Clerk organization is a business workspace. Organization admins invite team members and assign roles and permissions. Members manage agents and review outcomes within their active workspace according to their permissions.

## Product promise

Create an agent once; configure its identity, objective, instructions, model, voice, language, knowledge, structured fields, policy and approved abilities. Test it and share a browser demo. Connect an authorized telephone channel when available. Review outcomes and improve versions based on evidence.

## User journeys

1. Admin signs in with Clerk, selects an organization workspace and creates an agent from a template or custom definition. Sales, customer support and appointment booking share a runtime.
2. Admin provides business information (text first), selects approved tools and policy templates, configures model/voice and tests a draft. Publish an immutable version.
3. Admin creates a revocable share link. Reviewer opens it without signing in, selects a permitted language and speaks using their microphone after clear AI/recording disclosures. Use synthetic identity information.
4. Runtime uses that version to communicate, gather facts, perform validated actions and record structured results. Admin sees authorized conversation history and evaluation results.
5. Admin can initiate a verified, consenting test phone call through Exotel if the account permits. Calls use the same runtime.

## Priorities

| Priority | Requirements |
| --- | --- |
| Must | Generic runtime, versioned definitions, instructions and variables, scoped knowledge, validated tool registry, deterministic LAP policy, realtime S2S, browser sessions, public share link backend, session isolation, limits, transcripts/outcomes, consented demo recordings, evaluation and submission evidence |
| Should | Minimal agent-builder UI (later frontend phase), PIN-protected links, live progress, latency and usage reporting, outbound Exotel integration, second simple non-financial agent to prove reuse |
| Could | PDF/TXT/Markdown ingestion, hybrid retrieval, inbound phone routing, richer reporting, voice preview |
| Later | Dedicated phone numbers per agent, WhatsApp, visual workflows, approved third-party integrations, scheduled campaigns, multi-tenant billing, scaling beyond measured need |

The public demo, Aangan LAP scenario and original assignment deliverables outrank a broad agent-builder UI. Basic admin API comes before the frontend. Arbitrary business workflows require supported schemas, policy templates and tools; instructions alone cannot safely create new external capabilities.

## Success criteria

- Reuse the same runtime for LAP and a simple second definition without importing LAP logic into the engine.
- Reviewers can open a browser link without an admin account and test a pinned agent version.
- No successful qualification handoff when mandatory data is missing or invalid in the test suite. No duplicated callbacks under replay.
- Demonstrate natural Hindi and English, including out-of-order answers and clarification of ambiguous amounts.
- Record actual prompt revisions and provide accessible synthetic recordings/transcripts for submission.
- Enforce organization and resource permissions, session isolation, concurrency and spending limits. Public demo visitors can talk to the shared agent without Clerk sign-in, within the share link's session and tool limits. Report measured latency and failure behavior.

## Constraints and non-goals

Starting EmpirioLabs balance reported as approximately $2; Exotel trial shows 500 credits; exact billing, remaining balance and API access require verification. No real customer outreach or loan decisions. No enterprise SLA, unlimited concurrent calls, arbitrary workflow execution, model training or all-channel launch in this release. Frontend details will be designed after backend contracts stabilize.
