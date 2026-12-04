import os
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import jwt
import pytest
import pytest_asyncio
from clerk_backend_api.security.types import AuthenticateRequestOptions
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI

from baka_chan.core.config import Settings
from baka_chan.main import create_app

ISSUER = "https://clerk.example"
PARTY = "http://localhost:3000"


@pytest.fixture
def embedding_provider(request: pytest.FixtureRequest) -> str:
    return getattr(request, "param", "lexical")


@pytest.fixture
def app(request: pytest.FixtureRequest, embedding_provider: str) -> FastAPI:
    database_url = None
    if request.node.get_closest_marker("postgres"):
        database_url = os.environ.get("TEST_DATABASE_URL")
        if not database_url:
            pytest.skip("Set TEST_DATABASE_URL to a migrated test database")
    return create_app(
        Settings.model_validate(
            {
                "app_env": "test",
                "embedding_provider": embedding_provider,
                "max_agents_per_organization": 3,
                "database_url": database_url,
                "clerk_secret_key": None,
                "clerk_issuer": ISSUER,
                "allowed_origins": [PARTY],
                "supabase_url": None,
                "supabase_storage_key": None,
            }
        )
    )


@pytest.fixture
def clerk_token(app: FastAPI) -> Callable[[str], str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    app.state.clerk_options = AuthenticateRequestOptions(
        jwt_key=public.decode(),
        accepts_token=["session_token"],
        authorized_parties=[PARTY],
    )
    org = "org_" + uuid4().hex
    other = "org_" + uuid4().hex

    def token(
        alias: str,
        *,
        expires_in: int = 360,
        user: str | None = None,
        session: str = "sess_fixture",
    ) -> str:
        if alias == "invalid":
            return alias
        now = int(datetime.now(UTC).timestamp())
        claims = {
            "sub": f"user_{user or alias}",
            "iss": "https://other.example" if alias == "wrong-issuer" else ISSUER,
            "sid": session,
            "azp": "https://other.example" if alias == "wrong-origin" else PARTY,
            "iat": now - 120,
            "exp": now - 60 if alias == "expired" else now + expires_in,
            "v": 2,
            "sts": "pending" if alias == "pending" else "active",
        }
        if alias != "no-org":
            claims["o"] = {
                "id": other if alias == "bob" else org,
                "rol": "member" if alias in {"member", "manager"} else "admin",
            }
        if alias == "manager":
            claims["fea"] = "o:agents"
            claims["o"].update({"per": "manage", "fpm": "1"})
        return jwt.encode(claims, key, algorithm="RS256")

    return token


@pytest_asyncio.fixture
async def client(
    app: FastAPI, clerk_token: Callable[[str], str]
) -> AsyncIterator[httpx.AsyncClient]:
    async def sign(request: httpx.Request) -> None:
        alias = request.headers.get("Authorization", "").removeprefix("Bearer ")
        if alias:
            request.headers["Authorization"] = f"Bearer {clerk_token(alias)}"

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
            event_hooks={"request": [sign]},
        ) as api_client,
    ):
        yield api_client
