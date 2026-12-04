"""Normalized voice events and the contract consumed by the session runner."""

from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass
from typing import Protocol

type CaptureEvent = Callable[[str, dict[str, object]], None]


class VoiceError(RuntimeError):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


class TransportClosed(Exception):
    """A transport write encountered a closed connection."""


@dataclass(frozen=True)
class SpeechStarted:
    item: str


@dataclass(frozen=True)
class SpeechStopped:
    item: str
    received_at: float | None = None
    committed: bool = False


@dataclass(frozen=True)
class Transcript:
    item: str
    text: str
    final: bool
    failed: bool = False
    language: str | None = None


@dataclass(frozen=True)
class ResponseStarted:
    id: str
    received_at: float | None = None


@dataclass(frozen=True)
class AudioFrame:
    id: str
    pcm: bytes
    received_at: float | None = None


@dataclass(frozen=True)
class AssistantTranscript:
    id: str
    text: str
    item: str | None = None
    content_index: int | None = None


@dataclass(frozen=True)
class ToolCall:
    response: str
    id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class ResponseDone:
    id: str
    success: bool
    usage: dict[str, int]
    failed: bool = False
    received_at: float | None = None


@dataclass(frozen=True)
class ToolsFinished:
    response: str


@dataclass(frozen=True)
class TransportInterrupt:
    pass


@dataclass(frozen=True)
class TransportEnd:
    pass


@dataclass(frozen=True)
class TransportDisconnected:
    pass


@dataclass(frozen=True)
class PlaybackDone:
    pass


@dataclass(frozen=True)
class InferenceLimit:
    response: str


@dataclass(frozen=True)
class DemoDeadline:
    warning: bool


@dataclass(frozen=True)
class PlaybackDrained:
    id: int


@dataclass(frozen=True)
class SilenceElapsed:
    id: int


@dataclass(frozen=True)
class ReplyDeadline:
    generation: int


type ProviderEvent = (
    SpeechStarted
    | SpeechStopped
    | Transcript
    | ResponseStarted
    | AudioFrame
    | AssistantTranscript
    | ToolCall
    | ResponseDone
)
type VoiceEvent = (
    ProviderEvent
    | TransportInterrupt
    | TransportEnd
    | TransportDisconnected
    | PlaybackDone
    | DemoDeadline
    | PlaybackDrained
    | SilenceElapsed
    | ReplyDeadline
    | InferenceLimit
    | ToolsFinished
    | VoiceError
)


class Realtime(Protocol):
    def events(self) -> AsyncGenerator[ProviderEvent]: ...
    async def audio(self, pcm: bytes) -> None: ...
    async def create_response(
        self, *, instructions: str | None = None, tool_choice: str = "auto"
    ) -> None: ...
    async def result(self, call_id: str, result: dict[str, object]) -> None: ...


@dataclass(frozen=True)
class InputAudio:
    pcm: bytes


type TransportInput = (
    InputAudio
    | TransportInterrupt
    | TransportEnd
    | TransportDisconnected
    | PlaybackDrained
)


class VoiceTransport(Protocol):
    """One admitted session. PCM16 mono at 16 kHz in and 24 kHz out."""

    async def receive(self) -> TransportInput: ...
    async def send_audio(self, pcm: bytes) -> None: ...
    async def playback_started(self, turn_id: str | None) -> None: ...
    async def playback_finished(
        self, turn_id: str | None, receipt: int | None
    ) -> None: ...
    async def cancel_playback(self, *, speech_started: bool) -> None: ...
    async def notify(self, kind: str, **data: object) -> None: ...
