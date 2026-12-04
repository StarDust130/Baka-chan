"""Isolated Exotel Voicebot connectivity test."""

import asyncio
import base64
import binascii
import hmac
import json
import re
from uuid import uuid4

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import SecretStr

router = APIRouter()


class InvalidStream(Exception):
    def __init__(self, reason: str) -> None:
        self.reason = reason


def safe_value(value: object, allowed: set[str]) -> str:
    if isinstance(value, (str, int)) and str(value) in allowed:
        return str(value)
    return "missing" if value is None else "other"


def numeric_value(value: object) -> int | None:
    if type(value) is int and 0 <= value <= 999999:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,6}", value):
        return int(value)
    return None


def valid_bit_rate(value: object, sample_rate: int | None) -> bool:
    if sample_rate not in (8000, 16000, 24000):
        return False
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,6}kbps", value):
        return int(value[:-4]) == sample_rate * 16 // 1000
    return numeric_value(value) in (16, sample_rate * 16 // 1000)


def safe_bit_rate(value: object) -> str:
    """Expose only bounded numeric bitrate metadata, never arbitrary text."""
    if type(value) is int and 0 <= value <= 999999:
        return str(value)
    if isinstance(value, str) and re.fullmatch(
        r"[0-9]{1,6}(?: ?(?:kbps|bps|bits?))?", value, re.IGNORECASE
    ):
        return value
    return "missing" if value is None else "other"


def valid_id(value: object) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value))


def authorized(socket: WebSocket, *, branch_password: SecretStr | None = None) -> bool:
    settings = socket.app.state.settings
    username, password = (
        settings.exotel_stream_username,
        branch_password
        if branch_password is not None
        else settings.exotel_stream_password,
    )
    if username is None or password is None or settings.exotel_account_sid is None:
        return False
    user, secret = username.get_secret_value(), password.get_secret_value()
    if not user or not secret or not settings.exotel_account_sid.get_secret_value():
        return False
    expected = base64.b64encode(f"{user}:{secret}".encode()).decode()
    headers = socket.headers.getlist("authorization")
    return len(headers) == 1 and hmac.compare_digest(
        headers[0].encode(), f"Basic {expected}".encode()
    )


async def receive(socket: WebSocket) -> dict:
    message = await socket.receive()
    if message["type"] == "websocket.disconnect":
        raise WebSocketDisconnect(message.get("code", 1000))
    data = message.get("text")
    if not isinstance(data, str) or len(data) > 140_000:
        raise InvalidStream("non_text_or_oversize_message")
    try:
        event = json.loads(data)
    except (ValueError, RecursionError):
        raise InvalidStream("invalid_json") from None
    if not isinstance(event, dict):
        raise InvalidStream("non_object_message")
    return event


@router.websocket("/telephony/exotel/test")
async def exotel_test(socket: WebSocket) -> None:
    settings = socket.app.state.settings
    logger = socket.app.state.logger
    if not settings.exotel_test_enabled or not authorized(socket):
        await socket.close(code=1008)
        return
    lock = socket.app.state.exotel_test_lock
    if lock.locked():
        await socket.close(code=1013)
        return
    await lock.acquire()
    correlation = uuid4().hex
    received = sent = acknowledgements = 0
    event_type = "none"
    details: dict = {}
    try:
        await socket.accept()
        logger.info("exotel.test.connected", connection_id=correlation)
        async with asyncio.timeout(settings.exotel_test_duration_seconds):
            event = await receive(socket)
            event_type = safe_value(
                event.get("event"),
                {"connected", "start", "media", "dtmf", "mark", "stop"},
            )
            if event.get("event") != "connected":
                raise InvalidStream("expected_connected")
            event = await receive(socket)
            event_type = safe_value(
                event.get("event"),
                {"connected", "start", "media", "dtmf", "mark", "stop"},
            )
            start = event.get("start")
            if event.get("event") != "start":
                raise InvalidStream("expected_start")
            if not isinstance(start, dict):
                raise InvalidStream("invalid_start_object")
            stream = start.get("stream_sid")
            call = start.get("call_sid")
            account = start.get("account_sid")
            fmt = start.get("media_format")
            encoding = fmt.get("encoding") if isinstance(fmt, dict) else None
            sample_rate = (
                numeric_value(fmt.get("sample_rate")) if isinstance(fmt, dict) else None
            )
            account_match = isinstance(account, str) and hmac.compare_digest(
                account.encode(),
                settings.exotel_account_sid.get_secret_value().encode(),
            )
            failures = []
            if not valid_id(stream):
                failures.append("invalid_start_stream_sid")
            if event.get("stream_sid") != stream:
                failures.append("stream_sid_mismatch")
            if not valid_id(call):
                failures.append("invalid_call_sid")
            if not account_match:
                failures.append("account_sid_mismatch")
            if not isinstance(fmt, dict):
                failures.append("invalid_media_format")
            else:
                # "base64" describes transport; Exotel specifies PCM16 underneath.
                if encoding not in ("audio/x-raw", "raw", "raw/slin", "base64"):
                    failures.append("unsupported_encoding")
                if sample_rate != settings.exotel_sample_rate:
                    failures.append("sample_rate_mismatch")
            if failures:
                details["failures"] = failures
                raise InvalidStream("invalid_start_metadata")

            # This isolated test echoes bytes unchanged. Bitrate metadata is
            # advisory here, not an authorization or codec-negotiation check.
            bit_rate = fmt.get("bit_rate") if isinstance(fmt, dict) else None
            if not valid_bit_rate(bit_rate, sample_rate):
                logger.warning(
                    "exotel.test.bitrate_metadata_mismatch",
                    connection_id=correlation,
                    reported_bit_rate=safe_bit_rate(bit_rate),
                    sample_rate=sample_rate,
                )
            details = {}
            logger.info(
                "exotel.test.started",
                connection_id=correlation,
                encoding="audio/x-raw",
                sample_rate=settings.exotel_sample_rate,
                bit_depth=16,
            )
            buffer = bytearray()
            pending: set[str] = set()
            mark_number = 0
            while True:
                event = await receive(socket)
                kind = event.get("event")
                event_type = safe_value(
                    kind, {"connected", "start", "media", "dtmf", "mark", "stop"}
                )
                if event.get("stream_sid") != stream:
                    raise InvalidStream("stream_sid_mismatch")
                if kind == "stop":
                    stop = event.get("stop")
                    if (
                        not isinstance(stop, dict)
                        or stop.get("call_sid") != call
                        or stop.get("account_sid") != account
                    ):
                        raise InvalidStream("invalid_stop_metadata")
                    break
                if kind == "dtmf":
                    continue
                if kind == "mark":
                    mark = event.get("mark")
                    name = mark.get("name") if isinstance(mark, dict) else None
                    if not isinstance(name, str) or name not in pending:
                        raise InvalidStream("unknown_playback_mark")
                    pending.remove(name)
                    acknowledgements += 1
                    logger.info(
                        "exotel.test.playback_acknowledged", connection_id=correlation
                    )
                    continue
                if kind != "media" or not isinstance(event.get("media"), dict):
                    raise InvalidStream("unexpected_event_or_invalid_media")
                payload = event["media"].get("payload")
                if not isinstance(payload, str) or len(payload) > 133_336:
                    raise InvalidStream("invalid_or_oversize_payload")
                try:
                    audio = base64.b64decode(payload, validate=True)
                except (ValueError, binascii.Error):
                    raise InvalidStream("invalid_base64") from None
                if not audio or len(audio) > 100_000 or len(audio) % 2:
                    raise InvalidStream("invalid_audio_size")
                received += len(audio)
                buffer.extend(audio)
                size = min(len(buffer) // 320 * 320, 99_840)
                if size >= 3200:
                    chunk = bytes(buffer[:size])
                    del buffer[:size]
                    await socket.send_json(
                        {
                            "event": "media",
                            "stream_sid": stream,
                            "media": {"payload": base64.b64encode(chunk).decode()},
                        }
                    )
                    sent += size
                    if len(pending) >= 300:
                        raise InvalidStream("too_many_pending_marks")
                    mark_number += 1
                    name = str(mark_number)
                    pending.add(name)
                    await socket.send_json(
                        {"event": "mark", "stream_sid": stream, "mark": {"name": name}}
                    )
    except TimeoutError:
        logger.info("exotel.test.timeout", connection_id=correlation)
    except InvalidStream as exc:
        logger.info(
            "exotel.test.invalid_stream",
            connection_id=correlation,
            reason=exc.reason,
            event_type=event_type,
            **details,
        )
    except WebSocketDisconnect:
        pass
    finally:
        logger.info(
            "exotel.test.closed",
            connection_id=correlation,
            received_bytes=received,
            sent_bytes=sent,
            playback_acknowledgements=acknowledgements,
        )
        try:
            await socket.close(code=1000)
        except (RuntimeError, OSError, WebSocketDisconnect):
            pass
        finally:
            lock.release()
