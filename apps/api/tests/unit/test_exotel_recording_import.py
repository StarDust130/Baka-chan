from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from baka_chan.core.config import Settings
from baka_chan.persistence import exotel_recordings
from baka_chan.persistence.models import ConversationRecord


@pytest.mark.parametrize(
    "url",
    [
        "http://exotelrecordings.s3.amazonaws.com/a.mp3?Signature=x",
        "https://exotelrecordings.s3.amazonaws.com@127.0.0.1/a.mp3?Signature=x",
        "https://exotelrecordings.s3.amazonaws.com.evil.test/a.mp3?Signature=x",
        "https://exotelrecordings.s3.amazonaws.com:444/a.mp3?Signature=x",
        "https://exotelrecordings.s3.amazonaws.com/a.mp3",
    ],
)
def test_recording_rejects_unapproved_urls(url):
    assert not exotel_recordings.approved_url(url, "exotelrecordings.s3.amazonaws.com")


@pytest.mark.asyncio
@pytest.mark.parametrize("result", ["ok", "redirect", "bad_audio", "wrong_account"])
async def test_import_checks_provider_and_download_independently(monkeypatch, result):
    host = "exotelrecordings.s3.amazonaws.com"
    settings = Settings(
        exotel_api_key=SecretStr("test-key"),
        exotel_api_token=SecretStr("test-token"),
        exotel_recording_host=host,
    )
    row = cast(
        ConversationRecord,
        SimpleNamespace(
            id=uuid4(),
            provider_account_sid="ACdemo",
            provider_call_sid="CAdemo",
        ),
    )
    mp3 = b"\xff\xfb\x90\x64" + bytes(413)
    visited = []

    def respond(request):
        visited.append(request.url.host)
        if request.url.host == "api.exotel.com":
            assert "authorization" in request.headers
            assert request.url.params["Sid"] == "CAdemo"
            return httpx.Response(
                200,
                json={
                    "Calls": [
                        {
                            "AccountSid": "other"
                            if result == "wrong_account"
                            else "ACdemo",
                            "Sid": "CAdemo",
                            "Direction": "inbound",
                            "PreSignedRecordingUrl": f"https://{host}/sample.mp3?X-Amz-Signature=fake",
                        }
                    ]
                },
            )
        assert request.url.host == host
        assert "authorization" not in request.headers
        if result == "redirect":
            return httpx.Response(302, headers={"location": "http://127.0.0.1/"})
        return httpx.Response(
            200,
            headers={"content-type": "audio/mpeg"},
            content=mp3 if result != "bad_audio" else b"<html>",
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    monkeypatch.setattr(exotel_recordings.httpx, "AsyncClient", lambda **kwargs: client)
    uploaded = AsyncMock()
    monkeypatch.setattr(
        exotel_recordings,
        "RecordingStorage",
        lambda _: SimpleNamespace(upload=uploaded),
    )
    if result != "ok":
        with pytest.raises(exotel_recordings.RecordingImportError):
            await exotel_recordings.import_recording(settings, row)
        uploaded.assert_not_awaited()
        assert len(visited) == (1 if result == "wrong_account" else 2)
    else:
        path, size = await exotel_recordings.import_recording(settings, row)
        assert path.startswith(f"{row.id}/") and path.endswith(".mp3")
        assert size == len(mp3)
        uploaded.assert_awaited_once()
