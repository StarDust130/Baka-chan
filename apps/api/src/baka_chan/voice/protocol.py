"""Normalized voice events and the contract consumed by the session runner."""

from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Protocol

from starlette.types import Message


class VoiceError(RuntimeError):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class SpeechStarted:
    item: str


@dataclass(frozen=True)
class SpeechStopped:
    item: str


@dataclass(frozen=True)
class Transcript:
    item: str
    text: str
    final: bool


@dataclass(frozen=True)
class ResponseStarted:
    id: str
    item: str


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


@dataclass(frozen=True)
class BrowserInterrupt:
    pass


@dataclass(frozen=True)
class BrowserEnd:
    pass


@dataclass(frozen=True)
class BrowserDisconnected:
    pass


@dataclass(frozen=True)
class PlaybackDone:
    pass


@dataclass(frozen=True)
class InferenceLimit:
    pass


@dataclass(frozen=True)
class NativeTiming:
    provider_first_audio_ms: int
    verification_ms: int
    usage: dict[str, int]
    transcript: str | None = None


type ProviderEvent = (
    SpeechStarted
    | SpeechStopped
    | Transcript
    | ResponseStarted
    | ToolCall
    | ResponseDone
)
type VoiceEvent = (
    ProviderEvent
    | BrowserInterrupt
    | BrowserEnd
    | BrowserDisconnected
    | PlaybackDone
    | InferenceLimit
    | VoiceError
)


class Realtime(Protocol):
    def events(self) -> AsyncGenerator[ProviderEvent]: ...
    async def audio(self, pcm: bytes) -> None: ...
    async def request_proposal(self, item: str) -> None: ...
    async def result(self, call_id: str, result: dict[str, object]) -> None: ...
    async def instructions(self, text: str) -> None: ...
    async def cancel(self, response_id: str) -> None: ...


class ApprovedSpeech(Protocol):
    def speak(
        self, text: str, *, conversational: bool = False
    ) -> AsyncGenerator[bytes | NativeTiming]: ...


class Browser(Protocol):
    async def receive(self) -> Message: ...
    async def send_json(self, payload: dict[str, object], /) -> None: ...
    async def send_bytes(self, payload: bytes, /) -> None: ...
