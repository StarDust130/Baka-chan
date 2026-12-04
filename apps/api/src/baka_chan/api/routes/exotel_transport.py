"""Exotel Voicebot wire adapter for the 16 kHz PCM profile."""

import asyncio
import base64
import hmac
import re
import struct
from time import monotonic
from uuid import uuid4

from fastapi import WebSocket, WebSocketDisconnect

from baka_chan.api.routes.exotel import (
    InvalidStream,
    numeric_value,
    receive,
    valid_id,
)
from baka_chan.voice.conversation import AudioRate
from baka_chan.voice.protocol import (
    CaptureEvent,
    InputAudio,
    PlaybackDrained,
    TransportClosed,
    TransportDisconnected,
    TransportInput,
    VoiceError,
)

PACKET_BYTES = 3200
MAX_PENDING_PACKETS = 12
MAX_PENDING_MARKS = 24
PLAYBACK_ACK_TIMEOUT = 3


class PcmDownsampler:
    """Convert 3 input samples to 2 using weighted sample averages."""

    def __init__(self) -> None:
        self.tail = b""

    def convert(self, pcm: bytes) -> bytes:
        data = self.tail + pcm
        end = len(data) // 6 * 6
        self.tail = data[end:]
        output = bytearray(end // 3 * 2)
        for index, (a, b, c) in enumerate(struct.iter_unpack("<hhh", data[:end])):
            struct.pack_into(
                "<hh", output, index * 4, (2 * a + b) // 3, (b + 2 * c) // 3
            )
        return bytes(output)

    def finish(self) -> bytes:
        if not self.tail:
            return b""
        samples = len(self.tail) // 2
        return self.convert(self.tail[-2:] * (3 - samples))[: samples * 2]


class ExotelTransport:
    def __init__(self, socket: WebSocket, stream: str, call: str, account: str):
        self.socket = socket
        self.stream = stream
        self.call = call
        self.account = account
        self.masked_caller: str | None = None
        self.capture: CaptureEvent | None = None
        self.resampler = PcmDownsampler()
        self.output = bytearray()
        self.pending: dict[str, int | None] = {}
        self.mark_times: dict[str, float] = {}
        self.pending_packets = 0
        self.capacity_changed = asyncio.Event()
        self.pending_high_water = self.stale_marks = self.cancelled_packets = 0
        self.sequence = 0
        self.prefix = uuid4().hex
        self.received_bytes = self.sent_bytes = self.acknowledged = self.clears = 0
        self.reason = "closed"
        self.input_rate = AudioRate(monotonic())
        self.first_packet_ms: int | None = None
        self.startup_task: asyncio.Task[None] | None = None

    def start_ingress(self) -> None:
        self.startup_task = asyncio.create_task(self._discard_startup_audio())

    async def _discard_startup_audio(self) -> None:
        while True:
            event = await self.receive()
            if isinstance(event, TransportDisconnected):
                raise TransportClosed()
            if isinstance(event, InputAudio) and not self.input_rate.consume(
                len(event.pcm), monotonic()
            ):
                raise VoiceError(
                    "audio_rate_limit", "Telephone audio exceeded the streaming rate."
                )

    async def finish_startup(self, *, propagate_error: bool = True) -> None:
        task = self.startup_task
        if task is not None:
            if not task.done():
                task.cancel()
            try:
                (result,) = await asyncio.gather(task, return_exceptions=True)
                if propagate_error and isinstance(result, Exception):
                    raise result
            finally:
                self.startup_task = None

    async def receive(self) -> TransportInput:
        try:
            while True:
                event = await receive(self.socket)
                if event.get("stream_sid") != self.stream:
                    raise InvalidStream("stream_sid_mismatch")
                kind = event.get("event")
                if kind == "stop":
                    stop = event.get("stop")
                    if (
                        not isinstance(stop, dict)
                        or stop.get("call_sid") != self.call
                        or stop.get("account_sid") != self.account
                    ):
                        raise InvalidStream("invalid_stop")
                    self.reason = "caller_stop"
                    return TransportDisconnected()
                if kind == "dtmf":
                    continue
                if kind == "mark":
                    mark = event.get("mark")
                    name = mark.get("name") if isinstance(mark, dict) else None
                    if isinstance(name, str) and name in self.pending:
                        receipt = self.pending.pop(name)
                        self.acknowledged += 1
                        self.mark_times.pop(name)
                        if receipt is None:
                            self.pending_packets -= 1
                        self.capacity_changed.set()
                        if receipt is not None:
                            return PlaybackDrained(receipt)
                    else:
                        self.stale_marks += 1
                    continue
                media = event.get("media")
                payload = media.get("payload") if isinstance(media, dict) else None
                if (
                    kind != "media"
                    or not isinstance(payload, str)
                    or len(payload) > 8536
                ):
                    raise InvalidStream("invalid_media")
                try:
                    pcm = base64.b64decode(payload, validate=True)
                except ValueError:
                    raise InvalidStream("invalid_base64") from None
                if not pcm or len(pcm) > 6400 or len(pcm) % 2:
                    raise InvalidStream("invalid_pcm_size")
                self.received_bytes += len(pcm)
                return InputAudio(pcm)
        except WebSocketDisconnect:
            self.reason = "caller_disconnect"
            return TransportDisconnected()
        except InvalidStream as exc:
            self.reason = exc.reason
            raise VoiceError("exotel_invalid_stream", exc.reason) from None

    async def _send(self, kind: str, **data: object) -> None:
        try:
            await self.socket.send_json(
                {"event": kind, "stream_sid": self.stream, **data}
            )
        except (WebSocketDisconnect, OSError) as exc:
            raise TransportClosed from exc

    async def wait_for_playback_capacity(self, pcm_bytes: int | None) -> None:
        # The runtime has one output writer. Wait before taking its write lock
        # so a caller interruption can clear the pending playback.
        buffered = len(self.output)
        samples = (len(self.resampler.tail) + (pcm_bytes or 0)) // 2
        if pcm_bytes is None:
            packets = int(bool(buffered or samples))
        else:
            packets = (buffered + samples // 3 * 4) // PACKET_BYTES
        marks = packets + int(pcm_bytes is None)
        try:
            async with asyncio.timeout(PLAYBACK_ACK_TIMEOUT):
                while (
                    self.pending_packets + packets > MAX_PENDING_PACKETS
                    or len(self.pending) + marks > MAX_PENDING_MARKS
                ):
                    self.capacity_changed.clear()
                    await self.capacity_changed.wait()
        except TimeoutError:
            self.socket.app.state.logger.warning(
                "exotel.voice.playback_stalled",
                packet_limit=MAX_PENDING_PACKETS,
                mark_limit=MAX_PENDING_MARKS,
                pending_marks=len(self.pending),
                estimated_pending_ms=self.pending_packets * 100,
                oldest_mark_ms=round(
                    (monotonic() - min(self.mark_times.values(), default=monotonic()))
                    * 1000
                ),
                clear_count=self.clears,
            )
            raise VoiceError(
                "exotel_playback_backpressure", "Exotel playback stalled."
            ) from None

    async def _mark(self, receipt: int | None) -> None:
        self.sequence += 1
        name = f"{self.prefix}-{self.sequence}"
        self.pending[name] = receipt
        self.mark_times[name] = monotonic()
        self.pending_packets += int(receipt is None)
        self.pending_high_water = max(self.pending_high_water, len(self.pending))
        await self._send("mark", mark={"name": name})

    async def _media(self, pcm: bytes) -> None:
        if self.pending_packets >= MAX_PENDING_PACKETS:
            raise VoiceError("exotel_playback_backpressure", "Exotel playback stalled.")
        await self._send("media", media={"payload": base64.b64encode(pcm).decode()})
        if self.first_packet_ms is None:
            self.first_packet_ms = round(
                (monotonic() - self.input_rate.started_at) * 1000
            )
            self.socket.app.state.logger.info(
                "exotel.voice.first_packet", admitted_to_send_ms=self.first_packet_ms
            )
        self.sent_bytes += len(pcm)
        await self._mark(None)

    async def send_audio(self, pcm: bytes) -> None:
        self.output.extend(self.resampler.convert(pcm))
        while len(self.output) >= PACKET_BYTES:
            packet = bytes(self.output[:PACKET_BYTES])
            del self.output[:PACKET_BYTES]
            await self._media(packet)

    async def playback_started(self, turn_id: str | None) -> None:
        pass

    async def playback_finished(self, turn_id: str | None, receipt: int | None) -> None:
        self.output.extend(self.resampler.finish())
        if self.output:
            await self._media(bytes(self.output).ljust(PACKET_BYTES, b"\0"))
            self.output.clear()
        if receipt is not None:
            if len(self.pending) >= MAX_PENDING_MARKS:
                raise VoiceError(
                    "exotel_playback_backpressure", "Exotel playback stalled."
                )
            await self._mark(receipt)

    async def cancel_playback(self, *, speech_started: bool) -> None:
        self.cancelled_packets += self.pending_packets
        self.pending_packets = 0
        self.pending.clear()
        self.mark_times.clear()
        self.capacity_changed.set()
        self.output.clear()
        self.resampler = PcmDownsampler()
        self.clears += 1
        await self._send("clear")

    async def notify(self, kind: str, **data: object) -> None:
        if kind == "ready":
            await self.finish_startup()
        if self.capture is not None and kind in {"ready", "ended"}:
            self.capture(kind, data)
        if kind == "ready":
            self.socket.app.state.logger.info(
                "exotel.voice.provider_ready",
                provider_setup_ms=data.get("connect_ms"),
                startup_discarded_bytes=self.input_rate.total_bytes,
            )
        if kind == "notice" and data.get("code") == "closing_audio_unconfirmed":
            self.reason = "closing_audio_unconfirmed"
        if kind == "ended" and self.reason == "closed":
            self.reason = str(data.get("reason", "ended"))


async def admit_stream(socket: WebSocket, account: str) -> ExotelTransport:
    if (await receive(socket)).get("event") != "connected":
        raise InvalidStream("expected_connected")
    event = await receive(socket)
    start = event.get("start")
    if event.get("event") != "start" or not isinstance(start, dict):
        raise InvalidStream("expected_start")
    stream, call = start.get("stream_sid"), start.get("call_sid")
    actual_account = start.get("account_sid")
    if (
        not isinstance(stream, str)
        or not valid_id(stream)
        or event.get("stream_sid") != stream
        or not isinstance(call, str)
        or not valid_id(call)
        or not isinstance(actual_account, str)
        or not hmac.compare_digest(actual_account.encode(), account.encode())
    ):
        raise InvalidStream("invalid_start_identity")
    fmt = start.get("media_format")
    if (
        not isinstance(fmt, dict)
        or fmt.get("encoding") not in ("audio/x-raw", "raw", "raw/slin", "base64")
        or numeric_value(fmt.get("sample_rate")) != 16000
    ):
        raise InvalidStream("unsupported_audio_format")
    # The live 16 kHz PCM stream reported 128kbps. Bitrate is advisory.
    transport = ExotelTransport(socket, stream, call, account)
    caller = start.get("from")
    if isinstance(caller, str) and re.fullmatch(r"\+?[0-9]{7,15}", caller):
        transport.masked_caller = "••••" + caller[-4:]
    return transport
