import asyncio
import json

import httpx
import pytest
from structlog.contextvars import get_contextvars

from baka_chan.core.config import Settings
from baka_chan.core.exceptions import OperationTimedOut
from baka_chan.core.logging import make_logger
from baka_chan.main import create_app


@pytest.mark.asyncio
async def test_concurrent_requests_and_failures_are_correlated(
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings = Settings.model_validate(
        {
            "app_env": "production",
            "clerk_secret_key": None,
            "database_url": "postgresql://localhost/test?sslmode=verify-full",
            "allowed_origins": ["https://studio.example"],
        }
    )
    app = create_app(settings)

    @app.get("/test/fail")
    async def fail() -> None:
        await asyncio.sleep(0)
        app.state.logger.info("test.nested")
        raise RuntimeError("sensitive-diagnostic")

    @app.get("/test/timeout")
    async def timeout() -> None:
        raise OperationTimedOut()

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        headers = {"Origin": "https://studio.example", "X-Request-ID": "untrusted"}
        first, second = await asyncio.gather(
            client.get("/test/fail?token=ignored-value", headers=headers),
            client.get("/test/fail", headers=headers),
        )
        timed_out = await client.get("/test/timeout")
        preflight = await client.options(
            "/test/fail", headers={**headers, "Access-Control-Request-Method": "GET"}
        )
    assert "request_id" not in get_contextvars()
    assert preflight.status_code == 200
    assert preflight.headers["X-Request-ID"] != "untrusted"
    assert timed_out.status_code == 504
    assert timed_out.json()["error"]["code"] == "operation_timeout"
    ids = {response.headers["X-Request-ID"] for response in (first, second)}
    assert len(ids) == 2 and "untrusted" not in ids
    for response in (first, second):
        assert response.status_code == 500
        assert (
            response.headers["Access-Control-Allow-Origin"] == "https://studio.example"
        )
        assert (
            response.json()["error"]["request_id"] == response.headers["X-Request-ID"]
        )

    output = capsys.readouterr().out
    assert "sensitive-diagnostic" not in output
    assert "ignored-value" not in output
    records = [json.loads(line) for line in output.splitlines()]
    assert {
        item["request_id"] for item in records if item["event"] == "test.nested"
    } == ids
    assert {item["event"] for item in records} >= {
        "application.started",
        "application.stopped",
        "http.request_completed",
    }


def test_development_logs_are_readable(capsys: pytest.CaptureFixture[str]) -> None:
    logger = make_logger(Settings(app_env="development"))
    logger.info("application.started", component="lifespan")
    line = capsys.readouterr().out.strip()
    assert line and not line.startswith("{")
    assert "application.started" in line and "lifespan" in line
