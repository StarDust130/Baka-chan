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
| D17 | Native Qwen speech is streamed without transcript approval; the backend validates tools and outcomes | Removes the one-second approval wait and the withheld or mismatched replies that broke natural conversation and language switching. The reducer still rejects unsupported facts and terminal outcomes; wording control is now prompt- and result-guided, so human listening remains mandatory. |

## Open questions / risk register

| Question | Proposed handling / evidence needed |
| --- | --- |
| Does Exotel trial allow outbound bidirectional voice AI without business KYC? | Verify entitlement and actual consented test; no invented business details; browser fallback |
| What exact realtime events, audio sample formats, cancellation, tool ordering and transcript support are available per EmpirioLabs model? | Read current official docs and run bounded spike; do not assume OpenAI protocol compatibility |
| Can critical operations be validated before the model claims success? | Tool results are authoritative and are returned before a continuation; prompt and result payload forbid success claims. Native wording cannot be proveably gated without the removed approval delay. Test spoken outcomes and document the residual risk. |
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

The LAP demo records explicitly confirmed unemployment as `occupation=unemployed` and explicitly confirmed absence of current income as `income_mode=no_income`. Either ends preliminary screening as `ineligible`. No salaried job can mean self-employment, and no bank payment or salary can mean income from another source. Clarify those answers and leave eligibility open until the underlying fact is confirmed. Explicit refusal is `declined`. A screening that cannot continue without a confirmed disqualifying fact or refusal is `incomplete`. This interpretation adds no minimum loan amount, income, or property value.

## Phase 4 speech control

### Earlier gated prototype (superseded)

The first live EmpirioLabs path used Qwen with automatic responses disabled, mono PCM input and a text-only tool proposal followed by separately requested native audio. It compared the completed audio transcript with the approved wording before releasing buffered PCM. That approach added a transcript wait, withheld natural paraphrases and broke ordinary language switching, so it is no longer the current transport. A separate Seed TTS synthesis connection was an even earlier prototype. For knowledge, the gated path required a matching curated FAQ and otherwise abstained.

### Native speech-to-speech (current)

The current path uses only `qwen3-8-omni-flash-realtime` with `server_vad` and automatic responses. Ordinary speech is normalized to PCM and streamed to the browser as it arrives; the assistant transcript is used for history and diagnostics, not as a speech gate. Qwen proposes tool calls, the backend checks allowlist, permissions, revision, arguments and transcript evidence, then returns the authoritative result as a `function_call_output` and requests one continuation. The result carries the validated stage, outcome, missing fields and a safe next question. Nothing may claim a saved fact, callback, transfer, qualification or approval before that result.

`idle_timeout_ms` (12 s) supplies a natural silence follow-up instead of fixed local lines; the second unanswered idle ends with a short goodbye. Speaking while Qwen is replying interrupts generation upstream. Locally the affected response is marked stale, its late PCM is dropped and the browser receives `output_finished`; a browser interrupt additionally clears playback. The provider transcript is still not proof of what a listener heard, and critical wording requires human acceptance.

### Public demo input, voices and latency

The default Linux input can be a silent virtual device. Keep system selection under the caller’s control and offer an explicit browser microphone choice. A device change or voice choice takes effect when the user starts the next call. Keep device identifiers and audio samples out of server logs. Per-call metadata and aggregate counters support diagnosis without retaining customer speech.

Deterministic direct decisions still run for complete, unambiguous cues, but they no longer choose approved wording. They update the same reducer and can end the session after the current playback. Identity, interest, cap acceptance and refusals use stage-specific cues. The complete prompt and prior versions remain in the runtime and historical report.

### Phase 4 final reliability

Keep Qwen's native replies and direct PCM. The opening asks only for identity. A model quote can disagree with provider ASR even when the caller's meaning is clear, so the bound final transcript governs confirmation. Status and next-step instructions accompany accepted, rejected and tentative tool outcomes. Unsupported or ambiguous wording stays unconfirmed. Fixture tests cannot establish that Qwen consistently follows these instructions in spoken replies.

The 30-minute public maximum includes a short closing period. The deadline and resource limits stay server-side, and a failed socket ends the current session. A brief upload stall can recover within the existing buffer. Reopening a closed socket would create a new Qwen conversation, so callers can start a fresh call after a disconnect.


### Model-led interpretation with semantic VAD

The realtime model interprets the caller audio and sends typed tool calls. The backend uses the completed turn, permissions and the existing policy state to decide whether a tool can execute. Transcripts provide history and diagnostics. Structured decisions still require the appropriate business stage; readiness requires a separate validated handoff. Qwen-specific settings and wire events stay in the EmpirioLabs adapter. Semantic VAD replaces the vendor idle-timer path and automatic tool continuations happen when results arrive.
