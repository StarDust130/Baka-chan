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
