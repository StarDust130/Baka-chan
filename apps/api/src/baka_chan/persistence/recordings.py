"""Private Supabase Storage adapter. Only server-selected paths enter this module."""

import asyncio
from collections.abc import AsyncIterable

import httpx
import structlog

from baka_chan.core.config import Settings

MAX_RECORDING_BYTES = 32 * 1024 * 1024
RECORDING_BUCKET = "call-recordings"
PLAYBACK_TTL_SECONDS = 120
log = structlog.get_logger(__name__)


class RecordingStorageError(Exception):
    pass


class RecordingStorage:
    def __init__(self, settings: Settings) -> None:
        if settings.supabase_url is None or settings.supabase_storage_key is None:
            raise RecordingStorageError("Recordings are not configured")
        self.origin = str(settings.supabase_url).rstrip("/")
        self.base = f"{self.origin}/storage/v1"
        self.key = settings.supabase_storage_key.get_secret_value()

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            headers={"Authorization": f"Bearer {self.key}", "apikey": self.key},
            timeout=10,
        )

    async def upload(
        self, path: str, mime_type: str, size: int, body: AsyncIterable[bytes]
    ) -> None:
        key = f"{RECORDING_BUCKET}/{path}"
        stage = "bucket"
        status = None
        try:
            async with asyncio.timeout(30), self.client() as client:
                bucket = await client.get(f"{self.base}/bucket/{RECORDING_BUCKET}")
                status = bucket.status_code
                bucket.raise_for_status()
                configuration = bucket.json()
                if (
                    not isinstance(configuration, dict)
                    or configuration.get("public") is not False
                ):
                    raise RecordingStorageError("Recording bucket is not private")
                stage = "upload"
                response = await client.post(
                    f"{self.base}/object/{key}",
                    content=body,
                    headers={
                        "Cache-Control": "private, no-store",
                        "Content-Type": mime_type,
                        "Content-Length": str(size),
                        "x-upsert": "false",
                    },
                )
                status = response.status_code
                if response.is_success or status in (400, 409):
                    payload = response.json()
                    if not isinstance(payload, dict):
                        raise RecordingStorageError("Invalid storage response")
                    if response.is_success and payload.get("Key") == key:
                        return
                    if status in (400, 409) and (
                        payload.get("error") in ("Duplicate", "ResourceAlreadyExists")
                        or payload.get("code") == "ResourceAlreadyExists"
                    ):
                        # Verify a previous attempt committed the content-addressed object.
                        stage = "verify_duplicate"
                        stored = await client.head(
                            f"{self.base}/object/authenticated/{key}"
                        )
                        status = stored.status_code
                        if (
                            stored.status_code == 200
                            and stored.headers.get("content-length") == str(size)
                            and stored.headers.get("content-type", "").split(";", 1)[0]
                            == mime_type
                        ):
                            return
        except (
            RecordingStorageError,
            httpx.HTTPError,
            TimeoutError,
            ValueError,
        ) as error:
            log.warning(
                "recording.storage_failed",
                stage=stage,
                status=status,
                error_type=type(error).__name__,
            )
            raise RecordingStorageError("Recording upload failed") from None
        log.warning("recording.storage_failed", stage=stage, status=status)
        raise RecordingStorageError("Recording upload failed")

    async def sign_playback(self, path: str) -> str:
        try:
            async with asyncio.timeout(10), self.client() as client:
                response = await client.post(
                    f"{self.base}/object/sign/{RECORDING_BUCKET}/{path}",
                    json={"expiresIn": PLAYBACK_TTL_SECONDS},
                )
                response.raise_for_status()
                payload = response.json()
                signed = payload.get("signedURL") if isinstance(payload, dict) else None
                expected = f"/object/sign/{RECORDING_BUCKET}/{path}?token="
                if isinstance(signed, str) and signed.startswith(expected):
                    return self.base + signed
        except (httpx.HTTPError, TimeoutError, ValueError):
            pass
        raise RecordingStorageError("Recording playback unavailable")
