# ⚖️ Decisions and open questions

Status: decisions from product discussion; verify implementation and provider-specific assumptions before coding adapters. Update this file with concrete evidence, dates and consequences.

| ID | Decision | Why / trade-off |
| --- | --- | --- |
| D01 | Modular monolith | Fast delivery and simple operations; measure before horizontal scaling |
| D02 | Generic runtime + versioned agent definitions + approved policies | Reuse across use cases while preventing prompts from becoming unrestricted code |
| D03 | EmpirioLabs native speech-to-speech | Existing credits and natural realtime potential; trade-off is less direct control over generated speech |
| D04 | Qwen3.8 Omni Flash is the current model profile; future providers use the normalized voice contract | Budget-conscious; actual Hindi quality, event/tool compatibility and cost must be measured |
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
| D18 | Apply valid fields from a multi-answer LAP proposal and repair only rejected fields | The adapter normalizes unambiguous spoken amounts, tenure and categories, but model formatting still varies. Applying the valid subset avoids discarding clear facts, while field-level issues support one bounded technical repair from the same caller evidence without repeating accepted fields or asking the caller to repeat an answer. A fully rejected proposal leaves state and revision unchanged. |
| D19 | Hold terminal-proposal audio until the terminal tool is accepted | The model may speak its goodbye in the same response that proposes `end_session`. Releasing that PCM only after acceptance keeps a single farewell, avoids a duplicate continuation, and still disconnects after the matching playback receipt. If the provider emits a terminal proposal without audio, one bounded continuation may supply the closing; missing audio after that fails as `closing_audio_unconfirmed`. |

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

### Native speech-to-speech

The EmpirioLabs adapter uses `qwen3-8-omni-flash-realtime` with provider-managed turn detection and automatic replies. Customer PCM streams continuously to Qwen. A bounded sender forwards generated PCM and keeps playback pacing out of the control loop. Qwen interprets speech, handles interruptions, and retains conversation and language context. The model starts in feminine everyday Hinglish and switches language only at the caller's request or with their consent.

Qwen proposes typed tool calls. The backend checks the completed turn, tool permission, arguments, revision, and mandatory business rules. It returns the authoritative result promptly and requests one continuation. Results carry current state, confirmed and missing fields, and the validated outcome. A tool result is required before Asha describes a saved fact, callback, transfer, or eligibility outcome. Readiness requires a separate validated handoff. Asha can give a short acknowledgement for a likely slow operation while the backend runs the tool.

The browser clears playback on interruption and the backend discards stale audio. Caller speech stops upstream generation on this profile. A matching playback drain receipt starts the six-second silence interval for a contextual follow-up. Separate timeouts detect stalled generation and slow tools. Transcripts provide context and diagnostics. Human listening remains the acceptance check for spoken wording.

### Public demo input, voices and latency

The default Linux input can be a silent virtual device. Keep system selection under the caller’s control and offer an explicit browser microphone choice. A device change or voice choice takes effect when the user starts the next call. Keep device identifiers and audio samples out of server logs. Per-call metadata and aggregate counters support diagnosis without retaining customer speech.

The public maximum includes a short closing period. The server enforces the session deadline, turn and usage budgets. A failed socket ends the session. Opening another socket starts a fresh Qwen conversation.

### Authenticated loan demo name fallback (2026-12-03)

Clerk accounts may have no usable display name, and the Clerk user lookup may fail. The authenticated demo uses “the account holder” in that case rather than trusting a browser-supplied identity or inventing a name. The existing anonymous public voice API remains separate from the authenticated demo page; whether it should be retired is a later product decision.
# Demo call admission clarification (2026-12-04)

The owner requested Clerk sign-in before starting the Aangan demo call, while keeping the demo page public. This differs from the original anonymous-call requirement, which remains recorded in the PRD. The existing authenticated demo route verifies the user before connecting to the provider and binds the session to that user; this does not change the planned public share-link policy for other demos.

## Read-path and connection efficiency (2026-12-05)

Apply statement and lock timeouts once per physical connection with `set_config` after connect, keep bounded pool recycling, and pre-ping only connections idle beyond 30 seconds. The hosted Supabase Session Pooler was measured to ignore startup-packet `options` and reset session settings when the client disconnects, so startup options alone are not reliable. Commit the settings before checkout; this keeps timeout guarantees while removing an unconditional round trip from warm requests. If immediate recovery from a recently killed connection is required, set `DB_PRE_PING_IDLE_SECONDS=0` and accept a checkout round trip.

Stale conversation reconciliation is lifecycle work, not read work. GET endpoints must not mutate rows; a bounded periodic task closes stale sessions and browser recordings, with a short bounded pass at startup. Scoped Exotel recovery may still reconcile the conversation it is importing.

List and overview endpoints may combine independent aggregates into one statement when the response contract, ordering and empty-page behavior remain exact. Analytics may project only metrics consumed by the UI. Cache dashboard resources by user, organization, session, API base and path; serve cached data immediately, revalidate stale entries, deduplicate concurrent requests, and clear cached data when access is lost. A manual refresh forces one request per revision; record the attempted key, revision, TTL and invalidation generation so a refresh cannot loop. Never cache signed recording URLs.
