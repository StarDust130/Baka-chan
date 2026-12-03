from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from pydantic import AnyHttpUrl, SecretStr

from baka_chan.persistence.conversations import (
    DEMO_ORGANIZATION,
    ConversationStart,
    create_conversation,
    finalize_conversation,
    save_progress,
)
from baka_chan.persistence.recordings import (
    MAX_RECORDING_BYTES,
    RECORDING_BUCKET,
    RecordingStorage,
)

API = "/api/v1/conversations"
OWNER = {"Authorization": "Bearer no-org"}
OTHER = {"Authorization": "Bearer alice"}
# WebM EBML header and document type sufficient for testing upload admission.
WEBM = b"\x1a\x45\xdf\xa3\x9f\x42\x82\x84webm\x00voice-fixture"


async def start(
    app: FastAPI, *, age: timedelta = timedelta(), consent: bool = True
) -> ConversationStart:
    call = ConversationStart(
        id=uuid4(),
        user_id="user_no-org",
        organization_id=DEMO_ORGANIZATION,
        agent_id=uuid4(),
        agent_name="Fixture without an agent row",
        agent_version=1,
        language="en",
        started_at=datetime.now(UTC) - age,
        recording_consented=consent,
    )
    async with app.state.sessions() as db:
        await create_conversation(db, call)
        await create_conversation(db, call)
    return call


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_history_scopes_conversations_and_finalization_is_idempotent(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    call = await start(app, consent=False)
    transcript: list[dict[str, object]] = [
        {"sequence": 1, "speaker": "user", "text": "Sample"}
    ]
    async with app.state.sessions() as db:
        await save_progress(
            db,
            call.id,
            transcripts=transcript,
            events=[],
            transcript_complete=False,
            connected_at=call.started_at + timedelta(seconds=2),
            model="model",
            voice="voice",
        )
        for status in ("completed", "failed"):
            await finalize_conversation(
                db,
                call.id,
                ended_at=call.started_at + timedelta(seconds=8),
                status=status,
                termination_reason="test",
                facts={"confirmed": True},
                outcome={"qualified": False},
                metrics={"token_total": 100},
                transcript_complete=True,
            )
    details = await client.get(f"{API}/{call.id}", headers=OWNER)
    assert details.status_code == 200, details.text
    assert details.headers["cache-control"] == "private, no-store"
    data = details.json()
    assert data["transcripts"] == transcript
    assert data["transcript_complete"]
    assert data["status"] == "completed"
    assert data["outcome"] == {"qualified": False}
    assert data["duration_ms"] == 6000
    assert data["recording_status"] == "unavailable"
    history = await client.get(API, headers=OWNER, params={"limit": 1})
    assert history.status_code == 200, history.text
    assert history.json()["items"][0]["id"] == str(call.id)
    assert "transcripts" not in history.json()["items"][0]
    assert (await client.get(f"{API}/{call.id}", headers=OTHER)).status_code == 404
    assert (await client.get(f"{API}/{call.id}")).status_code == 401


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_stale_conversations_are_marked_incomplete(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    call = await start(app, age=timedelta(hours=3))
    details = await client.get(f"{API}/{call.id}", headers=OWNER)
    assert details.status_code == 200, details.text
    data = details.json()
    assert data["status"] == "disconnected"
    assert data["termination_reason"] == "unfinished_session"
    assert data["duration_ms"] is None
    assert not data["transcript_complete"]
    assert data["recording_status"] == "unavailable"


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_recording_upload_retries_and_playback_require_ownership(
    app: FastAPI, client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.state.settings.supabase_url = AnyHttpUrl("https://storage.example")
    app.state.settings.supabase_storage_key = SecretStr("server-test")
    calls: list[str] = []

    async def storage(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer server-test"
        calls.append(request.method)
        if "/sign/" in request.url.path:
            assert request.content == b'{"expiresIn":120}'
            suffix = request.url.path.removeprefix("/storage/v1")
            return httpx.Response(
                200, json={"signedURL": f"{suffix}?token=playback-test"}
            )
        assert request.headers["x-upsert"] == "false"
        assert request.headers["content-length"] == str(len(WEBM))
        assert await request.aread() == WEBM
        assert f"/{RECORDING_BUCKET}/" in request.url.path
        if len(calls) == 1:
            return httpx.Response(503)
        return httpx.Response(409, json={"error": "Duplicate"})

    def fake_storage(_self: RecordingStorage) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=httpx.MockTransport(storage),
            headers={"Authorization": "Bearer server-test"},
        )

    monkeypatch.setattr(RecordingStorage, "client", fake_storage)
    call = await start(app)
    path = f"{API}/{call.id}/recording"
    upload = {**OWNER, "Content-Type": "audio/webm;codecs=opus"}

    # Reject anyone other than the admitted owner, even if they know the UUID.
    assert (
        await client.put(path, content=WEBM, headers={**upload, **OTHER})
    ).status_code == 404
    assert (await client.get(path, headers=OTHER)).status_code == 404
    assert (
        await client.put(path, content=b"<html>", headers=upload)
    ).status_code == 415
    assert (
        await client.put(
            path,
            content=WEBM,
            headers={**upload, "Content-Length": str(MAX_RECORDING_BYTES + 1)},
        )
    ).status_code == 413
    assert calls == []

    for status in (503, 200, 200):
        response = await client.put(
            path,
            headers=upload,
            content=WEBM,
            params={"duration_ms": 1000, "partial": True},
        )
        assert response.status_code == status, response.text
    assert response.json()["recording_status"] == "partial"
    assert response.json()["recording_duration_ms"] == 1000
    assert (
        await client.put(path, content=WEBM + b"modified", headers=upload)
    ).status_code == 409
    playback = await client.get(path, headers=OWNER)
    assert playback.status_code == 200, playback.text
    signed = playback.json()["url"]
    assert signed.startswith(
        f"https://storage.example/storage/v1/object/sign/{RECORDING_BUCKET}/{call.id}/"
    )
    assert signed.endswith("?token=playback-test")
    assert playback.headers["cache-control"] == "private, no-store"
    assert calls == ["POST", "POST", "POST"]


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_recording_consent_and_local_failure_are_reported_independently(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    unconsented = await start(app, consent=False)
    path = f"{API}/{unconsented.id}/recording"
    assert (
        await client.put(
            path, headers={**OWNER, "Content-Type": "audio/webm"}, content=WEBM
        )
    ).status_code == 409
    consented = await start(app)
    path = f"{API}/{consented.id}/recording/status"
    assert (
        await client.post(path, headers=OTHER, json={"status": "failed"})
    ).status_code == 404
    assert (
        await client.post(path, headers=OWNER, json={"status": "failed"})
    ).status_code == 204
    details = await client.get(f"{API}/{consented.id}", headers=OWNER)
    assert details.json()["status"] == "started"
    assert details.json()["recording_status"] == "failed"
