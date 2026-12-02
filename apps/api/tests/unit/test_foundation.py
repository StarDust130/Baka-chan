from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from baka_chan.agents.schemas import AgentDefinition
from baka_chan.core.config import Settings

pytestmark = pytest.mark.asyncio


async def test_health_and_readiness_without_database(client: httpx.AsyncClient) -> None:
    health = await client.get(
        "/api/v1/health", headers={"Origin": "http://localhost:3000"}
    )
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "version": "0.1.0"}
    assert health.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"
    ready = await client.get("/api/v1/ready")
    assert ready.status_code == 503
    assert ready.json()["error"]["request_id"] == ready.headers["X-Request-ID"]
    assert ready.headers["X-Request-ID"] != health.headers["X-Request-ID"]


@pytest.mark.parametrize(
    ("token", "status"),
    [
        (None, 401),
        ("expired", 401),
        ("no-org", 403),
        ("pending", 403),
        ("wrong-issuer", 401),
        ("wrong-origin", 401),
        ("invalid", 401),
    ],
)
async def test_authentication_failure(
    client: httpx.AsyncClient, token: str | None, status: int
) -> None:
    headers = {"Authorization": f"Bearer {token}"} if token is not None else {}
    response = await client.get("/api/v1/agents", headers=headers)
    assert response.status_code == status
    assert response.json()["error"]["request_id"] == response.headers["X-Request-ID"]
    if status == 401:
        assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_validation_rejects_unsafe_configuration() -> None:
    for extra in (
        {"owner_id": "somebody-else"},
        {"name": " "},
        {"instructions": "before\x00after"},
        {"max_session_seconds": True},
        {"allowed_tools": ["callback", "callback"]},
        {"voice": "example"},
    ):
        with pytest.raises(ValidationError):
            AgentDefinition.model_validate(
                {"name": "Example", "instructions": "Say hello.", **extra}
            )


async def test_production_settings_require_verified_tls() -> None:
    with pytest.raises(ValidationError, match="sslmode"):
        Settings.model_validate(
            {
                "app_env": "production",
                "database_url": "postgresql://localhost/test",
            }
        )


async def test_empty_dotenv_placeholders_are_optional(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    for key in ("CLERK_ISSUER", "CLERK_SECRET_KEY", "DATABASE_URL", "APP_ENV"):
        monkeypatch.delenv(key, raising=False)
    (tmp_path / ".env").write_text("CLERK_ISSUER=\nCLERK_SECRET_KEY=\nDATABASE_URL=\n")
    settings = Settings()
    assert settings.clerk_issuer is None
    assert settings.postgres_url() is None


@pytest.mark.asyncio
async def test_oversized_json_fails_before_parsing(client: httpx.AsyncClient) -> None:
    async def chunks():
        for _ in range(3):
            yield b" " * (1024 * 1024)

    result = await client.post(
        "/api/v1/agents",
        headers={"Content-Type": "application/json"},
        content=chunks(),
    )
    assert result.status_code == 413, result.text
    assert result.json()["error"]["request_id"] == result.headers["X-Request-ID"]
