# Phase 0–4 engineering audit

## Voice architecture

The authenticated playground offers the packaged Aangan Loan Agent and organization-scoped published agents. Both use the same session reducer. The Aangan preset has an explicit version and is loaded without a database write. Custom agent versions pin their saved configuration and knowledge revision.

One EmpirioLabs WebSocket uses `qwen3-8-omni-flash-realtime` for microphone audio, transcription, tool proposals and native response audio. VAD detects utterance boundaries. The backend validates tools and evidence, selects approved wording, then requests native audio on the same socket. It releases buffered PCM only after the completed speech transcript matches that wording. Missing or mismatched transcripts, oversized replies and stale generations fail closed. The provider transcript is an imperfect proxy for what a listener hears.

Clerk renewal is bound to the same user, session and organization. A duration limit and provider-reported token allowance bound each session. Reported token usage arrives after generation, so the token limit can overshoot by an in-flight response. These controls do not imply a guaranteed monetary cap.

### Verified protocol behavior

The provider accepted VAD with automatic responses disabled, an explicit text-only tool proposal and a native audio continuation on the same connection. A synthetic ₹90 lakh request produced a function proposal. A denied result plus the server's exact wording produced the expected denial transcript. Playable provider audio arrived about one second before the final transcript, so the application holds it through that verification interval. The provider did not echo custom response metadata. [EmpirioLabs realtime protocol](https://docs.empiriolabs.ai/realtime)

## Findings and fixes

- An explicit correction flag let a proposal reuse the most recent evidence ID with a conflicting value and keep a required loan field confirmed. A regression reproduced the eligibility state remaining ready. The reducer now makes that field tentative until independent evidence supports the correction.
- A long voice socket could outlive its first Clerk session token. The socket now requests renewal before expiry and rejects any principal or organization change. Expiry cancels the active pipeline.
- Voice previously opened a separate synthesis WebSocket per reply. The adapter now uses Qwen audio on the existing realtime socket and checks the final transcript before playback.
- The earlier playground required manual selection and JSON for common actions. The packaged loan preset and custom agent forms now open the same runtime. Browser tests are included in the frontend CI workflow.

## Live latency evidence

The prior integrated English support path took 3,689–4,639 ms from VAD end to first API audio over two turns. In the new native protocol probe the controlled reply began producing PCM about 1.6 seconds after the completed tool proposal and finished its speech transcript about one second after its first PCM. The probe used synthetic microphone input and did not play through the browser. The gated application timing includes that verification delay.

## Short concurrent transport check

A local Uvicorn server accepted signed fixture tokens and ran the real Aangan WebSocket, session reducer and transport around a deterministic fake provider. Each session fed five seconds of paced PCM and processed ten replies. Across four waves all 22 sessions finished, each had a unique ID, and no fake provider task remained active. CPU and RSS include the loopback server and client in the same process. The embedding model was disabled.

| Concurrent sessions | Turns | Local handler p50 / p95 | CPU share of one core | RSS after wave |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 10 | 1 / 1 ms | 2.8% | 135.6 MiB |
| 5 | 50 | 2 / 3 ms | 5.7% | 139.5 MiB |
| 8 | 80 | 3 / 4 ms | 7.8% | 140.2 MiB |
| 8, repeated | 80 | 3 / 4 ms | 7.4% | 140.3 MiB |

RSS started at 133.7 MiB. The short check exercises socket and task cleanup. It does not measure provider capacity, browser playback or long-run growth.

## First integrated native run

A real Chromium AudioWorklet captured a synthetic WAV microphone fixture, exchanged real WebSocket audio with the local API, and rendered Qwen audio in the browser. Authentication used signed Clerk-shaped fixture tokens. Custom Support answered all three exact weekday questions and abstained on all three Saturday questions despite retrieving the weekday source. The provider replies were released after transcript verification.

| Phase | Samples | Median | Range |
| --- | ---: | ---: | ---: |
| VAD stop to first API audio | 6 | 3,248 ms | 2,956–3,855 ms |
| Browser VAD stop event to render | 6 | 3,256 ms | 2,963–3,864 ms |
| VAD stop to tool proposal | 6 | 1,618 ms | 1,227–1,995 ms |
| Knowledge execution | 6 | 19.5 ms | 19–26 ms |
| First browser audio packet to render | 7 | 8 ms | 4–10 ms |

Browser start to ready was 2,806 ms. The provider VAD was configured for 600 ms of trailing silence. That elapsed time precedes the VAD stop timestamp, and the browser estimated a further 45–58 ms of device output latency. Neither value represents timing measured at a speaker. API peak RSS was about 732 MiB with the real FastEmbed model loaded. Six live turns do not establish a reliable p95.

## Optimized path and live limitations

For a search-only agent, the final user transcript already provides the authorized search input. For explicit Aangan yes/no decisions, the reducer already knows the applicable question and answer. These paths now skip the extra Qwen tool proposal. They still go through tool validation and checked native speech. Chromium tests also cover playback clearing and show numeric usage counters with credentials redacted.

The first optimized live session rejected an opening that failed native transcript verification. A retry opened successfully, found the exact FAQ, and rendered its approved answer after 7,456 ms from the browser VAD stop event. Retrieval took 24 ms. Provider first PCM and transcript verification took 3,863 and 3,384 ms respectively. Later scheduled utterances interrupted pending output, and the session eventually terminated with a native generation interruption. The optimization removes a generation step. These runs do not show a reliable decrease in end-to-end latency or support a live p95.

The built-in Aangan path streamed approved native audio for initial identity, the preliminary capped offer, interest and property type. On the ownership turn, automatic transcription rendered the short synthetic “Sole” as Chinese. The app kept ownership unconfirmed and asked again. Explicit English and Hindi starting languages now set a transcription hint. Hinglish uses automatic detection. Automatic tests cover policy eligibility, cap acceptance and refusal, disqualification, callback and handoff. The complete live LAP matrix, language switching, physical echo cancellation and long-run provider stability still need acceptance.

## Verification

- Full backend suite on disposable PostgreSQL 16 with pgvector and the cached multilingual FastEmbed model. 96 passed, with 86% statement coverage and one TestClient deprecation warning. Peak test process RSS was about 910 MiB.
- Chromium exercised the actual React forms and AudioWorklets with fixture credentials and a fake provider. 10 passed. Coverage includes microphone loss, bounded PCM, repeated starts, cleanup, auth renewal, and interruption.
- Alembic upgrade and drift check passed with the existing SQLAlchemy reflection warning. Ruff, Pyright, pre-commit secret checks, ESLint, TypeScript, Prettier, and the Next.js production build passed locally. The workflow itself awaits a remote CI run.
- Commands were run sequentially for the test processes. Temporary local services were stopped after checking them.

## Before Phase 5

Phase 4 stays in progress. Use the [manual testing guide](PHASE_04_TESTING.md) to start a session and evaluate the audio heard. Complete human listening and mixed-language acceptance, the full live CAP and handoff matrix, and sustained live provider load before release.
