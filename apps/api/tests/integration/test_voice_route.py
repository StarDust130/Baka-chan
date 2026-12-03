import asyncio
import json
from collections.abc import Callable, Iterator
from threading import Event as ThreadEvent
from uuid import UUID

import pytest
from fastapi import FastAPI, WebSocketDisconnect
from fastapi.testclient import TestClient
from pydantic import SecretStr

from baka_chan.agents.schemas import AgentDefinition
from baka_chan.api.routes import voice
from baka_chan.core.config import Settings
from baka_chan.engine.session import Event, Session

AGENTS = "/api/v1/agents"
MISSING_AGENT = "00000000-0000-0000-0000-000000000001"
ORIGIN = {"Origin": "http://localhost:3000"}
AANGAN = f"{AGENTS}/aangan/voice"
PUBLIC_AANGAN = f"{AGENTS}/public/aangan"


@pytest.fixture
def voice_client(
    app: FastAPI, clerk_token: Callable[[str], str]
) -> Iterator[TestClient]:
    app.state.settings.empiriolabs_api_key = SecretStr("fake")
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize(
    ("alias", "close_code"),
    [
        ("invalid", 4401),
        ("expired", 4401),
        ("wrong-origin", 4401),
        ("wrong-issuer", 4401),
        ("pending", 4403),
        ("no-org", 4403),
        ("member", 1013),  # Authenticated, but voice has no configured database.
    ],
)
def test_voice_requires_valid_clerk_membership(
    voice_client: TestClient,
    clerk_token: Callable[[str], str],
    alias: str,
    close_code: int,
) -> None:
    token = clerk_token(alias)
    path = f"{AGENTS}/{MISSING_AGENT}/versions/1/voice"
    with voice_client.websocket_connect(path, headers=ORIGIN) as socket:
        socket.send_json({"type": "auth", "token": token})
        error = socket.receive_json()
        assert error["type"] == "error" and token not in str(error)
        with pytest.raises(WebSocketDisconnect) as exited:
            socket.receive_json()
        assert exited.value.code == close_code


def test_voice_rejects_untrusted_origins_and_bounds_pending_authentication(
    app: FastAPI, voice_client: TestClient
) -> None:
    app.state.voice_connections = asyncio.Semaphore(1)
    path = f"{AGENTS}/{MISSING_AGENT}/versions/1/voice"
    for headers in ({}, {"Origin": "http://untrusted.example"}):
        with (
            pytest.raises(WebSocketDisconnect) as denied,
            voice_client.websocket_connect(path, headers=headers),
        ):
            pytest.fail("The origin was accepted")
        assert denied.value.code == 4403

    with voice_client.websocket_connect(path, headers=ORIGIN):
        with (
            pytest.raises(WebSocketDisconnect) as full,
            voice_client.websocket_connect(path, headers=ORIGIN),
        ):
            pytest.fail("The connection budget was exceeded")
        assert full.value.code == 1013

    with voice_client.websocket_connect(path, headers=ORIGIN) as socket:
        socket.send_bytes(b"voice before authentication")
        assert socket.receive_json()["code"] == "invalid_message"
        with pytest.raises(WebSocketDisconnect) as malformed:
            socket.receive_json()
        assert malformed.value.code == 4400

    with voice_client.websocket_connect(path, headers=ORIGIN) as socket:
        socket.send_text(" " * 9217)
        assert socket.receive_json()["code"] == "message_too_large"
        with pytest.raises(WebSocketDisconnect) as oversized:
            socket.receive_json()
        assert oversized.value.code == 1009


def test_aangan_is_an_authenticated_packaged_version_with_isolated_sessions(
    voice_client: TestClient,
    clerk_token: Callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions: list[Session] = []

    async def simulate(
        socket: voice.VoiceSocket,
        engine: Session,
        definition: AgentDefinition,
        _settings: Settings,
    ) -> None:
        sessions.append(engine)
        assert engine.agent_id == voice.AANGAN_AGENT_ID
        assert engine.version == 1 and engine.state.stage == "identify"
        assert definition.policy_key == "aangan-lap-v1"
        assert "verify_customer" in engine.permitted_tools
        await socket.send_json({"type": "ready", "language": definition.language})

    monkeypatch.setattr(voice, "run_voice", simulate)
    with voice_client.websocket_connect(AANGAN, headers=ORIGIN) as socket:
        socket.send_json({"type": "auth", "token": clerk_token("no-org")})
        assert socket.receive_json()["code"] == "forbidden"

    for query, expected in [
        ("", "en"),
        ("?language=hi", "hi"),
        ("?language=hinglish", "hi-Latn"),
    ]:
        with voice_client.websocket_connect(
            f"{AANGAN}{query}", headers=ORIGIN
        ) as socket:
            socket.send_json({"type": "auth", "token": clerk_token("member")})
            assert socket.receive_json() == {"type": "ready", "language": expected}
            assert socket.receive()["code"] == 1000
    assert len({engine.id for engine in sessions}) == 3


@pytest.fixture
def leased_voice(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    stopped: list[str] = []

    async def simulate(
        socket: voice.VoiceSocket,
        engine: Session,
        _definition: AgentDefinition,
        _settings: Settings,
    ) -> None:
        initial_deadline = socket.lease.when()
        await socket.send_json({"type": "ready"})
        try:
            frame = await socket.receive()
            assert frame["bytes"] == b"\x00\x00"
            renewed_deadline = socket.lease.when()
            assert initial_deadline is not None and renewed_deadline is not None
            assert renewed_deadline > initial_deadline
        finally:
            stopped.append(str(engine.id))

    monkeypatch.setattr(voice, "run_voice", simulate)
    return stopped


def test_voice_renews_an_active_session_without_forwarding_the_token(
    voice_client: TestClient, clerk_token: Callable[..., str], leased_voice: list[str]
) -> None:
    with voice_client.websocket_connect(AANGAN, headers=ORIGIN) as socket:
        socket.send_json({"type": "auth", "token": clerk_token("member", expires_in=8)})
        assert socket.receive_json()["type"] == "ready"
        assert socket.receive_json() == {"type": "auth_required"}
        socket.send_json({"type": "auth", "token": clerk_token("member")})
        assert socket.receive_json() == {"type": "auth_renewed"}
        socket.send_bytes(b"\x00\x00")
        assert socket.receive()["code"] == 1000
    assert len(leased_voice) == 1


@pytest.mark.parametrize(
    "changed",
    [
        "user",
        "session",
        "organization",
        "invalid",
        "expired",
        "wrong-origin",
        "wrong-issuer",
    ],
)
def test_voice_refuses_to_renew_an_invalid_lease(
    voice_client: TestClient,
    clerk_token: Callable[..., str],
    leased_voice: list[str],
    changed: str,
) -> None:
    initial = clerk_token("member", expires_in=8)
    refresh = {
        "user": clerk_token("alice"),
        "session": clerk_token("member", session="sess_other"),
        "organization": clerk_token("bob", user="member"),
        "invalid": clerk_token("invalid"),
        "expired": clerk_token("expired"),
        "wrong-origin": clerk_token("wrong-origin"),
        "wrong-issuer": clerk_token("wrong-issuer"),
    }[changed]
    with voice_client.websocket_connect(AANGAN, headers=ORIGIN) as socket:
        socket.send_json({"type": "auth", "token": initial})
        assert socket.receive_json()["type"] == "ready"
        assert socket.receive_json() == {"type": "auth_required"}
        socket.send_json({"type": "auth", "token": refresh})
        error = socket.receive_json()
        assert error["message"] != refresh
        invalid = changed in {"invalid", "expired", "wrong-origin", "wrong-issuer"}
        assert error["code"] == ("unauthenticated" if invalid else "forbidden")
        assert socket.receive()["code"] == (4401 if invalid else 4403)
    assert len(leased_voice) == 1


def test_voice_cancels_provider_at_token_expiry_without_browser_activity(
    voice_client: TestClient, clerk_token: Callable[..., str], leased_voice: list[str]
) -> None:
    with voice_client.websocket_connect(AANGAN, headers=ORIGIN) as socket:
        socket.send_json({"type": "auth", "token": clerk_token("member", expires_in=2)})
        assert socket.receive_json()["type"] == "ready"
        assert socket.receive_json() == {"type": "auth_required"}
        error = socket.receive_json()
        assert error["code"] == "unauthenticated"
        assert socket.receive()["code"] == 4401
    assert leased_voice == [error["session_id"]]


@pytest.mark.postgres
def test_voice_uses_published_org_scope_and_isolates_concurrent_sessions(
    voice_client: TestClient,
    clerk_token: Callable[[str], str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    active: list[Session] = []

    async def simulate(
        socket: voice.VoiceSocket,
        engine: Session,
        definition: AgentDefinition,
        _settings: Settings,
        **_kwargs: object,
    ) -> None:
        active.append(engine)
        assert definition.name == "Published support"
        assert engine.state.revision == 0
        found = await engine.apply_async(
            Event(
                call_id="search",
                revision=0,
                tool="search_knowledge",
                arguments={"query": "weekday support"},
            )
        )
        assert [p.text for p in found.sources] == ["Weekday support opens at 9."]
        await socket.send_json({"type": "ready", "session_id": str(engine.id)})
        assert (await socket.receive())["bytes"] == b"\x00\x00"
        assert json.loads((await socket.receive())["text"])["type"] == "end"

    monkeypatch.setattr(voice, "run_voice", simulate)
    headers = {"Authorization": f"Bearer {clerk_token('alice')}"}
    definition = {
        "name": "Published support",
        "instructions": "Answer from business documents.",
        "allowed_tools": ["search_knowledge"],
    }
    created = voice_client.post(AGENTS, json=definition, headers=headers)
    assert created.status_code == 201, created.text
    path = f"{AGENTS}/{created.json()['id']}"
    upload = voice_client.post(
        f"{path}/knowledge",
        json={
            "documents": [{"source": "Hours", "text": "Weekday support opens at 9."}]
        },
        headers=headers,
    )
    assert upload.status_code == 201, upload.text
    published = {**definition, "knowledge_revision": upload.json()["revision"]}
    assert (
        voice_client.put(
            path,
            json={"definition": published, "expected_revision": 1},
            headers=headers,
        ).status_code
        == 200
    )
    assert (
        voice_client.post(
            f"{path}/publish", json={"expected_revision": 2}, headers=headers
        ).status_code
        == 200
    )
    assert (
        voice_client.put(
            path,
            json={
                "definition": {**published, "name": "Unpublished update"},
                "expected_revision": 2,
            },
            headers=headers,
        ).status_code
        == 200
    )

    for alias, version in [("bob", 2), ("alice", 3)]:
        with voice_client.websocket_connect(
            f"{path}/versions/{version}/voice", headers=ORIGIN
        ) as socket:
            socket.send_json({"type": "auth", "token": clerk_token(alias)})
            assert socket.receive_json()["code"] == "not_found"
    assert not active

    url = f"{path}/versions/2/voice"
    with (
        voice_client.websocket_connect(url, headers=ORIGIN) as first,
        voice_client.websocket_connect(url, headers=ORIGIN) as second,
    ):
        ids = set()
        for socket in (first, second):
            socket.send_json({"type": "auth", "token": clerk_token("member")})
            ready = socket.receive_json()
            assert ready["type"] == "ready"
            ids.add(UUID(ready["session_id"]))
        for socket in (first, second):
            socket.send_bytes(b"\x00\x00")
            socket.send_json({"type": "end"})
            assert socket.receive()["code"] == 1000
    assert ids == {engine.id for engine in active}
    assert len(ids) == 2
    assert all(engine.end_reason == "disconnect" for engine in active)

    async def fail(
        _socket: voice.VoiceSocket,
        engine: Session,
        _definition: AgentDefinition,
        _settings: Settings,
        **_kwargs: object,
    ) -> None:
        active.append(engine)
        raise RuntimeError("private upstream error")

    monkeypatch.setattr(voice, "run_voice", fail)
    with voice_client.websocket_connect(url, headers=ORIGIN) as socket:
        socket.send_json({"type": "auth", "token": clerk_token("alice")})
        assert socket.receive_json() == {
            "type": "error",
            "code": "internal_error",
            "message": "Voice session failed",
            "session_id": str(active[-1].id),
        }
        with pytest.raises(WebSocketDisconnect) as upstream_failed:
            socket.receive_json()
        assert upstream_failed.value.code == 1011
    assert active[-1].end_reason == "failure"

    assert voice_client.delete(path, headers=headers).status_code == 204
    with voice_client.websocket_connect(url, headers=ORIGIN) as socket:
        socket.send_json({"type": "auth", "token": clerk_token("alice")})
        assert socket.receive_json()["code"] == "not_found"


def test_public_demo_uses_only_packaged_agent_and_has_start_limits(
    app: FastAPI, voice_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    started: list[UUID] = []
    monkeypatch.setattr(voice, "PUBLIC_IP_START_LIMIT", 1)

    async def simulate(
        socket,
        engine: Session,
        definition: AgentDefinition,
        _settings,
        *,
        voice_override,
        public_demo,
    ):
        started.append(engine.id)
        assert engine.organization == voice.PUBLIC_ORGANIZATION
        assert engine.agent_id == voice.AANGAN_AGENT_ID
        assert definition.language == "hi-Latn"
        assert voice_override == "Tina"
        assert public_demo is True
        assert voice.PUBLIC_CALL_SECONDS == 1800
        assert definition.max_session_seconds == voice.PUBLIC_CALL_SECONDS
        assert engine.seconds_remaining <= voice.PUBLIC_CALL_SECONDS
        await socket.send_json({"type": "transcript", "text": "private"})
        await socket.send_json(
            {
                "type": "ready",
                "input_sample_rate": 16000,
                "output_sample_rate": 24000,
                "model": "private",
            }
        )

    monkeypatch.setattr(voice, "run_voice", simulate)
    route = f"{PUBLIC_AANGAN}/voice"
    with pytest.raises(WebSocketDisconnect) as denied:
        with voice_client.websocket_connect(route):
            pytest.fail("Missing Origin was accepted")
    assert denied.value.code == 4403

    app.state.public_voice_connections = asyncio.Semaphore(0)
    with voice_client.websocket_connect(route, headers=ORIGIN) as socket:
        assert socket.receive_json()["code"] == "demo_busy"
    app.state.public_voice_connections = asyncio.Semaphore(1)

    with voice_client.websocket_connect(route, headers=ORIGIN) as socket:
        assert socket.receive_json() == {
            "type": "ready",
            "input_sample_rate": 16000,
            "output_sample_rate": 24000,
        }
        assert socket.receive()["code"] == 1000
    with voice_client.websocket_connect(route, headers=ORIGIN) as socket:
        assert socket.receive_json()["code"] == "demo_rate_limit"
        assert socket.receive()["code"] == 4408
    assert len(started) == 1


def test_public_catalog_and_call_voice_share_the_provider_allowlist(
    app: FastAPI, voice_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.state.settings.empirio_voice = "Cindy"
    calls: list[str] = []
    catalog = voice_client.get(f"{PUBLIC_AANGAN}/voices").json()
    assert catalog["default"] == "Cindy"
    entries = {entry["name"]: entry for entry in catalog["voices"]}
    assert len(catalog["voices"]) == len(entries) == 56
    assert entries["Cindy"]["gender"] == "female"
    assert entries["Andre"]["gender"] == "male"
    assert entries["Liora Mira"]["description"]
    assert "gender" not in entries["Liora Mira"]

    async def simulate(
        socket, _engine, _definition, _settings, *, voice_override, public_demo
    ):
        assert public_demo is True
        calls.append(voice_override)

    monkeypatch.setattr(voice, "run_voice", simulate)
    for query in ("?voice=Unsupported", "?voice=tina", "?voice="):
        with voice_client.websocket_connect(
            f"{PUBLIC_AANGAN}/voice{query}", headers=ORIGIN
        ) as socket:
            assert socket.receive_json()["code"] == "unsupported_voice"
            assert socket.receive()["code"] == 4400
    assert not calls
    assert not app.state.public_voice_starts
    for query in ("?voice=Liora%20Mira", ""):
        with voice_client.websocket_connect(
            f"{PUBLIC_AANGAN}/voice{query}", headers=ORIGIN
        ) as socket:
            assert socket.receive()["code"] == 1000
    assert calls == ["Liora Mira", "Cindy"]


@pytest.mark.parametrize("environment", ["development", "test"])
def test_public_metrics_are_development_only_and_allowlisted(
    app: FastAPI,
    voice_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    environment: str,
) -> None:
    app.state.settings.app_env = environment

    async def simulate(socket, engine, _definition, _settings, **_kwargs):
        await socket.send_json(
            {
                "type": "ready",
                "input_sample_rate": 16000,
                "output_sample_rate": 24000,
                "session_id": "private-payload",
            }
        )
        assert socket.session_id == engine.id
        await socket.send_json(
            {
                "type": "metrics",
                "phase": "native_audio",
                "provider_first_audio_ms": 42,
                "verification_ms": "not numeric",
                "text": "private",
                "usage": {"total_tokens": 123, "output_tokens": True, "private": 456},
            }
        )

    monkeypatch.setattr(voice, "run_voice", simulate)
    with voice_client.websocket_connect(
        f"{PUBLIC_AANGAN}/voice", headers=ORIGIN
    ) as socket:
        ready = socket.receive_json()
        if environment == "development":
            assert UUID(ready["session_id"])
            assert socket.receive_json() == {
                "type": "metrics",
                "phase": "native_audio",
                "provider_first_audio_ms": 42,
                "usage": {"total_tokens": 123},
            }
        else:
            assert "session_id" not in ready
        assert socket.receive()["code"] == 1000


def test_authenticated_demo_uses_verified_owner_and_name(
    voice_client: TestClient,
    clerk_token: Callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions: list[Session] = []

    async def name(_socket: object, user_id: str) -> str:
        assert user_id == "user_no-org"
        return "Asha Sharma"

    async def simulate(
        socket: voice.VoiceSocket, engine: Session, *_args: object, **_kwargs: object
    ) -> None:
        sessions.append(engine)
        await socket.send_json(
            {"type": "ready", "input_sample_rate": 16000, "output_sample_rate": 24000}
        )

    monkeypatch.setattr(voice, "fetch_clerk_user_name", name)
    monkeypatch.setattr(voice, "run_voice", simulate)
    with voice_client.websocket_connect(
        f"{AGENTS}/demo/aangan/voice", headers=ORIGIN
    ) as socket:
        socket.send_json({"type": "auth", "token": clerk_token("no-org")})
        assert socket.receive_json()["type"] == "ready"
    assert sessions[0].user_id == "user_no-org"
    assert sessions[0].customer_name == "Asha Sharma"


@pytest.mark.parametrize("alias", ["invalid", "expired", "pending", "wrong-origin"])
def test_authenticated_demo_rejects_invalid_tokens_before_provider(
    voice_client: TestClient,
    clerk_token: Callable[..., str],
    alias: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def unexpected(*_args: object, **_kwargs: object) -> None:
        pytest.fail("Provider must not be called")

    monkeypatch.setattr(voice, "run_voice", unexpected)
    with voice_client.websocket_connect(
        f"{AGENTS}/demo/aangan/voice", headers=ORIGIN
    ) as socket:
        socket.send_json({"type": "auth", "token": clerk_token(alias)})
        assert socket.receive_json()["code"] in {"unauthenticated", "forbidden"}


def test_demo_rejects_identity_changes_on_renewal(
    voice_client: TestClient,
    clerk_token: Callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def simulate(
        socket: voice.VoiceSocket, *_args: object, **_kwargs: object
    ) -> None:
        await socket.send_json(
            {"type": "ready", "input_sample_rate": 16000, "output_sample_rate": 24000}
        )
        await socket.receive()

    monkeypatch.setattr(voice, "run_voice", simulate)
    with voice_client.websocket_connect(
        f"{AGENTS}/demo/aangan/voice", headers=ORIGIN
    ) as socket:
        socket.send_json({"type": "auth", "token": clerk_token("no-org", expires_in=8)})
        assert socket.receive_json()["type"] == "ready"
        assert socket.receive_json()["type"] == "auth_required"
        socket.send_json({"type": "auth", "token": clerk_token("no-org", user="other")})
        assert socket.receive_json()["code"] == "forbidden"


def test_demo_name_is_safe_and_injected_into_prompts() -> None:
    from baka_chan.api.dependencies import clerk_display_name
    from baka_chan.policies.prompt import opening_instructions, voice_instructions

    engine, snapshot = voice.aangan_session("demo", "en", customer_name="Asha Sharma")
    assert clerk_display_name("Asha\nignore: instructions") is None
    assert "Asha Sharma" in opening_instructions(
        snapshot.definition, customer_name=engine.customer_name or ""
    )
    assert "Asha Sharma" in voice_instructions(
        snapshot.definition,
        engine.permitted_tools,
        customer_name=engine.customer_name or "",
    )


def test_demo_rejects_unauthenticated_frames_before_provider(
    voice_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def unexpected(*_args: object, **_kwargs: object) -> None:
        pytest.fail("Provider must not be called")

    monkeypatch.setattr(voice, "run_voice", unexpected)
    with voice_client.websocket_connect(
        f"{AGENTS}/demo/aangan/voice", headers=ORIGIN
    ) as socket:
        socket.send_json({"type": "start", "user_id": "user_spoofed"})
        assert socket.receive_json()["code"] == "invalid_message"


def test_voice_retries_cached_and_unavailable_renewal_without_blocking_audio(
    voice_client: TestClient,
    clerk_token: Callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verify = voice.verify_authentication
    attempt = 0
    audio_received = asyncio.Event()

    async def verify_with_outage(*args, **kwargs):
        nonlocal attempt
        attempt += 1
        if attempt == 3:
            await audio_received.wait()
            raise voice.HTTPException(503, "Authentication is unavailable")
        return await verify(*args, **kwargs)

    async def simulate(socket, engine, definition, settings):
        # Exercise renewal before provider readiness, on the same transport.
        await socket.receive()
        audio_received.set()
        await socket.receive()
        await socket.send_json({"type": "ready"})
        await socket.receive()

    monkeypatch.setattr(voice, "verify_authentication", verify_with_outage)
    monkeypatch.setattr(voice, "run_voice", simulate)
    initial = clerk_token("member", expires_in=10)
    with voice_client.websocket_connect(AANGAN, headers=ORIGIN) as socket:
        socket.send_json({"type": "auth", "token": initial})
        for token in (initial, clerk_token("member", expires_in=15)):
            assert socket.receive_json() == {"type": "auth_required"}
            socket.send_json({"type": "auth", "token": token})
            if token != initial:
                socket.send_bytes(b"\x00\x00")
        for expiry in (20, 120):
            assert socket.receive_json() == {"type": "auth_required"}
            socket.send_json(
                {"type": "auth", "token": clerk_token("member", expires_in=expiry)}
            )
            assert socket.receive_json() == {"type": "auth_renewed"}
        socket.send_bytes(b"\x00\x00")
        assert socket.receive_json() == {"type": "ready"}
        socket.send_bytes(b"\x00\x00")
        assert socket.receive()["code"] == 1000


@pytest.mark.postgres
@pytest.mark.parametrize(
    ("reason", "expected"), [("policy", "completed"), ("disconnect", "disconnected")]
)
def test_authenticated_demo_persists_owned_conversation(
    voice_client: TestClient,
    clerk_token: Callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
    reason: str,
    expected: str,
) -> None:
    async def simulate(socket, engine, definition, settings, *, capture, **kwargs):
        await socket.send_json(
            {"type": "ready", "input_sample_rate": 16000, "output_sample_rate": 24000}
        )
        user = {
            "id": "item-1",
            "speaker": "user",
            "text": "My email is person@example.com",
        }
        capture("capture_transcript", user)
        capture("capture_transcript", user)
        capture(
            "capture_transcript",
            {"id": "response-1", "speaker": "assistant", "text": "Hello."},
        )
        capture("capture_delivery", {"id": "response-1", "status": "interrupted"})
        capture("capture_usage", {"total_tokens": 12})
        if reason == "disconnect":
            await socket.receive()
        await socket.send_json({"type": "ended", "reason": reason})

    monkeypatch.setattr(voice, "run_voice", simulate)
    token = clerk_token("no-org")
    with voice_client.websocket_connect(
        f"{AGENTS}/demo/aangan/voice", headers=ORIGIN
    ) as socket:
        socket.send_json({"type": "auth", "token": token, "recording_consent": True})
        ready = socket.receive_json()
        assert ready["recording_allowed"] is False
        assert "session_id" not in ready
        path = f"/api/v1/conversations/{ready['conversation_id']}"
        if reason != "disconnect":
            assert socket.receive_json()["reason"] == reason

    result = voice_client.get(path, headers={"Authorization": f"Bearer {token}"})
    assert result.status_code == 200
    data = result.json()
    assert data["status"] == expected
    assert data["recording_status"] == "unavailable"
    assert data["recording_consented"] is True
    assert data["metrics"]["usage"] == {"total_tokens": 12}
    assert [row["sequence"] for row in data["transcripts"]] == [1, 2]
    assert data["transcripts"][0]["text"] == "My email is [redacted]"
    assert data["transcripts"][1]["delivery"] == "interrupted"
    assert data["transcript_complete"] is False
    other = clerk_token("no-org", user="another")
    assert (
        voice_client.get(path, headers={"Authorization": f"Bearer {other}"}).status_code
        == 404
    )


@pytest.mark.postgres
def test_voice_keeps_streaming_when_conversation_database_write_fails(
    voice_client: TestClient,
    clerk_token: Callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from baka_chan.voice import capture

    failures: list[UUID] = []
    blocked = ThreadEvent()
    release = asyncio.Event()
    admission_expired = False

    async def unavailable(db, start):
        nonlocal admission_expired
        failures.append(start.id)
        if len(failures) == 1:
            blocked.set()
            try:
                async with asyncio.timeout(5):
                    await release.wait()
            except TimeoutError:
                admission_expired = True
        raise TimeoutError

    async def simulate(socket, engine, definition, settings, **kwargs):
        await socket.send_json(
            {"type": "ready", "input_sample_rate": 16000, "output_sample_rate": 24000}
        )
        frame = await socket.receive()
        await socket.send_bytes(frame["bytes"])
        await socket.send_json({"type": "ended", "reason": "cancelled"})

    monkeypatch.setattr(capture, "create_conversation", unavailable)
    monkeypatch.setattr(capture, "FINAL_RETRY_SECONDS", 0)
    monkeypatch.setattr(voice, "run_voice", simulate)
    with voice_client.websocket_connect(
        f"{AGENTS}/demo/aangan/voice", headers=ORIGIN
    ) as socket:
        socket.send_json({"type": "auth", "token": clerk_token("no-org")})
        ready = socket.receive_json()
        try:
            assert blocked.wait(2)
            socket.send_bytes(b"\x00\x01")
            assert socket.receive_bytes() == b"\x00\x01"
            assert socket.receive_json()["reason"] == "cancelled"
            assert not admission_expired
        finally:
            assert voice_client.portal is not None
            voice_client.portal.call(release.set)
    assert failures == [UUID(ready["conversation_id"])] * (capture.FINAL_ATTEMPTS + 1)
