"""EmpirioLabs beta realtime sockets and normalized PCM16 audio."""

import asyncio
import json
import logging
from base64 import b64decode, b64encode
from binascii import Error as Base64Error
from collections.abc import AsyncGenerator, Mapping
from dataclasses import dataclass, field
from hashlib import sha256
from time import monotonic
from typing import Protocol
from unicodedata import normalize
from urllib.parse import urlencode

import structlog
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from baka_chan.agents.schemas import AgentDefinition
from baka_chan.core.config import Settings
from baka_chan.engine.session import Session
from baka_chan.policies.voice import redact
from baka_chan.voice.conversation import initial_instructions, run_conversation
from baka_chan.voice.protocol import (
    Browser,
    NativeTiming,
    ProviderEvent,
    ResponseDone,
    ResponseStarted,
    SpeechStarted,
    SpeechStopped,
    ToolCall,
    Transcript,
    VoiceError,
)
from baka_chan.voice.voices import QWEN_VOICE_NAMES

ENDPOINT = "wss://api.empiriolabs.ai/v1/realtime"
DEFAULT_MODEL = "qwen3-8-omni-flash-realtime"
NETWORK_TIMEOUT = 8
MAX_PROVIDER_MESSAGE = 131_072
MAX_OUTPUT_FRAME = 48_000
MAX_NATIVE_AUDIO_BYTES = 24 * 48_000
MAX_NATIVE_AUDIO_FRAMES = 2048
MAX_APPROVED_CHARACTERS = 1024
USAGE_FIELDS = (
    "total_tokens",
    "input_tokens",
    "output_tokens",
    "input_audio_tokens",
    "output_audio_tokens",
    "input_text_tokens",
    "output_text_tokens",
)
LIFECYCLE_EVENTS = {
    "input_audio_buffer.speech_started",
    "input_audio_buffer.speech_stopped",
    "input_audio_buffer.committed",
    "conversation.item.input_audio_transcription.completed",
    "conversation.item.input_audio_transcription.failed",
    "response.created",
    "response.function_call_arguments.done",
    "response.done",
}
LOGGER = logging.getLogger("baka_chan.voice.provider")
# websockets debug traces include authorization and audio frames.
LOGGER.setLevel(logging.CRITICAL)


@dataclass(frozen=True)
class Capabilities:
    ids: tuple[str, ...]
    input_formats: tuple[str, ...]
    output_formats: tuple[str, ...]
    transcription: str
    cancel_event: bool = False


QWEN = Capabilities(
    (
        DEFAULT_MODEL,
        "qwen3.8-omni-flash-realtime",
        "alibaba/qwen3-8-omni-flash-realtime",
    ),
    ("pcm", "pcm16"),
    ("pcm", "pcm24"),
    "qwen3-asr-flash-realtime",
)


class Connection(Protocol):
    async def send(self, message: str) -> None: ...

    async def recv(self) -> str | bytes: ...


def _connect(model: str, key: str) -> connect:
    return connect(
        f"{ENDPOINT}?{urlencode({'model': model})}",
        additional_headers={
            "Authorization": f"Bearer {key}",
            "OpenAI-Beta": "realtime=v1",
        },
        open_timeout=NETWORK_TIMEOUT,
        close_timeout=2,
        ping_interval=15,
        ping_timeout=10,
        max_size=MAX_PROVIDER_MESSAGE,
        max_queue=8,
        compression=None,
        logger=LOGGER,
    )


def _object(value: object) -> dict[str, object]:
    if isinstance(value, dict):
        return {key: item for key, item in value.items() if isinstance(key, str)}
    return {}


def _string(value: object, maximum: int = 128) -> str:
    return value if isinstance(value, str) and len(value) <= maximum else ""


async def _send(ws: Connection, payload: Mapping[str, object]) -> None:
    async with asyncio.timeout(NETWORK_TIMEOUT):
        await ws.send(
            json.dumps(dict(payload), ensure_ascii=False, separators=(",", ":"))
        )


async def _receive(ws: Connection) -> dict[str, object]:
    raw = await ws.recv()
    if not isinstance(raw, str) or len(raw) > MAX_PROVIDER_MESSAGE:
        raise VoiceError("provider_protocol", "Voice provider sent an invalid message.")
    try:
        event = _object(json.loads(raw))
    except (ValueError, RecursionError):
        raise VoiceError(
            "provider_protocol", "Voice provider sent invalid JSON."
        ) from None
    if not _string(event.get("type")):
        raise VoiceError("provider_protocol", "Voice provider sent an invalid event.")
    if event["type"] == "error":
        raise VoiceError("provider_error", "Voice provider rejected the request.")
    return event


async def _expect(ws: Connection, event_type: str) -> dict[str, object]:
    async with asyncio.timeout(NETWORK_TIMEOUT):
        event = await _receive(ws)
    if event["type"] != event_type:
        raise VoiceError(
            "provider_protocol", "Voice provider returned unexpected settings."
        )
    return _object(event.get("session"))


def _usage(event: dict[str, object]) -> dict[str, int]:
    usage = _object(_object(event.get("response")).get("usage"))
    details_in = _object(
        usage.get("input_tokens_details") or usage.get("input_token_details")
    )
    details_out = _object(
        usage.get("output_tokens_details") or usage.get("output_token_details")
    )
    values = (
        usage.get("total_tokens"),
        usage.get("input_tokens"),
        usage.get("output_tokens"),
        details_in.get("audio_tokens"),
        details_out.get("audio_tokens"),
        details_in.get("text_tokens"),
        details_out.get("text_tokens"),
    )
    return {
        key: value
        for key, value in zip(USAGE_FIELDS, values, strict=True)
        if isinstance(value, int)
        and not isinstance(value, bool)
        and 0 <= value <= 1_000_000_000
    }


def normalize_event(event: dict[str, object]) -> ProviderEvent | None:
    kind = event["type"]
    item = _string(event.get("item_id"))
    if kind == "input_audio_buffer.speech_started" and item:
        return SpeechStarted(item)
    if kind == "input_audio_buffer.speech_stopped" and item:
        return SpeechStopped(item)
    if (
        kind
        in {
            "conversation.item.input_audio_transcription.completed",
            "conversation.item.input_audio_transcription.failed",
        }
        and item
    ):
        text = _string(event.get("transcript"), 2048)
        return Transcript(item, text.strip(), True)
    if kind == "response.function_call_arguments.done":
        response = _string(event.get("response_id"))
        call_id = _string(event.get("call_id"))
        name = _string(event.get("name"))
        if response and call_id and name:
            return ToolCall(
                response, call_id, name, _string(event.get("arguments"), 12_000)
            )
    if kind == "response.done":
        response = _object(event.get("response"))
        response_id = _string(response.get("id"))
        if response_id:
            return ResponseDone(
                response_id, response.get("status") == "completed", _usage(event)
            )
    # Unsolicited audio and generated text are not conversation proposals.
    return None


def _validate_audio(session: dict[str, object], caps: Capabilities) -> None:
    if (
        session.get("model") not in caps.ids
        or session.get("input_audio_format") not in caps.input_formats
        or session.get("output_audio_format") not in caps.output_formats
    ):
        raise VoiceError(
            "unsupported_capabilities",
            "Voice provider returned incompatible audio settings.",
        )


class EmpirioRealtime:
    def __init__(
        self,
        socket: Connection,
        caps: Capabilities,
        *,
        logger: structlog.typing.FilteringBoundLogger | None = None,
    ):
        self._socket = socket
        self._caps = caps
        self._write_lock = asyncio.Lock()
        self._native: NativeReply | None = None
        self._proposal_id: str | None = None
        self._proposal_item: str | None = None
        self._proposal_tool_choice = "none"
        self._response_idle = asyncio.Event()
        self._response_idle.set()
        self.trace_synthetic = False
        self._log = logger

    async def initialize(
        self,
        instructions: str,
        tools: list[dict[str, object]],
        language: str,
        voice: str,
    ) -> None:
        _validate_audio(await _expect(self._socket, "session.created"), self._caps)
        transcription = {"model": self._caps.transcription}
        self._proposal_tool_choice = "auto" if tools else "none"
        base_language = language.split("-", 1)[0]
        if base_language in {"en", "hi"} and language != "hi-Latn":
            transcription["language"] = base_language
        await self._send(
            {
                "type": "session.update",
                "session": {
                    "instructions": instructions,
                    "modalities": ["text", "audio"],
                    "voice": voice,
                    "tool_choice": self._proposal_tool_choice,
                    "tools": tools,
                    "turn_detection": {
                        "type": "server_vad",
                        "silence_duration_ms": 600,
                        "create_response": False,
                    },
                    "input_audio_transcription": transcription,
                    "max_response_output_tokens": 800,
                },
            }
        )
        updated = await _expect(self._socket, "session.updated")
        _validate_audio(updated, self._caps)
        turn_detection = _object(updated.get("turn_detection"))
        if (
            updated.get("modalities") != ["text", "audio"]
            or updated.get("voice") != voice
            or turn_detection.get("create_response") is not False
        ):
            raise VoiceError(
                "unsupported_capabilities",
                "Voice provider did not enable the requested native audio settings.",
            )
        if self._log is not None:
            self._log.info(
                "voice.provider_configured",
                protocol="realtime=v1",
                model=updated["model"],
                voice=voice if voice in QWEN_VOICE_NAMES else "custom",
                input_audio_format=updated["input_audio_format"],
                output_audio_format=updated["output_audio_format"],
                input_sample_rate=16000,
                output_sample_rate=24000,
                vad="server_vad"
                if turn_detection.get("type") == "server_vad"
                else None,
                silence_duration_ms=turn_detection["silence_duration_ms"]
                if type(turn_detection.get("silence_duration_ms")) is int
                else None,
                automatic_response=False,
                transcription_model=self._caps.transcription,
            )

    async def _send(self, payload: Mapping[str, object]) -> None:
        async with self._write_lock:
            await self._send_to_socket(payload)

    async def _send_to_socket(self, payload: Mapping[str, object]) -> None:
        try:
            await _send(self._socket, payload)
        except (OSError, WebSocketException, TimeoutError):
            raise VoiceError(
                "provider_disconnected", "Voice provider connection was interrupted."
            ) from None

    async def audio(self, pcm: bytes) -> None:
        await self._send(
            {
                "type": "input_audio_buffer.append",
                "audio": b64encode(pcm).decode("ascii"),
            }
        )

    async def result(self, call_id: str, result: dict[str, object]) -> None:
        await self._send(
            {
                "type": "conversation.item.create",
                "item": {
                    "type": "function_call_output",
                    "call_id": call_id,
                    "output": json.dumps(
                        result, ensure_ascii=False, separators=(",", ":")
                    ),
                },
            }
        )

    async def instructions(self, text: str) -> None:
        await self._send({"type": "session.update", "session": {"instructions": text}})

    async def request_proposal(self, item: str) -> None:
        # The conversation owns the turn deadline and can cancel this wait when
        # another caller turn supersedes this one.
        while True:
            await self._response_idle.wait()
            async with self._write_lock:
                if not self._response_idle.is_set():
                    continue
                self._response_idle.clear()
                self._proposal_id = ""
                self._proposal_item = item
                await self._send_to_socket(
                    {
                        "type": "response.create",
                        "response": {
                            "modalities": ["text"],
                            "tool_choice": self._proposal_tool_choice,
                        },
                    }
                )
                return

    async def cancel(self, response_id: str) -> None:
        if self._caps.cancel_event:
            await self._send({"type": "response.cancel", "response_id": response_id})

    async def speak(
        self, text: str, *, conversational: bool = False
    ) -> AsyncGenerator[bytes | NativeTiming]:
        if not text or len(text) > MAX_APPROVED_CHARACTERS:
            raise VoiceError(
                "voice_text_limit", "The approved voice reply was too long."
            )
        reply = NativeReply(text, asyncio.get_running_loop().create_future())
        if conversational:
            reply.stream = asyncio.Queue(maxsize=MAX_NATIVE_AUDIO_FRAMES + 1)
        try:
            async with asyncio.timeout(NETWORK_TIMEOUT):
                await self._response_idle.wait()
            async with self._write_lock:
                # An incomplete generation still owns its response ID. A new
                # request cannot claim its late audio.
                if not self._response_idle.is_set():
                    raise VoiceError(
                        "native_response_busy",
                        "Voice provider is still finishing an interrupted reply.",
                    )
                self._response_idle.clear()
                self._native = reply
                reply.started = monotonic()
                await self._send_to_socket(
                    {
                        "type": "response.create",
                        "response": {
                            "modalities": ["text", "audio"],
                            "tool_choice": "none",
                            "instructions": (
                                (
                                    "Respond briefly and naturally to the latest caller audio in their current "
                                    "language. Use everyday Indian English or Hinglish. Follow any explicit language request and briefly acknowledge the latest answer. You may clarify or redirect politely. "
                                    "The next question concerns this field: "
                                    + text
                                    + ". Ask about that field only. Do not claim any answer was saved, "
                                    "repeat private details, quote terms or rates, or state eligibility, "
                                    "approval, a callback or a handoff."
                                )
                                if conversational
                                else "Speak in a natural, conversational tone. "
                                "Read the following approved utterance aloud verbatim. "
                                "Do not add, omit, alter, translate, explain, or introduce any words. "
                                "Speak only the text on the next line.\n" + text
                            ),
                        },
                    },
                )
            if reply.stream is not None:
                while not reply.abandoned:
                    async with asyncio.timeout(NETWORK_TIMEOUT):
                        part = await reply.stream.get()
                    if part is None or reply.abandoned:
                        break
                    yield part
                if reply.abandoned:
                    return
                if (
                    reply.status != "completed"
                    or reply.invalid
                    or reply.first_audio is None
                ):
                    raise VoiceError(
                        "native_audio_interrupted", "The voice reply could not finish."
                    )
                assert reply.first_audio is not None
                yield NativeTiming(
                    provider_first_audio_ms=round(
                        (reply.first_audio - reply.started) * 1000
                    ),
                    verification_ms=0,
                    usage=reply.usage,
                    transcript=reply.transcript,
                )
                return
            async with asyncio.timeout(20):
                verified = await reply.verified
            if reply.abandoned:
                return
            if reply.status != "completed":
                raise VoiceError(
                    "native_audio_interrupted",
                    "Native voice generation was interrupted.",
                )
            if not verified or not reply.frames or reply.first_audio is None:
                raise VoiceError(
                    "native_audio_unverified",
                    "Voice provider did not speak the approved reply exactly.",
                )
            yield NativeTiming(
                provider_first_audio_ms=round(
                    (reply.first_audio - reply.started) * 1000
                ),
                verification_ms=round((monotonic() - reply.first_audio) * 1000),
                usage=reply.usage,
            )
            for part in reply.frames:
                yield part
        except TimeoutError:
            raise VoiceError(
                "native_audio_interrupted", "Native voice generation was interrupted."
            ) from None
        finally:
            if self._native is reply:
                reply.abandoned = True
            reply.frames.clear()

    def _track_response(self, event: dict[str, object]) -> bool:
        # Only this socket's reader receives provider messages. During a
        # requested reply, the next response owns that request. An intervening
        # VAD speech start retires it before any PCM can be verified.
        reply = self._native
        if reply is None:
            kind = event["type"]
            response = _object(event.get("response"))
            if kind == "response.created":
                if self._proposal_id != "":
                    return True  # Responses without a request cannot own a caller turn.
                self._proposal_id = _string(response.get("id"))
                return not self._proposal_id
            if kind == "response.function_call_arguments.done":
                return (
                    not self._proposal_id
                    or event.get("response_id") != self._proposal_id
                )
            if (
                kind == "response.done"
                and self._proposal_id
                and response.get("id") == self._proposal_id
            ):
                self._proposal_id = None
                self._proposal_item = None
                self._response_idle.set()
            return False
        kind = event["type"]
        if kind == "input_audio_buffer.speech_started":
            active = not reply.abandoned
            reply.abandoned = True
            reply.frames.clear()
            if reply.stream is not None and active:
                reply.stream.put_nowait(None)
            return False
        response = _object(event.get("response"))
        if kind == "response.created":
            response_id = _string(response.get("id"))
            if not reply.response_id:
                reply.response_id = response_id
            elif reply.response_id != response_id:
                reply.invalid = True
            return True
        if kind == "response.function_call_arguments.done":
            reply.invalid = True
            return True
        if not reply.response_id:
            return False
        if kind == "response.done" and response.get("id") == reply.response_id:
            self._native = None
            self._response_idle.set()
            reply.usage = _usage(event)
            reply.status = _string(response.get("status"))
            if (
                self.trace_synthetic
                and self._log is not None
                and reply.transcript is None
            ):
                # Some replies carry a transcript only in the terminal snapshot.
                output = response.get("output")
                for item in output if isinstance(output, list) else []:
                    content = _object(item).get("content")
                    for part in content if isinstance(content, list) else []:
                        transcript = _object(part).get("transcript")
                        if isinstance(transcript, str):
                            self._log.info(
                                "voice.synthetic_transcript",
                                event_type="response.done",
                                item_id=_string(_object(item).get("id")),
                                response_id=reply.response_id,
                                transcript=redact(transcript[:12000]),
                            )
            if reply.stream is not None:
                if not reply.abandoned:
                    reply.stream.put_nowait(None)
            elif not reply.verified.done():
                reply.verified.set_result(
                    not reply.abandoned
                    and not reply.invalid
                    and reply.status == "completed"
                    and _verified_transcript(reply, response)
                )
            return False  # Include the finished response in inference accounting.
        if event.get("response_id") != reply.response_id:
            return False
        if reply.abandoned:
            return True
        if kind in {"response.audio.delta", "response.audio_transcript.done"}:
            item = _string(event.get("item_id"))
            output_index = event.get("output_index")
            content_index = event.get("content_index")
            if (
                not item
                or type(output_index) is not int
                or type(content_index) is not int
            ):
                reply.invalid = True
                return True
            content = (item, output_index, content_index)
            if reply.content is not None and reply.content != content:
                reply.invalid = True
                return True
            reply.content = content
        if kind == "response.audio.delta":
            pcm = _decode_pcm(event)
            reply.audio_bytes += len(pcm)
            if (
                reply.audio_bytes > MAX_NATIVE_AUDIO_BYTES
                or len(reply.frames) >= MAX_NATIVE_AUDIO_FRAMES
            ):
                raise VoiceError(
                    "native_audio_limit",
                    "Voice provider exceeded the reply audio limit.",
                )
            if reply.first_audio is None:
                reply.first_audio = monotonic()
            if reply.stream is None:
                reply.frames.append(pcm)
            elif not reply.invalid:
                if reply.stream.qsize() >= MAX_NATIVE_AUDIO_FRAMES:
                    raise VoiceError(
                        "native_audio_limit",
                        "Voice provider exceeded the reply audio limit.",
                    )
                reply.stream.put_nowait(pcm)
        elif kind == "response.audio_transcript.done":
            if reply.transcript is not None:
                reply.invalid = True
            reply.transcript = _string(event.get("transcript"), MAX_APPROVED_CHARACTERS)
        return True

    async def events(self) -> AsyncGenerator[ProviderEvent]:
        try:
            while True:
                raw = await _receive(self._socket)
                if self._log is not None:
                    if self.trace_synthetic and raw["type"] in {
                        "response.audio_transcript.done",
                        "conversation.item.input_audio_transcription.completed",
                    }:
                        self._log.info(
                            "voice.synthetic_transcript",
                            event_type=raw["type"],
                            item_id=_string(raw.get("item_id")),
                            response_id=_string(raw.get("response_id")) or None,
                            transcript=redact(_string(raw.get("transcript"), 12000)),
                        )
                    self._report_event(raw)
                if not self._track_response(raw):
                    if (
                        raw["type"] == "response.created"
                        and self._proposal_id
                        and self._proposal_item
                    ):
                        event = ResponseStarted(self._proposal_id, self._proposal_item)
                    else:
                        event = normalize_event(raw)
                    if event is not None:
                        yield event
        except (OSError, WebSocketException, TimeoutError):
            raise VoiceError(
                "provider_disconnected", "Voice provider connection was interrupted."
            ) from None

    def _report_event(self, event: dict[str, object]) -> None:
        logger = self._log
        kind = event["type"]
        if logger is None or not isinstance(kind, str) or kind not in LIFECYCLE_EVENTS:
            return
        response = _object(event.get("response"))
        item = _string(event.get("item_id"))
        response_id = _string(response.get("id") or event.get("response_id"))
        status = _string(response.get("status"))
        logger.info(
            "voice.provider_event",
            event_type=kind,
            turn_id="speech-" + sha256(item.encode()).hexdigest() if item else None,
            response_id=sha256(response_id.encode()).hexdigest()
            if response_id
            else None,
            status=status
            if status in {"completed", "cancelled", "failed", "incomplete"}
            else None,
            usage=_usage(event) if kind == "response.done" else None,
        )


@dataclass
class NativeReply:
    text: str
    verified: asyncio.Future[bool]
    started: float = field(default_factory=monotonic)
    response_id: str = ""
    status: str = ""
    transcript: str | None = None
    first_audio: float | None = None
    stream: asyncio.Queue[bytes | None] | None = None
    frames: list[bytes] = field(default_factory=list)
    audio_bytes: int = 0
    content: tuple[str, int, int] | None = None
    usage: dict[str, int] = field(default_factory=dict)
    abandoned: bool = False
    invalid: bool = False


def _verified_transcript(reply: NativeReply, response: dict[str, object]) -> bool:
    expected = _speech_words(reply.text)
    if not expected or reply.content is None:
        return False
    if reply.transcript is not None and _speech_words(reply.transcript) != expected:
        return False
    output = response.get("output")
    if not output:
        return reply.transcript is not None
    item_id, output_index, content_index = reply.content
    # A terminal audio snapshot is usable only for the exact buffered PCM
    # content. Text and results from other output items cannot verify it.
    if not isinstance(output, list) or not 0 <= output_index < len(output):
        return False
    item = _object(output[output_index])
    content = item.get("content")
    if (
        item.get("id") != item_id
        or item.get("type") != "message"
        or item.get("role") != "assistant"
        or not isinstance(content, list)
        or not 0 <= content_index < len(content)
    ):
        return False
    part = _object(content[content_index])
    if part.get("type") != "audio":
        return False
    transcript = part.get("transcript")
    if transcript is None:
        return reply.transcript is not None
    return _speech_words(_string(transcript, MAX_APPROVED_CHARACTERS)) == expected


def _speech_words(text: str) -> str:
    # Ignore typography around otherwise unchanged words. Preserve notation
    # inside words/numbers so punctuation cannot hide model alterations.
    text = normalize("NFC", text).casefold().replace("’", "'")
    words = (word.strip('!,?।॥:;"“”()').rstrip(".") for word in text.split())
    return " ".join(filter(None, words))


def _decode_pcm(event: dict[str, object]) -> bytes:
    delta = _string(event.get("delta"), MAX_OUTPUT_FRAME * 2)
    try:
        pcm = b64decode(delta, validate=True)
    except Base64Error:
        raise VoiceError(
            "provider_protocol", "Voice provider returned invalid audio."
        ) from None
    if not 0 < len(pcm) <= MAX_OUTPUT_FRAME or len(pcm) % 2:
        raise VoiceError(
            "provider_protocol", "Voice provider returned an invalid audio frame."
        )
    return pcm


async def run_voice(
    ws: Browser,
    engine: Session,
    definition: AgentDefinition,
    settings: Settings,
    *,
    voice_override: str | None = None,
) -> None:
    if settings.empiriolabs_api_key is None:
        raise VoiceError("provider_unavailable", "Voice provider is unavailable.")
    model = definition.model or settings.empirio_model
    voice = voice_override or definition.voice or settings.empirio_voice
    if (
        definition.model_provider not in {None, "empirio", "empiriolabs"}
        or model not in QWEN.ids
    ):
        raise VoiceError(
            "unsupported_model", "The published agent uses an unsupported voice model."
        )
    key = settings.empiriolabs_api_key.get_secret_value()
    language = definition.language
    start = monotonic()
    tools: list[dict[str, object]] = [
        {
            "type": "function",
            "name": name,
            "description": description,
            "parameters": schema.model_json_schema(),
        }
        for name, schema in engine.permitted_tools.items()
        if (description := TOOL_DESCRIPTIONS.get(name))
    ]
    for tool in tools:
        if tool["name"] in {"verify_customer", "offer_response"}:
            parameters = engine.permitted_tools[str(tool["name"])].model_json_schema()
            parameters["properties"]["evidence"] = {
                "type": "string",
                "description": "Quote the entire latest caller answer in its original language. "
                "Only propose a decision if it explicitly answers the pending question. "
                "Abstain on hedges, contradictions, quoted speech or unrelated answers.",
            }
            parameters["required"] = [*parameters.get("required", []), "evidence"]
            tool["parameters"] = parameters
    deadline = asyncio.timeout(engine.seconds_remaining)
    log = (
        structlog.get_logger().bind(session_id=str(engine.id))
        if settings.app_env == "development"
        else None
    )
    try:
        async with deadline:
            async with _connect(model, key) as socket:
                realtime = EmpirioRealtime(socket, QWEN, logger=log)
                realtime.trace_synthetic = (
                    log is not None
                    and settings.voice_trace_synthetic_demo
                    and engine.organization == "public-aangan-demo"
                )
                await realtime.initialize(
                    initial_instructions(engine), tools, language, voice
                )
                await run_conversation(
                    ws,
                    engine,
                    definition,
                    realtime,
                    realtime,
                    model=model,
                    voice=voice,
                    connect_ms=round((monotonic() - start) * 1000),
                    max_inference_tokens=settings.voice_max_inference_tokens,
                    diagnostics=log is not None,
                    trace_synthetic=realtime.trace_synthetic,
                    stream_checklist=engine.organization == "public-aangan-demo",
                )
    except TimeoutError:
        if not deadline.expired():
            raise VoiceError(
                "provider_timeout", "Voice provider did not respond in time."
            ) from None
        engine.close("timeout")
        async with asyncio.timeout(1):
            await ws.send_json(
                {"type": "ended", "reason": "timeout", "outcome": engine.state.outcome}
            )
    except (OSError, WebSocketException):
        raise VoiceError(
            "provider_disconnected", "Voice provider connection was interrupted."
        ) from None
    finally:
        if log is not None:
            log.info("voice.provider_closed")


TOOL_DESCRIPTIONS = {
    "verify_customer": "Record the user's explicit answer to the identity question.",
    "offer_response": "Record the user's explicit interest or decline.",
    "accept_cap": "Record the user's explicit acceptance or rejection of the offered cap.",
    "collect_information": "Propose facts stated in the latest user utterance. Mark uncertain facts unconfirmed and explicit corrections with correction=true. Use integer rupees for amounts and years for tenure. LAP categories: residential/commercial/industrial/agricultural, sole/joint, salaried/self-employed, bank/cash/mixed.",
    "handoff": "Request the configured handoff only after the application says the session is ready.",
    "schedule_callback": "Record a callback time the user explicitly requests. This demonstration does not initiate a call.",
    "request_transfer": "Request a review for an existing loan or EMI reduction, if the user says so.",
    "search_knowledge": "Look up a factual question under the published version's knowledge.",
    "end_session": "End the session when the customer explicitly asks to end the call.",
}
