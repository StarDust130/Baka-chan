"""Opt-in inbound Exotel route for the synthetic Asha demo."""

import asyncio
from contextlib import suppress
from time import monotonic
from uuid import uuid4

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from structlog.contextvars import bound_contextvars

from baka_chan.api.routes.exotel import InvalidStream, authorized
from baka_chan.api.routes.exotel_transport import admit_stream
from baka_chan.api.routes.voice import aangan_session
from baka_chan.voice.empirio import run_voice
from baka_chan.voice.protocol import TransportClosed, VoiceError

router = APIRouter()


@router.websocket("/telephony/exotel/voice")
async def exotel_voice(socket: WebSocket) -> None:
    state = socket.app.state
    settings = state.settings
    account = settings.exotel_account_sid
    if (
        not settings.exotel_enabled
        or settings.exotel_sample_rate != 16000
        or account is None
        or not authorized(socket)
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
        with bound_contextvars(connection_id=uuid4().hex):
            try:
                async with asyncio.timeout(settings.exotel_max_call_duration_seconds):
                    await socket.accept()
                    async with asyncio.timeout(5):
                        transport = await admit_stream(
                            socket, account.get_secret_value()
                        )
                    state.logger.info(
                        "exotel.voice.admitted", sample_rate=16000, encoding="pcm16le"
                    )
                    engine, snapshot = aangan_session(
                        "exotel-aangan-demo", "hinglish", demo=True
                    )
                    transport.start_ingress()
                    voice_task = asyncio.create_task(
                        run_voice(transport, engine, snapshot.definition, settings)
                    )
                    startup_task = transport.startup_task
                    assert startup_task is not None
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
                        await transport.finish_startup()
                    reason = transport.reason
            except InvalidStream as exc:
                reason, code = exc.reason, 1008
            except VoiceError as exc:
                reason, code = exc.code, 1011
            except TimeoutError:
                reason, code = "timeout", 1013
            except (WebSocketDisconnect, TransportClosed, OSError):
                reason = "caller_disconnect"
            except asyncio.CancelledError:
                reason = "cancelled"
                raise
            finally:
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
