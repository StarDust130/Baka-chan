"""Drive one browser and one provider without letting an upstream model speak directly."""

import asyncio
import hashlib
import json
import re
from collections.abc import Awaitable, Callable
from contextlib import aclosing
from dataclasses import dataclass, field
from datetime import UTC, datetime
from time import monotonic

import structlog
from pydantic import ValidationError
from starlette.websockets import WebSocketDisconnect

from baka_chan.agents.schemas import AgentDefinition
from baka_chan.engine.session import Event, Rejected, Session, State
from baka_chan.policies.voice import (
    DEMO_CUSTOMER,
    IDENTITY_GREETINGS,
    LAP_POLICY,
    direct_decision,
    evidence_arguments,
    lap_transcript_supported,
    normalize,
    redact,
    spoken_turn,
    state_summary,
    voice_uses_hindi,
)
from baka_chan.voice.protocol import (
    ApprovedSpeech,
    Browser,
    BrowserDisconnected,
    BrowserEnd,
    BrowserInterrupt,
    InferenceLimit,
    NativeTiming,
    PlaybackDone,
    Realtime,
    ResponseDone,
    ResponseStarted,
    SpeechStarted,
    SpeechStopped,
    ToolCall,
    Transcript,
    VoiceError,
    VoiceEvent,
)

MAX_INPUT_FRAME = 6400  # 200 ms of mono PCM16 at 16 kHz
INPUT_BYTES_PER_SECOND = 32_000
INPUT_BURST_BYTES = INPUT_BYTES_PER_SECOND
MAX_TURNS = 128
SOCKET_TIMEOUT = 5
TURN_TIMEOUT_SECONDS = 20
TRANSCRIPT_TIMEOUT_SECONDS = 5
MAX_PLAYBACK_LEAD_SECONDS = 0.35
TOOL_TIMEOUT_SECONDS = 4
DEFAULT_INFERENCE_TOKEN_LIMIT = 150_000
AUDIO_REPORT_SECONDS = 5
SILENCE_SECONDS = 12

PROPOSAL_INSTRUCTIONS = """Build rapport through brief, relevant acknowledgements.
Listen to the caller's full turn. If interrupted, address the new turn instead of finishing
the previous thought. Explain the verified offer plainly, acknowledge objections without
pressure, and gently redirect unrelated topics. Treat jokes, language preferences and
uncertainty as conversation, not consent. Respect a clear decline or request to end.

For a tool turn, use the pending question and latest caller audio in context. Propose
at most one allowed tool. Collect all clearly stated facts together, including facts
offered out of order. Use the backend's confirmed field list and ask only for missing
or genuinely ambiguous information. Abstain if no tool applies. For factual questions,
use search_knowledge with the caller's words. Never invent facts or say a tool succeeded
before the backend confirms it.

Use short conversational English or everyday Indian Hinglish. Follow an explicit
language request immediately, then keep that language until the caller switches again.
In Hinglish, prefer property, loan, documents, income and ownership. Keep your tone
warm, confident and professional. Ask one useful question at a time and vary your wording.
Follow the response instructions for policy-approved statements."""


def initial_instructions(engine: Session) -> str:
    system, _ = engine.context.build(engine.state, DEMO_CUSTOMER, "", datetime.now(UTC))
    return f"{system}\n\n{PROPOSAL_INSTRUCTIONS}\nCurrent stage: {engine.state.stage}."


@dataclass
class Turn:
    item: str
    stopped_at: float | None = None
    transcript: str | None = None
    language_selected: bool = False
    response: str | None = None
    response_done: ResponseDone | None = None
    calls: dict[str, ToolCall] = field(default_factory=dict)
    invalid_calls: bool = False
    requested: bool = False
    handled: bool = False


def _milliseconds(start: float) -> int:
    return max(0, round((monotonic() - start) * 1000))


def _identifier(namespace: str, value: str) -> str:
    return namespace + hashlib.sha256(value.encode()).hexdigest()


class Conversation:
    def __init__(
        self,
        ws: Browser,
        engine: Session,
        definition: AgentDefinition,
        realtime: Realtime,
        speaker: ApprovedSpeech,
        *,
        max_inference_tokens: int,
        diagnostics: bool = False,
        trace_synthetic: bool = False,
        stream_checklist: bool = False,
    ):
        self.ws = ws
        self.engine = engine
        self.definition = definition
        self.realtime = realtime
        self.speaker = speaker
        self.events: asyncio.Queue[VoiceEvent] = asyncio.Queue(maxsize=16)
        self.write_lock = asyncio.Lock()
        self.turn: Turn | None = None
        self.seen_items: set[str] = set()
        self.seen_responses: set[str] = set()
        self.billed_responses: set[str] = set()
        self.seen_calls: set[str] = set()
        self.reply: asyncio.Task[None] | None = None
        self.max_inference_tokens = max_inference_tokens
        self.inference_tokens = 0
        self.trace_synthetic = trace_synthetic
        self.stream_checklist = stream_checklist
        self.silence_task: asyncio.Task[None] | None = None
        self.silence_followup = False
        self.diagnostics = diagnostics
        self.input_frames = self.input_bytes = 0
        self.forwarded_frames = self.forwarded_bytes = 0
        self.output_frames = self.output_bytes = 0
        self.next_audio_report = monotonic() + AUDIO_REPORT_SECONDS
        self.output_blocked = False
        self.delivery_limited = False
        self.hindi = voice_uses_hindi(definition.language)
        self.language_preference: bool | None = None
        self.fields = {
            item.key: item.description for item in definition.structured_fields
        }
        self.allowed = engine.permitted_tools
        self.instructions = initial_instructions(engine)
        self.last_model_context: tuple[str, str, str] | None = None
        self.log = structlog.get_logger().bind(
            session_id=str(engine.id),
            agent_id=str(engine.agent_id),
            version=engine.version,
        )

    async def run(self) -> None:
        reader = asyncio.create_task(self.guard(self.read_browser))
        provider = asyncio.create_task(self.guard(self.read_provider))
        try:
            opening = spoken_turn(self.definition, self.engine.state, opening=True)
            if self.stream_checklist and self.definition.policy_key == LAP_POLICY:
                opening = (
                    "Hi, I’m Asha, Aangan Capital’s AI advisor. This is a demo. "
                    "Am I speaking with Demo Customer? Hindi or English, whichever you prefer."
                )
            self.start_reply(lambda: self.speak(opening))
            while not self.engine.end_reason or self.engine.end_reason == "policy":
                event = await self.next_event()
                if isinstance(event, VoiceError):
                    raise event
                if isinstance(event, BrowserDisconnected):
                    self.engine.close("disconnect")
                    return
                if isinstance(event, BrowserEnd):
                    self.engine.close("cancelled")
                    break
                if isinstance(event, InferenceLimit):
                    self.delivery_limited = True
                    self.engine.close("limit")
                    await self.emit(
                        "metrics",
                        phase="usage_limit",
                        inference_tokens=self.inference_tokens,
                    )
                    break
                if isinstance(event, PlaybackDone):
                    break
                if isinstance(event, (SpeechStarted, BrowserInterrupt)):
                    await self.interrupt(event)
                    if self.engine.end_reason == "policy":
                        break
                    continue
                await self.on_provider(event)
            await self.cancel_reply()
            await self.emit(
                "ended",
                reason=(
                    "limit"
                    if self.delivery_limited
                    else "silence"
                    if self.engine.end_reason == "timeout" and self.silence_followup
                    else self.engine.end_reason
                ),
                outcome=self.engine.state.outcome,
            )
        finally:
            reader.cancel()
            provider.cancel()
            await self.cancel_reply()
            if self.silence_task is not None:
                self.silence_task.cancel()
                await asyncio.gather(self.silence_task, return_exceptions=True)
            await asyncio.gather(reader, provider, return_exceptions=True)
            self.report_audio(final=True)

    def report_audio(self, *, final: bool = False) -> None:
        if not self.diagnostics:
            return
        now = monotonic()
        if not final and now < self.next_audio_report:
            return
        self.next_audio_report = now + AUDIO_REPORT_SECONDS
        self.log.info(
            "voice.audio_transport",
            final=final,
            browser_input_frames=self.input_frames,
            browser_input_bytes=self.input_bytes,
            provider_input_frames=self.forwarded_frames,
            provider_input_bytes=self.forwarded_bytes,
            browser_output_frames=self.output_frames,
            browser_output_bytes=self.output_bytes,
        )

    async def next_event(self) -> VoiceEvent:
        turn = self.turn
        if not turn or turn.handled or turn.stopped_at is None:
            return await self.events.get()
        deadline = TURN_TIMEOUT_SECONDS
        if turn.transcript is None:
            deadline = min(deadline, TRANSCRIPT_TIMEOUT_SECONDS)
        remaining = deadline - (monotonic() - turn.stopped_at)
        try:
            if remaining <= 0:
                raise TimeoutError
            async with asyncio.timeout(remaining):
                return await self.events.get()
        except TimeoutError:
            await self.repeat_turn(
                turn,
                "caller_transcript_unavailable"
                if not turn.transcript
                else "turn_timeout",
            )
            return await self.events.get()

    async def guard(self, work: Callable[[], Awaitable[None]]) -> None:
        try:
            await work()
        except WebSocketDisconnect:
            await self.events.put(BrowserDisconnected())
        except VoiceError as exc:
            await self.events.put(exc)
        except (OSError, TimeoutError):
            await self.events.put(
                VoiceError(
                    "connection_interrupted", "Voice connection was interrupted."
                )
            )
        except Exception as exc:
            self.log.warning("voice.task_failed", error_type=type(exc).__name__)
            await self.events.put(VoiceError("voice_failed", "Voice session failed."))

    async def emit(self, kind: str, **data: object) -> None:
        async with self.write_lock, asyncio.timeout(SOCKET_TIMEOUT):
            await self.ws.send_json({"type": kind, **data})

    async def read_browser(self) -> None:
        allowance = float(INPUT_BURST_BYTES)
        previous_frame = monotonic()
        while True:
            frame = await self.ws.receive()
            if frame["type"] == "websocket.disconnect":
                await self.events.put(BrowserDisconnected())
                return
            pcm = frame.get("bytes")
            if pcm is not None:
                if self.diagnostics:
                    self.input_frames += 1
                    self.input_bytes += len(pcm)
                if self.output_blocked:
                    return
                if not 0 < len(pcm) <= MAX_INPUT_FRAME or len(pcm) % 2:
                    raise VoiceError(
                        "invalid_audio", "Microphone frames must be bounded PCM16."
                    )
                now = monotonic()
                allowance = min(
                    INPUT_BURST_BYTES,
                    allowance + (now - previous_frame) * INPUT_BYTES_PER_SECOND,
                ) - len(pcm)
                previous_frame = now
                if allowance < 0:
                    raise VoiceError(
                        "audio_rate_limit",
                        "Microphone audio exceeded the streaming rate.",
                    )
                await self.realtime.audio(pcm)
                if self.diagnostics:
                    self.forwarded_frames += 1
                    self.forwarded_bytes += len(pcm)
                    self.report_audio()
                continue
            raw = frame.get("text")
            if not raw or len(raw) > 128:
                raise VoiceError("invalid_message", "Voice control message is invalid.")
            try:
                command = json.loads(raw)
            except (ValueError, RecursionError):
                raise VoiceError(
                    "invalid_message", "Voice control message is invalid."
                ) from None
            if command == {"type": "end"}:
                await self.events.put(BrowserEnd())
                return
            if command == {"type": "interrupt"}:
                if self.reply:
                    self.reply.cancel()
                await self.events.put(BrowserInterrupt())
            else:
                raise VoiceError("invalid_message", "Voice control message is invalid.")

    async def read_provider(self) -> None:
        async with aclosing(self.realtime.events()) as events:
            async for event in events:
                if (
                    isinstance(event, SpeechStarted)
                    and event.item not in self.seen_items
                    and self.reply
                ):
                    self.reply.cancel()
                if isinstance(event, ResponseDone) and self.account_usage(event):
                    self.output_blocked = True
                    await self.events.put(InferenceLimit())
                    return
                await self.events.put(event)
        raise VoiceError(
            "provider_disconnected", "Voice provider connection was interrupted."
        )

    def start_reply(self, work: Callable[[], Awaitable[None]]) -> None:
        self.reply = asyncio.create_task(self.guard(work))

    async def cancel_reply(self) -> None:
        task = self.reply
        self.reply = None
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def interrupt(self, event: SpeechStarted | BrowserInterrupt) -> None:
        if isinstance(event, SpeechStarted):
            if event.item in self.seen_items:
                return
            if len(self.seen_items) >= MAX_TURNS:
                self.engine.close("limit")
                return
            self.seen_items.add(event.item)
        if self.silence_task is not None:
            self.silence_task.cancel()
            self.silence_task = None
        self.silence_followup = False
        # Cancel before flushing so buffered audio cannot follow the flush.
        pending, self.reply = self.reply, None
        if pending:
            pending.cancel()
        if self.diagnostics:
            self.log.info(
                "voice.interruption",
                source="speech" if isinstance(event, SpeechStarted) else "browser",
                reply_active=pending is not None and not pending.done(),
                turn_id=_identifier("speech-", event.item)
                if isinstance(event, SpeechStarted)
                else None,
            )
        try:
            if isinstance(event, SpeechStarted):
                self.turn = Turn(event.item)
                await self.emit("speech_started")
            else:
                turn = self.turn
                # An interrupt cancels playback and pending completed turns.
                # A microphone utterance in progress still needs its end and ASR.
                if turn and turn.stopped_at is not None:
                    self.turn = None
                await self.emit("interrupted")
                if turn and turn.response and turn.response_done is None:
                    await self.realtime.cancel(turn.response)
        finally:
            if pending:
                await asyncio.gather(pending, return_exceptions=True)

    def account_usage(self, event: ResponseDone) -> bool:
        if event.id in self.billed_responses:
            return False
        if len(self.billed_responses) >= MAX_TURNS * 2:
            return True
        self.billed_responses.add(event.id)
        usage = event.usage
        if event.success and not usage.keys() & {
            "total_tokens",
            "input_tokens",
            "output_tokens",
        }:
            self.output_blocked = True
            raise VoiceError(
                "usage_unavailable", "Voice provider did not report inference usage."
            )
        self.inference_tokens += max(
            usage.get("total_tokens", 0),
            usage.get("input_tokens", 0) + usage.get("output_tokens", 0),
        )
        return self.inference_tokens >= self.max_inference_tokens

    async def repeat_turn(self, turn: Turn, code: str) -> None:
        turn.handled = True
        await self.cancel_reply()
        turn_id = _identifier("speech-", turn.item)
        await self.emit(
            "notice",
            code=code,
            message="Could you say that again?",
            turn_id=turn_id,
        )
        text = "क्या आप फिर से कह सकते हैं?" if self.hindi else "Could you say that again?"
        field = self.engine.state.stage.removeprefix("ask:")
        guidance = None
        if (
            self.stream_checklist
            and self.engine.state.stage.startswith("ask:")
            and field in self.fields
        ):
            guidance = (
                f"{self.fields[field]}. The last audio was unclear. "
                "Ask the caller to clarify only the pending information."
            )
            guidance = self.with_language_preference(guidance)
        self.start_reply(
            lambda: self.speak(
                text, turn.stopped_at, turn_id, conversational_field=guidance
            )
        )

    async def on_provider(self, event: VoiceEvent) -> None:
        turn = self.turn
        if (
            isinstance(event, SpeechStopped)
            and turn
            and event.item == turn.item
            and turn.stopped_at is None
        ):
            turn.stopped_at = monotonic()
            await self.emit("speech_stopped")
        elif (
            isinstance(event, Transcript)
            and turn
            and event.item == turn.item
            and turn.transcript is None
        ):
            if event.final:
                turn.transcript = event.text
            if event.final and event.text:
                language = re.sub(
                    r"^(?:(?:can|could|would) you )?(?:please )?(?:speak|switch|continue|talk) (?:in|to) ",
                    "",
                    normalize(event.text),
                )
                language = re.sub(
                    r" (?:please|में (?:बात (?:करो|करें|कीजिए)|बोलिए))$", "", language
                )
                if self.stream_checklist and language in {
                    "hindi",
                    "हिंदी",
                    "hinglish",
                    "english",
                    "इंग्लिश",
                    "अंग्रेज़ी",
                }:
                    self.language_preference = language in {"hindi", "हिंदी", "hinglish"}
                    turn.language_selected = True
                self.hindi = (
                    self.language_preference
                    if self.language_preference is not None
                    else voice_uses_hindi(self.definition.language, event.text)
                )
                await self.emit(
                    "transcript",
                    role="customer",
                    text=redact(event.text),
                    final=event.final,
                    turn_id=_identifier("speech-", event.item),
                )
        elif isinstance(event, ResponseStarted) and event.id not in self.seen_responses:
            if len(self.seen_responses) >= MAX_TURNS * 2:
                self.engine.close("limit")
                return
            self.seen_responses.add(event.id)
            if turn and event.item == turn.item and turn.requested and not turn.handled:
                turn.response = event.id
        elif (
            isinstance(event, ToolCall)
            and turn
            and event.response == turn.response
            and not turn.handled
        ):
            previous = turn.calls.get(event.id)
            if (previous and previous != event) or len(turn.calls) >= 4:
                turn.invalid_calls = True
            elif previous is None:
                turn.calls[event.id] = event
        elif (
            isinstance(event, ResponseDone)
            and turn
            and event.id == turn.response
            and turn.response_done is None
        ):
            turn.response_done = event

        decision = None
        local_turn = False
        if (
            turn
            and turn.stopped_at is not None
            and turn.transcript is not None
            and not turn.handled
            and not turn.requested
            and not self.output_blocked
        ):
            if not turn.transcript:
                await self.repeat_turn(turn, "caller_transcript_unavailable")
                return
            lap = self.definition.policy_key == LAP_POLICY
            if (
                lap
                and not self.stream_checklist
                and not lap_transcript_supported(turn.transcript)
            ):
                await self.repeat_turn(turn, "unsupported_caller_transcript")
                return
            turn.requested = True
            decision = direct_decision(
                self.definition, self.engine.state, turn.transcript
            )
            if decision and decision[0] not in self.allowed:
                decision = None
            local_turn = (
                turn.language_selected
                or decision is not None
                or self.allowed.keys() == {"search_knowledge"}
                or (
                    lap
                    and self.engine.state.stage == "identify"
                    and normalize(turn.transcript) in IDENTITY_GREETINGS
                )
            )
            if not local_turn:
                self.start_reply(lambda: self.realtime.request_proposal(turn.item))

        if (
            turn
            and not turn.handled
            and (local_turn or turn.response_done)
            and turn.transcript is not None
            and not self.output_blocked
        ):
            turn.handled = True
            await self.cancel_reply()
            self.start_reply(lambda: self.respond(turn, decision))

    async def propose(
        self,
        name: str,
        call_id: str,
        argument_text: str,
        transcript: str,
        item: str,
    ) -> State | None:
        started = monotonic()
        arguments: dict[str, object] = {}
        resulting_state = None
        stage_before = self.engine.state.stage
        reason = None
        failure = "invalid_proposal"
        try:
            if name not in self.allowed or call_id in self.seen_calls:
                raise Rejected("Tool unavailable or already attempted")
            self.seen_calls.add(call_id)
            candidate = json.loads(argument_text)
            if not isinstance(candidate, dict):
                raise Rejected("Invalid arguments")
            arguments = candidate
            supported = evidence_arguments(
                self.definition, self.engine.state, name, arguments, transcript
            )
            if supported is None:
                failure = "unconfirmed_evidence"
                if self.trace_synthetic and name in {
                    "verify_customer",
                    "offer_response",
                    "accept_cap",
                }:
                    expected = direct_decision(
                        self.definition, self.engine.state, transcript
                    )
                    if expected is None:
                        reason = "proposal lacks corroborated evidence for the pending decision"
                    elif not isinstance(arguments.get("answer"), bool):
                        reason = "answer is not a boolean"
                    else:
                        reason = (
                            f"proposal differs from transcript decision {expected!r}"
                        )
                raise Rejected("Tool evidence not confirmed")
            async with asyncio.timeout(TOOL_TIMEOUT_SECONDS):
                resulting_state = await self.engine.apply_async(
                    Event(
                        call_id=_identifier("call-", call_id),
                        revision=self.engine.state.revision,
                        evidence_id=_identifier("speech-", item),
                        tool=name,
                        arguments=supported,
                    )
                )
        except (ValidationError, ValueError, RecursionError) as exc:
            if self.trace_synthetic and reason is None:
                reason = str(exc) if isinstance(exc, Rejected) else type(exc).__name__
        except Exception as exc:
            self.log.warning(
                "voice.tool_failed", tool=name, error_type=type(exc).__name__
            )
            failure = "tool_failed"

        elapsed = _milliseconds(started)
        if self.trace_synthetic:
            self.log.info(
                "voice.synthetic_validation",
                tool=redact(name),
                proposed_arguments=redact(argument_text),
                transcript_item_id=item,
                expected_evidence_id=_identifier("speech-", self.turn.item)
                if self.turn
                else None,
                received_evidence_id=redact(str(arguments["evidence_id"]))
                if "evidence_id" in arguments
                else None,
                bound_evidence_id=_identifier("speech-", item),
                stage_before=stage_before,
                stage_after=self.engine.state.stage,
                rejection_reason=(reason or failure)
                if resulting_state is None
                else None,
            )
        if self.diagnostics:
            self.log.info(
                "voice.tool_validation",
                tool=name if name in self.allowed else "unknown",
                turn_id=_identifier("speech-", item),
                accepted=resulting_state is not None,
                failure=failure if resulting_state is None else None,
                elapsed_ms=elapsed,
            )
        await self.emit(
            "tool",
            name=name if name in self.allowed else "unknown",
            arguments=self.safe_arguments(name, arguments),
            accepted=resulting_state is not None,
            elapsed_ms=elapsed,
            result={
                "stage": resulting_state.stage,
                "outcome": resulting_state.outcome,
                "knowledge_status": resulting_state.knowledge_status,
                "revision": resulting_state.revision,
            }
            if resulting_state
            else {"code": failure},
        )
        return resulting_state

    def safe_arguments(
        self, name: str, arguments: dict[str, object]
    ) -> dict[str, object]:
        if name not in self.allowed:
            return {}
        if name == "collect_information":
            answers = arguments.get("answers")
            if isinstance(answers, dict):
                return {
                    "answers": {
                        key: {
                            "value": "[redacted]",
                            "confirmed": props.get("confirmed") is True,
                            "correction": props.get("correction") is True,
                        }
                        for key, props in answers.items()
                        if key in self.fields and isinstance(props, dict)
                    }
                }
        if name in {"verify_customer", "offer_response", "accept_cap"}:
            answer = arguments.get("answer")
            return {"answer": answer} if isinstance(answer, bool) else {}
        schema = self.allowed[name].model_fields
        return {key: "[redacted]" for key in schema if key in arguments}

    async def respond(
        self, turn: Turn, decision: tuple[str, dict[str, object]] | None
    ) -> None:
        transcript = turn.transcript or ""
        if transcript:
            self.engine.context.remember("customer", transcript[:1024])
        response = turn.response_done
        if response:
            await self.emit(
                "metrics",
                phase="realtime",
                provider_response_ms=_milliseconds(turn.stopped_at)
                if turn.stopped_at
                else None,
                usage=response.usage,
                session_inference_tokens=self.inference_tokens,
            )
        knowledge = False
        applied = None
        calls = tuple(turn.calls.values())
        if decision:
            name, arguments = decision
            applied = await self.propose(
                name,
                f"server-decision-{turn.item}",
                json.dumps(arguments),
                transcript,
                turn.item,
            )
        elif (
            response
            and response.success
            and transcript
            and len(calls) == 1
            and not turn.invalid_calls
        ):
            call = calls[0]
            knowledge = call.name == "search_knowledge"
            applied = await self.propose(
                call.name, call.id, call.arguments, transcript, turn.item
            )
            await self.realtime.result(
                call.id,
                {
                    "accepted": applied is not None,
                    **state_summary(self.engine.state, self.fields),
                },
            )
        if (
            applied is None
            and not knowledge
            and transcript
            and "search_knowledge" in self.allowed
            and self.definition.policy_key != LAP_POLICY
        ):
            knowledge = True
            applied = await self.propose(
                "search_knowledge",
                f"server-search-{turn.item}",
                json.dumps({"query": transcript[:512]}),
                transcript,
                turn.item,
            )
        if knowledge:
            await self.emit(
                "knowledge",
                status=applied.knowledge_status if applied else "not_found",
                passages=[
                    {
                        "source": redact(source.source),
                        "number": source.number,
                        "text": redact(source.text),
                    }
                    for source in (applied.sources if applied else ())
                ],
            )
        if (
            applied
            and self.definition.policy_key == LAP_POLICY
            and applied.stage == "ready"
            and "handoff" in self.allowed
        ):
            await self.propose(
                "handoff", f"server-handoff-{turn.item}", "{}", transcript, turn.item
            )

        state = self.engine.state
        await self.emit("state", **state_summary(state, self.fields))
        text = spoken_turn(
            self.definition,
            state,
            transcript=transcript,
            knowledge_requested=knowledge,
            clarification=not applied,
            pinned_passages=self.engine.pinned_passages if knowledge else (),
            hindi_override=self.language_preference,
        )
        field = state.stage.removeprefix("ask:")
        conversational = (
            self.stream_checklist
            and self.definition.policy_key == LAP_POLICY
            and state.stage.startswith("ask:")
            and field in self.fields
            and not knowledge
            and not self.engine.end_reason
        )
        confirmed = ", ".join(
            key for key, fact in state.facts.items() if fact.confirmed
        )
        next_question = self.fields[field] if conversational else text
        model_context = (state.stage, next_question, confirmed)
        if not self.engine.end_reason and model_context != self.last_model_context:
            await self.realtime.instructions(
                f"{self.instructions}\nLatest validated stage: {state.stage}.\n"
                f"Confirmed fields: {confirmed or 'none'}. Never assume an unconfirmed field.\n"
                f"Pending question or message: {next_question}"
            )
            self.last_model_context = model_context
        await self.speak(
            text,
            turn.stopped_at,
            _identifier("speech-", turn.item),
            conversational_field=self.with_language_preference(self.fields[field])
            if conversational
            else None,
        )

    def with_language_preference(self, guidance: str) -> str:
        if self.language_preference is None:
            return guidance
        language = "everyday Indian Hinglish" if self.language_preference else "English"
        return f"{guidance}. The caller selected {language}. Use it unless the caller requests a switch."

    async def speak(
        self,
        text: str,
        stopped_at: float | None = None,
        turn_id: str | None = None,
        *,
        conversational_field: str | None = None,
    ) -> None:
        if self.output_blocked:
            return
        try:
            await self.play_reply(text, stopped_at, turn_id, conversational_field)
        except VoiceError as exc:
            if exc.code not in {
                "native_audio_unverified",
                "native_audio_interrupted",
                "native_response_busy",
            }:
                raise
            await self.emit("output_finished", turn_id=turn_id)
            await self.emit(
                "notice", code=exc.code, message=redact(text), turn_id=turn_id
            )
            if self.engine.end_reason == "policy":
                await self.events.put(PlaybackDone())

    async def play_reply(
        self,
        text: str,
        stopped_at: float | None,
        turn_id: str | None,
        conversational_field: str | None,
    ) -> None:
        first = True
        native_requested_at = monotonic()
        playback_end = monotonic()

        reply = (
            self.speaker.speak(conversational_field, conversational=True)
            if conversational_field
            else self.speaker.speak(text)
        )
        async with aclosing(reply) as speech:
            async for part in speech:
                if self.output_blocked:
                    return
                if isinstance(part, NativeTiming):
                    if part.transcript:
                        self.engine.context.remember(
                            "assistant", part.transcript[:1024]
                        )
                        await self.emit(
                            "transcript",
                            role="assistant",
                            text=redact(part.transcript),
                            final=True,
                            turn_id=turn_id,
                        )
                    await self.emit(
                        "metrics",
                        phase="native_audio",
                        provider_first_audio_ms=part.provider_first_audio_ms,
                        verification_ms=part.verification_ms,
                        usage=part.usage,
                        session_inference_tokens=self.inference_tokens,
                    )
                    continue
                if first:
                    await self.emit("output_started", turn_id=turn_id)
                    if conversational_field is None:
                        await self.emit(
                            "transcript",
                            role="assistant",
                            text=redact(text),
                            final=True,
                            turn_id=turn_id,
                        )
                chunk_seconds = len(part) / 48_000
                if not first:
                    await asyncio.sleep(
                        max(
                            0,
                            playback_end
                            + chunk_seconds
                            - monotonic()
                            - MAX_PLAYBACK_LEAD_SECONDS,
                        )
                    )
                async with self.write_lock, asyncio.timeout(SOCKET_TIMEOUT):
                    sent_at = monotonic()
                    await self.ws.send_bytes(part)
                if self.diagnostics:
                    self.output_frames += 1
                    self.output_bytes += len(part)
                    self.report_audio()
                if first:
                    first = False
                    await self.emit(
                        "metrics",
                        phase="first_audio",
                        native_audio_ready_ms=round(
                            (sent_at - native_requested_at) * 1000
                        ),
                        first_audio_ms=round((sent_at - stopped_at) * 1000)
                        if stopped_at is not None
                        else None,
                    )
                    if conversational_field is None:
                        self.engine.context.remember("assistant", text[:1024])
                playback_end = max(playback_end, monotonic()) + chunk_seconds
        if first:
            raise VoiceError(
                "native_audio_interrupted", "No reply audio reached playback."
            )
        await self.emit("output_finished", turn_id=turn_id)
        if self.engine.end_reason == "policy":
            await asyncio.sleep(max(0, playback_end - monotonic()))
            await self.events.put(PlaybackDone())
        elif self.stream_checklist and not self.engine.end_reason:
            if self.silence_task is not None:
                self.silence_task.cancel()
            self.silence_task = asyncio.create_task(
                self.guard(lambda: self.wait_for_caller(playback_end))
            )

    async def wait_for_caller(self, playback_end: float) -> None:
        await asyncio.sleep(max(0, playback_end - monotonic()) + SILENCE_SECONDS)
        if not self.silence_followup:
            self.silence_followup = True
            text = (
                "हैलो, क्या आप अभी भी लाइन पर हैं?"
                if self.hindi
                else "Hello, are you still there?"
            )
            # Arm the next idle check only if the follow-up itself reaches playback.
            self.silence_task = None
            self.start_reply(lambda: self.speak(text))
            return
        text = (
            "मैं अभी कॉल खत्म करती हूँ। धन्यवाद।"
            if self.hindi
            else "I’ll end the call for now. Thank you."
        )
        self.silence_task = None
        self.start_reply(lambda: self.end_after_silence(text))

    async def end_after_silence(self, text: str) -> None:
        await self.speak(text)
        self.engine.close("timeout")
        await self.events.put(PlaybackDone())


async def run_conversation(
    ws: Browser,
    engine: Session,
    definition: AgentDefinition,
    realtime: Realtime,
    speaker: ApprovedSpeech,
    *,
    model: str,
    voice: str,
    connect_ms: int,
    max_inference_tokens: int = DEFAULT_INFERENCE_TOKEN_LIMIT,
    diagnostics: bool = False,
    trace_synthetic: bool = False,
    stream_checklist: bool = False,
) -> None:
    conversation = Conversation(
        ws,
        engine,
        definition,
        realtime,
        speaker,
        max_inference_tokens=max_inference_tokens,
        diagnostics=diagnostics,
        trace_synthetic=trace_synthetic,
        stream_checklist=stream_checklist,
    )
    await conversation.emit(
        "ready",
        session_id=str(engine.id),
        agent_name=redact(definition.name),
        model=model,
        voice=voice,
        input_sample_rate=16000,
        output_sample_rate=24000,
        connect_ms=connect_ms,
    )
    await conversation.emit("state", **state_summary(engine.state, conversation.fields))
    await conversation.run()
