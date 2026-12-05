from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from pydantic import AnyHttpUrl, SecretStr
from sqlalchemy import event

from baka_chan.knowledge.files import MAX_FILE_BYTES
from baka_chan.persistence.conversations import (
    DEMO_ORGANIZATION,
    ConversationEnd,
    ConversationStart,
    create_conversation,
    reconcile_stale_once,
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
    async with app.state.sessions.begin() as db:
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
    async with app.state.sessions.begin() as db:
        await save_progress(
            db,
            call,
            transcripts=[],
            events=[],
            transcript_complete=False,
            model="model",
            voice="voice",
        )
    for status in ("completed", "failed"):
        async with app.state.sessions.begin() as db:
            await save_progress(
                db,
                call,
                transcripts=transcript if status == "completed" else [],
                events=[],
                transcript_complete=True,
                connected_at=call.started_at + timedelta(seconds=2),
                end=ConversationEnd(
                    ended_at=call.started_at + timedelta(seconds=8),
                    status=status,
                    termination_reason="test",
                    facts={"confirmed": True},
                    outcome={"qualified": False},
                    metrics={"token_total": 100},
                ),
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
    await start(app, age=timedelta(minutes=1), consent=False)
    history = await client.get(API, headers=OWNER, params={"limit": 1})
    assert history.status_code == 200, history.text
    assert history.json()["items"][0]["id"] == str(call.id)
    assert "transcripts" not in history.json()["items"][0]
    expected_totals = {
        "calls": 2,
        "completed": 1,
        "duration_ms": 6000,
        "playable_recordings": 0,
    }
    assert history.json()["totals"] == expected_totals
    next_offset = history.json()["next_offset"]
    assert next_offset == 1
    second_page = await client.get(
        API, headers=OWNER, params={"offset": next_offset, "limit": 1}
    )
    assert second_page.json()["totals"] == expected_totals
    assert (await client.get(f"{API}/{call.id}", headers=OTHER)).status_code == 404
    assert (await client.get(f"{API}/{call.id}")).status_code == 401


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_review_filters_and_analytics_use_verified_owner(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    call = await start(app, consent=False)
    filters = {
        "q": str(call.id),
        "recording": "unavailable",
        "started_from": (call.started_at - timedelta(seconds=1)).isoformat(),
        "started_before": (call.started_at + timedelta(seconds=1)).isoformat(),
    }
    history = await client.get(API, headers=OWNER, params=filters)
    assert history.status_code == 200, history.text
    assert [item["id"] for item in history.json()["items"]] == [str(call.id)]
    assert "db_init;dur=" in history.headers["server-timing"]
    other = await client.get(API, headers=OTHER, params=filters)
    assert other.json()["items"] == []
    assert other.json()["totals"]["calls"] == 0
    assert history.json()["totals"]["calls"] == 1
    ranges = {"start": filters["started_from"], "end": filters["started_before"]}
    analytics = await client.get(f"{API}/analytics", headers=OWNER, params=ranges)
    assert analytics.status_code == 200, analytics.text
    entry = next(
        item for item in analytics.json()["calls"] if item["id"] == str(call.id)
    )
    assert "metrics" in entry
    assert set(entry["metrics"]) == {
        "response_observations",
        "persistence_failed_attempts",
        "average_response_latency_ms",
    }
    assert "transcripts" not in entry
    assert analytics.headers["cache-control"] == "private, no-store"
    other = await client.get(f"{API}/analytics", headers=OTHER, params=ranges)
    assert other.json()["calls"] == []
    assert (
        await client.get(f"{API}/{call.id}/save-state", headers=OTHER)
    ).status_code == 404
    state = await client.get(f"{API}/{call.id}/save-state", headers=OWNER)
    assert state.json() == {"ended_at": None, "recording_status": "unavailable"}


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_history_returns_totals_without_a_second_statement_on_an_empty_page(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    call = await start(app, consent=False)
    statements: list[str] = []
    engine = app.state.engine

    def record(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", record)
    try:
        empty = await client.get(
            API,
            headers=OWNER,
            params={"q": str(call.id), "offset": 100, "limit": 5},
        )
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", record)
    assert empty.status_code == 200, empty.text
    data = empty.json()
    assert data["items"] == []
    assert data["next_offset"] is None
    assert data["totals"] == {
        "calls": 1,
        "completed": 0,
        "duration_ms": None,
        "playable_recordings": 0,
    }
    assert len(statements) == 1, statements
    # The organization filter narrows an authorized owner; it never widens scope.
    hidden = await client.get(
        API,
        headers=OTHER,
        params={"q": str(call.id), "organization_id": DEMO_ORGANIZATION},
    )
    assert hidden.json()["items"] == []
    assert hidden.json()["totals"]["calls"] == 0


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_stale_conversations_are_marked_incomplete(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    call = await start(app, age=timedelta(hours=3))
    before = await client.get(f"{API}/{call.id}", headers=OWNER)
    assert before.json()["status"] == "started"
    assert await reconcile_stale_once(app.state.sessions)
    details = await client.get(f"{API}/{call.id}", headers=OWNER)
    assert details.status_code == 200, details.text
    data = details.json()
    assert data["status"] == "disconnected"
    assert data["termination_reason"] == "unfinished_session"
    assert data["duration_ms"] is None
    assert not data["transcript_complete"]
    assert data["recording_status"] == "failed"


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_recording_upload_retries_and_playback_require_ownership(
    app: FastAPI, client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.state.settings.supabase_url = AnyHttpUrl("https://storage.example")
    app.state.settings.supabase_storage_key = SecretStr("server-test")
    calls: list[str] = []
    public_bucket = True
    upload_attempts = 0

    async def storage(request: httpx.Request) -> httpx.Response:
        nonlocal upload_attempts
        assert request.headers["Authorization"] == "Bearer server-test"
        calls.append(request.method)
        if request.method == "GET":
            assert request.url.path == f"/storage/v1/bucket/{RECORDING_BUCKET}"
            return httpx.Response(200, json={"public": public_bucket})
        if request.method == "HEAD":
            assert request.url.path.startswith(
                f"/storage/v1/object/authenticated/{RECORDING_BUCKET}/"
            )
            return httpx.Response(
                200,
                headers={
                    "Content-Length": str(len(WEBM)),
                    "Content-Type": "audio/webm",
                },
            )
        if "/sign/" in request.url.path:
            assert request.content == b'{"expiresIn":120}'
            suffix = request.url.path.removeprefix("/storage/v1")
            return httpx.Response(
                200, json={"signedURL": f"{suffix}?token=playback-test"}
            )
        assert request.headers["x-upsert"] == "false"
        assert await request.aread() in (WEBM, large_recording)
        assert request.headers["content-length"] == str(len(request.content))
        assert f"/{RECORDING_BUCKET}/" in request.url.path
        upload_attempts += 1
        if upload_attempts == 1:
            # A proxy success without an object key cannot prove persistence.
            return httpx.Response(200, json={})
        if upload_attempts == 2:
            return httpx.Response(409, json={"error": "Duplicate"})
        key = request.url.path.removeprefix("/storage/v1/object/")
        return httpx.Response(200, json={"Key": key})

    def fake_storage(_self: RecordingStorage) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=httpx.MockTransport(storage),
            headers={"Authorization": "Bearer server-test"},
        )

    monkeypatch.setattr(RecordingStorage, "client", fake_storage)
    large_recording = WEBM.ljust(MAX_FILE_BYTES + 1, b"\0")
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

    preflight = await client.options(
        path,
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert preflight.status_code == 200
    assert calls == []
    for status in (503, 503, 200, 200):
        response = await client.put(
            path,
            headers=upload,
            content=WEBM,
            params={"duration_ms": 1000, "partial": True},
        )
        assert response.status_code == status, response.text
        public_bucket = False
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
    assert calls == ["GET", "GET", "POST", "GET", "POST", "HEAD", "POST"]
    # The per-recording limit overrides FastAPI's inherited knowledge-file limit.
    longer_call = await start(app)
    response = await client.put(
        f"{API}/{longer_call.id}/recording", content=large_recording, headers=upload
    )
    assert response.status_code == 200, response.text
    assert response.json()["recording_status"] == "available"
    assert response.json()["recording_size"] == len(large_recording)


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


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_phone_scope_and_recording_reconciliation(
    app, client, clerk_token, monkeypatch
):
    from dataclasses import replace

    import jwt
    from sqlalchemy import select, update

    from baka_chan.persistence import exotel_recordings
    from baka_chan.persistence.models import ConversationRecord as Record

    token = clerk_token("alice")
    claims = jwt.decode(token, options={"verify_signature": False})
    org = claims["o"]["id"]
    settings = app.state.settings
    settings.exotel_account_sid = SecretStr("ACtest")
    settings.exotel_owner_user_id = claims["sub"]
    settings.exotel_owner_organization_id = org
    settings.exotel_consent_stream_password = SecretStr("test-only")
    when = datetime.now(UTC)
    call = ConversationStart(
        id=uuid4(),
        user_id=claims["sub"],
        organization_id=org,
        agent_id=uuid4(),
        agent_name="Asha",
        agent_version=1,
        language="hi-Latn",
        started_at=when,
        channel="phone",
        direction="inbound",
        provider_account_sid="ACtest",
        provider_call_sid=f"CA{uuid4().hex}",
        provider_stream_sid="MZtest",
        masked_caller="••••1234",
        recording_consented=True,
        consent_at=when,
        consent_source="exotel_ivr_branch",
        consent_disclosure_version="v1",
    )
    async with app.state.sessions.begin() as db:
        assert await create_conversation(db, call)
        assert not await create_conversation(db, replace(call, id=uuid4()))
        await save_progress(
            db,
            call,
            transcripts=[],
            events=[],
            transcript_complete=False,
            connected_at=when,
            end=ConversationEnd(when, "disconnected", "caller_stop", {}, {}, {}),
        )
    for _ in range(2):
        callback = await client.get(
            "/api/v1/telephony/exotel/recording-hint",
            params={
                "CallSid": call.provider_call_sid,
                "RecordingUrl": "http://127.0.0.1/",
            },
        )
        assert callback.status_code == 200

    good_headers = {"Authorization": "Bearer alice"}
    assert (
        await client.get(
            f"{API}/{call.id}", headers=OTHER | {"Authorization": "Bearer bob"}
        )
    ).status_code == 404
    history = await client.get(API, headers=good_headers, params={"channel": "phone"})
    assert history.status_code == 200, history.text
    assert [row["id"] for row in history.json()["items"]] == [str(call.id)]
    details = (await client.get(f"{API}/{call.id}", headers=good_headers)).json()
    assert details["masked_caller"] == "••••1234"
    assert details["consent_disclosure_version"] == "v1"
    assert "provider_call_sid" not in details
    assert (
        await client.put(f"{API}/{call.id}/recording", headers=good_headers)
    ).status_code == 409

    async def unavailable(*args):
        raise exotel_recordings.RecordingImportError("not ready")

    monkeypatch.setattr(exotel_recordings, "import_recording", unavailable)
    assert await exotel_recordings.reconcile_one(app.state.sessions, settings)
    assert not await exotel_recordings.reconcile_one(app.state.sessions, settings)
    async with app.state.sessions.begin() as db:
        await db.execute(
            update(Record)
            .where(Record.id == call.id)
            .values(recording_next_attempt_at=when)
        )

    async def imported(settings, row):
        return f"{row.id}/verified.mp3", 512

    monkeypatch.setattr(exotel_recordings, "import_recording", imported)
    assert await exotel_recordings.reconcile_one(app.state.sessions, settings)
    assert not await exotel_recordings.reconcile_one(app.state.sessions, settings)
    async with app.state.sessions() as db:
        row = await db.scalar(select(Record).where(Record.id == call.id))
        assert row is not None and row.recording_status == "partial"
        assert row.recording_attempts == 2
