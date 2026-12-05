"""EmpirioLabs beta realtime sockets and normalized PCM16 audio."""

import asyncio
import json
import logging
import re
from base64 import b64decode, b64encode
from binascii import Error as Base64Error
from collections.abc import AsyncGenerator, Iterator, Mapping
from time import monotonic
from typing import Protocol
from urllib.parse import urlencode

import structlog
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus, WebSocketException

from baka_chan.agents.schemas import AgentDefinition, DefinitionModel
from baka_chan.core.config import Settings
from baka_chan.engine.session import Session
from baka_chan.policies.prompt import (
    DEMO_CUSTOMER,
    TOOL_DESCRIPTIONS,
    voice_instructions,
)
from baka_chan.policies.voice import redact
from baka_chan.voice.conversation import run_conversation
from baka_chan.voice.protocol import (
    AssistantTranscript,
    AudioFrame,
    CaptureEvent,
    ProviderEvent,
    ResponseDone,
    ResponseStarted,
    SpeechStarted,
    SpeechStopped,
    ToolCall,
    Transcript,
    VoiceError,
    VoiceTransport,
)
from baka_chan.voice.voices import QWEN_VOICE_NAMES

ENDPOINT = "wss://api.empiriolabs.ai/v1/realtime"
DEFAULT_MODEL = "qwen3-8-omni-flash-realtime"
TURN_DETECTION = "server_vad"
TURN_SILENCE_MS = 600
NETWORK_TIMEOUT = 8
MAX_PROVIDER_MESSAGE = 131_072
MAX_OUTPUT_FRAME = 48_000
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
    "response.audio_transcript.done",
    "response.output_audio_transcript.done",
    "response.function_call_arguments.done",
    "response.output_item.done",
    "response.done",
}
LOGGER = logging.getLogger("baka_chan.voice.provider")
# websockets debug traces include authorization and audio frames.
LOGGER.setLevel(logging.CRITICAL)


class Capabilities:
    def __init__(
        self,
        ids: tuple[str, ...],
        input_formats: tuple[str, ...],
        output_formats: tuple[str, ...],
        transcription: str,
    ):
        self.ids = ids
        self.input_formats = input_formats
        self.output_formats = output_formats
        self.transcription = transcription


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
    return _decode_event(await ws.recv())


def _diagnostic_error_label(value: object) -> str | None:
    if value is None:
        return None
    if (
        isinstance(value, str)
        and re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,63}", value)
        and not re.search(r"(?i)(?:sk[_-]|ek[_-]|bearer|token[_-])", value)
        and redact(value) == value
    ):
        return value
    return "unrecognized"


def _decode_event(raw: str | bytes) -> dict[str, object]:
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
        error = _object(event.get("error"))
        # Provider errors can be rejected commands or fatal session failures.
        # Preserve only bounded protocol identifiers, never the raw message,
        # arguments, transcript or audio. Unknown errors still fail safely.
        structlog.get_logger().warning(
            "voice.provider_rejected_event",
            provider_code=_diagnostic_error_label(error.get("code")),
            provider_type=_diagnostic_error_label(error.get("type")),
            provider_param=_diagnostic_error_label(error.get("param")),
            provider_event_id_hash=_identifier(_string(event.get("event_id")))
            if _string(event.get("event_id"))
            else None,
            rejected_event_id_hash=_identifier(_string(error.get("event_id")))
            if _string(error.get("event_id"))
            else None,
        )
        if error.get("code") == "insufficient_credits":
            raise VoiceError(
                "provider_usage_limit", "Voice provider reached its usage limit."
            )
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


def _tool_call(response_id: str, item: dict[str, object]) -> ToolCall | None:
    call_id = _string(item.get("call_id"))
    name = _string(item.get("name"))
    if call_id and name:
        return ToolCall(
            response_id, call_id, name, _string(item.get("arguments"), 12_000)
        )
    return None


def _completed_tool_calls(
    event: dict[str, object], response_id: str
) -> Iterator[ToolCall]:
    output = _object(event.get("response")).get("output")
    if not isinstance(output, list):
        return
    for value in output:
        item = _object(value)
        if item.get("type") == "function_call" and item.get("status") in (
            None,
            "completed",
        ):
            if call := _tool_call(response_id, item):
                yield call


def normalize_event(
    event: dict[str, object], *, received_at: float | None = None
) -> ProviderEvent | None:
    kind = event["type"]
    item = _string(event.get("item_id"))
    if kind == "input_audio_buffer.speech_started" and item:
        return SpeechStarted(item)
    if (
        kind in {"input_audio_buffer.speech_stopped", "input_audio_buffer.committed"}
        and item
    ):
        return SpeechStopped(
            item, received_at, committed=kind == "input_audio_buffer.committed"
        )
    if kind in {
        "conversation.item.input_audio_transcription.completed",
        "conversation.item.input_audio_transcription.failed",
    }:
        if not item:
            return None
        text = _string(event.get("transcript"), 2048)
        return Transcript(
            item,
            text.strip(),
            True,
            kind == "conversation.item.input_audio_transcription.failed",
            _string(event.get("language"), 24) or None,
        )
    response = _object(event.get("response"))
    response_id = _string(event.get("response_id")) or _string(response.get("id"))
    if kind == "response.created":
        return ResponseStarted(response_id, received_at) if response_id else None
    if kind in {"response.audio.delta", "response.output_audio.delta"}:
        if not response_id:
            return None
        return AudioFrame(response_id, _decode_pcm(event), received_at)
    if kind in {
        "response.audio_transcript.done",
        "response.output_audio_transcript.done",
    }:
        if not response_id:
            return None
        return AssistantTranscript(
            response_id,
            _string(event.get("transcript"), 12_000),
            item or None,
            (index if type(index := event.get("content_index")) is int else None),
        )
    if kind == "response.function_call_arguments.done":
        # The realtime contract guarantees call_id/name/arguments but does not
        # always include response_id. Keep the call and associate it with the
        # active response in the conversation rather than dropping it.
        return _tool_call(response_id, event)
    if kind == "response.output_item.done" and response_id:
        output_item = _object(event.get("item"))
        if (
            output_item.get("type") == "function_call"
            and output_item.get("status") == "completed"
        ):
            return _tool_call(response_id, output_item)
    if kind == "response.done":
        if not response_id:
            return None
        return ResponseDone(
            response_id,
            response.get("status") == "completed",
            _usage(event),
            failed=response.get("status") == "failed",
            received_at=received_at,
        )
    return None


def tool_parameters(name: str, schema: type[DefinitionModel]) -> dict[str, object]:
    """Return a compact function schema the realtime provider can echo."""
    if name != "collect_information":
        return schema.model_json_schema()
    # Pydantic's nested $defs/patternProperties schema is valid JSON Schema but
    # gives small realtime tool-callers little room for error. Keep the same
    # validation contract in a flat, provider-friendly shape. The backend still
    # validates every answer with the Pydantic model.
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["answers"],
        "properties": {
            "answers": {
                "type": "object",
                "description": (
                    "Map each configured screening field key to one answer. Submit "
                    "all clearly stated facts from the latest caller turn together."
                ),
                "additionalProperties": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["value", "confirmed"],
                    "properties": {
                        "value": {
                            "type": ["boolean", "integer", "number", "string"],
                            "description": (
                                "Integer rupees for amounts, whole years for tenure, "
                                "and a supported category for category fields."
                            ),
                        },
                        "confirmed": {"type": "boolean"},
                        "correction": {"type": "boolean", "default": False},
                    },
                },
            }
        },
    }


def schema_summary(tools: list[dict[str, object]]) -> list[dict[str, object]]:
    summary: list[dict[str, object]] = []
    for tool in tools:
        parameters = _object(tool.get("parameters"))
        properties = parameters.get("properties")
        summary.append(
            {
                "name": tool.get("name")
                if isinstance(tool.get("name"), str)
                else "unknown",
                "properties": len(properties) if isinstance(properties, dict) else 0,
                "flat": "$defs" not in parameters,
            }
        )
    return summary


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
        self.trace_synthetic = False
        self._log = logger

    async def initialize(
        self,
        instructions: str,
        tools: list[dict[str, object]],
        language: str,
        voice: str,
    ) -> None:
        started = monotonic()
        _validate_audio(await _expect(self._socket, "session.created"), self._caps)
        created_at = monotonic()
        transcription = {"model": self._caps.transcription}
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
                    "tool_choice": "auto" if tools else "none",
                    "tools": tools,
                    "turn_detection": {
                        "type": TURN_DETECTION,
                        "create_response": True,
                        "silence_duration_ms": TURN_SILENCE_MS,
                    },
                    "input_audio_transcription": transcription,
                    "max_response_output_tokens": 800,
                },
            }
        )
        updated = await _expect(self._socket, "session.updated")
        if self._log is not None:
            self._log.info(
                "voice.provider_initialization_timing",
                session_created_ms=round((created_at - started) * 1000),
                session_update_ms=round((monotonic() - created_at) * 1000),
            )
        _validate_audio(updated, self._caps)
        turn_detection = _object(updated.get("turn_detection"))
        if (
            updated.get("modalities") != ["text", "audio"]
            or updated.get("voice") != voice
            or turn_detection.get("type") != TURN_DETECTION
            or turn_detection.get("create_response") is False
        ):
            raise VoiceError(
                "unsupported_capabilities",
                "Voice provider did not enable the requested native audio settings.",
            )
        if self._log is not None:
            returned_tools = updated.get("tools")
            requested_names = {
                name for tool in tools if isinstance(name := tool.get("name"), str)
            }
            acknowledged_names = (
                {
                    name
                    for tool in returned_tools
                    if isinstance(name := _object(tool).get("name"), str)
                }
                if isinstance(returned_tools, list)
                else None
            )
            self._log.info(
                "voice.provider_configured",
                protocol="realtime=v1",
                model=updated["model"],
                voice=voice if voice in QWEN_VOICE_NAMES else "custom",
                input_audio_format=updated["input_audio_format"],
                output_audio_format=updated["output_audio_format"],
                input_sample_rate=16000,
                output_sample_rate=24000,
                vad=TURN_DETECTION,
                silence_duration_ms=turn_detection["silence_duration_ms"]
                if type(turn_detection.get("silence_duration_ms")) is int
                else None,
                automatic_response=True,
                transcription_model=self._caps.transcription,
                instructions_acknowledged=(
                    updated["instructions"] == instructions
                    if isinstance(updated.get("instructions"), str)
                    else None
                ),
                requested_tool_count=len(requested_names),
                acknowledged_tool_count=(
                    len(acknowledged_names) if acknowledged_names is not None else None
                ),
                tools_acknowledged=(
                    acknowledged_names == requested_names
                    if acknowledged_names is not None
                    else None
                ),
                tool_choice_requested="auto" if tools else "none",
                tool_choice_acknowledged=(
                    updated.get("tool_choice") == ("auto" if tools else "none")
                    if isinstance(updated.get("tool_choice"), str)
                    else None
                ),
                transcription_hint=transcription.get("language"),
                transcription_hint_acknowledged=(
                    _object(updated.get("input_audio_transcription")).get("language")
                    == transcription["language"]
                    if "language" in transcription
                    else None
                ),
            )
        returned_tools = updated.get("tools")
        if isinstance(returned_tools, list):
            requested_names = {
                name for tool in tools if isinstance(name := tool.get("name"), str)
            }
            acknowledged_names = {
                name
                for tool in returned_tools
                if isinstance(name := _object(tool).get("name"), str)
            }
            if not requested_names <= acknowledged_names:
                raise VoiceError(
                    "unsupported_capabilities",
                    "Voice provider did not acknowledge the requested tools.",
                )

    async def _send(self, payload: Mapping[str, object]) -> None:
        started = monotonic()
        async with self._write_lock:
            locked_at = monotonic()
            try:
                await _send(self._socket, payload)
            except TimeoutError:
                raise VoiceError(
                    "provider_timeout", "Voice provider did not respond in time."
                ) from None
            except (OSError, WebSocketException):
                raise VoiceError(
                    "provider_disconnected",
                    "Voice provider connection was interrupted.",
                ) from None
            finally:
                total_ms = (monotonic() - started) * 1000
                if total_ms >= 250:
                    # Separate waiting for the shared writer from the socket
                    # write itself so congestion has one identifiable cause.
                    (self._log or structlog.get_logger()).warning(
                        "voice.provider_write_slow",
                        type=payload.get("type"),
                        lock_wait_ms=round((locked_at - started) * 1000),
                        send_ms=round((monotonic() - locked_at) * 1000),
                        total_ms=round(total_ms),
                    )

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

    async def create_response(
        self, *, instructions: str | None = None, tool_choice: str = "auto"
    ) -> None:
        response: dict[str, object] = {
            "modalities": ["text", "audio"],
            "tool_choice": tool_choice,
        }
        if instructions is not None:
            response["instructions"] = instructions
        await self._send({"type": "response.create", "response": response})

    # EmpirioLabs Qwen cancels on caller speech. Its endpoint rejects
    # response.cancel and conversation.item.truncate as unsupported.

    async def events(self) -> AsyncGenerator[ProviderEvent]:
        diagnostics: asyncio.Queue[dict[str, object]] = asyncio.Queue(maxsize=32)
        worker = (
            asyncio.create_task(self.report_events(diagnostics))
            if self._log is not None
            else None
        )
        try:
            while True:
                message = await self._socket.recv()
                received_at = monotonic()
                raw = _decode_event(message)
                event = normalize_event(raw, received_at=received_at)
                if (
                    worker is not None
                    and raw["type"] in LIFECYCLE_EVENTS
                    and not diagnostics.full()
                ):
                    diagnostics.put_nowait(raw)
                if event is not None:
                    if isinstance(event, ResponseDone) and event.success:
                        # Qwen repeats completed function items in response.done.
                        # Dispatch before completion so a missing arguments event
                        # cannot make the runtime skip a tool or its continuation.
                        for call in _completed_tool_calls(raw, event.id):
                            yield call
                    yield event
        except (OSError, WebSocketException, TimeoutError):
            raise VoiceError(
                "provider_disconnected", "Voice provider connection was interrupted."
            ) from None
        finally:
            if worker is not None:
                worker.cancel()
                await asyncio.gather(worker, return_exceptions=True)

    async def report_events(self, queue: asyncio.Queue[dict[str, object]]) -> None:
        while True:
            event = await queue.get()
            await asyncio.to_thread(self._report_event, event)

    def _report_event(self, event: dict[str, object]) -> None:
        logger = self._log
        kind = event["type"]
        if logger is None or not isinstance(kind, str) or kind not in LIFECYCLE_EVENTS:
            return
        if self.trace_synthetic and kind in {
            "response.audio_transcript.done",
            "response.output_audio_transcript.done",
            "conversation.item.input_audio_transcription.completed",
        }:
            logger.info(
                "voice.synthetic_transcript",
                event_type=kind,
                item_id=_identifier(_string(event.get("item_id"))),
                response_id=_identifier(_string(event.get("response_id"))),
                transcript=redact(_string(event.get("transcript"), 12_000)),
            )
        response = _object(event.get("response"))
        item = _string(event.get("item_id"))
        response_id = _string(response.get("id") or event.get("response_id"))
        status = _string(response.get("status"))
        logger.info(
            "voice.provider_event",
            event_type=kind,
            turn_id="speech-" + _identifier(item) if item else None,
            response_id=_identifier(response_id) if response_id else None,
            status=status
            if status in {"completed", "cancelled", "failed", "incomplete"}
            else None,
            usage=_usage(event) if kind == "response.done" else None,
        )


def _identifier(value: str) -> str:
    from hashlib import sha256

    return sha256(value.encode()).hexdigest()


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
    transport: VoiceTransport,
    engine: Session,
    definition: AgentDefinition,
    settings: Settings,
    *,
    voice_override: str | None = None,
    public_demo: bool = False,
    capture: CaptureEvent | None = None,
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
            "parameters": tool_parameters(name, schema),
        }
        for name, schema in engine.permitted_tools.items()
        if (description := TOOL_DESCRIPTIONS.get(name))
    ]
    deadline = asyncio.timeout(engine.seconds_remaining)
    log = (
        structlog.get_logger().bind(session_id=str(engine.id))
        if settings.app_env == "development"
        else None
    )
    if log is not None:
        log.info("voice.tool_schemas", tools=schema_summary(tools))
    try:
        async with deadline:
            async with _connect(model, key) as socket:
                if log is not None:
                    log.info(
                        "voice.provider_socket_connected",
                        elapsed_ms=round((monotonic() - start) * 1000),
                    )
                realtime = EmpirioRealtime(socket, QWEN, logger=log)
                realtime.trace_synthetic = (
                    log is not None
                    and settings.voice_trace_synthetic_demo
                    and engine.organization == "public-aangan-demo"
                )
                await realtime.initialize(
                    voice_instructions(
                        definition,
                        engine.permitted_tools,
                        customer_name=engine.customer_name or DEMO_CUSTOMER,
                        inbound=engine.channel == "phone",
                    ),
                    tools,
                    language,
                    voice,
                )
                await run_conversation(
                    transport,
                    engine,
                    definition,
                    realtime,
                    model=model,
                    voice=voice,
                    connect_ms=round((monotonic() - start) * 1000),
                    max_inference_tokens=settings.voice_max_inference_tokens,
                    diagnostics=log is not None or engine.channel == "phone",
                    trace_synthetic=realtime.trace_synthetic,
                    public_demo=public_demo,
                    capture=capture,
                )
    except TimeoutError:
        if not deadline.expired():
            raise VoiceError(
                "provider_timeout", "Voice provider did not respond in time."
            ) from None
        engine.close("timeout")
        async with asyncio.timeout(1):
            await transport.notify(
                "ended", reason="timeout", outcome=engine.state.outcome
            )
    except InvalidStatus as exc:
        if exc.response.status_code == 402:
            raise VoiceError(
                "provider_usage_limit", "Voice provider reached its usage limit."
            ) from None
        if exc.response.status_code == 429:
            raise VoiceError(
                "provider_rate_limited", "Voice service is busy. Try again shortly."
            ) from None
        raise VoiceError(
            "provider_disconnected", "Voice provider connection was interrupted."
        ) from None
    except (OSError, WebSocketException):
        raise VoiceError(
            "provider_disconnected", "Voice provider connection was interrupted."
        ) from None
    finally:
        if log is not None:
            log.info("voice.provider_closed")
