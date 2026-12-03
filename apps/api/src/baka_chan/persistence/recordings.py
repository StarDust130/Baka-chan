"""Private Supabase Storage adapter. Only server-selected paths enter this module."""

import asyncio
from collections.abc import AsyncIterable

import httpx

from baka_chan.core.config import Settings

MAX_RECORDING_BYTES = 32 * 1024 * 1024
RECORDING_BUCKET = "call-recordings"
PLAYBACK_TTL_SECONDS = 120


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
        try:
            async with asyncio.timeout(30), self.client() as client:
                response = await client.post(
                    f"{self.base}/object/{RECORDING_BUCKET}/{path}",
                    content=body,
                    headers={
                        "Content-Type": mime_type,
                        "Content-Length": str(size),
                        "x-upsert": "false",
                    },
                )
                if response.is_success:
                    return
                # Paths include a digest. An object already present is the same bytes.
                if response.status_code in (400, 409):
                    error = response.json()
                    if isinstance(error, dict) and (
                        error.get("error") in ("Duplicate", "ResourceAlreadyExists")
                        or error.get("code") == "ResourceAlreadyExists"
                    ):
                        return
        except (httpx.RequestError, TimeoutError, ValueError):
            pass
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
