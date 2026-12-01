# ⚖️ Decisions and open questions

Status: decisions from product discussion; verify implementation and provider-specific assumptions before coding adapters. Update this file with concrete evidence, dates and consequences.

| ID | Decision | Why / trade-off |
| --- | --- | --- |
| D01 | Modular monolith | Fast delivery and simple operations; measure before horizontal scaling |
| D02 | Generic runtime + versioned agent definitions + approved policies | Reuse across use cases while preventing prompts from becoming unrestricted code |
| D03 | EmpirioLabs native speech-to-speech | Existing credits and natural realtime potential; trade-off is less direct control over generated speech |
| D04 | Qwen3.8 Omni Flash candidate for development; alternate model configurable | Budget-conscious; actual Hindi quality, event/tool compatibility and cost must be measured |
| D05 | No Pipecat/LangGraph for initial native S2S implementation | Avoid unnecessary dependencies; revisit if transport or audio complexity justifies them |
| D06 | Supabase PostgreSQL, full-text search, pgvector and private Storage | Durable data and assets on an ephemeral hosting filesystem. Search features land with the knowledge phase. |
| D07 | Small curated text first, hybrid RAG later | Faster and cheaper for LAP; embeddings and ingestion need testing/provider choice |
| D08 | Browser first, Exotel outbound second, inbound later | Protect assignment against telephony/KYC blockers; one trial number only |
| D09 | Public demo browser-only by default | Low friction for reviewers with revocable tokens and hard limits; no public outbound dialing |
| D10 | Backend validates critical rules and tools | Prevent invalid state transitions and side effects; spoken accuracy still requires model control/testing |
| D11 | Heroku API, Vercel web | Independently deployable; hosting plans, WS timeouts and deployment commands remain to verify |
| D12 | Backend-first, frontend roadmap later | Stable contracts and evaluation before UI; minimal shareable browser UI still mandatory before submission |
| D13 | Clerk B2B for admin identity and organizations | Managed workspaces, roles, invitations and sessions. Requires a user-to-organization data migration and backend enforcement of resource permissions. |
| D14 | Structlog with correlated lifecycle events | Human-readable local output and queryable production JSON. Limit event volume and sensitive fields. |
| D15 | Small typed exception hierarchy and safe error contracts | Consistent client behavior and request correlation. Keep HTTP and WebSocket mappings at their respective boundaries. |
| D16 | One pre-commit workflow and comprehensive GitHub Actions checks | Quick feedback on common errors with extended type, test and build checks in CI. Keep hook tooling reproducible and fast. |

## Open questions / risk register

| Question | Proposed handling / evidence needed |
| --- | --- |
| Does Exotel trial allow outbound bidirectional voice AI without business KYC? | Verify entitlement and actual consented test; no invented business details; browser fallback |
| What exact realtime events, audio sample formats, cancellation, tool ordering and transcript support are available per EmpirioLabs model? | Read current official docs and run bounded spike; do not assume OpenAI protocol compatibility |
| Can critical speech be gated on validated tool results? | Test actual spoken output; use controlled turns or compatible fallback if not; document remaining limitation |
| Which Hindi voice sounds natural and what is actual end-to-end usage? | Compare short calls and measure billed usage; reserve final demo budget |
| Mixed bank/cash income? | Clarify income details; do not qualify ambiguous cases until policy confirmed |
| Existing loan plus independently ineligible answer? | Assignment does not state precedence; conservative provisional route: never mark fresh-loan eligible; where transfer intent clear, record transfer for specialist review; document and seek evaluator confirmation |
| Above-cap request refused? | Proposed polite incomplete/declined exit, no qualification at above-cap amount |
| Unavailable originals now but can obtain later? | Current offer requires originals available; clarify timing and do not qualify while missing |
| Exact market value validity, minimum loan, tenure fractions? | Do not invent financial thresholds. Clarify nonsensical/ambiguous amounts; decide tenure representation with requirements owner |
| Is browser recording sufficient if phone access is blocked? | Ask evaluator if necessary, disclose channel honestly; preserve original prompt deliverables |
| How many concurrent sessions and public budget? | Measure fake-provider load, then limited real calls; enforce caps based on evidence and provider quotas |
| Embedding model/provider and multilingual retrieval quality? | Deferred; baseline curated text, test relevance before adopting pgvector |
| Heroku/Supabase plan costs, DB pooler compatibility, migration access and storage? | Verify actual accounts and deployment docs before release |
| Clerk verification settings and role permissions? | Confirm the instance issuer, authorized origins or audience, organization role-to-action mapping and live session behavior. |
| Which organizations inherit legacy user-owned data? | Review existing rows and require an explicit verified mapping before backfill. |

Do not resolve ambiguous policy silently. Distinguish proposed defaults, confirmed requirements, implemented behavior and tested outcomes.

Phase 2 uses integer rupees and whole years. Mixed income requires clarification. A confirmed above-cap request requires a separate cap decision; declining ends the simulation. The adapter must present a clear existing-loan or EMI-reduction intent as a transfer request before submitting other facts from the same utterance. These are provisional demonstration rules pending business review.
