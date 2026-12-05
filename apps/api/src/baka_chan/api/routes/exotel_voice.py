"""Opt-in inbound Exotel route for the synthetic Asha demo."""

import asyncio
from contextlib import suppress
from datetime import UTC, datetime
from time import monotonic
from typing import Annotated
from uuid import uuid4

from anyio import CancelScope
from fastapi import APIRouter, Query, Request, Response, WebSocket, WebSocketDisconnect
from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError
from structlog.contextvars import bound_contextvars

from baka_chan.api.routes.exotel import InvalidStream, authorized
from baka_chan.api.routes.exotel_transport import admit_stream
from baka_chan.api.routes.voice import aangan_session
from baka_chan.persistence.conversations import ConversationStart, create_conversation
from baka_chan.persistence.models import ConversationRecord as Record
from baka_chan.voice.capture import ConversationCapture
from baka_chan.voice.conversation import FAREWELL_ACK_GRACE_SECONDS
from baka_chan.voice.empirio import run_voice
from baka_chan.voice.protocol import TransportClosed, VoiceError

router = APIRouter()


@router.websocket("/telephony/exotel/voice")
async def exotel_voice(socket: WebSocket) -> None:
    await serve_exotel(socket, consent_branch=False)


@router.websocket("/telephony/exotel/voice/recorded")
async def exotel_recorded_voice(socket: WebSocket) -> None:
    await serve_exotel(socket, consent_branch=True)


async def serve_exotel(socket: WebSocket, *, consent_branch: bool) -> None:
    state = socket.app.state
    settings = state.settings
    account = settings.exotel_account_sid
    branch_password = (
        settings.exotel_consent_stream_password if consent_branch else None
    )
    disclosure = settings.exotel_consent_disclosure_version if consent_branch else None
    owner = settings.exotel_owner_user_id
    organization = settings.exotel_owner_organization_id
    sessions = state.sessions
    if (
        not settings.exotel_enabled
        or settings.exotel_sample_rate != 16000
        or account is None
        or (consent_branch and (not branch_password or not disclosure or not owner))
        or not authorized(socket, branch_password=branch_password)
    ):
        await socket.close(code=1008)
        return
    # Share the existing process-local slot with the echo endpoint.
    lock = state.exotel_test_lock
    if lock.locked():
        await socket.close(code=1013)
        return
    async with lock:
        started = monotonic()
        reason = "closed"
        code = 1000
        transport = None
        capture = None
        engine = None
        definition = None
        started_at = datetime.now(UTC)
        with bound_contextvars(connection_id=uuid4().hex):
            try:
                async with asyncio.timeout(settings.exotel_max_call_duration_seconds):
                    await socket.accept()
                    accepted_at = monotonic()
                    async with asyncio.timeout(5):
                        transport = await admit_stream(
                            socket, account.get_secret_value()
                        )
                    admitted_at = datetime.now(UTC)
                    admitted_mono = monotonic()
                    transport.start_ingress()
                    # Keep one deadline budget for the whole telephone call.
                    # Admission, persistence and provider setup all draw from
                    # the same configured Exotel duration. The farewell is
                    # requested DEMO_FAREWELL_SECONDS before this budget ends,
                    # so reserve the bounded playback-ack grace as well; the
                    # outer Exotel timeout must outlast the goodbye.
                    budget_seconds = max(
                        1,
                        settings.exotel_max_call_duration_seconds
                        - int(monotonic() - started)
                        - FAREWELL_ACK_GRACE_SECONDS
                        - 1,
                    )
                    engine, snapshot = aangan_session(
                        organization or "exotel-aangan-demo",
                        "hinglish",
                        demo=True,
                        channel="phone",
                        max_session_seconds=budget_seconds,
                    )
                    definition = snapshot.definition
                    session_created_at = monotonic()
                    persisted_at = session_created_at
                    if owner and organization:
                        if sessions is None:
                            raise VoiceError(
                                "history_unavailable",
                                "Telephone history is unavailable.",
                            )
                        admission = ConversationStart(
                            id=engine.id,
                            user_id=owner,
                            organization_id=organization,
                            agent_id=engine.agent_id,
                            agent_name=definition.name,
                            agent_version=engine.version,
                            language=definition.language,
                            started_at=started_at,
                            channel="phone",
                            direction="inbound",
                            provider_account_sid=transport.account,
                            provider_call_sid=transport.call,
                            provider_stream_sid=transport.stream,
                            masked_caller=transport.masked_caller,
                            recording_consented=consent_branch,
                            consent_source="exotel_ivr_branch"
                            if consent_branch
                            else None,
                            consent_at=admitted_at if consent_branch else None,
                            consent_disclosure_version=disclosure,
                        )
                        async with asyncio.timeout(5), sessions() as db:
                            if not await create_conversation(db, admission):
                                raise InvalidStream("duplicate_call")
                            await db.commit()
                        persisted_at = monotonic()
                        capture = ConversationCapture(
                            sessions, admission, state.logger, settings
                        )
                        transport.capture = capture.observe
                    state.logger.info(
                        "exotel.voice.admitted",
                        sample_rate=16000,
                        encoding="pcm16le",
                        recording_consent="ivr_branch" if consent_branch else "unknown",
                        socket_accept_ms=round((accepted_at - started) * 1000),
                        stream_admission_ms=round((admitted_mono - accepted_at) * 1000),
                        session_setup_ms=round(
                            (session_created_at - admitted_mono) * 1000
                        ),
                        persistence_ms=round(
                            (persisted_at - session_created_at) * 1000
                        ),
                        session_budget_seconds=budget_seconds,
                    )
                    startup_task = transport.startup_task
                    assert startup_task is not None
                    if startup_task.done():
                        await startup_task
                    voice_task = asyncio.create_task(
                        run_voice(
                            transport,
                            engine,
                            definition,
                            settings,
                            capture=capture.observe,
                        )
                        if capture is not None
                        else run_voice(transport, engine, definition, settings)
                    )
                    try:
                        done, _ = await asyncio.wait(
                            (voice_task, startup_task),
                            return_when=asyncio.FIRST_COMPLETED,
                        )
                        if startup_task in done and not startup_task.cancelled():
                            await startup_task
                        await voice_task
                    finally:
                        voice_task.cancel()
                        await asyncio.gather(voice_task, return_exceptions=True)
                    reason = transport.reason
            except InvalidStream as exc:
                reason, code = exc.reason, 1008
            except VoiceError as exc:
                reason, code = exc.code, 1011
            except SQLAlchemyError:
                reason, code = "history_unavailable", 1013
            except TimeoutError:
                reason, code = "timeout", 1013
            except (WebSocketDisconnect, TransportClosed, OSError):
                reason = (
                    transport.reason if transport is not None else "caller_disconnect"
                )
                if reason == "closed":
                    reason = "caller_disconnect"
            except asyncio.CancelledError:
                reason = "cancelled"
                raise
            except Exception:
                reason, code = "internal_error", 1011
                raise
            finally:
                if transport is not None:
                    await transport.finish_startup(propagate_error=False)
                state.logger.info(
                    "exotel.voice.closed",
                    reason=reason,
                    duration_ms=int((monotonic() - started) * 1000),
                    received_bytes=transport.received_bytes if transport else 0,
                    sent_bytes=transport.sent_bytes if transport else 0,
                    playback_acknowledgements=transport.acknowledged
                    if transport
                    else 0,
                    clears=transport.clears if transport else 0,
                    pending_mark_high_water=transport.pending_high_water
                    if transport
                    else 0,
                    stale_or_duplicate_marks=transport.stale_marks if transport else 0,
                    estimated_cancelled_ms=transport.cancelled_packets * 100
                    if transport
                    else 0,
                )
                with suppress(RuntimeError, OSError, WebSocketDisconnect, TimeoutError):
                    async with asyncio.timeout(1):
                        await socket.close(code=code)
                if (
                    capture is not None
                    and engine is not None
                    and definition is not None
                ):
                    ended_at = datetime.now(UTC)
                    if reason in {"caller_disconnect", "caller_stop", "disconnect"}:
                        status = "disconnected"
                        engine.close("disconnect")
                    elif reason == "policy":
                        status = "completed"
                    elif reason == "cancelled":
                        status = "cancelled"
                        engine.close("cancelled")
                    elif reason in {
                        "timeout",
                        "inactivity",
                        "usage_limit",
                        "closing_audio_unconfirmed",
                    }:
                        status = "interrupted"
                        engine.close("timeout")
                    else:
                        status = "failed"
                        engine.close("failure")
                    with CancelScope(shield=True):
                        await capture.finish(
                            definition, engine.state, status, reason, ended_at
                        )


@router.get("/telephony/exotel/recording-hint", status_code=200)
async def recording_hint(
    request: Request,
    call_sid: Annotated[
        str, Query(alias="CallSid", max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    ],
) -> Response:
    """A Passthru hint can schedule the first lookup without authorizing import."""
    state = request.app.state
    settings = state.settings
    account = settings.exotel_account_sid
    if (
        state.sessions is not None
        and account
        and settings.exotel_consent_stream_password
    ):
        async with state.sessions() as db, db.begin():
            await db.execute(
                update(Record)
                .where(
                    Record.channel == "phone",
                    Record.provider_call_sid == call_sid,
                    Record.provider_account_sid == account.get_secret_value(),
                    Record.user_id == settings.exotel_owner_user_id,
                    Record.organization_id == settings.exotel_owner_organization_id,
                    Record.ended_at.is_not(None),
                    Record.recording_consented,
                    Record.recording_status == "pending",
                    Record.recording_attempts == 0,
                    Record.recording_next_attempt_at.is_(None),
                )
                .values(recording_next_attempt_at=datetime.now(UTC))
            )
    return Response(status_code=200)
