import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass
from math import isfinite
from time import time
from typing import Annotated

import httpx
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

    def same_principal(self, other: "ClerkSession") -> bool:
        return (
            self.session_id == other.session_id
            and self.access.user_id == other.access.user_id
            and self.access.organization_id == other.access.organization_id
        )


def unauthorized() -> HTTPException:
    return HTTPException(
        401,
        "A valid Clerk session token is required",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def verify_clerk_session(connection: HTTPConnection, token: str) -> ClerkSession:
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
    return ClerkSession(
        OrganizationAccess(claims["sub"], org, role, can_manage),
        claims["sid"],
        expires_at,
    )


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
