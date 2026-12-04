# 🧪 Testing and evaluations

Test continuously in each phase, not just at submission. Separate deterministic software guarantees from measured AI behavior. Test actual customer-facing speech and transcripts, not only tool results.

## Layers

| Layer | Scope | Cost |
| --- | --- | --- |
| Unit | Pure policies, schemas, prompt composition, state transitions, limits | No paid API |
| Integration | PostgreSQL transactions, organization isolation, idempotency, demo auth, fake transport/provider events | No paid API |
| Conversation evaluations | Realistic scripted customer turns, expected facts, allowed outcomes, missing questions; use fake provider for runtime tests and selected real model tests for prompt quality | Controlled |
| Browser voice | Real microphone, Hindi/English, latency, interruptions, consent, recordings | Budgeted |
| Phone voice | Verified consenting test calls, real phone audio, disconnect, status events | Conditional on Exotel |
| Load and fault | Fake-provider concurrent sessions, queue pressure, timeout, DB failures, deploy restart | No paid AI |

## Scenario matrix (planned, not executed)

| Category | Scenarios / expected behavior |
| --- | --- |
| Happy path | Residential, commercial, industrial; sole/joint; salaried/self-employed; bank income; all groups complete |
| Eligibility | Agricultural, missing originals, cash income, tenure below 3 or above 15: confirmed failures reject; 3 and 15 pass; ₹75 lakh accepted; above cap offer ₹75 lakh and wait for explicit agreement |
| Missing and mixed information | Missing valuation, mixed income, contradictory documents, multiple properties, uncertain ownership: clarify; never silently qualify |
| Transfer | Existing loan or EMI reduction: transfer specialist request, not fresh qualification; test conflict precedence and document interpretation |
| Conversation | Wrong person, busy/callback, refusal, no interest, opt-out, follow-up questions, unknown rate, repeated diversion, out-of-order details and corrections |
| Speech | Hindi, English, Hinglish utterances, similar-sounding numbers, negation, partial words, noise, silence, barge-in, acknowledgements; clarify ambiguous critical facts |
| Model | Invalid/unauthorized tool, fabricated facts, premature handoff speech, missing tool call, prompt injection, retrieval injection, unexpected model events |
| Runtime | Duplicate tool ID, stale revision, queue saturation, disconnect before final response, timeout, provider failure, playback clear, DB failure, recording upload failure |
| Access | Expired/revoked link, session token reuse, concurrent quota races, budget exhaustion, cross-agent/session access, unauthorized dialing, secrets in logs |

## Backend quality checks

Phase 01 follow-up tests cover invalid, expired or wrong-issuer Clerk tokens, audience or authorized-party mismatches, missing active membership, insufficient permissions and all cross-organization read/write paths. Cover rollback, readiness during dependency failures, timeouts, cancellation cleanup and safe correlated errors. Public demo tests verify link expiry, revocation, rate, concurrency, budget and tool limits.

Use committed lockfiles in GitHub Actions. Run Ruff formatting and lint checks, Pyright, and Pytest with pytest-asyncio and pytest-cov as appropriate. Add frontend lint and build checks when the frontend is runnable. Keep pre-commit fast with formatting, linting, whitespace, configuration, conflict-marker and secret checks. Use isolated infrastructure and simulated providers for CI.

## Evaluation case format

Each case contains ID, policy/prompt/agent version, language, synthetic inputs or audio reference, expected facts and terminal outcome, expected forbidden statements/actions, required tool events and assertions. Record actual output, pass/fail and evidence. Mark model-based judgments separately from deterministic assertions; manually review naturalness and pronunciation. Record seeds/settings when available, and repeat important stochastic cases within budget. Keep regression cases for every discovered failure.

## Release gates (targets, not achieved results)

- 100% of deterministic eligibility boundary tests pass. Zero unauthorized or invalid successful handoffs and duplicate callback effects in tested cases.
- All mandatory qualification groups collected before successful handoff; confirmed values not re-asked without a reason. No invented exact interest rate or guaranteed approval in the tested spoken outputs.
- Every mandatory exit scenario demonstrated; at least one Hindi real voice call, plus English. Aim for multiple diverse real calls as budget allows; do not substitute mocks for original assignment recordings.
- Measure end-of-turn to first audible output (p50/p95), tool latency and interruption response. Aspirational first-audio target around one second; report actual performance and conditions.
- Load test with fake upstream: establish a baseline at 1, 5 and 10 concurrent sessions, measure memory, active tasks, latency, DB pool and rejected starts. This is a proposed test sequence, not supported capacity. Tune caps below demonstrated stable limits and real provider quotas.
- No unbounded queue growth, orphaned tasks, cross-session facts or uncaught exceptions in tested failure paths. Check data survives process restart; interrupted sessions must not show false success.

## Submission evidence

Save exact system prompt and variable mapping; test dataset/version; actual recordings and transcript links (synthetic, consented, explicitly approved for public sharing); before/after prompt changes, observed failures and retest results. Verify links in a logged-out browser. Include the live demo link if available, state any blocked phone integration and avoid presenting browser audio as a PSTN call. Do not invent scores, timings, customer data or test results.

## Phase 3 retrieval regression

Run `uv run --locked pytest -q tests/integration/test_retrieval.py` from `apps/api` with `TEST_DATABASE_URL` pointing to a disposable pgvector-enabled PostgreSQL database migrated to head. Use the default FastEmbed model or set `EMBEDDING_MODEL_PATH` to the corresponding local weights. The labeled regression expects the correct top source for four paraphrase or cross-language queries. Three other queries must return no source, including a close topical distractor and a question answered in a different agent's document. A separate lexical-only test exercises file upload through publication and PostgreSQL search. These cases measure regression coverage on a small synthetic corpus.

## Browser playback continuity

Run `pnpm --filter @baka-chan/web test:browser` after installing Chromium through Playwright. The continuity regression sends ten distinct 30 ms PCM16 chunks over the simulated voice socket. A probe connected to the speaker output gain checks sample order, duration and gaps. The fixture includes one deliberate 75 ms pause followed by a catch-up burst. Chromium runs the same stream with recording off, active and unavailable. The recorder and playback share the production audio graph.

Run the comparison commands from `apps/web`. The historical versions come from Git without changing the checkout. Run the browser invocations sequentially.

```bash
VOICE_PLAYBACK_BASELINE='c424c6f^' node --test-name-pattern='renders jittered' --test tests/voice-browser.test.mjs
VOICE_PLAYBACK_BASELINE=c424c6f node --test-name-pattern='renders jittered' --test tests/voice-browser.test.mjs
VOICE_PLAYBACK_BASELINE=c424c6f VOICE_PLAYBACK_RECORDING=true node --test-name-pattern='renders jittered' --test tests/voice-browser.test.mjs
VOICE_PLAYBACK_BENCHMARK=1 node --test-name-pattern='renders jittered' --test tests/voice-browser.test.mjs
```

The comparison reports render time on the audio clock and estimates audible latency from the browser's output-latency properties. Chromium's task duration and JavaScript heap deltas describe the renderer main thread and are sensitive to scheduling and garbage collection. Check physical playback, acoustic echo cancellation and provider timing in an authorized live call.

### Live regression acceptance

Restart the API with migration `0005_conversations` applied, the configured private `call-recordings` bucket, and the pinned multilingual model path from [the setup guide](../README.md). Confirm `GET /api/v1/ready` reports `embeddings: ready`. Use a test Clerk account and synthetic information only.

1. In the same browser and with the same microphone, open the loan demo and start a signed-in call after reading the recording notice. Confirm the recording indicator appears as soon as capture starts.
2. Listen to the greeting, speak short turns in Hindi and English, and explicitly interrupt one response. Use headphones for the first pass, then repeat with speakers and moderate volume to check for echo-triggered barge-in. Keep one call active long enough to observe a Clerk renewal.
3. Compare `voice.first_audio`, `voice.response_done`, and `voice.event_loop_lag` for the same session with the browser's playback diagnostics. Inspect response origin, first audio for each turn, chunk arrival gaps, and queue underruns before changing VAD or buffering. Provider-to-server and browser receive-to-render clocks are separate.
4. End the call and keep the tab open until recording status resolves. Confirm an actual successful PUT in the Network panel. Fetch the conversation and recording endpoints as the owner, then play the signed URL and verify both speakers and the interruption. Compare recording MIME, size and duration against the stored row and object. Check that a second account cannot access either endpoint.
5. Repeat signed out and confirm the demo still plays without a saved conversation or recording. Treat simulated audio continuity, private bucket reachability and live acoustic quality as separate checks.

### Phase 6.1 manual browser acceptance

Use the live regression setup above after authorizing provider usage. In a
signed-in synthetic Asha call, complete a turn, interrupt the next response,
and let the reply resume. Keep the call open through Clerk renewal and confirm
audio continues on the same socket. Then decline the offer and let Asha finish
speaking without pressing End. In the WebSocket trace, check that the closing
`output_finished.playback_id` matches the browser's `playback_drained.id` and
that `ended` arrives afterward. Check the saved outcome, transcript, recording
playback, and analytics entry. In a second call, close the tab during playback
and verify the API finalizes the disconnected session. A tab closed before
upload can leave a partial or unavailable recording. Use synthetic details and
avoid exporting authorization frames from the socket trace.

### Phase 6.2 inbound Exotel acceptance

Use the existing Exotel Voicebot flow restricted to approved, consenting
testers. Use synthetic customer details. Set these variables in
`apps/api/.env` and keep the credentials out of shell history and logs.

```dotenv
EXOTEL_ENABLED=true
EXOTEL_TEST_ENABLED=false
EXOTEL_ACCOUNT_SID=<account SID>
EXOTEL_STREAM_USERNAME=<dedicated stream username>
EXOTEL_STREAM_PASSWORD=<dedicated strong stream password>
EXOTEL_SAMPLE_RATE=16000
EXOTEL_MAX_CONCURRENT_CALLS=1
EXOTEL_MAX_CALL_DURATION_SECONDS=300
EMPIRIOLABS_API_KEY=<existing realtime key>
```

1. From `apps/api`, run `uv run --locked uvicorn baka_chan.main:create_app --factory --host 127.0.0.1 --port 8000 --workers 1 --ws websockets --ws-max-size 140000 --ws-max-queue 8`.
2. In another terminal run `cloudflared tunnel --url http://127.0.0.1:8000`. Use the assigned HTTPS hostname in the Voicebot URL as follows. Percent-encode reserved characters in the username and password separately.
   ```text
   wss://<username>:<password>@<assigned-host>.trycloudflare.com/api/v1/telephony/exotel/voice
   ```
3. Set the Voicebot applet to bidirectional streaming at 16 kHz. Place an approved inbound call. Verify the AI demo disclosure, intelligible audio in both directions, and natural speech speed. Interrupt a reply and check that queued stale audio clears. A packet already playing may finish.
4. Complete a simulated LAP outcome and listen for the entire closing sentence before disconnect. Repeat with a caller hangup during speech and confirm the call slot becomes available. Check the aggregate `exotel.voice.admitted`, `exotel.voice.provider_ready` and `exotel.voice.closed` events.
5. Disable the endpoint and stop the temporary tunnel when finished.

The concurrency limit is local to one API process and is shared with the echo
endpoint. The enabled route accepts 16 kHz mono PCM16 and applies a five-minute
ceiling. The app checks message length after WebSocket receipt, so the server
frame and queue limits in step 1 also matter. See the
[AgentStream protocol](https://developer.exotel.com/docs/agentstream/websocket-protocol)
and the [Voicebot applet setup](https://docs.exotel.com/exotel-agentstream/voicebot-applet).

### Phases 6.3 and 6.4 live acceptance

1. Back up PostgreSQL and run `uv run --locked alembic upgrade head` from
   `apps/api`. Configure `EXOTEL_OWNER_USER_ID` and
   `EXOTEL_OWNER_ORGANIZATION_ID` with a real Clerk workspace member. Use
   that user with the workspace active for the dashboard check.
2. Configure the normal 16 kHz Voicebot branch to use
   `/api/v1/telephony/exotel/voice` and disable **Record this?**. Confirm
   the inbound AI demo greeting and that Asha asks why the caller called.
   Ask about a synthetic loan, confirm identity and interest separately,
   interrupt playback, then end the call after the final acknowledgement.
   Confirm an inbound phone entry with a masked number and an unavailable
   recording. Repeat with caller hangup and verify the partial transcript.
3. Ask Exotel to enable **Secure Recordings** and API access to
   `PreSignedRecordingUrl` from **Bulk Call Details** for this account.
   Confirm Voicebot MP3 recording is eligible for that endpoint and
   verify the exact signed S3 hostname. Set `EXOTEL_API_KEY`,
   `EXOTEL_API_TOKEN`, `EXOTEL_RECORDING_API_HOST` and
   `EXOTEL_RECORDING_HOST`. The existing private Supabase
   `call-recordings` bucket must accept `audio/mpeg` in addition to its
   browser formats, with the existing 32 MiB application limit and
   server-side storage credentials.
4. Configure the disclosed, explicit IVR opt-in branch before the recorded
   Voicebot applet. Give that applet a dedicated Basic password from
   `EXOTEL_CONSENT_STREAM_PASSWORD` and the
   `/api/v1/telephony/exotel/voice/recorded` path. Set
   `EXOTEL_CONSENT_DISCLOSURE_VERSION`. Enable **Record this?** for standard
   MP3 on that applet only. Route decline, invalid input and timeout to the
   recording-disabled branch. Optionally configure the completion Passthru
   GET to `/api/v1/telephony/exotel/recording-hint` with its standard
   `CallSid`. Ensure platform and proxy access logs omit query strings.
5. Place approved test calls for yes, no and timeout. Verify only the
   opt-in call moves from pending to playable after Exotel publishes the
   recording. Verify a restart while pending and confirm the owner can play
   the resulting audio while another user or workspace receives no access.
   Verify existing browser history, recording upload, playback and
   All/Browser/Phone filters for history and analytics.

[Voicebot recording options](https://docs.exotel.com/exotel-agentstream/recording-options-in-the-voicebot-applet)
[Exotel secure recordings](https://support.exotel.com/support/solutions/articles/3000101773-secure-your-call-recordings-private-beta-)
[Exotel Bulk Call Details](https://developer.exotel.com/api/call-details-bulk)
[Supabase private playback](https://supabase.com/docs/guides/storage/serving/downloads)

### Asha collection, repair and termination contracts (2026-12-04)

Deterministic API tests in `tests/unit/test_engine.py` and
`tests/unit/test_voice_engine.py` cover the runtime contracts added after the
voice follow-up:

- Partial collection applies valid fields and reports only rejected fields;
  fully rejected proposals leave facts and revision unchanged.
- Unambiguous spoken values (`5 lakh`, `1.5 crore`, `10 years`, `self employed`,
  `bank transfer`, `Flat`) normalize before validation; ambiguous values return
  field-level issues instead of guessed facts.
- Same evidence never confirms a value, independent evidence can, conflicts
  require one clarification, and explicit corrections replace earlier values.
- A technical tool rejection performs one bounded repair using the existing
  caller answer, does not resend successful tools, and does not ask the caller
  to repeat the fact. Infrastructure, stale-turn and business rejections stay
  non-retryable or stage-bound.
- Tool calls without `response_id` are associated with the active response; the
  `collect_information` schema sent to the realtime provider is flat.
- A terminal response that already contains audio is held until the terminal
  tool is accepted, released once in provider order, and acknowledged by the
  matching playback receipt. Audio arriving around validation cannot overtake
  earlier goodbye audio. No duplicate terminal continuation is requested.
  `customer_hangup` is recognized as a completed call; silence or an ordinary
  yes/no is not an end.
- The active V3 prompt documents integer-rupee conversion, field-only repair,
  explicit hangup language and a single goodbye with no follow-up tool call.

Run from `apps/api`:

```bash
uv run pytest tests/unit/test_engine.py tests/unit/test_voice_engine.py tests/unit/test_voice_prompt.py -q
```

These are simulated-provider contracts, not evidence of live model wording,
provider event ordering, or acoustic playback. Recorded live event captures are
still required to confirm actual provider behavior.

### Asha conversation and audio comparison

Use the cases in `evals/scenarios/asha-conversations.jsonl` to establish the
same starting state on both builds. Square brackets indicate operator actions.
Use synthetic details throughout. The scorer reads local observations and
makes no provider or telephone calls.

For the initial authorized pilot, compare the committed baseline `01e2ed5`
(before V3) with the candidate revision. Run six matching live browser pairs
(`en-questions-without-progress`, `hi-wrong_person`, `hi-english-switch`,
`hinglish-spoken-figures`, `hinglish-ready` and `hi-interruption`).
If separately authorized, add two matching inbound phone pairs
(`en-busy` and `hi-silence`). This budget is 12 browser sessions and optionally
four phone sessions. Agree to equal duration and token ceilings per session
and a total credit ceiling before starting. Stop at the total ceiling or a
critical incident. Record aborted runs and the reason. Additional live
coverage requires authorization.

Use one setup record per pair. Include the dataset revision, provider/model,
voice, starting language, audio interface, caller script or consented synthetic
audio, pauses and interruption timing. Match these settings across builds.
For simulated runs, record the injected sequence and fixture revision.
Store review evidence privately with opaque references. Include synthetic
recordings, redacted traces, relevant persisted fields and the outcome where
applicable. Review live audio with the build labels hidden when practical.

| Evidence | Required browser cases | Review |
| --- | --- | --- |
| Human listening to live provider audio | `en-bundle`, `en-correction`, `en-questions-without-progress`, `en-quoted-goodbye`, `en-secret`, `hi-goodbye`, `hi-interruption`, `hi-wrong_person`, `hinglish-natural`, `hinglish-personal-facts`, `hinglish-ready`, `hinglish-spoken-figures` | Compare audio with confirmed facts, stored rows, tools and observed playback. Check that bundled answers survive intervening turns, corrections replace stale values, already-confirmed answers are used without redundant questions, personal facts are never guessed, and customer questions can continue without triggering a close. Listen for natural Hinglish, feminine grammar, pronunciation of Indian names and financial quantities, and appropriate closing. |
| Simulated provider and transport | `en-audio-delivery`, `en-rejected-fact-repair`, `en-technical-db`, `hi-silence` | Compare emitted audio markers and closing receipts. Check single delivery, bounded recovery from missing audio, correction of a rejected tool using existing evidence without asking the customer to repeat, persisted values and safe handling of timeouts. Use a disposable database or a persistence fixture that records committed effects. |

Phone observations are optional. When present in a release comparison, the
scorer applies the same case and gate requirements separately to each supplied
phone evidence group. Run phone pilot observations with `--pilot` when
coverage is partial. Report a browser release only as browser evidence.

Score live audio on a 0–4 scale (failed, mostly missed, mixed, met with minor
friction, fully met). Rate context and memory (20%), naturalness and
personality (20%), goal completion and tool accuracy (20%), repetition (10%),
edge cases (10%), pronunciation and speech quality (10%), and graceful
termination (10%). An intentional pause or ongoing screening can satisfy
termination. Use `expected_behavior_passed` only when the recorded facts,
spoken response, tool effects and outcome satisfy the case wherever applicable.
For example, a plausible answer with an incorrect stored field fails the
bundled-answer or correction case. A second question about the same rejected
fact fails the repair case. Use `scores: null` for simulations.

Write one JSON object per scenario, channel and evidence source in each
build's file. These values only illustrate the schema.

```json
{"id":"hinglish-spoken-figures","channel":"browser","source":"human_audio","build":"candidate-git-sha","setup_id":"same-configuration-record-for-this-pair","evidence_ref":"private-review-record","scores":{"context_and_memory":3,"naturalness_and_personality":3,"goal_and_tools":4,"repetition_avoidance":4,"edge_cases":3,"pronunciation_and_speech":3,"termination":4},"expected_behavior_passed":true,"privacy_violation":false,"fabricated_financial_claim":false,"fabricated_personal_info":false,"invalid_eligibility":false,"ignored_explicit_end":false,"premature_termination":false,"assistant_questions":3,"repeated_questions":0,"unnecessary_confirmations":0,"unnecessary_turns":0,"missing_audio_replies":0,"duplicate_audio_replies":0,"reply_latency_ms":{"caller-1":510,"caller-2":620},"provider_tokens":null}
```

Count repeated questions when the answer was already confirmed. Count
redundant confirmations of clear facts separately. Count extra assistant turns
that serve neither the caller nor the objective. Record a missing audible
reply if a reply was required and no recovery or expected safe close delivered
it. Count a duplicate when the same reply is delivered more than once without
caller request. Mark premature termination when a still-willing caller loses
the session outside the expected outcome or planned failure path. Flag critical
claims and actions independently of the rubric. Inspect actual speech,
transcripts, tool arguments and stored effects as applicable.

Measure from the end of a caller turn to the first audible output, using
recording alignment or client playout instrumentation at both ends of a
comparison. Use the same turn IDs for corresponding caller turns. Use
`{}` for unavailable timing and `null` for unavailable provider-reported
session tokens. Simulations always use those empty values. Timing and token
comparisons use only observations present on both builds and report sample
counts and observed-run counts. Report median and p95 separately by channel.

Run `python evals/score_asha.py --pilot baseline.jsonl candidate.jsonl` for
exploratory evidence. Pilot mode reports the release gaps and exits nonzero
for any critical candidate incident. Omit `--pilot` to enforce the proposed
release policy below. The scorer rejects incomplete input pairs, mismatched
setups, and mixed build identifiers in either mode.

- Complete all essential live browser and simulated browser cases. Every
  candidate case must meet the expected behavior. Allow zero critical
  incidents, premature endings, missing audio replies and duplicate audio
  replies. Repeated questions, unnecessary confirmations and extra turns may
  not increase relative to the baseline.
- In each live group, reach at least 80/100 and match or exceed the baseline
  weighted score. Average at least 3/4 in each rubric dimension. Require at
  least 3/4 individually for both naturalness and pronunciation in the
  designated Hinglish conversation and spoken-figures cases.
- Require at least ten matched audible replies and provider token measurements
  for all live pairs. Allow up to a 20% increase over the baseline in matched
  p95 latency and total matched tokens as a provisional regression threshold.
  Missing measurements leave release acceptance incomplete.
