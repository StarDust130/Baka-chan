"""Bounded snapshots for admitted, authenticated voice conversations."""

import asyncio
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import cast as type_cast
from uuid import UUID

import structlog
from sqlalchemy import (
    CursorResult,
    Integer,
    Update,
    case,
    cast,
    func,
    select,
    true,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.sql.elements import ColumnElement

from baka_chan.persistence.models import ConversationRecord

DEMO_ORGANIZATION = "authenticated-aangan-demo"
ACTIVE_STATUSES = ("started", "connected")
# Voice admission and startup are bounded, and an agent can run for at most one hour.
STALE_AFTER = timedelta(hours=2)
STALE_BATCH_SIZE = 100
STALE_RECONCILE_SECONDS = 300
log = structlog.get_logger(__name__)


@dataclass(frozen=True)
class ConversationStart:
    id: UUID
    user_id: str
    organization_id: str
    agent_id: UUID
    agent_name: str
    agent_version: int
    language: str
    started_at: datetime
    recording_consented: bool = False
    recording_enabled: bool = True
    model: str | None = None
    voice: str | None = None
    channel: str = "browser"
    direction: str | None = None
    provider_account_sid: str | None = None
    provider_call_sid: str | None = None
    provider_stream_sid: str | None = None
    masked_caller: str | None = None
    consent_at: datetime | None = None
    consent_source: str | None = None
    consent_disclosure_version: str | None = None


@dataclass(frozen=True)
class ConversationEnd:
    ended_at: datetime
    status: str
    termination_reason: str
    facts: dict[str, object]
    outcome: dict[str, object]
    metrics: dict[str, object]


async def create_conversation(db: AsyncSession, admission: ConversationStart) -> bool:
    values = asdict(admission)
    values.pop("recording_enabled")
    result = await db.execute(
        insert(ConversationRecord)
        .values(
            **values,
            status="started",
            recording_status="pending"
            if admission.recording_consented and admission.recording_enabled
            else "unavailable",
            transcripts=[],
            events=[],
            facts={},
            outcome={},
            metrics={},
            transcript_complete=False,
            content_truncated=False,
        )
        .on_conflict_do_nothing()
        .returning(ConversationRecord.id)
    )

    return result.scalar_one_or_none() is not None


def json_size(value: object) -> int:
    # Leave margin for PostgreSQL's JSONB formatting and normalized numbers.
    return len(json.dumps(value, ensure_ascii=True, allow_nan=False))


def bounded_rows(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    size = 2
    for index, row in enumerate(rows):
        size += json_size(row) + 2
        if size > 1_000_000:
            return rows[:index]
    return rows


async def save_progress(
    db: AsyncSession,
    admission: ConversationStart,
    *,
    transcripts: list[dict[str, object]],
    events: list[dict[str, object]],
    transcript_complete: bool,
    content_truncated: bool = False,
    connected_at: datetime | None = None,
    model: str | None = None,
    voice: str | None = None,
    end: ConversationEnd | None = None,
    before_execute: Callable[[], None] | None = None,
) -> None:
    saved_transcripts = bounded_rows(transcripts)
    saved_events = bounded_rows(events)
    truncated = (
        content_truncated
        or len(saved_transcripts) < len(transcripts)
        or len(saved_events) < len(events)
    )
    connection_time = func.coalesce(ConversationRecord.connected_at, connected_at)
    terminal_values: dict[str, object] = {}
    if end is not None:
        snapshots = {"facts": end.facts, "outcome": end.outcome, "metrics": end.metrics}
        bounded = {
            key: value if json_size(value) <= 250_000 else {}
            for key, value in snapshots.items()
        }
        truncated |= bounded != snapshots
        terminal_values = {
            **bounded,
            "ended_at": end.ended_at,
            "termination_reason": end.termination_reason,
            "duration_ms": case(
                (
                    connection_time.is_not(None),
                    cast(
                        func.greatest(
                            0,
                            func.extract("epoch", end.ended_at - connection_time)
                            * 1000,
                        ),
                        Integer,
                    ),
                ),
                else_=0,
            ),
        }
    status = (
        end.status
        if end is not None
        else "connected"
        if connected_at is not None
        else ConversationRecord.status
    )
    statement = (
        update(ConversationRecord)
        .where(
            ConversationRecord.id == admission.id,
            ConversationRecord.user_id == admission.user_id,
            ConversationRecord.organization_id == admission.organization_id,
            ConversationRecord.status.in_(ACTIVE_STATUSES),
        )
        .values(
            **terminal_values,
            transcripts=saved_transcripts,
            events=saved_events,
            transcript_complete=transcript_complete and not truncated,
            content_truncated=truncated,
            connected_at=connection_time,
            status=status,
            model=func.coalesce(model, ConversationRecord.model),
            voice=func.coalesce(voice, ConversationRecord.voice),
        )
    )
    if before_execute is not None:
        before_execute()
    await db.execute(statement)


def _close_stale(
    scope: ColumnElement[bool], now: datetime, limit: int | None = None
) -> Update:
    stale = (
        select(ConversationRecord.id)
        .where(
            scope,
            ConversationRecord.status.in_(ACTIVE_STATUSES),
            ConversationRecord.started_at < now - STALE_AFTER,
        )
        .order_by(ConversationRecord.started_at)
        .limit(limit)
        .scalar_subquery()
    )
    return (
        update(ConversationRecord)
        .where(ConversationRecord.id.in_(stale))
        .values(
            ended_at=now,
            status="disconnected",
            termination_reason="unfinished_session",
            transcript_complete=False,
            recording_status=case(
                (
                    (ConversationRecord.recording_status == "pending")
                    & (ConversationRecord.channel == "browser"),
                    "failed",
                ),
                else_=ConversationRecord.recording_status,
            ),
        )
    )


def _fail_stale_recordings(
    scope: ColumnElement[bool], now: datetime, limit: int | None = None
) -> Update:
    stale = (
        select(ConversationRecord.id)
        .where(
            scope,
            ConversationRecord.channel == "browser",
            ConversationRecord.recording_status == "pending",
            ConversationRecord.ended_at < now - timedelta(minutes=15),
        )
        .order_by(ConversationRecord.ended_at)
        .limit(limit)
        .scalar_subquery()
    )
    return (
        update(ConversationRecord)
        .where(ConversationRecord.id.in_(stale))
        .values(recording_status="failed")
    )


async def mark_stale(db: AsyncSession, scope: ColumnElement[bool]) -> bool:
    """Close interrupted sessions for a known owner scope (provider recovery)."""
    now = datetime.now(UTC)
    unfinished = await db.execute(_close_stale(scope, now))
    recording = await db.execute(_fail_stale_recordings(scope, now))
    return (
        type_cast(CursorResult[tuple[()]], unfinished).rowcount != 0
        or type_cast(CursorResult[tuple[()]], recording).rowcount != 0
    )


async def reconcile_stale_once(sessions: async_sessionmaker[AsyncSession]) -> int:
    """Close a bounded batch of stale rows outside request handling."""
    now = datetime.now(UTC)
    async with sessions.begin() as db:
        unfinished = await db.execute(_close_stale(true(), now, limit=STALE_BATCH_SIZE))
        recording = await db.execute(
            _fail_stale_recordings(true(), now, limit=STALE_BATCH_SIZE)
        )
    changed = (type_cast(CursorResult[tuple[()]], unfinished).rowcount or 0) + (
        type_cast(CursorResult[tuple[()]], recording).rowcount or 0
    )
    if changed:
        log.info("conversations.stale_reconciled", rows=changed)
    return changed


async def reconcile_stale(sessions: async_sessionmaker[AsyncSession]) -> None:
    """Drain stale batches after each low-frequency poll."""
    while True:
        await asyncio.sleep(STALE_RECONCILE_SECONDS)
        try:
            while await reconcile_stale_once(sessions):
                pass
        except Exception as exc:
            log.warning(
                "conversations.stale_reconcile_failed",
                error_type=type(exc).__name__,
            )
