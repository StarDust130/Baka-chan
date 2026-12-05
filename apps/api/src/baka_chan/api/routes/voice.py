"""Authenticated browser transport for built-in and published voice agents."""

import asyncio
import json
from collections import deque
from contextlib import nullcontext, suppress
from datetime import UTC, datetime
from time import monotonic, time
from typing import Annotated, Literal, cast
from uuid import UUID, uuid4

from anyio import CancelScope
from fastapi import (
    APIRouter,
    HTTPException,
    Path,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
)
from pydantic import Field, ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.types import Message
from starlette.websockets import WebSocketState
from structlog.contextvars import bound_contextvars

from baka_chan.agents.schemas import DefinitionModel, VersionRead
from baka_chan.api.dependencies import (
    ClerkSession,
    ClerkUser,
    fetch_clerk_user_name,
    verify_clerk_session,
    verify_clerk_user,
)
from baka_chan.api.routes.agents import get_pinned_index, get_published_version
from baka_chan.api.routes.browser_transport import BrowserTransport
from baka_chan.core.config import Settings
from baka_chan.core.exceptions import DependencyUnavailable
from baka_chan.engine.session import Session
from baka_chan.knowledge.library import Index, Passage
from baka_chan.knowledge.retrieval import Embeddings, hybrid
from baka_chan.persistence.conversations import DEMO_ORGANIZATION, ConversationStart
from baka_chan.policies.lap import lap_definition
from baka_chan.policies.registry import POLICIES
from baka_chan.voice.capture import ConversationCapture
from baka_chan.voice.empirio import QWEN, USAGE_FIELDS, run_voice
from baka_chan.voice.protocol import TransportClosed, VoiceError
from baka_chan.voice.voices import (
    DEFAULT_QWEN_VOICE,
    QWEN_VOICE_NAMES,
    QWEN_VOICES,
    Voice,
)

router = APIRouter(prefix="/agents", tags=["voice"])
AANGAN_AGENT_ID = UUID("4cbd0c21-628a-4e4a-aaf3-75b6ac65d38c")
AANGAN_VERSION = 1
AUTH_MESSAGE_LIMIT = 9216
AUTH_RENEWAL_LEAD_SECONDS = 25
AUTH_RENEWAL_REQUEST_LIMIT = 3
PUBLIC_CALL_SECONDS = 30 * 60
PUBLIC_START_WINDOW = 60
PUBLIC_START_LIMIT = 12
PUBLIC_IP_START_LIMIT = 3
PUBLIC_CONCURRENCY = 2
PUBLIC_ORGANIZATION = "public-aangan-demo"
FALLBACK_CUSTOMER_NAME = "the account holder"
type AanganLanguage = Literal["en", "hi", "hinglish"]
type ClerkPrincipal = ClerkSession | ClerkUser

WS_ERRORS = {
    400: (4400, "invalid_message"),
    401: (4401, "unauthenticated"),
    403: (4403, "forbidden"),
    404: (4404, "not_found"),
    413: (1009, "message_too_large"),
    503: (1013, "service_unavailable"),
}
WS_CLOSE_CODES = {error: close for close, error in WS_ERRORS.values()}
METRIC_FIELDS = {
    "realtime": ("provider_response_ms", "session_inference_tokens"),
    "native_audio": (
        "provider_first_audio_ms",
        "verification_ms",
        "session_inference_tokens",
    ),
    "first_audio": (
        "native_audio_ready_ms",
        "first_audio_ms",
        "audio_ingress_to_send_ms",
        "speech_stop_to_provider_audio_ms",
        "provider_generation_ms",
    ),
    "usage_limit": ("inference_tokens",),
}


class VoiceCatalog(DefinitionModel):
    default: str
    voices: tuple[Voice, ...]


def public_default_voice(settings: Settings) -> str:
    if settings.empirio_voice in QWEN_VOICE_NAMES:
        return settings.empirio_voice
    return DEFAULT_QWEN_VOICE


class Authenticate(DefinitionModel):
    type: Literal["auth"]
    token: str = Field(min_length=1, max_length=8192, repr=False)
    recording_consent: bool = False


async def verify_authentication(
    socket: WebSocket, payload: str, *, user_only: bool = False
) -> ClerkPrincipal:
    if len(payload) > AUTH_MESSAGE_LIMIT:
        raise HTTPException(413, "Authentication message is too large")
    try:
        auth = Authenticate.model_validate_json(payload)
    except ValidationError:
        raise HTTPException(400, "Expected a voice authentication message") from None
    verify = verify_clerk_user if user_only else verify_clerk_session
    return await verify(socket, auth.token)


async def read_authentication(
    socket: WebSocket, *, user_only: bool = False
) -> tuple[ClerkPrincipal, bool]:
    try:
        async with asyncio.timeout(5):
            frame = await socket.receive()
    except TimeoutError:
        raise HTTPException(401, "Voice authentication timed out") from None
    if frame["type"] == "websocket.disconnect":
        raise WebSocketDisconnect(frame.get("code", 1000))
    payload = frame.get("text") or ""
    principal = await verify_authentication(socket, payload, user_only=user_only)
    return principal, Authenticate.model_validate_json(payload).recording_consent


def expiry_deadline(session: ClerkPrincipal) -> float:
    return asyncio.get_running_loop().time() + (session.expires_at - time())


class VoiceSocket:
    """Keep renewal credentials at the transport boundary, away from the provider."""

    def __init__(
        self,
        socket: WebSocket,
        session: ClerkPrincipal,
        lease: asyncio.Timeout,
        *,
        user_only: bool = False,
        public_output: "PublicVoiceSocket | None" = None,
        capture: ConversationCapture | None = None,
        recording_allowed: bool = False,
    ) -> None:
        self.socket = socket
        self.session = session
        self.lease = lease
        self.user_only = user_only
        self.public_output = public_output
        self.capture = capture
        self.recording_allowed = recording_allowed
        self.renew_at = expiry_deadline(session) - AUTH_RENEWAL_LEAD_SECONDS
        self.renewal_requested = False
        self.renewal_requests = 0
        self.verification: asyncio.Task[None] | None = None
        self.logger = socket.app.state.logger
        self.write_lock = asyncio.Lock()

    async def send_json(self, data: object, mode: str = "text") -> None:
        async with self.write_lock:
            if isinstance(data, dict) and self.capture is not None:
                kind = data.get("type")
                if kind == "ready":
                    self.capture.observe("ready", data)
                    data = {
                        **data,
                        "conversation_id": str(self.capture.start.id),
                        "recording_allowed": self.recording_allowed,
                    }
                elif kind == "ended":
                    self.capture.observe("ended", data)
            if (
                self.public_output is not None
                and isinstance(data, dict)
                and data.get("type") not in {"auth_required", "auth_renewed"}
            ):
                await self.public_output.send_json(cast(dict[str, object], data))
            else:
                await self.socket.send_json(data, mode)

    async def send_bytes(self, data: bytes) -> None:
        async with self.write_lock:
            await self.socket.send_bytes(data)

    async def receive(self) -> Message:
        while True:
            loop = asyncio.get_running_loop()
            if (
                not self.renewal_requested
                and self.renewal_requests < AUTH_RENEWAL_REQUEST_LIMIT
                and loop.time() >= self.renew_at
            ):
                self.renewal_requested = True
                self.renewal_requests += 1
                self.logger.info(
                    "voice.auth_renewal_requested",
                    previous_expiry=self.session.expires_at,
                    attempt=self.renewal_requests,
                )
                await self.send_json({"type": "auth_required"})
            verification = self.verification
            if verification is not None:
                incoming = asyncio.create_task(self.socket.receive())
                try:
                    await asyncio.wait(
                        (incoming, verification), return_when=asyncio.FIRST_COMPLETED
                    )
                    if verification.done():
                        self.verification = None
                        verification.result()
                    if not incoming.done():
                        continue
                    frame = incoming.result()
                finally:
                    if not incoming.done():
                        incoming.cancel()
                        await asyncio.gather(incoming, return_exceptions=True)
            else:
                next_request = (
                    self.renew_at
                    if not self.renewal_requested
                    and self.renewal_requests < AUTH_RENEWAL_REQUEST_LIMIT
                    else None
                )
                wait = asyncio.timeout_at(next_request)
                try:
                    async with wait:
                        frame = await self.socket.receive()
                except TimeoutError:
                    if not wait.expired():
                        raise
                    continue
            if is_authentication_frame(frame):
                if self.renewal_requested and self.verification is None:
                    self.verification = asyncio.create_task(self.renew(frame["text"]))
                continue
            return frame

    async def close_renewal(self) -> None:
        if self.verification is not None:
            self.verification.cancel()
            await asyncio.gather(self.verification, return_exceptions=True)

    def retry_renewal(self, reason: str) -> None:
        self.logger.warning(
            "voice.auth_renewal_failed",
            reason=reason,
            previous_expiry=self.session.expires_at,
            attempts_exhausted=self.renewal_requests >= AUTH_RENEWAL_REQUEST_LIMIT,
        )
        self.renewal_requested = False
        self.renew_at = asyncio.get_running_loop().time() + 1

    async def renew(self, payload: str) -> None:
        previous_expiry = self.session.expires_at
        self.logger.info(
            "voice.auth_renewal_token_received", previous_expiry=previous_expiry
        )
        try:
            refreshed = await verify_authentication(
                self.socket, payload, user_only=self.user_only
            )
        except HTTPException as exc:
            _, code = WS_ERRORS.get(exc.status_code, WS_ERRORS[503])
            self.logger.warning("voice.auth_renewal_verified", valid=False, reason=code)
            if exc.status_code == 503:
                self.retry_renewal("verification_unavailable")
                return
            raise VoiceError(code, str(exc.detail)) from None
        self.logger.info(
            "voice.auth_renewal_verified",
            valid=True,
            previous_expiry=previous_expiry,
            new_expiry=refreshed.expires_at,
        )
        if type(self.session) is not type(refreshed) or (
            self.session.user_id != refreshed.user_id
            or self.session.session_id != refreshed.session_id
            or (
                isinstance(self.session, ClerkSession)
                and isinstance(refreshed, ClerkSession)
                and not self.session.same_principal(refreshed)
            )
        ):
            self.logger.warning("voice.auth_renewal_failed", reason="principal_changed")
            raise VoiceError(
                "forbidden", "Voice session identity or organization changed"
            )
        current_deadline = self.lease.when()
        if (
            current_deadline is None
            or current_deadline <= asyncio.get_running_loop().time()
        ):
            raise VoiceError("unauthenticated", "Voice authentication expired")
        if refreshed.expires_at <= self.session.expires_at:
            self.retry_renewal("expiry_not_advanced")
            return
        deadline = expiry_deadline(refreshed)
        self.lease.reschedule(deadline)
        self.session = refreshed
        self.renew_at = deadline - AUTH_RENEWAL_LEAD_SECONDS
        self.renewal_requested = False
        self.renewal_requests = 0
        self.logger.info(
            "voice.auth_renewal_succeeded",
            previous_expiry=previous_expiry,
            new_expiry=refreshed.expires_at,
        )
        await self.send_json({"type": "auth_renewed"})


class PublicVoiceSocket:
    """Expose only call controls and audio on the anonymous demo."""

    def __init__(
        self, socket: WebSocket, session_id: UUID, *, diagnostics: bool
    ) -> None:
        self.socket = socket
        self.session_id = session_id
        self.diagnostics = diagnostics

    async def receive(self) -> Message:
        return await self.socket.receive()

    async def send_bytes(self, payload: bytes, /) -> None:
        await self.socket.send_bytes(payload)

    async def send_json(self, payload: dict[str, object], /) -> None:
        kind = payload.get("type")
        if kind == "ready":
            ready = {
                key: payload[key]
                for key in ("type", "input_sample_rate", "output_sample_rate")
            }
            for key in ("conversation_id", "recording_allowed"):
                if key in payload:
                    ready[key] = payload[key]
            if self.diagnostics:
                ready["session_id"] = str(self.session_id)
            await self.socket.send_json(ready)
        elif kind == "pong":
            await self.socket.send_json({"type": kind, "id": payload.get("id")})
        elif kind == "notice":
            await self.socket.send_json(
                {key: payload[key] for key in ("type", "code", "message")}
            )
        elif kind == "ended":
            await self.socket.send_json({"type": kind, "reason": payload.get("reason")})
        elif kind == "metrics" and self.diagnostics:
            phase = payload.get("phase")
            if not isinstance(phase, str) or phase not in METRIC_FIELDS:
                return
            metrics: dict[str, object] = {"type": kind, "phase": phase}
            for key in METRIC_FIELDS[phase]:
                if type(value := payload.get(key)) is int:
                    metrics[key] = value
            if isinstance(usage := payload.get("usage"), dict):
                metrics["usage"] = {
                    key: value
                    for key in USAGE_FIELDS
                    if type(value := usage.get(key)) is int
                }
            await self.socket.send_json(metrics)
        elif kind in (
            "speech_started",
            "speech_stopped",
            "output_started",
            "output_finished",
            "interrupted",
        ):
            event: dict[str, object] = {"type": kind}
            if (
                kind == "output_finished"
                and type(receipt := payload.get("playback_id")) is int
            ):
                event["playback_id"] = receipt
            await self.socket.send_json(event)


def is_authentication_frame(frame: Message) -> bool:
    raw = frame.get("text")
    if not isinstance(raw, str):
        return False
    if len(raw) > AUTH_MESSAGE_LIMIT:
        raise VoiceError("message_too_large", "Voice message is too large")
    try:
        message = json.loads(raw)
    except (ValueError, RecursionError):
        return False
    return isinstance(message, dict) and message.get("type") == "auth"


def aangan_session(
    organization: str,
    language: AanganLanguage,
    *,
    public: bool = False,
    demo: bool = False,
    user_id: str | None = None,
    customer_name: str | None = None,
    channel: Literal["browser", "phone"] = "browser",
    max_session_seconds: int | None = None,
) -> tuple[Session, VersionRead]:
    definition = lap_definition("hi-Latn" if language == "hinglish" else language)
    if max_session_seconds is not None:
        definition.max_session_seconds = max(1, max_session_seconds)
    elif public or demo:
        definition.max_session_seconds = PUBLIC_CALL_SECONDS
    snapshot = VersionRead(
        agent_id=AANGAN_AGENT_ID,
        version=AANGAN_VERSION,
        created_at=datetime(2026, 12, 2, tzinfo=UTC),
        definition=definition,
    )
    return (
        Session(
            organization,
            snapshot,
            frozenset(definition.allowed_tools),
            POLICIES,
            user_id=user_id,
            customer_name=customer_name,
            channel=channel,
        ),
        snapshot,
    )


async def load_session(
    factory: async_sessionmaker[AsyncSession],
    embeddings: Embeddings,
    organization: str,
    agent_id: UUID,
    version: int,
    *,
    user_id: str | None = None,
) -> tuple[Session, VersionRead]:
    async with factory() as database:
        snapshot = VersionRead.model_validate(
            await get_published_version(database, organization, agent_id, version)
        )
        pin = snapshot.definition.knowledge_revision
        index = (
            await get_pinned_index(database, organization, agent_id, pin)
            if pin is not None
            else None
        )

    async def retrieve(index: Index, query: str) -> tuple[Passage, ...]:
        async with factory() as database:
            return await hybrid(database, index, query, embeddings)

    engine = Session(
        organization,
        snapshot,
        frozenset(snapshot.definition.allowed_tools),
        POLICIES,
        knowledge=index,
        retrieve=retrieve,
        user_id=user_id,
    )
    return engine, snapshot


async def finish(
    socket: WebSocket,
    close_code: int,
    *,
    error: dict[str, str] | None = None,
) -> None:
    if (
        socket.application_state is WebSocketState.CONNECTED
        and socket.client_state is WebSocketState.CONNECTED
    ):
        with suppress(WebSocketDisconnect, OSError, TimeoutError):
            async with asyncio.timeout(2):
                if error is not None:
                    await socket.send_json({"type": "error", **error})
                await socket.close(code=close_code)


@router.websocket("/{agent_id}/versions/{version}/voice")
async def voice_session(
    socket: WebSocket,
    agent_id: UUID,
    version: Annotated[int, Path(ge=1, le=2_147_483_647)],
) -> None:
    await admit_voice(socket, agent_id, version)


@router.websocket("/aangan/voice")
async def aangan_voice_session(
    socket: WebSocket, language: Annotated[AanganLanguage, Query()] = "en"
) -> None:
    await admit_voice(socket, AANGAN_AGENT_ID, AANGAN_VERSION, language=language)


@router.websocket("/demo/aangan/voice")
async def demo_aangan_voice_session(
    socket: WebSocket, language: Annotated[AanganLanguage, Query()] = "hinglish"
) -> None:
    await admit_voice(
        socket,
        AANGAN_AGENT_ID,
        AANGAN_VERSION,
        language=language,
        user_only=True,
    )


@router.get("/public/aangan/voices", response_model_exclude_none=True)
async def public_aangan_voices(request: Request) -> VoiceCatalog:
    settings: Settings = request.app.state.settings
    if settings.empirio_model not in QWEN.ids:
        raise HTTPException(503, "Voice is unavailable")
    return VoiceCatalog(default=public_default_voice(settings), voices=QWEN_VOICES)


@router.websocket("/public/aangan/voice")
async def public_aangan_voice_session(socket: WebSocket) -> None:
    await socket.close(code=4401)


async def admit_voice(
    socket: WebSocket,
    agent_id: UUID,
    version: int,
    *,
    language: AanganLanguage | None = None,
    public: bool = False,
    user_only: bool = False,
    voice_override: str | None = None,
) -> None:
    settings: Settings = socket.app.state.settings
    allowed = {str(origin).rstrip("/") for origin in settings.allowed_origins}
    origins = socket.headers.getlist("origin")
    if len(origins) != 1 or origins[0] not in allowed:
        await socket.close(code=4403)
        return

    slots: asyncio.Semaphore = socket.app.state.voice_connections
    if slots.locked():
        await socket.close(code=1013)
        return

    public_slots = socket.app.state.public_voice_connections
    if public or user_only:
        if voice_override is not None and voice_override not in QWEN_VOICE_NAMES:
            await deny_public(
                socket,
                "unsupported_voice",
                "Choose a voice from the available list.",
                4400,
            )
            return
        if voice_override is None:
            voice_override = public_default_voice(settings)
        if public_slots.locked():
            await deny_public(
                socket, "demo_busy", "Asha is on another call. Try again shortly.", 1013
            )
            return
        if settings.empiriolabs_api_key is not None and not reserve_public_start(
            socket
        ):
            await deny_public(
                socket,
                "demo_rate_limit",
                "Too many calls. Try again in a minute.",
                4408,
            )
            return

    async with slots, public_slots if public or user_only else nullcontext():
        connection_id = uuid4().hex
        with bound_contextvars(connection_id=connection_id):
            await serve_voice(
                socket,
                settings,
                agent_id,
                version,
                language,
                public=public,
                user_only=user_only,
                voice_override=voice_override,
            )


def reserve_public_start(socket: WebSocket) -> bool:
    peer = socket.client
    if peer is None:
        return False
    starts: deque[tuple[float, str]] = socket.app.state.public_voice_starts
    now = monotonic()
    while starts and now - starts[0][0] >= PUBLIC_START_WINDOW:
        starts.popleft()
    if (
        len(starts) >= PUBLIC_START_LIMIT
        or sum(host == peer.host for _, host in starts) >= PUBLIC_IP_START_LIMIT
    ):
        return False
    starts.append((now, peer.host))
    return True


async def deny_public(socket: WebSocket, code: str, message: str, close: int) -> None:
    await socket.accept()
    await finish(socket, close, error={"code": code, "message": message})


async def serve_voice(
    socket: WebSocket,
    settings: Settings,
    agent_id: UUID,
    version: int,
    language: AanganLanguage | None,
    *,
    public: bool = False,
    user_only: bool = False,
    voice_override: str | None = None,
) -> None:
    logger = socket.app.state.logger.bind(
        component="voice", agent_id=str(agent_id), version=version
    )
    engine: Session | None = None
    capture: ConversationCapture | None = None
    definition = None
    started_at = datetime.now(UTC)
    lease: asyncio.Timeout | None = None
    authenticated_socket: VoiceSocket | None = None
    deadline: asyncio.Timeout | None = None
    close_code = 1000
    error: dict[str, str] | None = None
    try:
        await socket.accept()
        authenticated, recording_consent = (
            (None, False)
            if public
            else await read_authentication(socket, user_only=user_only)
        )
        if authenticated is None:
            organization = PUBLIC_ORGANIZATION
            user_id = None
        elif isinstance(authenticated, ClerkUser):
            organization = DEMO_ORGANIZATION
            user_id = authenticated.user_id
        else:
            organization = authenticated.access.organization_id
            user_id = authenticated.user_id
        if settings.empiriolabs_api_key is None:
            raise HTTPException(503, "Voice is unavailable")
        if authenticated:
            lease = asyncio.timeout_at(expiry_deadline(authenticated))
        customer_name = None
        if user_only and isinstance(authenticated, ClerkUser):
            customer_name = authenticated.name or await fetch_clerk_user_name(
                socket, authenticated.user_id
            )
            customer_name = customer_name or FALLBACK_CUSTOMER_NAME
        with bound_contextvars(organization_id=organization):
            async with lease if lease is not None else nullcontext():
                if language is not None:
                    engine, snapshot = aangan_session(
                        organization,
                        language,
                        public=public,
                        demo=user_only,
                        user_id=user_id,
                        customer_name=customer_name,
                    )
                else:
                    factory: async_sessionmaker[AsyncSession] | None = (
                        socket.app.state.sessions
                    )
                    if factory is None:
                        raise HTTPException(503, "Voice is unavailable")
                    async with asyncio.timeout(10):
                        engine, snapshot = await load_session(
                            factory,
                            socket.app.state.embeddings,
                            organization,
                            agent_id,
                            version,
                            user_id=user_id,
                        )
                definition = snapshot.definition
                logger = logger.bind(session_id=str(engine.id))
                factory = socket.app.state.sessions
                recording_allowed = bool(
                    recording_consent
                    and settings.supabase_url
                    and settings.supabase_storage_key
                )
                if factory is not None and user_id is not None:
                    capture = ConversationCapture(
                        factory,
                        ConversationStart(
                            id=engine.id,
                            user_id=user_id,
                            organization_id=organization,
                            agent_id=engine.agent_id,
                            agent_name=definition.name,
                            agent_version=engine.version,
                            language=definition.language,
                            model=definition.model or settings.empirio_model,
                            voice=voice_override
                            or definition.voice
                            or settings.empirio_voice,
                            started_at=started_at,
                            recording_consented=recording_consent,
                            recording_enabled=recording_allowed,
                        ),
                        logger,
                        settings,
                    )
                # The provider normally handles the session deadline and reports its end.
                deadline = asyncio.timeout(snapshot.definition.max_session_seconds + 5)
                with bound_contextvars(session_id=str(engine.id)):
                    async with deadline:
                        if authenticated is not None and lease is not None:
                            authenticated_socket = VoiceSocket(
                                socket,
                                authenticated,
                                lease,
                                user_only=user_only,
                                capture=capture,
                                recording_allowed=recording_allowed,
                                public_output=(
                                    PublicVoiceSocket(
                                        socket,
                                        engine.id,
                                        diagnostics=settings.app_env == "development",
                                    )
                                    if user_only
                                    else None
                                ),
                            )
                            await run_voice(
                                BrowserTransport(authenticated_socket),
                                engine,
                                snapshot.definition,
                                settings,
                                **(
                                    {"capture": capture.observe}
                                    if capture is not None
                                    else {}
                                ),
                                **(
                                    {
                                        "voice_override": voice_override,
                                        "public_demo": True,
                                    }
                                    if user_only
                                    else {}
                                ),
                            )
                        else:
                            await run_voice(
                                BrowserTransport(
                                    PublicVoiceSocket(
                                        socket,
                                        engine.id,
                                        diagnostics=settings.app_env == "development",
                                    )
                                ),
                                engine,
                                snapshot.definition,
                                settings,
                                voice_override=voice_override,
                                public_demo=public,
                            )
    except (WebSocketDisconnect, TransportClosed):
        pass
    except HTTPException as exc:
        close_code, code = WS_ERRORS.get(exc.status_code, WS_ERRORS[503])
        error = {"code": code, "message": str(exc.detail)}
    except TimeoutError:
        if lease is not None and lease.expired():
            logger.warning("voice.auth_renewal_failed", reason="lease_expired")
            close_code = 4401
            error = {
                "code": "unauthenticated",
                "message": "Voice authentication expired",
            }
        elif engine is None:
            close_code = 1013
            error = {"code": "startup_timeout", "message": "Voice setup timed out"}
        elif deadline is not None and deadline.expired():
            engine.close("timeout")
            error = {"code": "session_timeout", "message": "Voice session timed out"}
        else:
            close_code = 1011
            error = {"code": "provider_timeout", "message": "Voice provider timed out"}
    except VoiceError as exc:
        close_code = WS_CLOSE_CODES.get(exc.code, 1011)
        error = {"code": exc.code, "message": exc.message}
    except (SQLAlchemyError, DependencyUnavailable) as exc:
        logger.warning("voice.dependency_failed", error_type=type(exc).__name__)
        close_code = 1013
        error = {"code": "service_unavailable", "message": "Voice is unavailable"}
    except asyncio.CancelledError:
        if engine is not None:
            engine.close("cancelled")
        raise
    except Exception as exc:
        logger.error("voice.unexpected_error", error_type=type(exc).__name__)
        close_code = 1011
        error = {"code": "internal_error", "message": "Voice session failed"}
    finally:
        ended_at = datetime.now(UTC)
        try:
            if authenticated_socket is not None:
                await authenticated_socket.close_renewal()
            if engine is not None:
                engine.close("failure" if error is not None else "disconnect")
            if error is not None:
                if engine is not None:
                    error["session_id"] = str(engine.id)
                logger.warning("voice.connection_failed", code=error["code"])
            await finish(socket, close_code, error=error)
        finally:
            if capture is not None and engine is not None and definition is not None:
                reason = (
                    error["code"]
                    if error
                    else capture.ended_reason or engine.end_reason or "disconnect"
                )
                status = (
                    "failed"
                    if error
                    else "disconnected"
                    if reason == "disconnect"
                    else "cancelled"
                    if reason in {"cancelled", "user_end"}
                    else "failed"
                    if reason == "failure"
                    else "completed"
                    if reason == "policy"
                    else "interrupted"
                )
                # The WebSocket task may already be inside a cancelled ASGI scope.
                # Flush only bounded database operations after releasing the transport.
                with CancelScope(shield=True):
                    await capture.finish(
                        definition, engine.state, status, reason, ended_at
                    )
