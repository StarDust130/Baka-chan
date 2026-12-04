"""Reconcile consented Exotel recordings outside the realtime session."""

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from tempfile import SpooledTemporaryFile
from urllib.parse import parse_qs, urlsplit

import httpx
import structlog
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from baka_chan.core.config import Settings
from baka_chan.persistence.conversations import mark_stale
from baka_chan.persistence.models import ConversationRecord as Record
from baka_chan.persistence.recordings import MAX_RECORDING_BYTES, RecordingStorage

MAX_ATTEMPTS = 8
LEASE = timedelta(minutes=2)
POLL_SECONDS = 15
log = structlog.get_logger(__name__)


class RecordingImportError(Exception):
    """The provider has no safely importable recording at present."""


def approved_url(url: str, host: str) -> bool:
    parsed = urlsplit(url)
    query = parse_qs(parsed.query)
    return (
        parsed.scheme == "https"
        and parsed.netloc == host
        and not parsed.fragment
        and bool(query.get("X-Amz-Signature") or query.get("Signature"))
    )


async def recording_url(
    client: httpx.AsyncClient, settings: Settings, account: str, call: str
) -> str:
    key, token = settings.exotel_api_key, settings.exotel_api_token
    assert key is not None and token is not None
    endpoint = (
        f"https://{settings.exotel_recording_api_host}/v1/Accounts/{account}/Calls.json"
    )
    async with client.stream(
        "GET",
        endpoint,
        params={"Sid": call, "RecordingUrlValidity": 5},
        auth=(key.get_secret_value(), token.get_secret_value()),
    ) as response:
        response.raise_for_status()
        body = bytearray()
        async for part in response.aiter_bytes(65536):
            body.extend(part)
            if len(body) > 1024 * 1024:
                raise RecordingImportError("Call Details response exceeds limit")
    payload = json.loads(body)
    calls = payload.get("Calls") if isinstance(payload, dict) else None
    if not isinstance(calls, list) or len(calls) != 1:
        raise RecordingImportError("Call Details are not yet available")
    entry = calls[0]
    if (
        not isinstance(entry, dict)
        or entry.get("Sid") != call
        or entry.get("AccountSid") != account
        or entry.get("Direction") != "inbound"
    ):
        raise RecordingImportError("Call Details identity mismatch")
    url = entry.get("PreSignedRecordingUrl")
    host = settings.exotel_recording_host
    if not isinstance(url, str) or host is None or not approved_url(url, host):
        raise RecordingImportError("Approved signed recording URL unavailable")
    return url


async def import_recording(settings: Settings, row: Record) -> tuple[str, int]:
    account, call = row.provider_account_sid, row.provider_call_sid
    assert account and call
    async with (
        asyncio.timeout(60),
        httpx.AsyncClient(
            timeout=10, follow_redirects=False, trust_env=False
        ) as client,
    ):
        url = await recording_url(client, settings, account, call)
        with SpooledTemporaryFile[bytes](max_size=512 * 1024) as file:
            digest = hashlib.sha256()
            size = 0
            async with client.stream("GET", url) as response:
                if response.status_code != 200:
                    raise RecordingImportError("Recording download unavailable")
                mime = response.headers.get("content-type", "").split(";", 1)[0].strip()
                if mime not in {"audio/mpeg", "audio/mp3", "application/octet-stream"}:
                    raise RecordingImportError("Unsupported recording content type")
                length = response.headers.get("content-length")
                if length is not None and not 0 < int(length) <= MAX_RECORDING_BYTES:
                    raise RecordingImportError("Invalid recording length")
                async for part in response.aiter_bytes(65536):
                    size += len(part)
                    if size > MAX_RECORDING_BYTES:
                        raise RecordingImportError("Recording exceeds size limit")
                    digest.update(part)
                    await asyncio.to_thread(file.write, part)
            if length is not None and int(length) != size:
                raise RecordingImportError("Incomplete recording")
            file.seek(0)
            header = file.read(10)
            if (
                header.startswith(b"ID3")
                and len(header) == 10
                and all(n < 128 for n in header[6:])
            ):
                offset = 10 + sum(
                    n << shift for n, shift in zip(header[6:], (21, 14, 7, 0))
                )
                file.seek(offset)
                header = file.read(4)
            if (
                len(header) < 4
                or header[0] != 255
                or header[1] & 0xE0 != 0xE0
                or header[1] & 0x06 != 0x02
                or header[1] & 0x18 == 0x08
                or header[2] & 0xF0 in (0, 0xF0)
                or header[2] & 0x0C == 0x0C
            ):
                raise RecordingImportError("Invalid MP3 frame")
            file.seek(0)
            path = f"{row.id}/{digest.hexdigest()}.mp3"

            async def chunks() -> AsyncIterator[bytes]:
                while part := await asyncio.to_thread(file.read, 65536):
                    yield part

            await RecordingStorage(settings).upload(path, "audio/mpeg", size, chunks())
            return path, size


async def reconcile_one(
    factory: async_sessionmaker[AsyncSession], settings: Settings
) -> bool:
    account = settings.exotel_account_sid
    assert account is not None
    scope = (
        (Record.channel == "phone")
        & (Record.user_id == settings.exotel_owner_user_id)
        & (Record.organization_id == settings.exotel_owner_organization_id)
        & (Record.provider_account_sid == account.get_secret_value())
        & Record.recording_consented
    )
    now = datetime.now(UTC)
    lease_until = now + LEASE
    async with factory() as db, db.begin():
        await mark_stale(db, scope)
        row = await db.scalar(
            select(Record)
            .where(
                scope,
                Record.recording_status == "pending",
                Record.ended_at.is_not(None),
                or_(
                    Record.recording_next_attempt_at.is_(None),
                    Record.recording_next_attempt_at <= now,
                ),
            )
            .order_by(Record.ended_at, Record.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if row is None:
            return False
        if row.recording_attempts >= MAX_ATTEMPTS:
            row.recording_status = "failed"
            row.recording_next_attempt_at = None
            return True
        row.recording_attempts += 1
        row.recording_next_attempt_at = lease_until

    values: dict[str, object]
    try:
        path, size = await import_recording(settings, row)
        values = {
            "recording_path": path,
            "recording_size": size,
            "recording_mime_type": "audio/mpeg",
            "recording_status": "available" if row.status == "completed" else "partial",
            "recording_next_attempt_at": None,
        }
    except Exception as exc:
        log.warning(
            "exotel.recording_retry",
            error_type=type(exc).__name__,
            attempt=row.recording_attempts,
        )
        exhausted = row.recording_attempts >= MAX_ATTEMPTS
        values = {
            "recording_status": "failed" if exhausted else "pending",
            "recording_next_attempt_at": None
            if exhausted
            else datetime.now(UTC)
            + timedelta(seconds=min(900, 30 * 2 ** (row.recording_attempts - 1))),
        }
    async with factory() as db, db.begin():
        await db.execute(
            update(Record)
            .where(
                scope,
                Record.id == row.id,
                Record.recording_status == "pending",
                Record.recording_next_attempt_at == lease_until,
            )
            .values(**values)
        )
    return True


async def reconcile_recordings(
    factory: async_sessionmaker[AsyncSession], settings: Settings
) -> None:
    while True:
        try:
            if await reconcile_one(factory, settings):
                continue
        except Exception as exc:
            log.warning(
                "exotel.recording_reconcile_failed", error_type=type(exc).__name__
            )
        await asyncio.sleep(POLL_SECONDS)
