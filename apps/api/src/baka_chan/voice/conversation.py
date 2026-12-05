"""One native speech-to-speech conversation with validated backend tools."""

import asyncio
import hashlib
import json
import re
from collections import deque
from collections.abc import Coroutine
from contextlib import aclosing, suppress
from dataclasses import dataclass, field
from time import monotonic
from typing import Any

import structlog
from pydantic import ValidationError

from baka_chan.agents.schemas import AgentDefinition
from baka_chan.engine.session import (
    Event,
    FieldIssue,
    FieldRejected,
    Rejected,
    Session,
    State,
    Value,
)
from baka_chan.policies.prompt import (
    DEMO_CUSTOMER,
    LAP_FINAL_QUESTIONS,
    next_voice_step,
    opening_instructions,
)
from baka_chan.policies.voice import redact, state_summary, voice_tool_rejection
from baka_chan.voice.protocol import (
    AssistantTranscript,
    AudioFrame,
    CaptureEvent,
    DemoDeadline,
    InferenceLimit,
    InputAudio,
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
    ToolsFinished,
    Transcript,
    TransportClosed,
    TransportDisconnected,
    TransportEnd,
    TransportInterrupt,
    VoiceError,
    VoiceEvent,
    VoiceTransport,
)

MAX_INPUT_FRAME = 6400  # 200 ms of mono PCM16 at 16 kHz
# PCM is nominally 32,000 B/s. Reserve 5% for browser clock drift and
# tolerate coalesced delivery without changing the sustained rate or session budget.
INPUT_BYTES_PER_SECOND = 33_600
# Charge audio by elapsed capture time, not individual delivery gaps. Retain
# bounded short-window and peak protection for untrusted browser input.
INPUT_INITIAL_BURST_BYTES = 64_000
INPUT_RATE_WINDOW_SECONDS = 30
INPUT_BURST_BYTES = 192_000  # six seconds of jitter in the rolling window
MAX_INPUT_QUEUE_BYTES = 256_000  # eight seconds, including in-flight audio
MAX_INPUT_QUEUE_FRAMES = 512
MAX_INPUT_PEAK_BYTES = 320_000  # absolute per-second arrival bucket bound
INPUT_BACKLOG_NOTICE_SECONDS = 1.0
INPUT_BACKLOG_MAX_SECONDS = 8.0
# Coalesce only frames that are already queued. Qwen accepts a PCM append of
# any length, so a 1 second batch cuts write overhead without adding latency.
MAX_INPUT_BATCH_BYTES = 32_000
MAX_INPUT_BATCH_FRAMES = 10
MAX_TURNS = 128
MAX_RESPONSES = MAX_TURNS * 4
SOCKET_TIMEOUT = 5
TOOL_TIMEOUT_SECONDS = 8
MAX_TOOL_ROUNDS = 3
MAX_EMPTY_RETRIES = 2
MAX_PLAYBACK_LEAD_SECONDS = 0.35
MAX_OUTPUT_CHUNK = 9600  # 200 ms of mono PCM16 at 24 kHz
OUTPUT_BYTES_PER_SECOND = 48_000
MAX_QUEUED_AUDIO_CHUNKS = 1024
MAX_QUEUED_AUDIO_BYTES = 24 * OUTPUT_BYTES_PER_SECOND
AUDIO_REPORT_SECONDS = 5
# Bound a stalled provider independently of real-time browser playback.
TERMINAL_WATCHDOG_SECONDS = 12
TERMINAL_GENERATION_MAX_SECONDS = 35
TERMINAL_PLAYBACK_MAX_SECONDS = 45
TERMINAL_PLAYBACK_GRACE_SECONDS = 8
FAREWELL_ACK_GRACE_SECONDS = 3
TERMINAL_WATCHDOG_POLL_SECONDS = 0.25
REPLY_PROGRESS_TIMEOUT_SECONDS = 12
FOLLOW_UP_SILENCE_SECONDS = 6
INACTIVITY_AFTER_FOLLOW_UP_SECONDS = 20
SILENCE_FOLLOW_UP = (
    "The caller paused after your last reply. Offer one short, natural follow-up "
    "that is relevant to the conversation so far. For example, give them room to "
    "think, briefly clarify the open question, or invite a concern. If they asked for "
    "time, give them room without repeating the question or treating the pause as an "
    "answer. Keep the established language. Avoid a connection check or any tool call."
)
DEMO_WARNING_SECONDS = 60
DEMO_FAREWELL_SECONDS = 12
DEMO_FAREWELL = (
    "The free demo time is ending. In the established language, "
    "briefly explain that the free demo session is ending, thank the caller, "
    "and say a warm goodbye. Do not ask a question, use a tool, or promise follow-up."
)
TELEPHONE_FAREWELL = (
    "The call time is almost over. In the established language, briefly and warmly "
    "explain that the call is ending, thank the caller, and say goodbye. Keep it to "
    "two short sentences. Do not ask a question, use a tool, or promise follow-up."
)


def _milliseconds(start: float, end: float | None = None) -> int:
    return max(0, round(((monotonic() if end is None else end) - start) * 1000))


def _identifier(namespace: str, value: str) -> str:
    return namespace + hashlib.sha256(value.encode()).hexdigest()


# A terminal refusal needs explicit evidence. A bare "no"/"नहीं" is read against
# the question currently being asked, never as a loan refusal by itself. Generic
# negatives such as "I don't want a callback" are deliberately not refusal
# evidence; only a refused loan/offer/call or an explicit opt-out counts.
_EXPLICIT_REFUSAL = re.compile(
    r"(?i)(?:"
    r"not\s+interested|no\s+interest|"
    r"(?:don'?t|do\s+not)\s+(?:want|need)\s+(?:the\s+|this\s+|a\s+|any\s+)?"
    r"(?:loan|offer|demo|call)\b|"
    r"stop\s+calling|stop\s+the\s+call|end\s+the\s+call|hang\s+up|"
    r"remove\s+me|opt\s+out|good\s?bye|\bbye\b|"
    r"interest\s+nahi|interest\s+nahin|ruchi\s+nahi|ruchi\s+nahin|"
    r"nahi\s+chahiye|nahin\s+chahiye|call\s+mat|phone\s+mat|band\s+kar|"
    r"अलविदा|इंटरेस्ट\s+नहीं|रुचि\s+नहीं|नहीं\s+चाहिए|फोन\s+मत|"
    r"कॉल\s+मत|बंद\s+कर"
    r")"
)
# Only a bare negative answering the offer or cap question is a valid decline.
# The same word answering an eligibility question is not.
_SHORT_NEGATIVE = re.compile(
    r"(?i)^[\s.!।,]*(?:"
    r"(?:no|nope|nah)(?:[\s,.!।]+(?:thanks|thank\s+you|not\s+really|ji))?|"
    r"not\s+really|"
    r"(?:नहीं|नही|ना|जी\s+नहीं|नहीं\s+जी)(?:[\s,.!।]+(?:धन्यवाद|जी))?"
    r")[\s.!।,]*$"
)
_OFFER_STAGES = {"offer", "confirm_cap"}


def explicit_refusal(text: str | None) -> bool:
    return bool(text and _EXPLICIT_REFUSAL.search(text))


def short_negative(text: str | None) -> bool:
    return bool(text and _SHORT_NEGATIVE.match(text))


# Language changes are only made on an explicit request, never because the
# caller used a word from another language.
_ENGLISH_REQUEST = re.compile(
    r"(?i)(?:"
    r"\b(?:speak|talk|reply|answer|respond|continue|switch)\s+(?:to\s+me\s+)?"
    r"(?:in\s+|to\s+)english\b|"
    r"\benglish\s+(?:please|mein|me)\b|"
    r"अंग्रेज़ी\s*(?:में|मे)|अंग्रेजी\s*(?:में|मे)|इंग्लिश\s*(?:में|मे)"
    r")"
)
_HINDI_REQUEST = re.compile(
    r"(?i)(?:"
    r"\b(?:speak|talk|reply|answer|respond|continue|switch)\s+(?:to\s+me\s+)?"
    r"(?:in\s+|to\s+)(?:hindi|hinglish)\b|"
    r"\b(?:hindi|hinglish)\s+(?:please|mein|me)\b|"
    r"हिंदी\s*(?:में|मे)|हिन्दी\s*(?:में|मे)"
    r")"
)


def requested_language(text: str | None) -> str | None:
    """Return an explicitly requested language, never a guessed one."""
    if not text:
        return None
    if _HINDI_REQUEST.search(text):
        return "hi"
    if _ENGLISH_REQUEST.search(text):
        return "en"
    return None


def unexpected_transcript_language(text: str, language: str | None) -> bool:
    """Flag unexpected language evidence; never guess replacement words."""
    detected = (language or "").strip().lower().replace("_", "-").split("-")[0]
    expected = {
        "",
        "auto",
        "und",
        "unknown",
        "mul",
        "mixed",
        "hi",
        "en",
        "hin",
        "eng",
        "hindi",
        "english",
        "hinglish",
    }
    # CJK, kana and Hangul are unexpected in this Hindi/English transcript.
    # Latin-script errors without language metadata cannot be identified reliably.
    return detected not in expected or bool(re.search(r"[぀-ヿ㐀-鿿가-힯𠀀-𯨟]", text))


@dataclass
class AudioRate:
    started_at: float
    allowance: float = INPUT_INITIAL_BURST_BYTES
    total_bytes: int = 0
    window_bytes: int = 0
    buckets: deque[tuple[int, int]] = field(default_factory=deque)

    def consume(self, size: int, now: float) -> bool:
        # WebSocket delivery can be bunched by either network hop. A small
        # token bucket discards credit during stalls, then rejects the catch-up
        # burst even when the actual captured duration is completely normal.
        # Bound the whole session, a rolling window, and a peak bucket instead.
        # One-second aggregation keeps this O(1) amortized with bounded memory.
        elapsed = max(0.0, now - self.started_at)
        second = int(elapsed)
        while self.buckets and self.buckets[0][0] <= second - INPUT_RATE_WINDOW_SECONDS:
            _, expired = self.buckets.popleft()
            self.window_bytes -= expired
        if self.buckets and self.buckets[-1][0] == second:
            _, previous = self.buckets.pop()
        else:
            previous = 0
        peak = previous + size
        self.buckets.append((second, peak))
        self.total_bytes += size
        self.window_bytes += size
        self.allowance = min(
            INPUT_INITIAL_BURST_BYTES
            + elapsed * INPUT_BYTES_PER_SECOND
            - self.total_bytes,
            INPUT_RATE_WINDOW_SECONDS * INPUT_BYTES_PER_SECOND
            + INPUT_BURST_BYTES
            - self.window_bytes,
            MAX_INPUT_PEAK_BYTES - peak,
        )
        return self.allowance >= 0


@dataclass
class Turn:
    item: str
    stage: str
    number: int
    transcript_seen: bool = False
    first_audio_sent: bool = False
    stopped_at: float | None = None
    committed: bool = False
    response_started: bool = False
    vad_recovery_requested: bool = False
    tool_rounds: int = 0
    terminal_attempts: int = 0
    recovered_empty_reply: bool = False
    tool_repair_attempted: bool = False
    callback_failed: bool = False
    transcript: str | None = None
    repairable_tools: set[str] = field(default_factory=set)


@dataclass
class ToolRun:
    response: str
    call_id: str
    name: str
    arguments: str
    turn: Turn | None
    result: dict[str, object] | None = None
    result_sent: asyncio.Event = field(default_factory=asyncio.Event)


@dataclass
class ManualResponse:
    tool_choice: str
    origin: str
    requested_at: float = field(default_factory=monotonic)


@dataclass
class Response:
    id: str
    turn: Turn | None
    created_at: float
    provider_started_at: float | None = None
    requested_at: float | None = None
    origin: str = "server_vad"
    last_chunk_at: float | None = None
    provider_chunks: int = 0
    provider_audio_bytes: int = 0
    largest_chunk_gap: float = 0.0
    chunk_gap_total: float = 0.0
    allow_tools: bool = True
    audio_started: bool = False
    playback_started: bool = False
    audio_sent: bool = False
    audio_finished: bool = False
    done: bool = False
    success: bool = False
    tools: list[ToolRun] = field(default_factory=list)
    tools_finished: bool = False
    followed_up: bool = False
    stale: bool = False
    finalized: bool = False
    terminal: bool = False
    held_audio: list[AudioFrame] = field(default_factory=list)
    held_transcripts: list[str] = field(default_factory=list)
    held_audio_bytes: int = 0


class Conversation:
    """Forward native audio immediately and keep policy actions in the backend."""

    def __init__(
        self,
        transport: VoiceTransport,
        engine: Session,
        definition: AgentDefinition,
        realtime: Realtime,
        *,
        max_inference_tokens: int,
        diagnostics: bool = False,
        trace_synthetic: bool = False,
        public_demo: bool = False,
        capture: CaptureEvent | None = None,
    ):
        self.transport = transport
        self.capture = capture
        self.capture_receipt: tuple[int, str] | None = None
        self.engine = engine
        self.inbound = engine.channel == "phone"
        self.is_lap = definition.policy_key == "aangan-lap-v1"
        self.starts_in_hinglish = self.is_lap and definition.language == "hi-Latn"
        # Explicit caller request only; cleared only by another explicit request.
        self.language_preference: str | None = None
        # The ready-stage explanation is injected once and then tracked by
        # actual playback so it is neither repeated nor skipped silently.
        self.final_explanation_attempts = 0
        self.final_explanation_response: str | None = None
        self.final_explanation_delivered = False
        self.playback_receipt_response: str | None = None
        self.definition = definition
        self.realtime = realtime
        self.customer_name = engine.customer_name or DEMO_CUSTOMER
        self.events: asyncio.Queue[VoiceEvent] = asyncio.Queue(maxsize=32)
        self.audio_input: asyncio.Queue[tuple[bytes, float]] = asyncio.Queue(
            maxsize=MAX_INPUT_QUEUE_FRAMES
        )
        self.queued_input_bytes = 0
        self.held_input: tuple[bytes, float] | None = None
        self.input_backlog_reported = False
        self.audio_output: asyncio.Queue[tuple[Response, AudioFrame | None]] = (
            asyncio.Queue(maxsize=MAX_QUEUED_AUDIO_CHUNKS)
        )
        self.queued_audio_bytes = 0
        self.playback_reset = asyncio.Event()
        self.write_lock = asyncio.Lock()
        self.tool_lock = asyncio.Lock()
        self.tasks: set[asyncio.Task[None]] = set()
        self.turns: dict[str, Turn] = {}
        self.current_turn: Turn | None = None
        self.speech_active = False
        self.responses: dict[str, Response] = {}
        self.active_responses: set[str] = set()
        self.seen_calls: set[str] = set()
        self.billed_responses: set[str] = set()
        self.expected_manual: deque[ManualResponse] = deque()
        self.deferred_reply: tuple[Response, str, str | None, str] | None = None
        self.stalled_generation: int | None = None
        self.empty_retries = 0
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
        self.terminal_source_id: str | None = None
        self.terminal_receipt: int | None = None
        self.terminal_started_at: float | None = None
        self.terminal_generation_progress_at: float | None = None
        self.terminal_playback_progress_at: float | None = None
        self.terminal_receipt_at: float | None = None
        self.terminal_failure_notified = False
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
        self.spawn(self.read_transport())
        self.spawn(self.forward_microphone())
        self.spawn(self.read_provider())
        self.spawn(self.send_audio())
        if self.public_demo or self.inbound:
            self.spawn(self.demo_deadlines())
        if self.diagnostics:
            self.spawn(self.report_loop_lag())
        try:
            self.expected_manual.append(ManualResponse("none", "opening"))
            self.expect_reply_progress()
            try:
                opening_started = monotonic()
                await self.realtime.create_response(
                    instructions=opening_instructions(
                        self.definition,
                        customer_name=self.customer_name,
                        inbound=self.inbound,
                    ),
                    tool_choice="none",
                )
                if self.diagnostics:
                    self.log.info(
                        "voice.opening_requested",
                        elapsed_ms=_milliseconds(opening_started),
                    )
            except Exception:
                self.expected_manual.clear()
                raise
            while not self.terminating:
                event = await self.events.get()
                if isinstance(event, VoiceError):
                    if self.engine.end_reason in {
                        "policy",
                        "inactivity",
                    } and event.code in {
                        "provider_disconnected",
                        "provider_response_failed",
                    }:
                        if any(
                            response.terminal
                            and response.done
                            and response.audio_started
                            and not response.stale
                            for response in self.responses.values()
                        ):
                            continue
                        await self.finish_without_farewell()
                        continue
                    raise event
                if isinstance(event, ReplyDeadline):
                    await self.handle_reply_deadline(event)
                    continue
                if isinstance(event, PlaybackDrained):
                    if self.capture_receipt and event.id == self.capture_receipt[0]:
                        self.observe(
                            "capture_delivery",
                            id=self.capture_receipt[1],
                            status="delivered",
                        )
                        self.capture_receipt = None
                    if event.id == self.terminal_receipt:
                        self.log.info(
                            "voice.terminal_playback_drained", playback_id=event.id
                        )
                        self.terminating = True
                        break
                    if event.id == self.playback_receipt:
                        if (
                            self.playback_receipt_response
                            == self.final_explanation_response
                        ):
                            # Only an acknowledged playback counts as heard.
                            self.final_explanation_delivered = True
                        if self.silence_timer is None:
                            self.silence_timer = self.spawn(
                                self.wait_for_silence(event.id)
                            )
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
                            if self.inbound and self.engine.end_reason is None:
                                self.engine.close("timeout")
                            self.clear_silence()
                            self.clear_reply_wait()
                            await self.emit(
                                "notice",
                                code="demo_ending",
                                message="The demo is ending.",
                            )
                            await self.maybe_start_farewell()
                    continue
                if isinstance(event, TransportDisconnected):
                    self.engine.close("disconnect")
                    self.terminating = True
                    break
                if isinstance(event, TransportEnd):
                    self.engine.close("cancelled")
                    self.terminating = True
                    break
                if isinstance(event, InferenceLimit):
                    self.engine.close("limit")
                    response = self.responses.get(event.response)
                    if (
                        response
                        and response.audio_started
                        and not response.done
                        and not response.stale
                    ):
                        self.enqueue_output(response, None)
                    await self.emit(
                        "notice",
                        code="voice_budget_reached",
                        message="This call has reached its usage limit. Ending after playback.",
                    )
                    await self.emit(
                        "metrics",
                        phase="usage_limit",
                        inference_tokens=self.inference_tokens,
                    )
                    self.spawn(self.finish_after_playback())
                    continue
                if isinstance(event, PlaybackDone):
                    self.terminating = True
                    break
                if isinstance(event, (SpeechStarted, TransportInterrupt)):
                    # Late provider VAD must not cancel a validated closing. An
                    # explicit browser interruption/end still works immediately.
                    if isinstance(event, SpeechStarted) and self.engine.end_reason in {
                        "policy",
                        "inactivity",
                    }:
                        continue
                    await self.interrupt(event)
                    if self.engine.end_reason in {"policy", "inactivity"}:
                        self.terminating = True
                    continue
                if isinstance(event, SpeechStopped):
                    if self.engine.end_reason not in {"policy", "inactivity"}:
                        await self.speech_stopped(event)
                    continue
                if isinstance(event, Transcript):
                    await self.customer_transcript(event)
                    continue
                if isinstance(event, ResponseStarted):
                    await self.response_started(event)
                    continue
                if isinstance(event, AudioFrame):
                    await self.queue_audio(event)
                    continue
                if isinstance(event, AssistantTranscript):
                    await self.assistant_transcript(event)
                    continue
                if isinstance(event, ToolCall):
                    await self.tool_call(event)
                    continue
                if isinstance(event, ResponseDone):
                    await self.response_done(event)
                    continue
                if isinstance(event, ToolsFinished):
                    if self.diagnostics:
                        self.log.info(
                            "voice.tools_finished",
                            response_id=_identifier("response-", event.response),
                        )
                    await self.finish_after_tools(self.responses[event.response])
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
        except TransportClosed:
            await self.events.put(TransportDisconnected())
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
        while not self.audio_input.empty():
            self.audio_input.get_nowait()
            self.audio_input.task_done()
        self.queued_input_bytes = 0
        self.held_input = None
        while not self.audio_output.empty():
            self.audio_output.get_nowait()
            self.audio_output.task_done()
        self.queued_audio_bytes = 0

    def observe(self, kind: str, **data: object) -> None:
        if self.capture is not None:
            self.capture(kind, data)

    async def emit(self, kind: str, **data: object) -> None:
        async with self.write_lock, asyncio.timeout(SOCKET_TIMEOUT):
            await self.transport.notify(kind, **data)
        if kind not in {"ready", "ended"}:
            self.observe(kind, **data)

    async def emit_ended(self) -> None:
        reason = (
            "usage_limit"
            if self.delivery_limited
            else "failure"
            if self.audio_failed
            else self.engine.end_reason or "disconnect"
        )
        with suppress(TransportClosed, OSError, TimeoutError):
            await self.emit("ended", reason=reason, outcome=self.engine.state.outcome)

    async def read_transport(self) -> None:
        rate = getattr(self.transport, "input_rate", None) or AudioRate(monotonic())
        while True:
            event = await self.transport.receive()
            if isinstance(event, InputAudio):
                pcm = event.pcm
                if self.diagnostics:
                    self.input_frames += 1
                    self.input_bytes += len(pcm)
                if self.output_blocked:
                    return
                if (
                    self.demo_ending
                    or self.delivery_limited
                    or self.engine.end_reason in {"policy", "inactivity"}
                ):
                    # Stop creating VAD turns during a validated closing, but
                    # continue reading hangup, auth and playback receipts.
                    continue
                if not 0 < len(pcm) <= MAX_INPUT_FRAME or len(pcm) % 2:
                    raise VoiceError(
                        "invalid_audio", "Microphone frames must be bounded PCM16."
                    )
                received_at = monotonic()
                if not rate.consume(len(pcm), received_at):
                    self.log.warning(
                        "voice.input_rate_exceeded",
                        frame_bytes=len(pcm),
                        allowance_bytes=round(rate.allowance),
                        rate_bytes_per_second=INPUT_BYTES_PER_SECOND,
                        window_bytes=rate.window_bytes,
                        total_bytes=rate.total_bytes,
                    )
                    raise VoiceError(
                        "audio_rate_limit",
                        "Microphone audio exceeded the streaming rate.",
                    )
                if (
                    self.audio_input.full()
                    or self.queued_input_bytes + len(pcm) > MAX_INPUT_QUEUE_BYTES
                ):
                    self.log.warning(
                        "voice.input_backpressure",
                        queued_bytes=self.queued_input_bytes,
                        queued_frames=self.audio_input.qsize(),
                    )
                    raise VoiceError(
                        "input_backpressure",
                        "The voice service could not keep up with the microphone stream.",
                    )
                self.queued_input_bytes += len(pcm)
                self.audio_input.put_nowait((pcm, received_at))
                # The receiver must never await an upstream audio write. Yield
                # fairly even when the transport has buffered frames.
                await asyncio.sleep(0)
                continue
            if isinstance(event, PlaybackDrained) and event.id not in (
                self.playback_receipt,
                self.terminal_receipt,
                self.capture_receipt[0] if self.capture_receipt else None,
            ):
                continue
            await self.events.put(event)
            if isinstance(event, (TransportDisconnected, TransportEnd)):
                return

    async def forward_microphone(self) -> None:
        """One ordered upstream writer keeps channel controls responsive."""
        while True:
            if self.held_input is not None:
                pcm, received_at = self.held_input
                self.held_input = None
            else:
                pcm, received_at = await self.audio_input.get()
            frames = 1
            batch = [pcm]
            size = len(pcm)
            newest_at = received_at
            # Telephone bursts are coalesced because Exotel frames are small and
            # a provider write can be temporarily slow. The browser keeps its
            # existing one-frame-per-write streaming. Only frames already
            # waiting are drained, so normal conversation adds no latency.
            if self.inbound:
                while frames < MAX_INPUT_BATCH_FRAMES:
                    if size >= MAX_INPUT_BATCH_BYTES:
                        break
                    try:
                        next_pcm, next_at = self.audio_input.get_nowait()
                    except asyncio.QueueEmpty:
                        break
                    if size + len(next_pcm) > MAX_INPUT_BATCH_BYTES:
                        # Keep this frame for the next write rather than
                        # exceeding the limit or dropping audio.
                        self.held_input = (next_pcm, next_at)
                        break
                    batch.append(next_pcm)
                    frames += 1
                    size += len(next_pcm)
                    newest_at = next_at
                if frames > 1:
                    pcm = b"".join(batch)
            try:
                if (
                    self.terminating
                    or self.output_blocked
                    or self.demo_ending
                    or self.delivery_limited
                    or self.engine.end_reason in {"policy", "inactivity"}
                ):
                    continue
                delay = monotonic() - received_at
                current_delay = monotonic() - newest_at
                if delay > INPUT_BACKLOG_MAX_SECONDS:
                    self.log.warning(
                        "voice.input_backpressure",
                        queue_delay_ms=round(delay * 1000),
                        newest_frame_delay_ms=round(current_delay * 1000),
                        queued_bytes=self.queued_input_bytes,
                        batch_frames=frames,
                        batch_bytes=size,
                    )
                    raise VoiceError(
                        "input_backpressure",
                        "The voice service could not keep up with the microphone stream.",
                    )
                if delay >= INPUT_BACKLOG_NOTICE_SECONDS:
                    if not self.input_backlog_reported:
                        self.input_backlog_reported = True
                        self.log.warning(
                            "voice.input_backlog",
                            queue_delay_ms=round(delay * 1000),
                            newest_frame_delay_ms=round(current_delay * 1000),
                            queued_bytes=self.queued_input_bytes,
                            batch_frames=frames,
                            batch_bytes=size,
                        )
                elif self.input_backlog_reported:
                    self.input_backlog_reported = False
                    self.log.info("voice.input_backlog_recovered")
                started = monotonic()
                await self.realtime.audio(pcm)
                write_ms = _milliseconds(started)
                if write_ms >= 250:
                    self.log.warning(
                        "voice.provider_audio_write_slow",
                        elapsed_ms=write_ms,
                        batch_frames=frames,
                        batch_bytes=size,
                        queue_delay_ms=round(delay * 1000),
                    )
                if self.diagnostics:
                    self.forwarded_frames += frames
                    self.forwarded_bytes += size
                    self.report_audio()
            finally:
                self.queued_input_bytes -= size
                for _ in range(frames):
                    self.audio_input.task_done()
            await asyncio.sleep(0)

    async def read_provider(self) -> None:
        async with aclosing(self.realtime.events()) as events:
            async for event in events:
                if isinstance(event, ResponseDone) and self.account_usage(event):
                    self.delivery_limited = True
                    await self.events.put(InferenceLimit(event.id))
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

    def expect_reply_progress(self) -> None:
        self.clear_reply_wait()
        if not self.demo_ending and self.engine.end_reason is None:
            self.reply_timer = self.spawn(self.expire_reply(self.reply_generation))

    async def handle_reply_deadline(self, event: ReplyDeadline) -> None:
        if event.generation != self.reply_generation:
            return
        turn = self.current_turn
        active = [
            self.responses[key]
            for key in self.active_responses
            if key in self.responses
        ]
        self.log.warning(
            "voice.reply_progress_timeout",
            turn_id=self.turn_id(turn),
            active_responses=len(self.active_responses),
            active_with_audio=sum(1 for item in active if item.audio_started),
            oldest_active_ms=(
                round((monotonic() - min(item.created_at for item in active)) * 1000)
                if active
                else None
            ),
            awaiting_ack=bool(self.expected_manual),
            continuation_deferred=self.deferred_reply is not None,
            grace_exhausted=self.stalled_generation == event.generation,
        )
        if self.stalled_generation != event.generation:
            self.stalled_generation = event.generation
            await self.emit(
                "notice",
                code="reply_delayed",
                message="Taking a little longer than usual…",
            )
            self.reply_timer = self.spawn(
                self.expire_reply(
                    event.generation, delay=min(3, REPLY_PROGRESS_TIMEOUT_SECONDS)
                )
            )
            return
        if (
            turn is not None
            and turn.committed
            and not turn.response_started
            and not turn.recovered_empty_reply
            and not self.speech_active
            and not self.active_responses
            and not self.expected_manual
        ):
            # VAD committed the caller turn without starting a reply. Reuse
            # the same conversation and committed input for one request.
            turn.recovered_empty_reply = True
            turn.vad_recovery_requested = True
            self.expected_manual.append(ManualResponse("auto", "vad_recovery"))
            self.expect_reply_progress()
            await self.realtime.create_response()
            return
        raise VoiceError(
            "provider_timeout", "The voice provider did not complete its reply in time."
        )

    async def report_loop_lag(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            peak = 0.0
            for _ in range(10):
                scheduled = loop.time() + 0.5
                await asyncio.sleep(0.5)
                peak = max(peak, loop.time() - scheduled)
            await self.log.ainfo("voice.event_loop_lag", max_ms=round(1000 * peak))

    async def expire_reply(
        self, generation: int, *, delay: float | None = None
    ) -> None:
        await asyncio.sleep(REPLY_PROGRESS_TIMEOUT_SECONDS if delay is None else delay)
        await self.events.put(ReplyDeadline(generation))

    def clear_silence(self) -> None:
        self.playback_receipt = None
        if self.silence_timer is not None:
            self.silence_timer.cancel()
            self.silence_timer = None

    async def wait_for_silence(self, playback_id: int) -> None:
        delay = (
            INACTIVITY_AFTER_FOLLOW_UP_SECONDS
            if self.silence_followed_up
            else FOLLOW_UP_SILENCE_SECONDS
        )
        await asyncio.sleep(delay)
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
        if self.silence_followed_up:
            self.engine.close("inactivity")
            self.start_terminal_watchdog()
            self.expected_manual.append(ManualResponse("none", "terminal_continuation"))
            await self.realtime.create_response(
                instructions=self.state_continuation(
                    "The caller did not respond after a check-in. Say one short "
                    "goodbye without asking a question or implying a loan decision."
                ),
                tool_choice="none",
            )
            return
        self.silence_followed_up = True
        self.expected_manual.append(ManualResponse("none", "silence_follow_up"))
        self.expect_reply_progress()
        guidance = SILENCE_FOLLOW_UP
        if self.definition.policy_key == "aangan-lap-v1" and not self.inbound:
            guidance += (
                " Stay in your role as the outbound loan advisor. If an answer is "
                "pending and the caller did not ask to wait, clarify only that question "
                "if needed. Do not repeat the loan amount, "
                "the pitch, or ask for interest again. Do not infer an answer."
            )
        await self.realtime.create_response(
            instructions=self.state_continuation(guidance), tool_choice="none"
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
        self.expected_manual.append(ManualResponse("none", "farewell"))
        farewell = TELEPHONE_FAREWELL if self.inbound else DEMO_FAREWELL
        language = self.language_guidance()
        await self.realtime.create_response(
            instructions=f"{farewell} {language}".strip() if language else farewell,
            tool_choice="none",
        )

    def turn_id(self, turn: Turn | None) -> str | None:
        return _identifier("speech-", turn.item) if turn else None

    async def interrupt(self, event: SpeechStarted | TransportInterrupt) -> None:
        if self.demo_ending and isinstance(event, SpeechStarted):
            return
        if isinstance(event, SpeechStarted):
            if event.item in self.turns:
                return
            if self.engine.end_reason not in {"policy", "inactivity"}:
                if len(self.turns) >= MAX_TURNS:
                    self.engine.close("limit")
                    self.terminating = True
                    return
                turn = Turn(event.item, self.engine.state.stage, len(self.turns) + 1)
                self.turns[event.item] = turn
                self.current_turn = turn
                if self.capture is not None:
                    self.observe("capture_turn", id=_identifier("speech-", event.item))
            self.clear_silence()
            self.deferred_reply = None
            self.clear_reply_wait()
            self.silence_followed_up = False
            self.speech_active = True
            self.expected_manual.clear()
        else:
            self.clear_silence()
            self.clear_reply_wait()
            if self.expected_manual:
                if not self.demo_ending:
                    self.expected_manual[0].tool_choice = "stale"

        if self.capture_receipt:
            self.observe(
                "capture_delivery", id=self.capture_receipt[1], status="interrupted"
            )
            self.capture_receipt = None
        self.terminal_receipt = None
        retired = []
        for response in self.responses.values():
            if response.stale or (response.finalized and response.audio_finished):
                continue
            response.stale = True
            self.observe(
                "capture_delivery",
                id=_identifier("response-", response.id),
                status="interrupted",
            )
            if response.playback_started and not response.audio_finished:
                retired.append(response)
            response.audio_finished = True
            response.held_audio.clear()
            response.held_transcripts.clear()
            response.held_audio_bytes = 0
        while not self.audio_output.empty():
            self.audio_output.get_nowait()
            self.audio_output.task_done()
        self.queued_audio_bytes = 0
        self.playback_end = monotonic()
        self.playback_reset.set()
        self.playback_reset = asyncio.Event()
        speech_started = isinstance(event, SpeechStarted)
        async with self.write_lock, asyncio.timeout(SOCKET_TIMEOUT):
            await self.transport.cancel_playback(speech_started=speech_started)
        self.observe("speech_started" if speech_started else "interrupted")
        for response in retired:
            turn_id = self.turn_id(response.turn)
            async with self.write_lock, asyncio.timeout(SOCKET_TIMEOUT):
                await self.transport.playback_finished(turn_id, None)
            self.observe("output_finished", turn_id=turn_id)
        if self.diagnostics:
            self.log.info(
                "voice.interruption",
                source="speech" if isinstance(event, SpeechStarted) else "browser",
                response_count=len(self.active_responses),
            )

    async def speech_stopped(self, event: SpeechStopped) -> None:
        if event.item not in self.turns and not self.demo_ending:
            if self.speech_active:
                return
            self.log.info(
                "voice.speech_start_recovered",
                turn_id=_identifier("speech-", event.item),
            )
            await self.interrupt(SpeechStarted(event.item))
        turn = self.current_turn
        if turn is None or event.item != turn.item:
            return
        turn.committed |= event.committed
        if turn.stopped_at is not None:
            return
        turn.stopped_at = (
            event.received_at if event.received_at is not None else monotonic()
        )
        self.speech_active = False
        self.expect_reply_progress()
        await self.emit("speech_stopped")

    async def customer_transcript(self, event: Transcript) -> None:
        if not event.final:
            return
        turn = self.turns.get(event.item)
        if turn is not None and turn.transcript_seen:
            return
        unexpected = self.definition.language in {
            "hi-Latn",
            "hi",
            "en",
        } and unexpected_transcript_language(event.text, event.language)
        status = (
            "failed"
            if event.failed or not event.text
            else "unreliable"
            if unexpected
            else "completed"
        )
        if self.capture is not None:
            self.observe(
                "capture_transcript",
                speaker="user",
                id=_identifier("speech-", event.item),
                turn_id=_identifier("speech-", event.item),
                text="" if event.failed else event.text,
                transcription_status=status,
                provider_language=event.language,
            )
        if status != "completed":
            self.log.info(
                "voice.transcription_uncertain",
                status=status,
                turn_id=self.turn_id(turn),
            )
            return
        if turn is not None:
            turn.transcript_seen = True
            turn.transcript = event.text
        # A transcript whose item does not match a VAD turn is not evidence for
        # any turn. It still reaches the model as conversation context, but it
        # can never authorize or block a terminal action.
        self.language_preference = (
            requested_language(event.text) or self.language_preference
        )
        self.engine.context.remember("customer", event.text[:1024])
        await self.emit(
            "transcript",
            role="customer",
            text=redact(event.text),
            final=True,
            turn_id=self.turn_id(turn),
        )

    async def response_started(self, event: ResponseStarted) -> None:
        if event.id in self.responses or self.terminating or self.finishing:
            return
        if len(self.responses) >= MAX_RESPONSES:
            self.engine.close("limit")
            self.terminating = True
            return
        self.clear_silence()
        manual = self.expected_manual.popleft() if self.expected_manual else None
        if manual and manual.origin == "farewell":
            self.farewell_id = event.id
        turn = self.current_turn
        response = Response(
            event.id,
            turn,
            monotonic(),
            provider_started_at=event.received_at,
            requested_at=manual.requested_at if manual else None,
            origin=manual.origin if manual else "server_vad",
            allow_tools=not manual or manual.tool_choice == "auto",
            stale=self.speech_active
            or (manual is not None and manual.tool_choice == "stale")
            # A late automatic reply can race the one missing-response retry.
            # Only the first response may consume the outstanding request.
            or (manual is None and turn is not None and turn.vad_recovery_requested),
            terminal=manual is not None and manual.origin == "terminal_continuation",
        )
        self.responses[event.id] = response
        if response.origin == "final_questions":
            self.final_explanation_response = event.id
        if response.origin == "terminal_continuation" and not response.stale:
            self.terminal_generation_progress_at = monotonic()
        self.active_responses.add(event.id)
        if not response.stale:
            if response.turn is not None:
                response.turn.response_started = True
            self.expect_reply_progress()
        if self.capture is not None:
            self.observe(
                "capture_response",
                id=_identifier("response-", event.id),
                turn_id=self.turn_id(response.turn),
            )
        if self.diagnostics:
            self.log.info(
                "voice.response_started",
                response_id=_identifier("response-", event.id),
                origin=response.origin,
                turn_id=self.turn_id(response.turn),
            )

    async def ensure_response(self, response_id: str) -> Response | None:
        """Recover a response whose start event was absent or arrived late."""
        response = self.responses.get(response_id)
        if response is not None:
            return response
        await self.response_started(ResponseStarted(response_id))
        return self.responses.get(response_id)

    def enqueue_output(self, response: Response, frame: AudioFrame | None) -> None:
        size = len(frame.pcm) if frame is not None else 0
        if (
            self.audio_output.full()
            or self.queued_audio_bytes + size > MAX_QUEUED_AUDIO_BYTES
        ):
            raise VoiceError(
                "playback_backpressure", "Voice playback could not keep up."
            )
        self.audio_output.put_nowait((response, frame))
        self.queued_audio_bytes += size

    def hold_output(self, response: Response, frame: AudioFrame) -> None:
        if (
            len(response.held_audio) >= MAX_QUEUED_AUDIO_CHUNKS - 1
            or response.held_audio_bytes + len(frame.pcm) > MAX_QUEUED_AUDIO_BYTES
        ):
            raise VoiceError(
                "playback_backpressure", "Voice playback could not keep up."
            )
        response.held_audio.append(frame)
        response.held_audio_bytes += len(frame.pcm)

    def enqueue_pcm(
        self, response: Response, pcm: bytes, received_at: float | None = None
    ) -> None:
        for offset in range(0, len(pcm), MAX_OUTPUT_CHUNK):
            self.enqueue_output(
                response,
                AudioFrame(
                    response.id, pcm[offset : offset + MAX_OUTPUT_CHUNK], received_at
                ),
            )

    def has_pending_tools(self, response: Response) -> bool:
        return any(
            other is not response
            and other.turn is response.turn
            and not other.stale
            and other.allow_tools
            and other.tools
            and not other.tools_finished
            for other in self.responses.values()
        )

    async def queue_audio(self, event: AudioFrame) -> None:
        response = await self.ensure_response(event.id)
        if (
            response is None
            or response.stale
            or response.done
            or self.output_blocked
            or (
                self.engine.end_reason in {"policy", "inactivity"}
                and not response.terminal
            )
            or (self.farewell_id is not None and event.id != self.farewell_id)
        ):
            return
        if self.diagnostics and event.received_at is not None:
            response.provider_chunks += 1
            response.provider_audio_bytes += len(event.pcm)
            if response.last_chunk_at is not None:
                gap = max(0.0, event.received_at - response.last_chunk_at)
                response.chunk_gap_total += gap
                response.largest_chunk_gap = max(response.largest_chunk_gap, gap)
            response.last_chunk_at = event.received_at
        response.audio_started = True
        if response.terminal or response.origin == "terminal_continuation":
            self.terminal_generation_progress_at = monotonic()
        self.empty_retries = 0
        self.expect_reply_progress()
        if self.is_lap and response.allow_tools:
            # Qwen can generate audio before its tool proposal. Keep this
            # response private until its full output identifies any tools.
            self.hold_output(response, event)
            return
        self.enqueue_pcm(response, event.pcm, event.received_at)

    async def send_audio(self) -> None:
        while True:
            response, frame = await self.audio_output.get()
            if frame is not None:
                self.queued_audio_bytes -= len(frame.pcm)
            try:
                if response.stale or self.output_blocked:
                    continue
                if frame is None:
                    await self.finish_audio(response)
                else:
                    await self.send_audio_chunk(response, frame)
            finally:
                self.audio_output.task_done()

    async def send_audio_chunk(self, response: Response, frame: AudioFrame) -> None:
        delay = self.playback_end - MAX_PLAYBACK_LEAD_SECONDS - monotonic()
        if delay > 0:
            try:
                await asyncio.wait_for(self.playback_reset.wait(), delay)
            except TimeoutError:
                pass
        wait_for_capacity = getattr(self.transport, "wait_for_playback_capacity", None)
        if (
            wait_for_capacity is not None
            and not response.stale
            and not self.output_blocked
        ):
            await wait_for_capacity(len(frame.pcm))
        first_audio = not response.audio_sent
        async with self.write_lock, asyncio.timeout(SOCKET_TIMEOUT):
            if response.stale or self.output_blocked:
                return
            if first_audio:
                response.playback_started = True
                await self.transport.playback_started(self.turn_id(response.turn))
                if response.stale or self.output_blocked:
                    return
                response.audio_sent = True
            await self.transport.send_audio(frame.pcm)
            sent_at = monotonic()
            if self.terminal_started_at is not None and not response.stale:
                self.terminal_playback_progress_at = sent_at
            if not response.stale:
                self.playback_end = max(self.playback_end, sent_at) + (
                    len(frame.pcm) / OUTPUT_BYTES_PER_SECOND
                )
        if self.diagnostics:
            self.output_frames += 1
            self.output_bytes += len(frame.pcm)
            self.report_audio()
        if not first_audio or response.stale or self.output_blocked:
            return
        ingress = frame.received_at if frame.received_at is not None else sent_at
        turn = response.turn
        stopped_at = turn.stopped_at if turn and not turn.first_audio_sent else None
        if turn is not None:
            turn.first_audio_sent = True
        origin_at = response.requested_at or response.provider_started_at
        if origin_at is None:
            origin_at = response.created_at
        metrics = {
            "native_audio_ready_ms": _milliseconds(origin_at, ingress),
            "first_audio_ms": _milliseconds(
                stopped_at if stopped_at is not None else origin_at, sent_at
            ),
            "audio_ingress_to_send_ms": _milliseconds(ingress, sent_at),
        }
        if stopped_at is not None:
            metrics["speech_stop_to_provider_audio_ms"] = _milliseconds(
                stopped_at, ingress
            )
        if response.provider_started_at is not None and frame.received_at is not None:
            metrics["provider_generation_ms"] = _milliseconds(
                response.provider_started_at, ingress
            )
        if response.requested_at is not None:
            metrics["request_to_provider_audio_ms"] = _milliseconds(
                response.requested_at, ingress
            )
        if self.diagnostics:
            self.log.info(
                "voice.first_audio",
                response_id=_identifier("response-", response.id),
                turn_id=self.turn_id(response.turn),
                origin=response.origin,
                first_audio_for_turn=stopped_at is not None,
                **metrics,
            )
        await self.emit("metrics", phase="first_audio", **metrics)
        self.observe(
            "capture_latency",
            id=_identifier("response-", response.id),
            has_turn=stopped_at is not None,
            turn_number=turn.number if turn else None,
            has_ingress=frame.received_at is not None,
            **metrics,
        )

    async def assistant_transcript(self, event: AssistantTranscript) -> None:
        response = await self.ensure_response(event.id)
        self.observe(
            "capture_transcript",
            speaker="assistant",
            id=_identifier("response-", event.id),
            turn_id=self.turn_id(response.turn if response else None),
            text=event.text,
            item_id=_identifier("item-", event.item) if event.item else None,
            content_index=event.content_index,
        )
        if response is None or response.stale or self.speech_active:
            return
        text = event.text.strip()
        if not text:
            return
        if self.is_lap and response.allow_tools:
            if not response.done:
                if len(response.held_transcripts) < 8:
                    response.held_transcripts.append(text)
                return
            if response.tools or not response.audio_started:
                return
        await self.publish_assistant_transcript(response, text)

    async def publish_assistant_transcript(self, response: Response, text: str) -> None:
        self.engine.context.remember("assistant", text[:1024])
        await self.emit(
            "transcript",
            role="assistant",
            text=redact(text),
            final=True,
            turn_id=self.turn_id(response.turn),
        )

    async def tool_call(self, event: ToolCall) -> None:
        if self.terminating or event.id in self.seen_calls:
            return
        if len(self.seen_calls) >= MAX_TURNS * 4:
            return
        response: Response | None
        if event.response:
            response = self.responses.get(event.response)
            if response is None:
                response = await self.ensure_response(event.response)
        else:
            # An id-less call can only be bound when one response is in
            # flight. Completed provider output carries an explicit ID.
            active = list(self.active_responses)
            response = self.responses[active[0]] if len(active) == 1 else None
            if self.diagnostics:
                self.log.info(
                    "voice.tool_call_response_association",
                    call_id=_identifier("call-", event.id),
                    tool=event.name if event.name in self.allowed else "unknown",
                    associated=response is not None,
                    active_responses=len(active),
                )
        if response is None or response.done or len(response.tools) >= 4:
            return
        self.seen_calls.add(event.id)
        run = ToolRun(
            response.id,
            event.id,
            event.name,
            event.arguments,
            response.turn,
        )
        response.tools.append(run)
        if (
            not response.stale
            and response.turn is self.current_turn
            and len(response.tools) == 1
        ):
            self.expect_reply_progress()
        self.spawn(self.execute_tool(run))

    async def response_done(self, event: ResponseDone) -> None:
        response = self.responses.get(event.id)
        if response is None:
            response = await self.ensure_response(event.id)
        if response is None or response.done:
            return
        if (
            event.failed
            and response.turn is None
            and response.origin == "server_vad"
            and not response.stale
            and not self.demo_ending
        ):
            raise VoiceError(
                "provider_response_failed",
                "The voice provider could not generate a reply.",
            )
        response.done = True
        response.success = event.success
        if (
            response.terminal or response.origin == "terminal_continuation"
        ) and not response.stale:
            self.terminal_generation_progress_at = monotonic()
        self.active_responses.discard(event.id)
        pending_tools = self.has_pending_tools(response)
        if (
            not response.stale
            and not pending_tools
            and response.turn is self.current_turn
            and not any(not self.responses[key].stale for key in self.active_responses)
        ):
            self.clear_reply_wait()
        if response.held_audio:
            if (
                not response.stale
                and response.success
                and not response.tools
                and not pending_tools
                and self.engine.end_reason is None
            ):
                for frame in response.held_audio:
                    self.enqueue_pcm(response, frame.pcm, frame.received_at)
            else:
                response.audio_started = False
            response.held_audio.clear()
            response.held_audio_bytes = 0
        if response.audio_started and not response.stale:
            self.enqueue_output(response, None)
            for text in response.held_transcripts:
                await self.publish_assistant_transcript(response, text)
        response.held_transcripts.clear()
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
                origin=response.origin,
                stage=self.engine.state.stage,
                revision=self.engine.state.revision,
                tools_allowed=response.allow_tools,
                provider_audio_chunks=response.provider_chunks,
                provider_audio_duration_ms=round(
                    1000 * response.provider_audio_bytes / OUTPUT_BYTES_PER_SECOND
                ),
                provider_chunk_gap_max_ms=round(1000 * response.largest_chunk_gap)
                if response.provider_chunks > 1
                else None,
                provider_chunk_gap_mean_ms=round(
                    1000 * response.chunk_gap_total / (response.provider_chunks - 1)
                )
                if response.provider_chunks > 1
                else None,
            )
        if self.demo_ending:
            if event.id == self.farewell_id:
                self.spawn(self.finish_after_playback())
            else:
                await self.maybe_start_farewell()
            return
        if (
            self.deferred_reply
            and not self.expected_manual
            and not any(not self.responses[key].stale for key in self.active_responses)
        ):
            source, choice, instructions, origin = self.deferred_reply
            self.deferred_reply = None
            if origin == "terminal_continuation" or self.can_follow_up(source):
                await self.create_follow_up(
                    source, tool_choice=choice, instructions=instructions, origin=origin
                )
                if not response.tools:
                    return
        if response.tools:
            if self.can_follow_up(response):
                self.expect_reply_progress()
            self.spawn(self.wait_for_tools(response))
        elif not pending_tools:
            await self.finalize_response(response)

    async def finish_audio(self, response: Response) -> None:
        if response.audio_finished:
            return
        if not response.playback_started:
            response.audio_finished = True
            return
        wait_for_capacity = getattr(self.transport, "wait_for_playback_capacity", None)
        if wait_for_capacity is not None and response.audio_sent:
            await wait_for_capacity(None)
        async with self.write_lock, asyncio.timeout(SOCKET_TIMEOUT):
            if response.stale or self.output_blocked:
                return
            response.audio_finished = True
            receipt = None
            if (
                response.audio_sent
                and response.terminal
                and self.engine.end_reason in {"policy", "inactivity"}
            ):
                self.clear_silence()
                self.playback_sequence += 1
                self.terminal_receipt = self.playback_sequence
                self.terminal_receipt_at = monotonic()
                receipt = self.terminal_receipt
                self.log.info(
                    "voice.terminal_audio_sent", playback_id=self.terminal_receipt
                )
                if self.capture is not None:
                    self.capture_receipt = (
                        self.terminal_receipt,
                        _identifier("response-", response.id),
                    )
            elif (
                response.audio_sent
                and self.inbound
                and self.demo_ending
                and response.id == self.farewell_id
            ):
                # A telephone deadline is only confirmed after Exotel reports
                # playback of the final farewell packet.
                self.playback_sequence += 1
                self.terminal_receipt = self.playback_sequence
                self.terminal_receipt_at = monotonic()
                receipt = self.terminal_receipt
                self.log.info(
                    "voice.farewell_audio_sent", playback_id=self.terminal_receipt
                )
                if self.capture is not None:
                    self.capture_receipt = (
                        self.terminal_receipt,
                        _identifier("response-", response.id),
                    )
            elif (
                response.audio_sent
                and response.success
                and self.audio_output.empty()
                and not response.tools
                and not self.speech_active
                and not self.expected_manual
                and not any(
                    not self.responses[key].stale for key in self.active_responses
                )
                and not self.demo_ending
                and self.engine.end_reason is None
            ):
                self.playback_sequence += 1
                self.playback_receipt = self.playback_sequence
                self.playback_receipt_response = response.id
                receipt = self.playback_receipt
                if self.capture is not None:
                    self.capture_receipt = (
                        self.playback_receipt,
                        _identifier("response-", response.id),
                    )
            await self.transport.playback_finished(self.turn_id(response.turn), receipt)

    async def finalize_response(self, response: Response) -> None:
        if response.finalized or response.stale or self.terminating:
            return
        response.finalized = True
        if self.engine.end_reason in {"policy", "inactivity"}:
            if response.terminal or response.id == self.terminal_source_id:
                await self.finish_terminal(response)
            return
        if not response.success:
            await self.recover_empty_reply(response)
            return
        if not response.audio_started:
            if response.turn is not None and response.turn is not self.current_turn:
                return
            if self.speech_active or self.terminating:
                return
            if self.empty_retries >= MAX_EMPTY_RETRIES:
                await self.fail_audio()
                return
            self.empty_retries += 1
            await self.create_follow_up(
                response,
                tool_choice=(
                    "auto"
                    if response.turn is not None
                    and response.allow_tools
                    and response.turn.tool_rounds < MAX_TOOL_ROUNDS
                    and not self.silence_followed_up
                    and not response.tools
                    else "none"
                ),
                instructions=(
                    self.state_continuation(SILENCE_FOLLOW_UP)
                    if self.silence_followed_up
                    else opening_instructions(
                        self.definition,
                        customer_name=self.customer_name,
                        inbound=self.inbound,
                    )
                    if response.turn is None
                    else None
                ),
            )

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
                instructions=opening_instructions(
                    self.definition,
                    customer_name=self.customer_name,
                    inbound=self.inbound,
                ),
            )
            return
        if not self.can_follow_up(response):
            return
        if turn.recovered_empty_reply:
            await self.fail_audio()
            return
        turn.recovered_empty_reply = True
        if self.demo_final_questions_due(turn):
            await self.request_final_questions(response)
            return
        await self.create_follow_up(
            response,
            tool_choice=(
                "auto"
                if response.allow_tools
                and not response.tools
                and turn.tool_rounds < MAX_TOOL_ROUNDS
                else "none"
            ),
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
        if self.terminating:
            return
        turn = response.turn
        if response.terminal and response.audio_started:
            # The validated closing is already headed to playback.
            return
        if response.origin == "terminal_continuation":
            # The one requested closing produced no audio. Do not ask again;
            # report the failed delivery and end instead of looping.
            await self.finish_without_farewell()
            return
        if response.followed_up or (
            self.deferred_reply is not None and self.deferred_reply[0] is response
        ):
            return
        if turn is None or turn.terminal_attempts >= 1:
            await self.finish_without_farewell()
            return
        turn.terminal_attempts += 1
        self.start_terminal_watchdog()
        self.log.info(
            "voice.termination",
            stage="continuation_requested",
            outcome=self.engine.state.outcome,
            attempt=turn.terminal_attempts,
        )
        await self.create_follow_up(
            response,
            tool_choice="none",
            instructions=self.state_continuation(
                "Speak the validated outcome and one warm goodbye in at most two short "
                "sentences (about 20–30 words). Do not recap the application, repeat "
                "the offer, call a tool, ask a question, or make a new commitment."
                + (
                    " Say that the callback preference could not be recorded."
                    if turn.callback_failed
                    else ""
                )
            ),
            origin="terminal_continuation",
        )
        self.clear_reply_wait()

    async def finish_without_farewell(self) -> None:
        if self.terminating or self.terminal_failure_notified:
            return
        self.terminal_failure_notified = True
        await self.emit(
            "notice",
            code="closing_audio_unconfirmed",
            message="The call ended before Asha’s goodbye could be confirmed.",
        )
        self.terminating = True
        # Wake the event loop if the watchdog called us. Do not wait on a full
        # queue when the event-loop task itself is handling a failed closing.
        with suppress(asyncio.QueueFull):
            self.events.put_nowait(PlaybackDone())

    async def wait_for_tools(self, response: Response) -> None:
        await asyncio.gather(*(run.result_sent.wait() for run in response.tools))
        await self.events.put(ToolsFinished(response.id))

    async def finish_after_tools(self, response: Response) -> None:
        response.tools_finished = True
        if self.terminating or self.output_blocked:
            return
        if self.demo_ending:
            return
        if self.engine.end_reason == "limit":
            self.terminating = True
            return
        turn = response.turn
        if self.engine.end_reason in {"policy", "inactivity"}:
            if response.terminal or response.id == self.terminal_source_id:
                await self.finish_terminal(response)
            return
        if not self.can_follow_up(response):
            return
        if not self.expected_manual and not self.active_responses:
            self.clear_reply_wait()
        if not response.allow_tools:
            await self.finalize_response(response)
            return
        if not response.success:
            await self.recover_empty_reply(response)
            return
        # Duplicate completion notifications must not replace a deferred repair.
        if response.followed_up or (
            self.deferred_reply is not None and self.deferred_reply[0] is response
        ):
            return
        assert turn is not None
        if self.demo_final_questions_due(turn):
            await self.request_final_questions(response)
            return
        turn.tool_rounds += 1
        results = [run.result for run in response.tools if run.result is not None]
        technical = [
            run
            for run in response.tools
            if run.result is not None
            and (
                run.result.get("category") == "technical"
                or run.result.get("code") == "invalid_proposal"
                or (
                    run.name not in self.allowed
                    and run.result.get("code") == "tool_unavailable"
                )
            )
        ]
        infrastructure = [
            run
            for run in response.tools
            if run.result is not None and run.result.get("category") == "infrastructure"
        ]
        unconfirmed_fields: set[str] = set()
        for run in response.tools:
            if run.result is None:
                continue
            unconfirmed = run.result.get("unconfirmed")
            if isinstance(unconfirmed, list):
                unconfirmed_fields.update(
                    field for field in unconfirmed if isinstance(field, str)
                )
        clarification = sorted(unconfirmed_fields)
        business = [
            run
            for run in response.tools
            if run.result is not None and run.result.get("category") == "business"
        ]
        context_failures = [
            run
            for run in response.tools
            if run.result is not None and run.result.get("category") == "context"
        ]
        intent_unclear = [
            run
            for run in response.tools
            if run.result is not None and run.result.get("code") == "intent_unclear"
        ]
        accepted_names = sorted(
            {
                run.name
                for run in response.tools
                if run.result is not None
                and run.result.get("accepted")
                and run.name in self.allowed
            }
        )
        failed_names = sorted(
            {
                run.name
                for run in response.tools
                if run.result is not None
                and not run.result.get("accepted")
                and run.name in self.allowed
            }
        )
        # A premature collection proposal at the offer stage is repairable even
        # when another tool in the same response succeeded: the provider heard
        # the current answer but chose the wrong business operation. Never infer
        # consent from the rejected collection or execute it ourselves.
        repair_offer = (
            self.definition.policy_key == "aangan-lap-v1"
            and turn.stage == self.engine.state.stage == "offer"
            and "offer_response" in self.allowed
            and any(
                run.name == "collect_information"
                and run.result is not None
                and run.result.get("accepted") is False
                and run.result.get("code") == "policy_rejected"
                for run in response.tools
            )
        )
        repair_budget = (
            not turn.tool_repair_attempted and turn.tool_rounds < MAX_TOOL_ROUNDS
        )
        if (repair_offer or technical) and repair_budget:
            turn.tool_repair_attempted = True
            self.log.info(
                "voice.tool_proposal_repair",
                turn_id=self.turn_id(turn),
                revision=self.engine.state.revision,
                offer_decision=repair_offer,
                technical=bool(technical),
                clarification=bool(clarification),
                accepted_tools=accepted_names,
                failed_tools=failed_names,
            )
            guidance = ""
            if repair_offer:
                guidance = (
                    "The offer has already been discussed. Do not repeat the pitch or "
                    "amount. Reconsider only the latest caller audio in context. "
                    "If it clearly accepts the offer or explicitly requests the loan, "
                    "call offer_response with answer=true before collecting facts. "
                    "If the caller clearly refuses or wants to stop, call end_session. "
                    "If intent is unclear, speak one brief clarification and wait. "
                    "Never infer consent from a property detail or the rejected tool."
                )
                if accepted_names:
                    guidance += (
                        " These tools already succeeded and must not be re-sent: "
                        + ", ".join(accepted_names)
                        + "."
                    )
            elif technical:
                guidance = (
                    "Use the tool results to repair a rejected field format, schema "
                    "or tool selection; the caller's answer still exists in the "
                    "conversation. Correct only the failed operation"
                    + (f" ({', '.join(failed_names)})" if failed_names else "")
                    + " once, using only facts or intent clearly supported by the "
                    "latest caller audio. Do not ask the caller to repeat something "
                    "they already said."
                )
                if accepted_names:
                    guidance += (
                        " These tools already succeeded and must not be re-sent: "
                        + ", ".join(accepted_names)
                        + "."
                    )
            await self.create_follow_up(
                response,
                tool_choice="auto",
                origin="tool_continuation",
                instructions=self.state_continuation(guidance),
            )
            return
        force_speech = (
            bool(technical)
            or bool(infrastructure)
            or bool(business)
            or bool(context_failures)
            or bool(intent_unclear)
            or bool(clarification)
            or turn.tool_rounds >= MAX_TOOL_ROUNDS
            or not results
        )
        guidance = None
        if intent_unclear:
            guidance = (
                "The proposed closing was not applied because the latest caller "
                "answer is not explicit refusal evidence. A short no usually answers "
                "the pending screening question. Do not end the call or mark the offer "
                "declined. Address the latest answer and, only if intent is still "
                "unclear, ask one short focused question in the established language."
            )
        elif technical:
            guidance = (
                "The same technical problem remains after one correction attempt. "
                "Do not call the failed tool again or claim it succeeded. Continue "
                "with what is validated, or ask one focused clarification if needed."
            )
        elif (
            self.is_lap
            and len(infrastructure) == 1
            and infrastructure[0].name == "schedule_callback"
            and "end_session" in self.allowed
            and turn.tool_rounds < MAX_TOOL_ROUNDS
        ):
            force_speech = False
            guidance = (
                "The callback preference could not be recorded. Do not retry the "
                "callback or claim it was saved. If the caller cannot continue, "
                "use end_session with reason incomplete, then explain the failure "
                "briefly in the goodbye."
            )
        elif infrastructure:
            guidance = (
                "The backend could not complete a tool operation. Do not retry it now "
                "or claim success; explain briefly and continue only with validated "
                "information."
            )
        elif business:
            guidance = (
                "The rejected operation is not allowed at this validated stage. Do not "
                "retry it. Respond to the caller's latest intent with speech and at "
                "most one focused question."
            )
        elif context_failures:
            guidance = (
                "The tool call could not be applied to the current caller turn. Do not "
                "retry it; wait for the caller to finish and continue from validated "
                "information."
            )
        elif clarification:
            guidance = (
                "Ask one short, focused clarification about: "
                + ", ".join(clarification)
                + ". Do not repeat accepted facts."
            )
        if (
            not force_speech
            and self.starts_in_hinglish
            and accepted_names == ["verify_customer"]
            and self.engine.state.stage == "offer"
        ):
            # Identity is settled, but an offer decision needs a new caller
            # answer. Stream this speech-only turn as soon as Qwen has PCM.
            force_speech = True
            guidance = next_voice_step(self.definition, self.engine.state)
        await self.create_follow_up(
            response,
            tool_choice="none" if force_speech else "auto",
            origin="tool_continuation",
            instructions=self.state_continuation(guidance) if guidance else None,
        )

    async def request_final_questions(self, response: Response) -> None:
        """Ask the ready-stage explanation at most twice per session."""
        self.final_explanation_attempts += 1
        self.final_explanation_response = None
        await self.create_follow_up(
            response,
            tool_choice="none",
            origin="final_questions",
            instructions=self.state_continuation(LAP_FINAL_QUESTIONS),
        )

    def demo_final_questions_due(self, turn: Turn) -> bool:
        return (
            (self.public_demo or self.inbound)
            and self.is_lap
            and turn.stage != "ready"
            and self.engine.state.stage == "ready"
            and not self.final_explanation_delivered
            and self.final_explanation_attempts < 2
        )

    def final_questions_undelivered(self) -> bool:
        """A telephone handoff waits once for the explanation to be heard."""
        return (
            self.inbound
            and self.is_lap
            and self.engine.state.stage == "ready"
            and self.engine.state.outcome is None
            and self.engine.end_reason is None
            and self.final_explanation_attempts > 0
            and not self.final_explanation_delivered
            and self.final_explanation_attempts < 2
        )

    def state_continuation(self, guidance: str = "") -> str:
        state = self.engine.state
        facts = self.confirmed_facts(state)
        # LAP values are policy-constrained. Generic fields can contain free text;
        # their values already appear in the provider's tool result data.
        confirmed = (
            json.dumps(facts, ensure_ascii=False)
            if facts and self.definition.policy_key == "aangan-lap-v1"
            else ", ".join(facts) or "none"
        )
        next_step = (
            next_voice_step(self.definition, state, inbound=self.inbound)
            if state.outcome is not None and self.engine.end_reason != "inactivity"
            else ""
        )
        if (
            (self.public_demo or self.inbound)
            and self.is_lap
            and state.outcome == "qualified"
        ):
            next_step = (
                "The demo handoff is complete. Thank the caller warmly and say goodbye."
            )
        return (
            f"{guidance} Validated stage: {state.stage}. Revision: {state.revision}. "
            f"Confirmed fields: {confirmed}. Validated outcome: {state.outcome or 'pending'}. "
            f"{next_step} Address the latest caller intent and keep the established "
            "language. Never ask again for a confirmed field or restart the assessment."
            + self.language_guidance()
            + self.final_explanation_guidance()
        ).strip()

    def language_guidance(self) -> str:
        """State the session language so every continuation keeps it."""
        if self.language_preference == "en":
            return (
                " The caller explicitly requested English in this session. Respond only "
                "in English, including clarifications, tool continuations and the "
                "farewell, until they explicitly change it."
            )
        if self.language_preference == "hi":
            return (
                " The caller explicitly requested Hindi in this session. Keep natural "
                "Indian Hinglish with Hindi in Devanagari, respectful आप and feminine "
                "grammar for Asha until they explicitly change it."
            )
        if self.starts_in_hinglish:
            return (
                " Unless the caller explicitly requested another language, keep natural "
                "Indian Hinglish with Hindi in Devanagari, respectful आप and feminine "
                "grammar for Asha."
            )
        return ""

    def final_explanation_guidance(self) -> str:
        if not self.final_explanation_delivered:
            return ""
        return (
            " The preliminary eligibility explanation has already been delivered; do "
            "not repeat it or ask the same final question again."
        )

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
        self,
        response: Response,
        *,
        tool_choice: str,
        instructions: str | None = None,
        origin: str = "reply_recovery",
    ) -> None:
        if response.followed_up or self.delivery_limited:
            return
        busy = (
            "awaiting_ack"
            if self.expected_manual
            else "active_response"
            if any(not self.responses[key].stale for key in self.active_responses)
            else None
        )
        if busy:
            if origin in {
                "tool_continuation",
                "terminal_continuation",
                "final_questions",
            }:
                self.deferred_reply = (response, tool_choice, instructions, origin)
                self.expect_reply_progress()
                self.log.info(
                    "voice.continuation_deferred",
                    reason=busy,
                    response_id=_identifier("response-", response.id),
                    turn_id=self.turn_id(response.turn),
                )
            return
        response.followed_up = True
        if origin == "terminal_continuation":
            self.terminal_generation_progress_at = monotonic()
        self.expected_manual.append(ManualResponse(tool_choice, origin))
        self.expect_reply_progress()
        if self.diagnostics:
            self.log.info(
                "voice.continuation_requested",
                origin=origin,
                response_id=_identifier("response-", response.id),
                generation=self.reply_generation,
            )
        try:
            await self.realtime.create_response(
                tool_choice=tool_choice,
                instructions=instructions,
            )
        except Exception:
            self.expected_manual.clear()
            raise

    def start_terminal_watchdog(self) -> None:
        if self.terminal_started_at is not None:
            return
        now = monotonic()
        self.terminal_started_at = now
        self.terminal_generation_progress_at = now
        self.clear_reply_wait()
        self.clear_silence()
        self.spawn(self.terminal_watchdog())

    async def terminal_watchdog(self) -> None:
        """Generation, paced output delivery and playback drain have separate bounds."""
        started = self.terminal_started_at or monotonic()
        playback_started: float | None = None
        while not self.terminating and not self.finishing:
            now = monotonic()
            if self.terminal_receipt_at is not None:
                # Wait for the matching playback receipt. The estimated
                # tail is only a failure deadline, not proof of delivery.
                if (
                    now
                    >= max(self.terminal_receipt_at, self.playback_end)
                    + TERMINAL_PLAYBACK_GRACE_SECONDS
                ):
                    self.log.warning("voice.terminal_playback_ack_timeout")
                    break
            elif any(
                response.terminal
                and response.done
                and response.audio_started
                and not response.stale
                for response in self.responses.values()
            ):
                if playback_started is None:
                    playback_started = now
                    self.log.info("voice.terminal_playback_wait")
                progress = max(
                    playback_started,
                    self.terminal_playback_progress_at or playback_started,
                )
                if (
                    now - progress >= TERMINAL_WATCHDOG_SECONDS
                    or now - playback_started >= TERMINAL_PLAYBACK_MAX_SECONDS
                ):
                    self.log.warning("voice.terminal_output_stalled")
                    break
            elif (
                now - (self.terminal_generation_progress_at or started)
                >= TERMINAL_WATCHDOG_SECONDS
                or now - started >= TERMINAL_GENERATION_MAX_SECONDS
            ):
                self.log.warning("voice.terminal_generation_timeout")
                break
            await asyncio.sleep(TERMINAL_WATCHDOG_POLL_SECONDS)
        if not self.terminating and not self.finishing:
            await self.finish_without_farewell()

    async def finish_after_playback(self) -> None:
        if self.finishing or self.terminating:
            return
        self.finishing = True
        self.clear_reply_wait()
        self.clear_silence()
        await self.audio_output.join()
        if self.inbound and self.terminal_receipt is not None:
            # A telephone goodbye is only confirmed after Exotel reports
            # playback of the final packet. The estimated tail is only a
            # bounded fallback for a peer that never acknowledges playback.
            grace = (
                FAREWELL_ACK_GRACE_SECONDS
                if self.demo_ending
                else TERMINAL_PLAYBACK_GRACE_SECONDS
            )
            deadline = max(self.playback_end, self.terminal_receipt_at or 0.0) + grace
            while not self.terminating and monotonic() < deadline:
                await asyncio.sleep(0.05)
            if self.terminating:
                return
            with suppress(TransportClosed, OSError, TimeoutError):
                await self.emit(
                    "notice",
                    code="closing_audio_unconfirmed",
                    message="The call ended before Asha’s goodbye could be confirmed.",
                )
        else:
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
            if self.terminating or self.output_blocked or self.delivery_limited:
                return
            if (
                self.demo_ending
                or response.stale
                or (turn is not None and self.current_turn is not turn)
            ):
                payload = self.tool_payload(run.name, None, "stale_turn")
            elif (
                self.engine.end_reason in {"policy", "inactivity"}
                or not response.allow_tools
            ):
                payload = self.tool_payload(run.name, None, "tool_unavailable")
            elif turn is None or turn.stopped_at is None or self.speech_active:
                payload = self.tool_payload(run.name, None, "no_completed_turn")
            else:
                await self.apply_tool(run, turn, started)
                return
            await self.send_tool_result(run, payload, started)

    async def send_tool_result(
        self, run: ToolRun, payload: dict[str, object], started: float
    ) -> None:
        if self.delivery_limited:
            return
        await self.realtime.result(run.call_id, payload)
        run.result = payload
        run.result_sent.set()
        if self.diagnostics:
            payload_issues = payload.get("issues")
            self.log.info(
                "voice.tool_result_sent",
                response_id=_identifier("response-", run.response),
                turn_id=self.turn_id(run.turn),
                accepted=payload["accepted"],
                tool=run.name if run.name in self.allowed else "unknown",
                code=payload.get("code"),
                category=payload.get("category"),
                stage=payload.get("stage"),
                issues=[
                    issue.get("code")
                    for issue in payload_issues
                    if isinstance(issue, dict)
                ]
                if isinstance(payload_issues, list)
                else [],
                elapsed_ms=_milliseconds(started),
            )

    def terminal_intent_rejection(
        self, name: str, arguments: dict[str, object], turn: Turn
    ) -> str | None:
        """Gate a telephone decline on evidence from this caller turn."""
        if self.definition.policy_key != "aangan-lap-v1" or not self.inbound:
            return None
        negative = (
            name == "end_session" and arguments.get("reason") == "declined"
        ) or (
            name in {"offer_response", "accept_cap"}
            and arguments.get("answer") is False
        )
        if not negative:
            return None
        transcript = turn.transcript
        # Opt-outs and loan/offer refusals count at every stage.
        if explicit_refusal(transcript):
            return None
        # A bare "no" is a valid decline only while the offer or cap is the
        # question actually being answered; answering a screening question
        # with it is information, not a refusal.
        if turn.stage in _OFFER_STAGES and short_negative(transcript):
            return None
        return "intent_unclear"

    async def apply_tool(self, run: ToolRun, turn: Turn, started: float) -> None:
        name = run.name
        arguments: dict[str, object] = {}
        resulting_state = None
        failure = "invalid_proposal"
        detail = None
        issues: tuple[FieldIssue, ...] = ()
        if name not in self.allowed:
            await self.send_tool_result(
                run, self.tool_payload(name, None, "tool_unavailable"), started
            )
            return
        if name == "schedule_callback" and turn.callback_failed:
            await self.send_tool_result(
                run,
                self.tool_payload(
                    name,
                    None,
                    "tool_unavailable",
                    "The callback could not be recorded. Do not retry on this turn.",
                ),
                started,
            )
            return
        if name == "handoff" and self.demo_final_questions_due(turn):
            await self.send_tool_result(
                run,
                self.tool_payload(name, None, "wrong_question", LAP_FINAL_QUESTIONS),
                started,
            )
            return
        if name == "handoff" and self.final_questions_undelivered():
            # The caller interrupted or never heard the ready-stage explanation.
            # Re-offer it once; a second undelivered attempt allows the handoff.
            self.final_explanation_attempts += 1
            await self.send_tool_result(
                run,
                self.tool_payload(
                    name,
                    None,
                    "wrong_question",
                    "The preliminary eligibility explanation was not delivered. "
                    + LAP_FINAL_QUESTIONS,
                ),
                started,
            )
            return
        rejection = voice_tool_rejection(
            self.definition,
            name,
            turn.stage,
            self.engine.state.stage,
            repairing=name in turn.repairable_tools,
        )
        if rejection is not None:
            await self.send_tool_result(
                run, self.tool_payload(name, None, rejection), started
            )
            return
        candidate: object = None
        with suppress(ValueError, RecursionError):
            candidate = json.loads(run.arguments)
        if not isinstance(candidate, dict):
            detail = "Tool arguments must be a valid JSON object."
        else:
            arguments = candidate
            intent = self.terminal_intent_rejection(name, arguments, turn)
            if intent is not None:
                await self.send_tool_result(
                    run,
                    self.tool_payload(
                        name,
                        None,
                        intent,
                        "The latest caller answer is not explicit evidence of refusal. "
                        "A negative answer may belong to the pending screening question. "
                        "Ask one short focused clarification in the established language "
                        "and wait. Do not end the call or mark the offer declined unless "
                        "the caller clearly refuses or asks to stop.",
                    ),
                    started,
                )
                return
            try:
                async with asyncio.timeout(TOOL_TIMEOUT_SECONDS):
                    resulting_state = await self.engine.apply_async(
                        Event(
                            call_id=_identifier("call-", run.call_id),
                            revision=self.engine.state.revision,
                            evidence_id=_identifier("speech-", turn.item),
                            tool=name,
                            arguments=arguments,
                        )
                    )
            except FieldRejected as exc:
                # The answer was intelligible but its representation was wrong.
                # Return field-level feedback so the model can correct the same
                # answer without asking the caller to repeat it.
                failure, detail = "invalid_proposal", str(exc)
                issues = exc.issues
            except Rejected as exc:
                failure, detail = "policy_rejected", str(exc)
            except ValidationError as exc:
                fields = self.allowed[name].model_fields
                labels = []
                for issue in exc.errors(
                    include_url=False, include_context=False, include_input=False
                )[:4]:
                    location = issue["loc"]
                    label = (
                        location[0]
                        if location and location[0] in fields
                        else "arguments"
                    )
                    labels.append(f"{label} ({issue['type']})")
                detail = "Tool schema validation failed: " + ", ".join(labels) + "."
            except TimeoutError:
                failure = "tool_timeout"
            except Exception as exc:
                self.log.warning(
                    "voice.tool_failed", tool=name, error_type=type(exc).__name__
                )
                failure = "tool_failed"

        accepted = resulting_state is not None
        if (
            self.is_lap
            and name == "schedule_callback"
            and not accepted
            and failure in {"tool_timeout", "tool_failed"}
        ):
            turn.callback_failed = True
        if accepted and resulting_state.issues:
            issues = resulting_state.issues
        technical = (not accepted and failure == "invalid_proposal") or (
            accepted and any(issue.code != "conflict" for issue in issues)
        )
        if technical:
            # A repair on this same caller turn may legitimately target a stage
            # advanced by another tool in the failed response.
            turn.repairable_tools.add(name)
        if accepted and self.engine.end_reason in {"policy", "inactivity"}:
            self.terminal_source_id = run.response
            # Cover a provider stall even before its terminal tool response.done.
            self.start_terminal_watchdog()
        payload = self.tool_payload(
            name, resulting_state, failure, detail, issues=issues
        )
        if name == "end_session":
            self.log.info(
                "voice.termination_observed",
                accepted=accepted,
                code=payload.get("code"),
                category=payload.get("category"),
                stage=self.engine.state.stage,
                outcome=self.engine.state.outcome,
            )
        if name == "collect_information" and resulting_state is not None:
            submitted = arguments.get("answers")
            if isinstance(submitted, dict):
                unconfirmed = sorted(
                    key
                    for key in submitted
                    if key not in resulting_state.facts
                    or not resulting_state.facts[key].confirmed
                )
                if unconfirmed:
                    payload["unconfirmed"] = unconfirmed
                    if "issues" not in payload:
                        payload["message"] = (
                            "Some proposed fields remain unconfirmed. Clarify only the "
                            "outstanding details before advancing."
                        )

        await self.send_tool_result(run, payload, started)
        self.observe(
            "capture_tool",
            name=name,
            call_id=_identifier("call-", run.call_id),
            response_id=_identifier("response-", run.response),
            turn_id=self.turn_id(turn),
            accepted=accepted,
            code=None if accepted else failure,
            elapsed_ms=_milliseconds(started),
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

    def confirmed_facts(self, state: State) -> dict[str, Value]:
        return {
            key: fact.value
            for key, fact in state.facts.items()
            if fact.confirmed
            and not (
                self.definition.policy_key == "aangan-lap-v1"
                and key == "income_mode"
                and fact.value == "mixed"
            )
        }

    @staticmethod
    def failure_category(failure: str) -> str:
        if failure == "invalid_proposal":
            return "technical"
        if failure in {"tool_timeout", "tool_failed"}:
            return "infrastructure"
        if failure in {"stale_turn", "no_completed_turn", "tool_unavailable"}:
            return "context"
        if failure == "intent_unclear":
            return "clarification"
        return "business"

    def issue_summaries(
        self, issues: tuple[FieldIssue, ...]
    ) -> list[dict[str, object]]:
        return [issue.summary() for issue in issues]

    def state_category(self, issues: tuple[FieldIssue, ...]) -> str:
        if any(issue.code != "conflict" for issue in issues):
            return "technical"
        if issues:
            return "clarification"
        return "success"

    def tool_payload(
        self,
        name: str,
        state: State | None,
        failure: str,
        detail: str | None = None,
        *,
        issues: tuple[FieldIssue, ...] = (),
    ) -> dict[str, object]:
        current = state or self.engine.state
        confirmed = self.confirmed_facts(current)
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
        }
        if issues:
            payload["issues"] = self.issue_summaries(issues)
        if state is None:
            category = self.failure_category(failure)
            payload["code"] = failure
            payload["category"] = category
            payload["retryable"] = category == "technical"
            payload["message"] = detail or {
                "invalid_proposal": "The tool arguments did not match its schema.",
                "wrong_question": "This answer was given before the current decision was asked.",
                "no_completed_turn": "Wait for the caller to finish before submitting an answer.",
                "identity_required": "Confirm the caller's identity before looking up offer details.",
                "stale_turn": "This call belongs to a turn that is no longer current.",
                "tool_unavailable": "This tool is unavailable in this session.",
                "tool_timeout": "The backend timed out while running this tool.",
                "tool_failed": "The backend could not complete this operation.",
                "intent_unclear": "The latest caller answer is not explicit evidence of "
                "refusal. Clarify the current question before closing.",
            }.get(failure, "The backend rejected this operation.")
            if (
                self.definition.policy_key == "aangan-lap-v1"
                and current.stage == "offer"
                and name == "collect_information"
                and failure == "policy_rejected"
            ):
                payload["required_tool"] = "offer_response"
                payload["message"] = (
                    "Interest must be explicitly accepted before collection. If the current "
                    "caller answer clearly expresses interest, use offer_response(answer=true); "
                    "otherwise clarify briefly. Do not repeat the offer or invent consent."
                )
            return payload
        payload["category"] = self.state_category(issues)
        income = current.facts.get("income_mode")
        guidance_due = current.outcome is not None or (
            self.is_lap
            and name not in {"search_knowledge"}
            and not issues
            and (
                current.stage.startswith("ask:")
                or current.stage in {"offer", "confirm_cap"}
            )
        )
        if guidance_due or (
            self.is_lap
            and current.stage == "ask:income_mode"
            and income is not None
            and income.confirmed
            and income.value == "mixed"
            and not issues
        ):
            payload["message"] = next_voice_step(
                self.definition, current, inbound=self.inbound
            )
        elif issues:
            payload["message"] = (
                "The valid fields were accepted. Correct or clarify only these fields "
                "using the caller's existing answer: "
                + ", ".join(issue.field for issue in issues)
                + "."
            )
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
            payload["message"] = "The backend accepted this update."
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
        self.observe("capture_usage", **usage)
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
            input_queue_bytes=self.queued_input_bytes,
            input_queue_frames=self.audio_input.qsize(),
            browser_output_frames=self.output_frames,
            browser_output_bytes=self.output_bytes,
        )


async def run_conversation(
    transport: VoiceTransport,
    engine: Session,
    definition: AgentDefinition,
    realtime: Realtime,
    *,
    model: str,
    voice: str,
    connect_ms: int,
    max_inference_tokens: int,
    diagnostics: bool = False,
    trace_synthetic: bool = False,
    public_demo: bool = False,
    capture: CaptureEvent | None = None,
) -> None:
    conversation = Conversation(
        transport,
        engine,
        definition,
        realtime,
        max_inference_tokens=max_inference_tokens,
        diagnostics=diagnostics,
        trace_synthetic=trace_synthetic,
        public_demo=public_demo,
        capture=capture,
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
