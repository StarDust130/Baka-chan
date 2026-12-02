import asyncio
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from baka_chan.api.errors import ErrorResponse
from baka_chan.core.exceptions import DatabaseUnavailable

router = APIRouter(tags=["health"])


class HealthStatus(BaseModel):
    status: Literal["ok", "ready"]
    version: str


@router.get("/health")
async def health(request: Request) -> HealthStatus:
    """Check whether the API process is responsive."""
    return HealthStatus(status="ok", version=request.app.version)


@router.get("/ready", responses={503: {"model": ErrorResponse}})
async def readiness(request: Request) -> HealthStatus:
    """Check that the database supports the current API schema."""
    engine: AsyncEngine | None = request.app.state.engine
    if engine is None:
        raise DatabaseUnavailable()
    try:
        async with (
            asyncio.timeout(request.app.state.settings.db_readiness_timeout_seconds),
            engine.connect() as connection,
        ):
            await connection.execute(
                text("""
                SELECT to_regclass('baka_chan.agents'),
                       to_regclass('baka_chan.agent_versions'),
                       to_regclass('baka_chan.knowledge_revisions'),
                       to_regclass('baka_chan.knowledge_chunks')
            """)
            )
    except (SQLAlchemyError, TimeoutError) as exc:
        request.app.state.logger.warning(
            "database.readiness_failed",
            component="database",
            error_type=type(exc).__name__,
        )
        raise DatabaseUnavailable() from None
    return HealthStatus(status="ready", version=request.app.version)
