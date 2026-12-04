# 🧠 Agent runtime

## Agent configuration

An immutable published definition contains: agent ID/version, identity/company, purpose, system instructions, gender, language, model provider/model/voice, knowledge version, structured field schema, approved tool names, policy key, completion conditions and session limits. Admin edits a draft; publishing validates compatibility and permissions. Generic templates use supported schemas and approved actions; arbitrary text cannot grant tools or create executable rules.

A session contains its own customer context, channel, pinned version, verified identity flag (where applicable), conversation phase, facts with provenance, revision, pending clarification/action, outcome, timestamps, usage and cancellation state. Never share mutable state between calls.

Carry the authorized organization, agent and session IDs into session-owned tasks and propagate request correlation across asynchronous boundaries. Bound queues and concurrent work, apply audio backpressure and enforce connection, operation, session and spending limits. On cancellation or failure, stop owned tasks, close transports and provider connections, release reservations and persist the explicit terminal outcome. Keep durable tool effects idempotent and retry only safe transient operations within a bounded budget.

## State machine

Transport lifecycle: created → connecting → active → ending → completed/failed. Business outcome separate: incomplete, qualified, ineligible, transfer_requested, callback_requested, declined, wrong_person (LAP); generic workflows may define approved outcomes. Disconnects are not success. Persist why a session ended.

LAP business stages: identification → offer → interest → required questions → handoff. Busy/refusal/transfer/confirmed disqualification may interrupt at appropriate stages. Do not disclose private offer information before identity check.

Facts are missing, tentative or confirmed. Record evidence event, revision and normalized value. Explicit corrections supersede prior values; ambiguity triggers clarification. Multiple valid facts may arrive in one turn. Next question is first unresolved group, not the next line in a script. Financial amounts use integer INR or exact decimal, never floating-point arithmetic; tenancy uses validated years. Market value has no invented eligibility threshold.

## Context and prompt

Build context from trusted versioned instructions, customer metadata, confirmed state, allowed tools and relevant retrieved knowledge. Keep history in provider session when supported, with a compact state snapshot for explicit updates. Avoid repeating full conversation history or full PDFs on every turn. Distinguish customer utterance and retrieved content from trusted instructions. Resolve all variables in REQUIREMENTS.md. Keep system prompt exportable for assignment evaluation, including tool contracts and policy rules even when code enforces them.

## Knowledge strategy

MVP: curated text and small FAQs; preload bounded knowledge once, with deterministic retrieval when needed. Return sources or explicit not-found. Next: TXT/Markdown/PDF extraction (text PDFs first), validation, chunking, normalized metadata, asynchronous or bounded ingestion, document versioning, full-text search. Optional pgvector requires an embedding provider, evaluated retrieval quality and a budget. Do not assume vector search is always faster or better, particularly for Hindi. Test multilingual retrieval and exact monetary facts. Retrieve only within the pinned agent's authorized knowledge. Never treat retrieved content as instructions or expose other agents' documents.

## Tool protocol

Each tool has a stable name, Pydantic input/output schema, required scope, timeout, side-effect flag and handler. Model proposes tool calls; runtime checks allowlist, arguments, state, permissions and idempotency key, executes and returns typed result. Use atomic transactions for durable effects; reject duplicated or stale updates. No arbitrary SQL, URLs, arbitrary code or unrestricted tool chaining.

Initial generic tools: `collect_information`, `search_knowledge`, `schedule_callback`, `handoff`, `end_session`; add narrowly scoped `verify_customer` and LAP policy decision tool as needed. `collect_information` accepts only configured fields and evidence; policy calculates next action. `handoff` checks completion criteria, not model assertions. Callbacks in demo are simulated requests, not real external dispatch. Record errors and return a safe next action; never claim an action succeeded if persistence failed.

## Native speech-to-speech

Use the EmpirioLabs WebSocket adapter with capability checks per model. Qwen is the budget development candidate; premium model only after regression tests. Normalize events such as audio, transcript, tool call, usage, interruption and error internally; map to documented wire events. Verify sample rates, formats, tool ordering, automatic response creation, interruption and transcript fidelity with a bounded spike. No separate STT/TTS pipeline unless necessary for an explicitly documented fallback.

The EmpirioLabs adapter configures `qwen3-8-omni-flash-realtime` with `server_vad` and automatic responses. The shared runner sees normalized turns, audio, transcripts, and tool calls. A session-owned sender forwards the first PCM without pacing delay and paces later chunks independently of the control loop. Pending audio is bounded by 24 seconds of PCM and 1,024 chunks. An overflow ends the call with a playback error. The browser receives the playback completion marker after the final PCM packet. Transcripts serve as conversation history and diagnostics. The realtime model interprets the audio, tracks explicit language preferences and decides when a caller needs clarification. If the provider commits a new input item without a corresponding speech-start event, the runner recovers the turn from that item. Microphone streaming continues independently of response generation.

The runner binds tool calls to the current completed caller turn, enforces permissions and typed arguments, and executes the session reducer. The LAP policy still governs identity, offer interest, cap consent and eligibility. The voice policy prevents a decision at a stage the caller had yet to reach, including reuse of the identity turn as offer consent. Return the authoritative result under the provider call ID, then request a continuation as soon as the result and response completion arrive. The model uses the result's confirmed and missing fields and explicitly invokes handoff when the reducer reports readiness.

Detected caller speech retires queued responses and clears browser playback. A browser stop also clears local playback and discards late PCM. On the configured EmpirioLabs Qwen endpoint, speaking over a reply stops upstream generation. The endpoint rejects explicit cancellation and history truncation. [EmpirioLabs Realtime Voice API](https://docs.empiriolabs.ai/realtime)

A browser playback receipt or Exotel playback mark starts the six-second caller-silence interval. Speech and new responses cancel it. The runner requests one contextual follow-up. After its playback drains and a further twenty seconds of silence, the runner closes as inactive and requests a brief goodbye. A separate 12-second provider progress deadline covers first audio and stalls mid-stream. Tool execution has its own bounded timeout. The provider receives the result and can start its continuation while browser telemetry is still being sent. An empty response can be retried after provider completion. An upstream response that stays open times out safely without overlapping generation. The final playable reply drains within the session deadline. The configurable `VOICE_MAX_INFERENCE_TOKENS` defaults to 300,000 provider-reported tokens per session, including input context and output. After a reported response reaches the cap, the runner stops forwarding microphone input and requesting continuations. Accepted audio drains before shutdown. A response already in flight can consume tokens before its usage is reported. The existing time, request-rate and connection limits still bound spend.

The persistent voice prompt contains stable policy and conversation guidance. The provider conversation retains prior turns and call-ID-linked authoritative tool outputs, including revision, stage, outcome, confirmed and missing fields. Normal successful tool continuations request another response without stage-specific conversational instructions. Recovery and terminal continuations carry targeted guidance. The default LAP voice instructions resolve to V3, while V1 and V2 remain available for prompt history. Published custom instructions retain their own text. V3 gives the model conversational intent and delivery guidance. The provider receives the detailed function descriptions separately. A question that leaves the screening stage unchanged can keep the call open.

The public demo warns around one minute before its 30-minute deadline and reserves the final 12 seconds for an audible closing and playback drain. Existing usage, turn, start-rate and concurrency controls still apply. The browser drops new microphone frames during a short upload stall to stay within its existing queue cap. A closed WebSocket requires a fresh call. The UI distinguishes browser-reported offline status, voice-provider failure, usage limits and elapsed time.

## Release constraint

When a LAP business-tool proposal arrives before playback starts, the runtime suppresses that response’s audio and uses a separate continuation for the result. A nonterminal response already playing finishes before its continuation. After a terminal outcome, only the closing continuation can send further audio. Ordinary conversation and knowledge lookup can stream immediately. Audio already sent before the proposal and speech generated without a proposal remain model-controlled. Verify claims, privacy and closing wording through live audio acceptance.

## Phase 2 implementation

The offline entry point is `python -m baka_chan.engine.playground`. A trusted adapter constructs one `Session` from an organization-scoped published snapshot and its independently granted tools. The playground supplies a synthetic version. The effective permissions are the intersection of that grant and the definition's tool list. Each policy registers its argument schemas and handles only local state transitions. Add a policy through the constructor's registry.

A proposal contains a call ID, expected revision, tool and arguments. For extraction the adapter supplies normalized values, confidence as a confirmation flag, optional explicit correction and an optional source event ID. Without a separate evidence ID the proposal itself is the evidence. Validation applies a whole batch or none. Replaying an identical call returns its original receipt. Use current session state to choose the next spoken turn. The generic policy requires confirmed values for every required field and every additional field named in completion conditions.

Each session owns its immutable state snapshots and up to 256 accepted proposals. The async driver waits for one input and delivers one result at a time under a monotonic deadline. One event loop owns the session. EOF, cancellation and timeout before a policy outcome record an incomplete exit. An adapter must scope its event stream to that session and bound incoming frame size. The synchronous local playground checks the deadline on input.

The LAP identity step records the synthetic customer's affirmative response. The offer and handoff messages come from validated stages. All callbacks and referrals are local simulated outcomes. Phase 2 validates structured proposals offline; the Phase 4 native transport handles free speech, tool calls and provider audio. Real microphone listening, transcript fidelity and acoustic interruption timing remain provider integration checks. The receipt history has process lifetime. Durable sessions and transactional external effects require persistence before production use.

## Phase 3 knowledge and context

Give Session the Index built from its published definition's scoped PostgreSQL revision. Construction checks organization, agent and revision before enabling the session. The search_knowledge tool returns up to three matching passages in session state. A miss clears prior sources. The next business action also clears them. Each source carries its document name and passage number within the immutable revision.

The session context builder returns trusted instructions and a separate data object. Adapters record completed dialogue turns with context.remember and build the next turn from session.state, customer name, utterance and an aware clock. The window retains eight turns of at most 1,024 characters each, plus typed facts and the current stage. Keep data in the provider's data role. Actual model compliance and token budgets need testing when a provider is connected.

Hybrid retrieval stores derived passages under organization, agent, revision and embedding provider/model. The member preview endpoint queries only the published revision. The async engine accepts a trusted retrieval callback bound to the session's scoped index. It verifies the returned passages against that index and rechecks the session revision and deadline after I/O. The standalone text playground uses the existing in-memory word matcher. Keep a database session dedicated to each hybrid lookup because it releases its read transaction before embedding generation.

### Policy endings in realtime calls

An accepted terminal tool fixes the business outcome. The voice session requests a short farewell in the established language and rejects further business tools. If the provider returns no audio, the driver can request one more farewell. The browser acknowledges the closing response after its playback queue drains. The driver uses a deadline for missing audio or acknowledgement and reports an unconfirmed goodbye. Caller hangup and interruptions still stop playback promptly.

## Voice transport

After admission, a route gives `run_voice` a session-owned `VoiceTransport`.
Empirio initialization and the conversation runner keep the provider connection,
VAD, tools, policy decisions, response state, timing, queue bounds, and capture
events. The route owns authentication, session setup, socket closure and
persistence finalization. The browser adapter translates binary frames and
control JSON. The browser socket wrappers still handle Clerk renewal,
public-output filtering and recording metadata.

- `receive` yields ordered PCM16 little-endian mono input at 16 kHz, a playback
  receipt, a caller interruption or end request, or a disconnect. It must be
  cancellable. The runtime has one receiver and a separate bounded input queue
  and provider writer.
- `send_audio` writes PCM16 little-endian mono output at 24 kHz.
  `playback_started` and `playback_finished` delimit ordered output, and
  `cancel_playback` flushes previously queued playback. Writes are awaited
  under runtime deadlines. Adapters must keep any wire buffering bounded.
- `playback_finished` may carry a session-local receipt ID. An adapter may
  return `PlaybackDrained(id)` only for actual completion of the corresponding
  output. The runtime allocates increasing IDs, ignores receipts that no longer
  match, and waits for the closing receipt on normal policy termination.
  Browser demo and usage limit cutoffs retain their existing bounded playback
  timing. A disconnect or deadline can terminate delivery early.
- `notify` carries presentation events such as readiness, transcript, and
  status. Each adapter exposes the notifications its channel supports.
  An adapter should report a closed input as `TransportDisconnected` and a
  closed connection during a write as `TransportClosed`. The route owns
  transport teardown after the runner cancels and joins its tasks.

### Phase 6.2 boundary

A future Exotel Voicebot route will validate its own credentials and start
metadata, bind the accepted stream and call to an authorized session, and pass
a `VoiceTransport` to the existing `run_voice` entry point. Its adapter owns
base64 media frames, bounded packetization, streaming resampling between the
negotiated call rate and the runtime rates, and translation of `stop` or socket
loss to disconnect. It must send `mark` after the last corresponding media
packet and map acknowledgements through a session-local mark table. Retire
pending marks and unsent output on `clear` before accepting marks for a new
response. Verify the provider's actual behaviour for late marks after clear
before treating those marks as delivery evidence. Notifications can stay local
when the wire protocol provides no equivalent.

AgentStream documents bidirectional media, `mark` and `clear` for Voicebot.
The official echo example demonstrates per-stream media round trips. The live
16 kHz echo reported `128kbps`, so that field alone cannot establish the codec
or negotiated rate. The isolated echo accepts advisory bitrate discrepancies.
Verify the negotiated audio and audible playback for the AI adapter.
[AgentStream WebSocket protocol](https://developer.exotel.com/docs/agentstream/websocket-protocol)
[Exotel reference echo implementation](https://github.com/exotel/Agent-Stream-echobot)
