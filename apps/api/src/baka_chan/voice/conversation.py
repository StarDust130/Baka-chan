"""One native speech-to-speech conversation with validated backend tools."""

import asyncio
import hashlib
import json
from collections import deque
from collections.abc import Coroutine
from contextlib import aclosing, suppress
from dataclasses import dataclass, field
from time import monotonic
from typing import Any

import structlog
from pydantic import ValidationError
from starlette.websockets import WebSocketDisconnect

from baka_chan.agents.schemas import AgentDefinition
from baka_chan.engine.session import Event, Rejected, Session, State
from baka_chan.policies.prompt import (
    next_voice_step,
    opening_instructions,
)
from baka_chan.policies.voice import redact, state_summary, voice_tool_rejection
from baka_chan.voice.protocol import (
    AssistantTranscript,
    AudioFrame,
    Browser,
    BrowserDisconnected,
    BrowserEnd,
    BrowserInterrupt,
    DemoDeadline,
    InferenceLimit,
    PlaybackDone,
    PlaybackDrained,
    Realtime,
    ReplyDeadline,
    ResponseDone,
    ResponseStarted,
    SilenceElapsed,
    SpeechStarted,
    SpeechStopped,
    ToolCall,
    Transcript,
    VoiceError,
    VoiceEvent,
)

MAX_INPUT_FRAME = 6400  # 200 ms of mono PCM16 at 16 kHz
# PCM is nominally 32,000 B/s. Reserve 5% for browser clock drift and
# tolerate coalesced delivery without changing the audio or session budget.
INPUT_BYTES_PER_SECOND = 33_600
INPUT_BURST_BYTES = 64_000
MAX_TURNS = 128
MAX_RESPONSES = MAX_TURNS * 4
SOCKET_TIMEOUT = 5
TOOL_TIMEOUT_SECONDS = 8
MAX_TOOL_ROUNDS = 3
MAX_EMPTY_RETRIES = 2
MAX_PLAYBACK_LEAD_SECONDS = 0.35
MAX_OUTPUT_CHUNK = 9600  # 200 ms of mono PCM16 at 24 kHz
OUTPUT_BYTES_PER_SECOND = 48_000
DEFAULT_INFERENCE_TOKEN_LIMIT = 150_000
AUDIO_REPORT_SECONDS = 5
TERMINAL_WATCHDOG_SECONDS = 12
FIRST_AUDIO_TIMEOUT_SECONDS = 12
FOLLOW_UP_SILENCE_SECONDS = 6
SILENCE_FOLLOW_UP = (
    "The caller paused after your last reply. Offer one short, natural follow-up "
    "that is relevant to the conversation so far. For example, give them room to "
    "think, briefly clarify the open question, or invite a concern. Keep the established "
    "language. Avoid a connection check, a verbatim repeat, or any tool call."
)
DEMO_WARNING_SECONDS = 60
DEMO_FAREWELL_SECONDS = 12
DEMO_FAREWELL = (
    "The free demo time is ending. In the established language, "
    "briefly explain that the free demo session is ending, thank the caller, "
    "and say a warm goodbye. Do not ask a question, use a tool, or promise follow-up."
)


def _milliseconds(start: float, end: float | None = None) -> int:
    return max(0, round(((monotonic() if end is None else end) - start) * 1000))


def _identifier(namespace: str, value: str) -> str:
    return namespace + hashlib.sha256(value.encode()).hexdigest()


@dataclass
class AudioRate:
    previous: float
    allowance: float = INPUT_BURST_BYTES

    def consume(self, size: int, now: float) -> bool:
        self.allowance = (
            min(
                INPUT_BURST_BYTES,
                self.allowance + (now - self.previous) * INPUT_BYTES_PER_SECOND,
            )
            - size
        )
        self.previous = now
        return self.allowance >= 0


@dataclass
class Turn:
    item: str
    stage: str
    transcript_seen: bool = False
    stopped_at: float | None = None
    tool_rounds: int = 0
    terminal_followed_up: bool = False
    recovered_empty_reply: bool = False


@dataclass
class ToolRun:
    response: str
    call_id: str
    name: str
    arguments: str
    turn: Turn | None
    task: asyncio.Task[None] | None = None
    result: dict[str, object] | None = None


@dataclass
class Response:
    id: str
    turn: Turn | None
    created_at: float
    provider_started_at: float | None = None
    allow_tools: bool = True
    audio_started: bool = False
    audio_finished: bool = False
    done: bool = False
    success: bool = False
    tools: list[ToolRun] = field(default_factory=list)
    followed_up: bool = False
    stale: bool = False
    finalized: bool = False


class Conversation:
    """Forward native audio immediately and keep policy actions in the backend."""

    def __init__(
        self,
        ws: Browser,
        engine: Session,
        definition: AgentDefinition,
        realtime: Realtime,
        *,
        max_inference_tokens: int,
        diagnostics: bool = False,
        trace_synthetic: bool = False,
        public_demo: bool = False,
    ):
        self.ws = ws
        self.engine = engine
        self.definition = definition
        self.realtime = realtime
        self.events: asyncio.Queue[VoiceEvent] = asyncio.Queue(maxsize=32)
        self.write_lock = asyncio.Lock()
        self.tool_lock = asyncio.Lock()
        self.tasks: set[asyncio.Task[None]] = set()
        self.turns: dict[str, Turn] = {}
        self.current_turn: Turn | None = None
        self.speech_active = False
        self.responses: dict[str, Response] = {}
        self.active_responses: set[str] = set()
        self.seen_responses: set[str] = set()
        self.seen_calls: set[str] = set()
        self.billed_responses: set[str] = set()
        self.expected_manual: deque[str] = deque()
        self.empty_retries = 0
        self.last_ping_at = float("-inf")
        self.playback_sequence = 0
        self.playback_receipt: int | None = None
        self.silence_timer: asyncio.Task[None] | None = None
        self.reply_timer: asyncio.Task[None] | None = None
        self.reply_generation = 0
        self.silence_followed_up = False
        self.public_demo = public_demo
        self.demo_ending = False
        self.farewell_requested = False
        self.farewell_id: str | None = None
        self.terminating = False
        self.finishing = False
        self.audio_failed = False
        self.output_blocked = False
        self.delivery_limited = False
        self.inference_tokens = 0
        self.max_inference_tokens = max_inference_tokens
        self.playback_end = 0.0
        self.trace_synthetic = trace_synthetic
        self.diagnostics = diagnostics
        self.input_frames = self.input_bytes = 0
        self.forwarded_frames = self.forwarded_bytes = 0
        self.output_frames = self.output_bytes = 0
        self.next_audio_report = monotonic() + AUDIO_REPORT_SECONDS
        self.fields = {
            item.key: item.description for item in definition.structured_fields
        }
        self.allowed = engine.permitted_tools
        self.log = structlog.get_logger().bind(
            session_id=str(engine.id),
            agent_id=str(engine.agent_id),
            version=engine.version,
        )

    async def run(self) -> None:
        self.spawn(self.read_browser())
        self.spawn(self.read_provider())
        if self.public_demo:
            self.spawn(self.demo_deadlines())
        try:
            self.expected_manual.append("none")
            self.expect_first_audio()
            try:
                await self.realtime.create_response(
                    instructions=opening_instructions(self.definition),
                    tool_choice="none",
                )
            except Exception:
                self.expected_manual.clear()
                raise
            while not self.terminating:
                event = await self.events.get()
                if isinstance(event, VoiceError):
                    raise event
                if isinstance(event, ReplyDeadline):
                    if event.generation == self.reply_generation:
                        self.log.warning(
                            "voice.first_audio_timeout",
                            turn_id=self.turn_id(self.current_turn),
                            pending_responses=len(self.active_responses),
                        )
                        raise VoiceError(
                            "provider_timeout",
                            "The voice provider did not respond in time.",
                        )
                    continue
                if isinstance(event, PlaybackDrained):
                    if event.id == self.playback_receipt and self.silence_timer is None:
                        self.silence_timer = self.spawn(self.wait_for_silence(event.id))
                    continue
                if isinstance(event, SilenceElapsed):
                    await self.follow_up_on_silence(event.id)
                    continue
                if isinstance(event, DemoDeadline):
                    if self.engine.end_reason is None:
                        if event.warning:
                            await self.emit(
                                "notice",
                                code="demo_time_remaining",
                                message="About 1 minute left in this demo.",
                            )
                        else:
                            self.demo_ending = True
                            self.clear_silence()
                            self.clear_reply_wait()
                            await self.emit(
                                "notice",
                                code="demo_ending",
                                message="The demo is ending.",
                            )
                            await self.maybe_start_farewell()
                    continue
                if isinstance(event, BrowserDisconnected):
                    self.engine.close("disconnect")
                    self.terminating = True
                    break
                if isinstance(event, BrowserEnd):
                    self.engine.close("cancelled")
                    self.terminating = True
                    break
                if isinstance(event, InferenceLimit):
                    self.delivery_limited = True
                    self.engine.close("limit")
                    await self.emit(
                        "metrics",
                        phase="usage_limit",
                        inference_tokens=self.inference_tokens,
                    )
                    self.terminating = True
                    break
                if isinstance(event, PlaybackDone):
                    self.terminating = True
                    break
                if isinstance(event, (SpeechStarted, BrowserInterrupt)):
                    await self.interrupt(event)
                    continue
                if isinstance(event, SpeechStopped):
                    await self.speech_stopped(event)
                    continue
                if isinstance(event, Transcript):
                    await self.customer_transcript(event)
                    continue
                if isinstance(event, ResponseStarted):
                    await self.response_started(event)
                    continue
                if isinstance(event, AudioFrame):
                    await self.output_audio(event)
                    continue
                if isinstance(event, AssistantTranscript):
                    await self.assistant_transcript(event)
                    continue
                if isinstance(event, ToolCall):
                    await self.tool_call(event)
                    continue
                if isinstance(event, ResponseDone):
                    await self.response_done(event)
        finally:
            await self.stop_tasks()
            self.report_audio(final=True)
        await self.emit_ended()

    def spawn(self, work: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        task = asyncio.create_task(self.guard(work))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        # A task cancelled before its guard starts never awaits the work.
        task.add_done_callback(lambda _: work.close())
        return task

    async def guard(self, work: Coroutine[Any, Any, None]) -> None:
        try:
            await work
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
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.log.warning("voice.task_failed", error_type=type(exc).__name__)
            await self.events.put(VoiceError("voice_failed", "Voice session failed."))

    async def stop_tasks(self) -> None:
        tasks = tuple(self.tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def emit(self, kind: str, **data: object) -> None:
        async with self.write_lock, asyncio.timeout(SOCKET_TIMEOUT):
            await self.ws.send_json({"type": kind, **data})

    async def emit_ended(self) -> None:
        reason = (
            "usage_limit"
            if self.delivery_limited
            else "failure"
            if self.audio_failed
            else self.engine.end_reason or "disconnect"
        )
        with suppress(WebSocketDisconnect, OSError, TimeoutError):
            await self.emit("ended", reason=reason, outcome=self.engine.state.outcome)

    async def read_browser(self) -> None:
        rate = AudioRate(monotonic())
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
                if self.demo_ending:
                    continue
                if not 0 < len(pcm) <= MAX_INPUT_FRAME or len(pcm) % 2:
                    raise VoiceError(
                        "invalid_audio", "Microphone frames must be bounded PCM16."
                    )
                if not rate.consume(len(pcm), monotonic()):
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
            if (
                isinstance(command, dict)
                and command.keys() == {"type", "id"}
                and command["type"] == "ping"
                and type(command["id"]) is int
                and 0 <= command["id"] < 2**31
            ):
                now = monotonic()
                if now - self.last_ping_at >= 1:
                    self.last_ping_at = now
                    await self.emit("pong", id=command["id"])
                continue
            if (
                self.public_demo
                and isinstance(command, dict)
                and command.keys() == {"type", "id"}
                and command["type"] == "playback_drained"
                and type(command["id"]) is int
                and 0 < command["id"] <= MAX_RESPONSES
            ):
                await self.events.put(PlaybackDrained(command["id"]))
                continue
            if command == {"type": "end"}:
                await self.events.put(BrowserEnd())
                return
            if command == {"type": "interrupt"}:
                await self.events.put(BrowserInterrupt())
            else:
                raise VoiceError("invalid_message", "Voice control message is invalid.")

    async def read_provider(self) -> None:
        async with aclosing(self.realtime.events()) as events:
            async for event in events:
                if isinstance(event, ResponseDone) and self.account_usage(event):
                    self.output_blocked = True
                    await self.events.put(InferenceLimit())
                    return
                await self.events.put(event)
        raise VoiceError(
            "provider_disconnected", "Voice provider connection was interrupted."
        )

    def clear_reply_wait(self) -> None:
        self.reply_generation += 1
        if self.reply_timer is not None:
            self.reply_timer.cancel()
            self.reply_timer = None

    def expect_first_audio(self) -> None:
        self.clear_reply_wait()
        if not self.demo_ending and self.engine.end_reason is None:
            self.reply_timer = self.spawn(self.expire_reply(self.reply_generation))

    async def expire_reply(self, generation: int) -> None:
        await asyncio.sleep(FIRST_AUDIO_TIMEOUT_SECONDS)
        await self.events.put(ReplyDeadline(generation))

    def clear_silence(self) -> None:
        self.playback_receipt = None
        if self.silence_timer is not None:
            self.silence_timer.cancel()
            self.silence_timer = None

    async def wait_for_silence(self, playback_id: int) -> None:
        await asyncio.sleep(FOLLOW_UP_SILENCE_SECONDS)
        await self.events.put(SilenceElapsed(playback_id))

    async def follow_up_on_silence(self, playback_id: int) -> None:
        if self.playback_receipt != playback_id:
            return
        self.clear_silence()
        if (
            self.speech_active
            or self.demo_ending
            or self.engine.end_reason is not None
            or self.expected_manual
            or self.finishing
            or any(not self.responses[key].stale for key in self.active_responses)
        ):
            return
        self.silence_followed_up = True
        self.expected_manual.append("none")
        await self.realtime.create_response(
            instructions=SILENCE_FOLLOW_UP, tool_choice="none"
        )

    async def demo_deadlines(self) -> None:
        remaining = self.engine.seconds_remaining
        if remaining > DEMO_FAREWELL_SECONDS:
            await asyncio.sleep(max(0, remaining - DEMO_WARNING_SECONDS))
            await self.events.put(DemoDeadline(warning=True))
        await asyncio.sleep(
            max(0, self.engine.seconds_remaining - DEMO_FAREWELL_SECONDS)
        )
        await self.events.put(DemoDeadline(warning=False))

    async def maybe_start_farewell(self) -> None:
        if (
            not self.demo_ending
            or self.farewell_requested
            or self.active_responses
            or self.expected_manual
        ):
            return
        self.farewell_requested = True
        self.expected_manual.append("farewell")
        await self.realtime.create_response(
            instructions=DEMO_FAREWELL, tool_choice="none"
        )

    def turn_id(self, turn: Turn | None) -> str | None:
        return _identifier("speech-", turn.item) if turn else None

    async def interrupt(self, event: SpeechStarted | BrowserInterrupt) -> None:
        if self.demo_ending:
            return
        if isinstance(event, SpeechStarted):
            if event.item in self.turns:
                return
            if self.engine.end_reason != "policy":
                if len(self.turns) >= MAX_TURNS:
                    self.engine.close("limit")
                    self.terminating = True
                    return
                turn = Turn(event.item, self.engine.state.stage)
                self.turns[event.item] = turn
                self.current_turn = turn
            self.clear_silence()
            self.clear_reply_wait()
            self.silence_followed_up = False
            self.speech_active = True
            self.expected_manual.clear()
            await self.emit("speech_started")
        else:
            self.clear_silence()
            self.clear_reply_wait()
            await self.emit("interrupted")

        # The provider stops generation when it hears speech. Locally, every
        # response that was playing is now stale and its late audio is dropped.
        for response_id in tuple(self.active_responses):
            response = self.responses.get(response_id)
            if response is None:
                continue
            response.stale = True
            if response.audio_started and not response.audio_finished:
                response.audio_finished = True
                await self.emit("output_finished", turn_id=self.turn_id(response.turn))
        self.playback_end = monotonic()
        if self.diagnostics:
            self.log.info(
                "voice.interruption",
                source="speech" if isinstance(event, SpeechStarted) else "browser",
                response_count=len(self.active_responses),
            )
        if isinstance(event, BrowserInterrupt):
            for response_id in tuple(self.active_responses):
                await self.realtime.cancel(response_id)

    async def speech_stopped(self, event: SpeechStopped) -> None:
        turn = self.current_turn
        if turn is None or event.item != turn.item or turn.stopped_at is not None:
            return
        turn.stopped_at = (
            event.received_at if event.received_at is not None else monotonic()
        )
        self.speech_active = False
        self.expect_first_audio()
        await self.emit("speech_stopped")

    async def customer_transcript(self, event: Transcript) -> None:
        turn = self.turns.get(event.item)
        if not event.final or (turn is not None and turn.transcript_seen):
            return
        if turn is not None:
            turn.transcript_seen = True
        if event.text:
            self.engine.context.remember("customer", event.text[:1024])
        await self.emit(
            "transcript",
            role="customer",
            text=redact(event.text),
            final=True,
            turn_id=self.turn_id(turn),
        )

    async def response_started(self, event: ResponseStarted) -> None:
        if event.id in self.seen_responses or self.terminating or self.finishing:
            return
        if event.id in self.responses:
            self.seen_responses.add(event.id)
            return
        if len(self.seen_responses) >= MAX_RESPONSES:
            self.engine.close("limit")
            self.terminating = True
            return
        self.clear_silence()
        self.seen_responses.add(event.id)
        manual = self.expected_manual.popleft() if self.expected_manual else None
        if manual == "farewell":
            self.farewell_id = event.id
        response = Response(
            event.id,
            self.current_turn,
            monotonic(),
            provider_started_at=event.received_at,
            allow_tools=manual not in {"none", "farewell"},
        )
        self.responses[event.id] = response
        self.active_responses.add(event.id)
        if self.diagnostics:
            self.log.info(
                "voice.response_started",
                response_id=_identifier("response-", event.id),
            )

    async def ensure_response(self, response_id: str) -> Response | None:
        """Recover a response whose start event was absent or arrived late."""
        response = self.responses.get(response_id)
        if response is not None:
            return response
        await self.response_started(ResponseStarted(response_id))
        return self.responses.get(response_id)

    async def output_audio(self, event: AudioFrame) -> None:
        response = self.responses.get(event.id)
        if response is None:
            response = await self.ensure_response(event.id)
        if (
            response is None
            or response.stale
            or self.output_blocked
            or (self.farewell_id is not None and event.id != self.farewell_id)
        ):
            return
        if response.audio_finished:
            return
        first_audio = not response.audio_started
        ingress = event.received_at if event.received_at is not None else monotonic()
        if first_audio:
            self.clear_reply_wait()
            response.audio_started = True
            self.empty_retries = 0
            await self.emit("output_started", turn_id=self.turn_id(response.turn))
        for offset in range(0, len(event.pcm), MAX_OUTPUT_CHUNK):
            if response.stale or self.output_blocked or response.audio_finished:
                return
            pcm = event.pcm[offset : offset + MAX_OUTPUT_CHUNK]
            chunk_seconds = len(pcm) / OUTPUT_BYTES_PER_SECOND
            send_at = max(monotonic(), self.playback_end - MAX_PLAYBACK_LEAD_SECONDS)
            if send_at > monotonic():
                await asyncio.sleep(send_at - monotonic())
            if response.stale or self.output_blocked or response.audio_finished:
                return
            async with self.write_lock, asyncio.timeout(SOCKET_TIMEOUT):
                await self.ws.send_bytes(pcm)
            if self.diagnostics:
                self.output_frames += 1
                self.output_bytes += len(pcm)
                self.report_audio()
            sent_at = monotonic()
            self.playback_end = max(self.playback_end, sent_at) + chunk_seconds
            if first_audio:
                first_audio = False
                stopped_at = response.turn.stopped_at if response.turn else None
                metrics = {
                    "native_audio_ready_ms": _milliseconds(
                        response.created_at, ingress
                    ),
                    "first_audio_ms": _milliseconds(
                        stopped_at if stopped_at is not None else response.created_at,
                        sent_at,
                    ),
                    "audio_ingress_to_send_ms": _milliseconds(ingress, sent_at),
                }
                if stopped_at is not None:
                    metrics["speech_stop_to_provider_audio_ms"] = _milliseconds(
                        stopped_at, ingress
                    )
                if (
                    response.provider_started_at is not None
                    and event.received_at is not None
                ):
                    metrics["provider_generation_ms"] = _milliseconds(
                        response.provider_started_at, ingress
                    )
                if self.diagnostics:
                    self.log.info(
                        "voice.first_audio",
                        response_id=_identifier("response-", event.id),
                        turn_id=self.turn_id(response.turn),
                        **metrics,
                    )
                await self.emit("metrics", phase="first_audio", **metrics)

    async def assistant_transcript(self, event: AssistantTranscript) -> None:
        response = self.responses.get(event.id)
        if response is not None and response.stale:
            return
        text = event.text.strip()
        if not text:
            return
        self.engine.context.remember("assistant", text[:1024])
        await self.emit(
            "transcript",
            role="assistant",
            text=redact(text),
            final=True,
            turn_id=self.turn_id(response.turn if response else None),
        )

    async def tool_call(self, event: ToolCall) -> None:
        if self.terminating or event.id in self.seen_calls:
            return
        if len(self.seen_calls) >= MAX_TURNS * 4:
            return
        response = self.responses.get(event.response)
        if response is None:
            response = await self.ensure_response(event.response)
        if response is None or len(response.tools) >= 4:
            return
        self.seen_calls.add(event.id)
        run = ToolRun(
            event.response,
            event.id,
            event.name,
            event.arguments,
            response.turn,
        )
        response.tools.append(run)
        if (
            not response.stale
            and response.turn is self.current_turn
            and not response.audio_started
        ):
            self.expect_first_audio()
        run.task = self.spawn(self.execute_tool(run))

    async def response_done(self, event: ResponseDone) -> None:
        response = self.responses.get(event.id)
        if response is None:
            response = await self.ensure_response(event.id)
        if response is None or response.done:
            return
        if event.failed and not response.stale and not self.demo_ending:
            raise VoiceError(
                "provider_response_failed",
                "The voice provider could not generate a reply.",
            )
        response.done = True
        response.success = event.success
        self.active_responses.discard(event.id)
        if (
            not response.stale
            and response.turn is self.current_turn
            and not any(not self.responses[key].stale for key in self.active_responses)
        ):
            self.clear_reply_wait()
        if response.audio_started and not response.audio_finished:
            response.audio_finished = True
            receipt = {}
            if (
                self.public_demo
                and response.success
                and not response.stale
                and not response.tools
                and not self.speech_active
                and not self.silence_followed_up
                and not self.expected_manual
                and not any(
                    not self.responses[key].stale for key in self.active_responses
                )
                and not self.demo_ending
                and self.engine.end_reason is None
            ):
                self.playback_sequence += 1
                self.playback_receipt = self.playback_sequence
                receipt["playback_id"] = self.playback_receipt
            await self.emit(
                "output_finished", turn_id=self.turn_id(response.turn), **receipt
            )
        if self.diagnostics:
            self.log.info(
                "voice.response_done",
                response_id=_identifier("response-", event.id),
                success=event.success,
                stale=response.stale,
                audio_started=response.audio_started,
                provider_response_ms=(
                    _milliseconds(response.provider_started_at, event.received_at)
                    if response.provider_started_at is not None
                    and event.received_at is not None
                    else None
                ),
                turn_id=self.turn_id(response.turn),
                tools=len(response.tools),
            )
        if self.demo_ending:
            if event.id == self.farewell_id:
                self.spawn(self.finish_after_playback())
            else:
                await self.maybe_start_farewell()
            return
        if response.tools:
            self.spawn(self.finish_after_tools(response))
        else:
            await self.finalize_response(response)

    async def finalize_response(self, response: Response) -> None:
        if response.finalized or response.stale or self.terminating:
            return
        response.finalized = True
        if self.engine.end_reason == "policy":
            await self.finish_terminal(response)
            return
        if not response.success:
            await self.recover_empty_reply(response)
            return
        if not response.audio_started:
            if self.silence_followed_up:
                return
            if response.turn is not None and response.turn is not self.current_turn:
                return
            if self.speech_active or self.terminating:
                return
            if self.empty_retries >= MAX_EMPTY_RETRIES:
                await self.fail_audio()
                return
            self.empty_retries += 1
            await self.create_follow_up(response, tool_choice="none")
            return

    async def recover_empty_reply(self, response: Response) -> None:
        turn = response.turn
        if (
            response.audio_started
            or self.silence_followed_up
            or self.expected_manual
            or any(not self.responses[key].stale for key in self.active_responses)
        ):
            return
        if turn is None:
            if self.current_turn is not None or self.speech_active or self.terminating:
                return
            if self.empty_retries:
                await self.fail_audio()
                return
            self.empty_retries += 1
            await self.create_follow_up(
                response,
                tool_choice="none",
                instructions=opening_instructions(self.definition),
            )
            return
        if not self.can_follow_up(response):
            return
        if turn.recovered_empty_reply:
            await self.fail_audio()
            return
        turn.recovered_empty_reply = True
        await self.create_follow_up(
            response,
            tool_choice="none" if response.tools or turn.tool_rounds else "auto",
            instructions=self.state_continuation(
                "Continue from the latest caller answer and any returned tool results. "
                "Do not repeat a tool operation already submitted for this answer."
            ),
        )

    async def fail_audio(self) -> None:
        if self.audio_failed:
            return
        self.audio_failed = True
        self.output_blocked = True
        self.engine.close("failure")
        await self.emit(
            "notice",
            code="audio_unavailable",
            message="No reply audio reached playback. Ending the call.",
        )
        self.terminating = True

    async def finish_terminal(self, response: Response) -> None:
        if self.terminating or not self.can_follow_up(response):
            self.spawn(self.finish_after_playback())
            return
        turn = response.turn
        if turn is not None and not turn.terminal_followed_up:
            turn.terminal_followed_up = True
            await self.create_follow_up(
                response, tool_choice="none", instructions=self.state_continuation()
            )
            self.spawn(self.terminal_watchdog())
            return
        if not response.audio_started and not response.tools:
            await self.fail_audio()
            return
        self.spawn(self.finish_after_playback())

    async def finish_after_tools(self, response: Response) -> None:
        tasks = tuple(run.task for run in response.tools if run.task is not None)
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        if self.terminating or self.output_blocked:
            return
        if self.demo_ending:
            return
        if self.engine.end_reason == "limit":
            self.terminating = True
            await self.events.put(PlaybackDone())
            return
        turn = response.turn
        if self.engine.end_reason == "policy":
            await self.finish_terminal(response)
            return
        if not self.can_follow_up(response):
            return
        if not response.success:
            await self.recover_empty_reply(response)
            return
        if not response.allow_tools:
            await self.finalize_response(response)
            return
        rejected = any(
            run.result is None
            or not run.result.get("accepted")
            or run.result.get("unconfirmed")
            for run in response.tools
        )
        assert turn is not None
        turn.tool_rounds += 1
        tool_choice = (
            "none" if rejected or turn.tool_rounds >= MAX_TOOL_ROUNDS else "auto"
        )
        await self.create_follow_up(
            response,
            tool_choice=tool_choice,
            instructions=self.state_continuation(
                "The latest tool outputs govern this reply. If an operation was rejected "
                "or the proposed facts are unconfirmed, use their reason and ask for "
                "clarification without retrying on this same answer."
                if rejected
                else "Use the latest tool outputs and continue from the validated stage."
            ),
        )

    def state_continuation(self, guidance: str = "") -> str:
        state = self.engine.state
        return (
            f"{guidance} Validated stage: {state.stage}. "
            f"Validated outcome: {state.outcome or 'pending'}. "
            f"{next_voice_step(self.definition, state)} "
            "Keep the established language, including any preference the caller requested or confirmed. Reply briefly."
        ).strip()

    def can_follow_up(self, response: Response) -> bool:
        return (
            not self.terminating
            and not self.output_blocked
            and not self.demo_ending
            and not self.speech_active
            and response.turn is not None
            and response.turn is self.current_turn
            and not response.stale
        )

    async def create_follow_up(
        self, response: Response, *, tool_choice: str, instructions: str | None = None
    ) -> None:
        if response.followed_up:
            return
        response.followed_up = True
        self.expected_manual.append(tool_choice)
        if not self.silence_followed_up:
            self.expect_first_audio()
        try:
            await self.realtime.create_response(
                tool_choice=tool_choice, instructions=instructions
            )
        except Exception:
            self.expected_manual.clear()
            raise

    async def terminal_watchdog(self) -> None:
        await asyncio.sleep(TERMINAL_WATCHDOG_SECONDS)
        if not self.terminating and not self.finishing:
            self.spawn(self.finish_after_playback())

    async def finish_after_playback(self) -> None:
        if self.finishing or self.terminating:
            return
        self.finishing = True
        self.clear_reply_wait()
        self.clear_silence()
        await asyncio.sleep(max(0.0, self.playback_end - monotonic()) + 0.05)
        if self.terminating:
            return
        if self.engine.end_reason is None:
            self.engine.close("timeout")
        await self.events.put(PlaybackDone())

    async def execute_tool(self, run: ToolRun) -> None:
        started = monotonic()
        turn = run.turn
        async with self.tool_lock:
            response = self.responses[run.response]
            if self.terminating or self.output_blocked:
                return
            if (
                self.demo_ending
                or response.stale
                or (turn is not None and self.current_turn is not turn)
            ):
                payload = self.tool_payload(run.name, None, "stale_turn")
            elif not response.allow_tools:
                payload = self.tool_payload(run.name, None, "tool_unavailable")
            elif turn is None or turn.stopped_at is None or self.speech_active:
                payload = self.tool_payload(run.name, None, "no_completed_turn")
            else:
                payload = await self.apply_tool(
                    run.name, run.call_id, run.arguments, turn
                )
            await self.realtime.result(run.call_id, payload)
            run.result = payload
            if self.diagnostics:
                self.log.info(
                    "voice.tool_result_sent",
                    response_id=_identifier("response-", run.response),
                    turn_id=self.turn_id(turn),
                    accepted=payload["accepted"],
                    elapsed_ms=_milliseconds(started),
                )

    async def apply_tool(
        self,
        name: str,
        call_id: str,
        argument_text: str,
        turn: Turn,
    ) -> dict[str, object]:
        started = monotonic()
        arguments: dict[str, object] = {}
        resulting_state = None
        failure = "invalid_proposal"
        detail = None
        if name not in self.allowed:
            return self.tool_payload(name, None, "tool_unavailable")
        rejection = voice_tool_rejection(
            self.definition, name, turn.stage, self.engine.state.stage
        )
        if rejection is not None:
            return self.tool_payload(name, None, rejection)
        try:
            candidate = json.loads(argument_text)
            if not isinstance(candidate, dict):
                raise ValueError("Invalid arguments")
            arguments = candidate
            async with asyncio.timeout(TOOL_TIMEOUT_SECONDS):
                resulting_state = await self.engine.apply_async(
                    Event(
                        call_id=_identifier("call-", call_id),
                        revision=self.engine.state.revision,
                        evidence_id=_identifier("speech-", turn.item),
                        tool=name,
                        arguments=arguments,
                    )
                )
        except Rejected as exc:
            failure, detail = "policy_rejected", str(exc)
        except (ValidationError, ValueError, RecursionError):
            failure = "invalid_proposal"
        except TimeoutError:
            failure = "tool_timeout"
        except Exception as exc:
            self.log.warning(
                "voice.tool_failed", tool=name, error_type=type(exc).__name__
            )
            failure = "tool_failed"

        accepted = resulting_state is not None
        payload = self.tool_payload(name, resulting_state, failure, detail)
        if name == "collect_information" and resulting_state is not None:
            submitted = arguments.get("answers")
            if isinstance(submitted, dict):
                unconfirmed = sorted(
                    key
                    for key in submitted
                    if not resulting_state.facts[key].confirmed
                    or resulting_state.stage == f"ask:{key}"
                )
                if unconfirmed:
                    payload["unconfirmed"] = unconfirmed
                    payload["message"] = (
                        "Some proposed fields remain unconfirmed. Clarify the outstanding details before advancing."
                    )

        await self.emit(
            "tool",
            name=name if name in self.allowed else "unknown",
            arguments=self.safe_arguments(name, arguments),
            accepted=accepted,
            elapsed_ms=_milliseconds(started),
            result={
                "stage": resulting_state.stage,
                "outcome": resulting_state.outcome,
                "knowledge_status": resulting_state.knowledge_status,
                "revision": resulting_state.revision,
            }
            if resulting_state
            else {"code": failure, "stage": self.engine.state.stage},
        )
        if name == "search_knowledge" and resulting_state is not None:
            await self.emit(
                "knowledge",
                status=resulting_state.knowledge_status,
                passages=[
                    {
                        "source": redact(source.source),
                        "number": source.number,
                        "text": redact(source.text),
                    }
                    for source in resulting_state.sources
                ],
            )
        if resulting_state is not None:
            await self.emit("state", **state_summary(resulting_state, self.fields))
        if self.diagnostics or self.trace_synthetic:
            self.log.info(
                "voice.tool_validation",
                tool=name if name in self.allowed else "unknown",
                turn_id=_identifier("speech-", turn.item),
                accepted=accepted,
                failure=None if accepted else failure,
                elapsed_ms=_milliseconds(started),
            )
        return payload

    def tool_payload(
        self,
        name: str,
        state: State | None,
        failure: str,
        detail: str | None = None,
    ) -> dict[str, object]:
        current = state or self.engine.state
        confirmed = {
            key: fact.value
            for key, fact in current.facts.items()
            if fact.confirmed
            and not (
                self.definition.policy_key == "aangan-lap-v1"
                and key == "income_mode"
                and fact.value == "mixed"
            )
        }
        missing = [
            field.key
            for field in self.definition.structured_fields
            if field.key not in confirmed
        ]
        payload: dict[str, object] = {
            "accepted": state is not None,
            "stage": current.stage,
            "outcome": current.outcome,
            "revision": current.revision,
            "confirmed": confirmed,
            "missing": missing,
            "next_step": next_voice_step(self.definition, current),
        }
        if state is None:
            payload["code"] = failure
            payload["message"] = detail or {
                "invalid_proposal": "The tool arguments did not match its schema.",
                "wrong_question": "This answer was given before the current decision was asked.",
                "no_completed_turn": "Wait for the caller to finish before submitting an answer.",
                "identity_required": "Confirm the caller's identity before looking up offer details.",
                "stale_turn": "This call belongs to a turn that is no longer current.",
                "tool_unavailable": "This tool is unavailable in this session.",
                "tool_timeout": "The backend timed out while running this tool.",
                "tool_failed": "The backend could not complete this operation.",
            }.get(failure, "The backend rejected this operation.")
            return payload
        if current.outcome is not None:
            payload["message"] = payload["next_step"]
        elif name == "search_knowledge":
            payload["knowledge_status"] = current.knowledge_status
            payload["passages"] = [
                {
                    "source": redact(source.source),
                    "number": source.number,
                    "text": redact(source.text),
                }
                for source in current.sources
            ]
            payload["message"] = (
                "Use these passages to answer the caller's question. If there are "
                "none, say you do not have a verified answer. Do not invent one."
            )
        else:
            payload["message"] = (
                "The backend accepted this update. Continue naturally from the "
                "validated stage and ask only for genuinely missing information."
            )
        return payload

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

    def account_usage(self, event: ResponseDone) -> bool:
        if event.id in self.billed_responses:
            return False
        if len(self.billed_responses) >= MAX_RESPONSES:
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


async def run_conversation(
    ws: Browser,
    engine: Session,
    definition: AgentDefinition,
    realtime: Realtime,
    *,
    model: str,
    voice: str,
    connect_ms: int,
    max_inference_tokens: int = DEFAULT_INFERENCE_TOKEN_LIMIT,
    diagnostics: bool = False,
    trace_synthetic: bool = False,
    public_demo: bool = False,
) -> None:
    conversation = Conversation(
        ws,
        engine,
        definition,
        realtime,
        max_inference_tokens=max_inference_tokens,
        diagnostics=diagnostics,
        trace_synthetic=trace_synthetic,
        public_demo=public_demo,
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
