import asyncio
import base64
import struct
from typing import cast
from uuid import uuid4

import pytest
from fastapi import WebSocket, WebSocketDisconnect
from fastapi.testclient import TestClient
from pydantic import SecretStr

from baka_chan.api.routes import exotel_transport, exotel_voice
from baka_chan.api.routes.exotel_transport import PcmDownsampler
from baka_chan.voice.conversation import FAREWELL_ACK_GRACE_SECONDS
from baka_chan.voice.protocol import (
    InputAudio,
    PlaybackDrained,
    TransportDisconnected,
    VoiceError,
)

PATH = "/api/v1/telephony/exotel/voice"
AUTH = {"Authorization": "Basic " + base64.b64encode(b"user:pass").decode()}


@pytest.fixture
def client(app):
    settings = app.state.settings
    settings.exotel_enabled = True
    settings.exotel_account_sid = SecretStr("account")
    settings.exotel_stream_username = SecretStr("user")
    settings.exotel_stream_password = SecretStr("pass")
    with TestClient(app) as client:
        yield client


def start(ws, *, rate=16000, account="account", call_sid="call"):
    ws.send_json({"event": "connected"})
    ws.send_json(
        {
            "event": "start",
            "stream_sid": "stream",
            "start": {
                "stream_sid": "stream",
                "account_sid": account,
                "call_sid": call_sid,
                "media_format": {
                    "encoding": "base64",
                    "sample_rate": rate,
                    "bit_rate": "128kbps",
                },
            },
        }
    )


def send(ws, event, **data):
    ws.send_json({"event": event, "stream_sid": "stream", **data})


def test_admission_rejects_before_provider(client, app, monkeypatch):
    async def unexpected(*args):
        pytest.fail("Provider started before authentication and metadata validation")

    monkeypatch.setattr(exotel_voice, "run_voice", unexpected)
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(PATH):
        pass
    app.state.settings.exotel_enabled = False
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(PATH, headers=AUTH),
    ):
        pass
    app.state.settings.exotel_enabled = True
    for rate, account in ((8000, "account"), (16000, "other")):
        with client.websocket_connect(PATH, headers=AUTH) as ws:
            start(ws, rate=rate, account=account)
            assert ws.receive()["code"] == 1008


def test_phone_session_budget_matches_the_exotel_duration(client, app, monkeypatch):
    app.state.settings.exotel_max_call_duration_seconds = 120
    seen: dict[str, object] = {}

    async def fake(transport, engine, definition, settings):
        seen["limit"] = definition.max_session_seconds
        seen["remaining"] = engine.seconds_remaining
        seen["channel"] = engine.channel
        await transport.notify("ready")

    monkeypatch.setattr(exotel_voice, "run_voice", fake)
    with client.websocket_connect(PATH, headers=AUTH) as ws:
        start(ws)
        assert ws.receive()["code"] == 1000
    assert seen["channel"] == "phone"
    limit = cast(int, seen["limit"])
    remaining = cast(float, seen["remaining"])
    # The farewell is requested inside the session budget, and the bounded
    # playback acknowledgement must still fit before the outer Exotel timeout.
    assert limit <= 120 - FAREWELL_ACK_GRACE_SECONDS - 1
    assert remaining <= float(limit)
    assert remaining > float(limit) - 3
    assert limit + FAREWELL_ACK_GRACE_SECONDS < 120


def test_bidirectional_audio_clear_and_terminal_receipt(client, monkeypatch):
    async def fake(transport, engine, definition, settings):
        await transport.notify("ready")
        assert engine.organization == "exotel-aangan-demo"
        assert isinstance(await transport.receive(), InputAudio)
        await transport.send_audio(b"\x01\x00" * 2401)
        await transport.playback_finished(None, 1)
        await transport.send_audio(b"\x7f\x00")
        await transport.cancel_playback(speech_started=True)
        await transport.send_audio(b"\xfe\xff" * 2401)
        await transport.playback_finished(None, 2)
        assert await transport.receive() == PlaybackDrained(2)

    monkeypatch.setattr(exotel_voice, "run_voice", fake)
    with client.websocket_connect(PATH, headers=AUTH) as ws:
        start(ws)
        send(ws, "media", media={"payload": base64.b64encode(bytes(3200)).decode()})
        stale = None
        for sample in (b"\x01\x00", b"\xfe\xff"):
            for count in (1600, 1):
                media = ws.receive_json()
                assert base64.b64decode(media["media"]["payload"]) == (
                    sample * count
                ).ljust(3200, b"\0")
                send(ws, "mark", mark=ws.receive_json()["mark"])
            mark = ws.receive_json()["mark"]
            if sample == b"\x01\x00":
                stale = mark
                assert ws.receive_json()["event"] == "clear"
            else:
                for ack in (stale, stale, mark):
                    send(ws, "mark", mark=ack)
        assert ws.receive()["code"] == 1000


@pytest.mark.parametrize(
    "failure", ["timeout", "provider", "disconnect", "backpressure"]
)
def test_call_slot_released(client, app, monkeypatch, failure):
    app.state.settings.exotel_max_call_duration_seconds = 1
    closed = []
    monkeypatch.setattr(exotel_transport, "PLAYBACK_ACK_TIMEOUT", 0.05)

    async def fake(transport, engine, definition, settings):
        try:
            await transport.notify("ready")
            if failure == "provider":
                raise VoiceError("provider_error", "Fake error")
            if failure == "backpressure":
                for _ in range(13):
                    await transport.wait_for_playback_capacity(4800)
                    await transport.send_audio(bytes(4800))
            if failure == "timeout":
                await asyncio.Future()
            assert isinstance(await transport.receive(), TransportDisconnected)
        finally:
            closed.append(True)

    monkeypatch.setattr(exotel_voice, "run_voice", fake)
    with client.websocket_connect(PATH, headers=AUTH) as ws:
        start(ws)
        if failure == "disconnect":
            with (
                pytest.raises(WebSocketDisconnect),
                client.websocket_connect(PATH, headers=AUTH),
            ):
                pass
        if failure == "backpressure":
            for _ in range(24):
                ws.receive_json()
        if failure != "disconnect":
            assert ws.receive()["code"] == (1013 if failure == "timeout" else 1011)
    assert closed
    with client.websocket_connect(PATH, headers=AUTH):
        pass


def test_resampler_duration_and_chunk_independence():
    pcm = struct.pack("<24000h", *(index % 120 - 60 for index in range(24000)))
    continuous = PcmDownsampler()
    expected = continuous.convert(pcm) + continuous.finish()
    split = PcmDownsampler()
    actual = b"".join(split.convert(pcm[i : i + 158]) for i in range(0, len(pcm), 158))
    assert actual + split.finish() == expected
    assert len(expected) == 32000
    assert struct.unpack_from("<4h", expected) == (-60, -59, -57, -56)


@pytest.mark.asyncio
@pytest.mark.parametrize("seconds", [4, 8])
async def test_startup_audio_rate_uses_ingress_clock(monkeypatch, seconds):
    from baka_chan.api.routes import exotel_transport
    from baka_chan.api.routes.exotel_transport import ExotelTransport

    now = [100.0]
    monkeypatch.setattr(exotel_transport, "monotonic", lambda: now[0])
    transport = ExotelTransport(cast(WebSocket, None), "stream", "call", "account")
    frames = [InputAudio(bytes(3200)) for _ in range(seconds * 10)]

    async def receive():
        if frames:
            now[0] += 0.06 if len(frames) % 2 else 0.14
            return frames.pop(0)
        await asyncio.Future()

    monkeypatch.setattr(transport, "receive", receive)
    transport.start_ingress()
    await asyncio.sleep(0)
    await transport.finish_startup()
    assert transport.input_rate.total_bytes == seconds * 32000
    assert transport.input_rate.consume(3200, now[0] + 0.1)


@pytest.mark.asyncio
async def test_startup_rejects_excessive_audio(monkeypatch):
    from baka_chan.api.routes.exotel_transport import ExotelTransport

    transport = ExotelTransport(cast(WebSocket, None), "stream", "call", "account")

    async def receive():
        return InputAudio(bytes(6400))

    monkeypatch.setattr(transport, "receive", receive)
    transport.start_ingress()
    assert transport.startup_task is not None
    with pytest.raises(VoiceError, match="streaming rate"):
        await transport.startup_task


def test_delayed_playback_credits_allow_long_responses(client, monkeypatch):
    async def fake(transport, engine, definition, settings):
        await transport.notify("ready")

        async def read_marks():
            while True:
                event = await transport.receive()
                if isinstance(event, PlaybackDrained):
                    return event

        # The peer holds a full window before returning marks in batches.
        async with asyncio.TaskGroup() as tasks:
            reader = tasks.create_task(read_marks())
            for _ in range(2):
                for _ in range(87):
                    await transport.wait_for_playback_capacity(4800)
                    await transport.send_audio(bytes(4800))
                await transport.wait_for_playback_capacity(960)
                await transport.send_audio(bytes(960))
            await transport.wait_for_playback_capacity(None)
            await transport.playback_finished(None, 9)
            assert await reader == PlaybackDrained(9)
            assert transport.pending_high_water <= 13

    monkeypatch.setattr(exotel_voice, "run_voice", fake)
    with client.websocket_connect(PATH, headers=AUTH) as ws:
        start(ws)
        batch = []
        for index in range(175):
            media = ws.receive_json()
            assert len(base64.b64decode(media["media"]["payload"])) == 3200
            batch.append(ws.receive_json()["mark"])
            if len(batch) == 12 or index == 174:
                for mark in batch:
                    send(ws, "mark", mark=mark)
                batch.clear()
        send(ws, "mark", mark=ws.receive_json()["mark"])
        assert ws.receive()["code"] == 1000


def test_recorded_branch_rejects_normal_stream_credentials(client, app):
    app.state.settings.exotel_owner_user_id = "user_owner"
    app.state.settings.exotel_owner_organization_id = "org_team"
    app.state.settings.exotel_consent_stream_password = SecretStr("separate")
    app.state.settings.exotel_consent_disclosure_version = "v1"
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(f"{PATH}/recorded", headers=AUTH),
    ):
        pass


@pytest.mark.postgres
def test_phone_route_captures_partial_call_and_rejects_duplicate(
    client, app, monkeypatch
):
    from threading import Event

    ready = Event()

    async def voice(transport, engine, definition, settings, *, capture):
        assert engine.user_id is None and engine.channel == "phone"
        await transport.notify("ready")
        capture(
            "capture_transcript",
            {"id": "utterance", "speaker": "user", "text": "Hello"},
        )
        ready.set()
        assert isinstance(await transport.receive(), TransportDisconnected)

    call_sid = f"CA{uuid4().hex}"
    settings = app.state.settings
    settings.exotel_owner_user_id = "user_owner"
    settings.exotel_owner_organization_id = "org_team"
    monkeypatch.setattr(exotel_voice, "run_voice", voice)
    with client.websocket_connect(PATH, headers=AUTH) as ws:
        start(ws, call_sid=call_sid)
        assert ready.wait(3)
        send(ws, "stop", stop={"account_sid": "account", "call_sid": call_sid})
        assert ws.receive()["code"] == 1000
    with client.websocket_connect(PATH, headers=AUTH) as ws:
        start(ws, call_sid=call_sid)
        assert ws.receive()["code"] == 1008

    async def check():
        from sqlalchemy import select

        from baka_chan.persistence.models import ConversationRecord as Record

        async with app.state.sessions() as db:
            row = await db.scalar(
                select(Record).where(Record.provider_call_sid == call_sid)
            )
            assert row is not None
            assert (
                row.status == "disconnected" and row.termination_reason == "caller_stop"
            )
            assert row.transcripts[0]["text"] == "Hello"
            assert row.recording_status == "unavailable" and not row.recording_consented

    client.portal.call(check)
