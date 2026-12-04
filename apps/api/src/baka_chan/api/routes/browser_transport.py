"""Translate the existing browser WebSocket protocol to session events."""

import asyncio
import json
from time import monotonic
from typing import Protocol

from starlette.types import Message
from starlette.websockets import WebSocketDisconnect

from baka_chan.voice.conversation import MAX_RESPONSES, SOCKET_TIMEOUT
from baka_chan.voice.protocol import (
    InputAudio,
    PlaybackDrained,
    TransportClosed,
    TransportDisconnected,
    TransportEnd,
    TransportInput,
    TransportInterrupt,
    VoiceError,
)


class BrowserSocket(Protocol):
    async def receive(self) -> Message: ...
    async def send_json(self, payload: dict[str, object], /) -> None: ...
    async def send_bytes(self, payload: bytes, /) -> None: ...


class BrowserTransport:
    def __init__(self, socket: BrowserSocket) -> None:
        self.socket = socket
        self.last_ping_at = float("-inf")
        self.write_lock = asyncio.Lock()

    async def receive(self) -> TransportInput:
        while True:
            try:
                frame = await self.socket.receive()
            except WebSocketDisconnect:
                return TransportDisconnected()
            if frame["type"] == "websocket.disconnect":
                return TransportDisconnected()
            if (pcm := frame.get("bytes")) is not None:
                return InputAudio(pcm)
            raw = frame.get("text")
            if not raw or len(raw) > 128:
                raise VoiceError("invalid_message", "Voice control message is invalid.")
            try:
                command = json.loads(raw)
            except (ValueError, RecursionError):
                raise VoiceError(
                    "invalid_message", "Voice control message is invalid."
                ) from None
            if isinstance(command, dict) and command.keys() == {"type", "id"}:
                identifier = command["id"]
                if type(identifier) is int:
                    if command["type"] == "ping" and 0 <= identifier < 2**31:
                        now = monotonic()
                        if now - self.last_ping_at >= 1:
                            self.last_ping_at = now
                            async with asyncio.timeout(SOCKET_TIMEOUT):
                                await self.notify("pong", id=identifier)
                        continue
                    if (
                        command["type"] == "playback_drained"
                        and 0 < identifier <= MAX_RESPONSES
                    ):
                        return PlaybackDrained(identifier)
            if command == {"type": "end"}:
                return TransportEnd()
            if command == {"type": "interrupt"}:
                return TransportInterrupt()
            raise VoiceError("invalid_message", "Voice control message is invalid.")

    async def send_audio(self, pcm: bytes) -> None:
        async with self.write_lock:
            try:
                await self.socket.send_bytes(pcm)
            except WebSocketDisconnect as exc:
                raise TransportClosed from exc

    async def playback_started(self, turn_id: str | None) -> None:
        await self.notify("output_started", turn_id=turn_id)

    async def playback_finished(self, turn_id: str | None, receipt: int | None) -> None:
        if receipt is None:
            await self.notify("output_finished", turn_id=turn_id)
        else:
            await self.notify("output_finished", turn_id=turn_id, playback_id=receipt)

    async def cancel_playback(self, *, speech_started: bool) -> None:
        await self.notify("speech_started" if speech_started else "interrupted")

    async def notify(self, kind: str, **data: object) -> None:
        async with self.write_lock:
            try:
                await self.socket.send_json({"type": kind, **data})
            except WebSocketDisconnect as exc:
                raise TransportClosed from exc
