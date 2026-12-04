import base64

import pytest
from fastapi import FastAPI, WebSocketDisconnect
from fastapi.testclient import TestClient
from pydantic import SecretStr

PATH = "/api/v1/telephony/exotel/test"
AUTH = {"Authorization": "Basic " + base64.b64encode(b"user:pass").decode()}


@pytest.fixture
def client(app: FastAPI):
    app.state.settings.exotel_test_enabled = True
    app.state.settings.exotel_account_sid = SecretStr("account")
    app.state.settings.exotel_stream_username = SecretStr("user")
    app.state.settings.exotel_stream_password = SecretStr("pass")
    app.state.settings.exotel_sample_rate = 16000
    with TestClient(app) as test_client:
        yield test_client


def start(ws, encoding="audio/x-raw"):
    ws.send_json({"event": "connected"})
    ws.send_json(
        {
            "event": "start",
            "stream_sid": "stream",
            "start": {
                "stream_sid": "stream",
                "call_sid": "call",
                "account_sid": "account",
                "media_format": {
                    "encoding": encoding,
                    "sample_rate": "16000",
                    "bit_rate": "16",
                },
            },
        }
    )


def test_authentication_and_disabled(client, app):
    for headers in ({}, {"Authorization": "Basic wrong"}):
        with (
            pytest.raises(WebSocketDisconnect),
            client.websocket_connect(PATH, headers=headers),
        ):
            pass
    app.state.settings.exotel_test_enabled = False
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(PATH, headers=AUTH),
    ):
        pass


def test_echo_ack_stop_and_cleanup(client):
    payload = base64.b64encode(bytes(3200)).decode()
    with client.websocket_connect(PATH, headers=AUTH) as ws:
        start(ws)
        ws.send_json(
            {"event": "media", "stream_sid": "stream", "media": {"payload": payload}}
        )
        assert ws.receive_json()["media"]["payload"] == payload
        mark = ws.receive_json()["mark"]["name"]
        ws.send_json({"event": "mark", "stream_sid": "stream", "mark": {"name": mark}})
        ws.send_json(
            {
                "event": "stop",
                "stream_sid": "stream",
                "stop": {"call_sid": "call", "account_sid": "account"},
            }
        )
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    with client.websocket_connect(PATH, headers=AUTH):
        pass


@pytest.mark.parametrize(
    "event",
    [
        {"event": "unknown", "stream_sid": "stream"},
        {"event": "media", "stream_sid": "stream", "media": {"payload": "!!!"}},
        {"event": "media", "stream_sid": "stream", "media": {"payload": "AA=="}},
    ],
)
def test_invalid_events(client, event):
    with client.websocket_connect(PATH, headers=AUTH) as ws:
        start(ws)
        ws.send_json(event)
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_unsupported_format(client):
    with client.websocket_connect(PATH, headers=AUTH) as ws:
        start(ws, "audio/mulaw")
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_concurrency(client):
    with client.websocket_connect(PATH, headers=AUTH):
        with (
            pytest.raises(WebSocketDisconnect),
            client.websocket_connect(PATH, headers=AUTH),
        ):
            pass


def test_duration(client, app):
    app.state.settings.exotel_test_duration_seconds = 1
    with client.websocket_connect(PATH, headers=AUTH) as ws:
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_start_diagnostics_are_specific_and_sanitized(client, app):
    from unittest.mock import Mock

    logger = Mock()
    app.state.logger = logger
    with client.websocket_connect(PATH, headers=AUTH) as ws:
        ws.send_json({"event": "connected"})
        ws.send_json(
            {
                "event": "start",
                "stream_sid": "stream",
                "start": {
                    "stream_sid": "stream",
                    "call_sid": "call",
                    "account_sid": "wrong-secret-account",
                    "from": "+911234567890",
                    "private-secret-field": "private-secret-value",
                    "media_format": {
                        "encoding": "audio/mulaw",
                        "sample_rate": "8000",
                        "bit_rate": "8",
                    },
                },
            }
        )
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    call = next(
        c
        for c in logger.info.call_args_list
        if c.args[0] == "exotel.test.invalid_stream"
    )
    assert call.kwargs["reason"] == "invalid_start_metadata"
    assert call.kwargs["event_type"] == "start"
    assert set(call.kwargs["failures"]) == {
        "account_sid_mismatch",
        "unsupported_encoding",
        "sample_rate_mismatch",
    }
    assert not any(
        secret in str(call)
        for secret in (
            "wrong-secret-account",
            "+911234567890",
            "private-secret-field",
            "private-secret-value",
        )
    )


def test_invalid_json_diagnostic(client, app):
    from unittest.mock import Mock

    logger = Mock()
    app.state.logger = logger
    with client.websocket_connect(PATH, headers=AUTH) as ws:
        ws.send_text("not-json-secret")
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    call = next(
        c
        for c in logger.info.call_args_list
        if c.args[0] == "exotel.test.invalid_stream"
    )
    assert call.kwargs["reason"] == "invalid_json"
    assert "not-json-secret" not in str(call)


@pytest.mark.parametrize(
    ("encoding", "rate", "bit_rate"),
    [
        ("base64", "8000", "128kbps"),
        ("base64", "16000", "256kbps"),
        ("base64", 16000, "128kbps"),
        ("base64", 16000, "16kbps"),
        ("raw", 16000, 128),
        ("raw", 16000, True),
        ("raw", 16000, 256000),
        ("audio/x-raw", "8000", "16"),
        ("raw", "8000", "128"),
        ("raw", 8000, 256),
        ("raw", 16000, 256),
        ("raw/slin", "16000", "256"),
        ("raw", 24000, "384"),
    ],
)
def test_supported_pcm_formats_echo(client, app, encoding, rate, bit_rate):
    from unittest.mock import Mock

    logger = Mock()
    app.state.logger = logger
    app.state.settings.exotel_sample_rate = int(rate)
    payload = base64.b64encode(bytes(3200)).decode()
    with client.websocket_connect(PATH, headers=AUTH) as ws:
        ws.send_json({"event": "connected"})
        ws.send_json(
            {
                "event": "start",
                "stream_sid": "stream",
                "start": {
                    "stream_sid": "stream",
                    "call_sid": "call",
                    "account_sid": "account",
                    "media_format": {
                        "encoding": encoding,
                        "sample_rate": rate,
                        "bit_rate": bit_rate,
                    },
                },
            }
        )
        ws.send_json(
            {"event": "media", "stream_sid": "stream", "media": {"payload": payload}}
        )
        assert ws.receive_json()["media"]["payload"] == payload

    if (encoding, rate, bit_rate) == ("base64", 16000, "128kbps"):
        warning = next(
            call
            for call in logger.warning.call_args_list
            if call.args == ("exotel.test.bitrate_metadata_mismatch",)
        )
        assert warning.kwargs["sample_rate"] == 16000
        assert warning.kwargs["reported_bit_rate"] == "128kbps"


@pytest.mark.parametrize(
    ("encoding", "rate", "bit_rate"),
    [
        ("raw", 8000, 256),
        ("ulaw", 16000, 256),
    ],
)
def test_reject_incompatible_pcm_formats(client, app, encoding, rate, bit_rate):
    app.state.settings.exotel_sample_rate = 16000
    with client.websocket_connect(PATH, headers=AUTH) as ws:
        ws.send_json({"event": "connected"})
        ws.send_json(
            {
                "event": "start",
                "stream_sid": "stream",
                "start": {
                    "stream_sid": "stream",
                    "call_sid": "call",
                    "account_sid": "account",
                    "media_format": {
                        "encoding": encoding,
                        "sample_rate": rate,
                        "bit_rate": bit_rate,
                    },
                },
            }
        )
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_input_pcm_sample_alignment_and_output_buffering(client):
    with client.websocket_connect(PATH, headers=AUTH) as ws:
        start(ws)
        for size in (1602, 1598):
            ws.send_json(
                {
                    "event": "media",
                    "stream_sid": "stream",
                    "media": {"payload": base64.b64encode(bytes(size)).decode()},
                }
            )
        assert len(base64.b64decode(ws.receive_json()["media"]["payload"])) == 3200
        assert ws.receive_json()["event"] == "mark"
