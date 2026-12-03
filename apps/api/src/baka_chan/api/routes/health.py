import asyncio
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import select, true
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from baka_chan.api.errors import ErrorResponse
from baka_chan.core.exceptions import DatabaseUnavailable
from baka_chan.persistence.models import (
    Agent,
    AgentVersion,
    ConversationRecord,
    KnowledgeChunk,
    KnowledgeRevision,
)

router = APIRouter(tags=["health"])

# PostgreSQL resolves the columns and checks access, but reads no table rows.
schema_probe = (
    select(Agent, AgentVersion, KnowledgeRevision, KnowledgeChunk, ConversationRecord)
    .select_from(
        Agent.__table__.join(AgentVersion.__table__, true())
        .join(KnowledgeRevision.__table__, true())
        .join(KnowledgeChunk.__table__, true())
        .join(ConversationRecord.__table__, true())
    )
    .limit(0)
)


class HealthStatus(BaseModel):
    status: Literal["ok", "ready"]
    version: str


class ReadinessStatus(HealthStatus):
    embeddings: Literal["ready", "degraded", "lexical", "external"]


@router.get("/health")
async def health(request: Request) -> HealthStatus:
    """Check whether the API process is responsive."""
    return HealthStatus(status="ok", version=request.app.version)


@router.get("/ready", responses={503: {"model": ErrorResponse}})
async def readiness(request: Request) -> ReadinessStatus:
    """Check that the database supports the current API schema."""
    engine: AsyncEngine | None = request.app.state.engine
    if engine is None:
        raise DatabaseUnavailable()
    try:
        async with (
            asyncio.timeout(request.app.state.settings.db_readiness_timeout_seconds),
            engine.connect() as connection,
        ):
            await connection.execute(schema_probe)
    except (SQLAlchemyError, TimeoutError) as exc:
        request.app.state.logger.warning(
            "database.readiness_failed",
            component="database",
            error_type=type(exc).__name__,
        )
        raise DatabaseUnavailable() from None
    provider = request.app.state.settings.embedding_provider
    if provider == "fastembed":
        embeddings = (
            "ready" if request.app.state.embeddings.model is not None else "degraded"
        )
    else:
        embeddings = "lexical" if provider == "lexical" else "external"
    return ReadinessStatus(
        status="ready", version=request.app.version, embeddings=embeddings
    )
