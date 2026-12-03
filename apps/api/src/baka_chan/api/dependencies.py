import asyncio
import unicodedata
from collections.abc import AsyncIterator
from dataclasses import dataclass
from math import isfinite
from time import time
from typing import Annotated, cast

import httpx
from clerk_backend_api import Clerk
from clerk_backend_api.security.authenticaterequest import authenticate_request_async
from clerk_backend_api.security.types import (
    AuthenticateRequestOptions,
    TokenVerificationErrorReason,
)
from fastapi import Depends, HTTPException, Request
from fastapi.requests import HTTPConnection
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from structlog.contextvars import bind_contextvars, reset_contextvars

from baka_chan.core.config import Settings
from baka_chan.core.exceptions import DatabaseUnavailable

bearer = HTTPBearer(bearerFormat="Clerk session token", auto_error=False)


@dataclass(frozen=True)
class OrganizationAccess:
    user_id: str
    organization_id: str
    role: str
    can_manage_agents: bool


@dataclass(frozen=True)
class ClerkSession:
    access: OrganizationAccess
    session_id: str
    expires_at: float

    @property
    def user_id(self) -> str:
        return self.access.user_id

    def same_principal(self, other: "ClerkSession") -> bool:
        return (
            self.session_id == other.session_id
            and self.access.user_id == other.access.user_id
            and self.access.organization_id == other.access.organization_id
        )


@dataclass(frozen=True)
class ClerkUser:
    user_id: str
    session_id: str
    expires_at: float
    name: str | None = None

    def same_principal(self, other: "ClerkUser") -> bool:
        return self.session_id == other.session_id and self.user_id == other.user_id


def clerk_display_name(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    if any(unicodedata.category(char).startswith("C") for char in value):
        return None
    name = " ".join(value.split())
    if (
        not name
        or len(name) > 80
        or any(
            not (unicodedata.category(char)[0] in {"L", "M"} or char in " .'’-")
            for char in name
        )
    ):
        return None
    return name


def unauthorized() -> HTTPException:
    return HTTPException(
        401,
        "A valid Clerk session token is required",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def verified_claims(
    connection: HTTPConnection, token: str
) -> tuple[dict[str, object], float]:
    if not token or len(token) > 8192 or not token.isascii() or not token.isprintable():
        raise unauthorized()
    options: AuthenticateRequestOptions | None = connection.app.state.clerk_options
    settings: Settings = connection.app.state.settings
    if options is None or settings.clerk_issuer is None:
        raise HTTPException(503, "Authentication is unavailable")
    url = connection.url
    scheme = {"ws": "http", "wss": "https"}.get(url.scheme, url.scheme)
    try:
        async with asyncio.timeout(5):
            result = await authenticate_request_async(
                httpx.Request(
                    "GET",
                    str(url.replace(scheme=scheme)),
                    headers={"Authorization": f"Bearer {token}"},
                ),
                options,
            )
    except (httpx.RequestError, TimeoutError):
        raise HTTPException(503, "Authentication is unavailable") from None
    if result.reason in {
        TokenVerificationErrorReason.JWK_FAILED_TO_LOAD,
        TokenVerificationErrorReason.JWK_REMOTE_INVALID,
    }:
        raise HTTPException(503, "Authentication is unavailable")
    claims = result.payload or {}
    expires_at = claims.get("exp")
    if (
        not result.is_signed_in
        or claims.get("v") != 2
        or claims.get("iss") != str(settings.clerk_issuer).rstrip("/")
        or not isinstance(expires_at, (int, float))
        or not isfinite(expires_at)
        or expires_at <= time()
        or not isinstance(claims.get("sub"), str)
        or not claims["sub"].startswith("user_")
        or not isinstance(claims.get("sid"), str)
        or not claims["sid"].startswith("sess_")
    ):
        raise unauthorized()
    return claims, expires_at


async def verify_clerk_session(connection: HTTPConnection, token: str) -> ClerkSession:
    claims, expires_at = await verified_claims(connection, token)
    return ClerkSession(
        organization_access_from_claims(claims),
        cast(str, claims["sid"]),
        expires_at,
    )


def organization_access_from_claims(claims: dict[str, object]) -> OrganizationAccess:
    org = claims.get("org_id")
    role = claims.get("org_role")
    if (
        claims.get("sts") not in (None, "active")
        or not isinstance(claims.get("o"), dict)
        or not isinstance(org, str)
        or not org.startswith("org_")
        or not 4 < len(org) <= 128
        or not isinstance(role, str)
        or not role
    ):
        raise HTTPException(403, "An active organization membership is required")
    permissions = claims.get("org_permissions")
    can_manage = role in {"admin", "org:admin"} or (
        isinstance(permissions, list) and "org:agents:manage" in permissions
    )
    return OrganizationAccess(cast(str, claims["sub"]), org, role, can_manage)


async def verify_clerk_user(connection: HTTPConnection, token: str) -> ClerkUser:
    claims, expires_at = await verified_claims(connection, token)
    if claims.get("sts") not in (None, "active"):
        raise HTTPException(403, "An active Clerk session is required")
    name = clerk_display_name(claims.get("name")) or clerk_display_name(
        claims.get("full_name")
    )
    return ClerkUser(
        cast(str, claims["sub"]), cast(str, claims["sid"]), expires_at, name
    )


async def fetch_clerk_user_name(connection: HTTPConnection, user_id: str) -> str | None:
    settings: Settings = connection.app.state.settings
    if settings.clerk_secret_key is None:
        return None
    try:
        async with asyncio.timeout(5):
            async with Clerk(
                bearer_auth=settings.clerk_secret_key.get_secret_value(),
                timeout_ms=4000,
            ) as clerk:
                user = await clerk.users.get_async(user_id=user_id)
    except Exception:
        return None
    full_name = " ".join(
        part.strip() for part in (user.first_name, user.last_name) if part
    )
    return clerk_display_name(full_name)


async def get_organization(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> AsyncIterator[OrganizationAccess]:
    if credentials is None:
        raise unauthorized()
    access = (await verify_clerk_session(request, credentials.credentials)).access
    tokens = bind_contextvars(organization_id=access.organization_id)
    try:
        yield access
    finally:
        reset_contextvars(**tokens)


Organization = Annotated[OrganizationAccess, Depends(get_organization)]


async def require_manage_agents(access: Organization) -> OrganizationAccess:
    if not access.can_manage_agents:
        raise HTTPException(403, "Agent management permission is required")
    return access


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    factory: async_sessionmaker[AsyncSession] | None = request.app.state.sessions
    if factory is None:
        raise DatabaseUnavailable()
    async with factory() as session:
        yield session


ManageAgents = Annotated[OrganizationAccess, Depends(require_manage_agents)]
Session = Annotated[AsyncSession, Depends(get_session)]
