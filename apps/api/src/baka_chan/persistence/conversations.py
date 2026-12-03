"""Bounded snapshots for admitted, authenticated voice conversations."""

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import Integer, case, cast, func, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from baka_chan.persistence.models import ConversationRecord

DEMO_ORGANIZATION = "authenticated-aangan-demo"
ACTIVE_STATUSES = ("started", "connected")
# Voice admission and startup are bounded, and an agent can run for at most one hour.
STALE_AFTER = timedelta(hours=2)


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


async def create_conversation(db: AsyncSession, admission: ConversationStart) -> None:
    values = asdict(admission)
    values.pop("recording_enabled")
    await db.execute(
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
        .on_conflict_do_nothing(index_elements=[ConversationRecord.id])
    )
    await db.commit()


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
    id: UUID,
    *,
    transcripts: list[dict[str, object]],
    events: list[dict[str, object]],
    transcript_complete: bool,
    connected_at: datetime | None = None,
    model: str | None = None,
    voice: str | None = None,
) -> None:
    saved_transcripts = bounded_rows(transcripts)
    saved_events = bounded_rows(events)
    truncated = len(saved_transcripts) < len(transcripts) or len(saved_events) < len(
        events
    )
    await db.execute(
        update(ConversationRecord)
        .where(
            ConversationRecord.id == id, ConversationRecord.status.in_(ACTIVE_STATUSES)
        )
        .values(
            transcripts=saved_transcripts,
            events=saved_events,
            transcript_complete=transcript_complete and not truncated,
            content_truncated=truncated,
            connected_at=func.coalesce(ConversationRecord.connected_at, connected_at),
            status="connected"
            if connected_at is not None
            else ConversationRecord.status,
            model=func.coalesce(model, ConversationRecord.model),
            voice=func.coalesce(voice, ConversationRecord.voice),
        )
    )
    await db.commit()


async def finalize_conversation(
    db: AsyncSession,
    id: UUID,
    *,
    ended_at: datetime,
    status: str,
    termination_reason: str | None,
    facts: dict[str, object],
    outcome: dict[str, object],
    metrics: dict[str, object],
    transcript_complete: bool,
) -> None:
    snapshots = {"facts": facts, "outcome": outcome, "metrics": metrics}
    bounded = {
        key: value if json_size(value) <= 250_000 else {}
        for key, value in snapshots.items()
    }
    truncated = bounded != snapshots
    await db.execute(
        update(ConversationRecord)
        .where(
            ConversationRecord.id == id, ConversationRecord.status.in_(ACTIVE_STATUSES)
        )
        .values(
            **bounded,
            ended_at=ended_at,
            status=status,
            termination_reason=termination_reason,
            duration_ms=case(
                (
                    ConversationRecord.connected_at.is_not(None),
                    cast(
                        func.greatest(
                            0,
                            func.extract(
                                "epoch", ended_at - ConversationRecord.connected_at
                            )
                            * 1000,
                        ),
                        Integer,
                    ),
                ),
                else_=0,
            ),
            transcript_complete=~ConversationRecord.content_truncated
            if transcript_complete
            else False,
            content_truncated=True
            if truncated
            else ConversationRecord.content_truncated,
        )
    )
    await db.commit()


async def mark_stale(db: AsyncSession, scope: ColumnElement[bool]) -> None:
    now = datetime.now(UTC)
    await db.execute(
        update(ConversationRecord)
        .where(
            scope,
            ConversationRecord.status.in_(ACTIVE_STATUSES),
            ConversationRecord.started_at < now - STALE_AFTER,
        )
        .values(
            ended_at=now,
            status="disconnected",
            termination_reason="unfinished_session",
            transcript_complete=False,
            recording_status=case(
                (ConversationRecord.recording_status == "pending", "unavailable"),
                else_=ConversationRecord.recording_status,
            ),
        )
    )
    await db.execute(
        update(ConversationRecord)
        .where(
            scope,
            ConversationRecord.recording_status == "pending",
            ConversationRecord.ended_at < now - timedelta(minutes=15),
        )
        .values(
            recording_status=case(
                (ConversationRecord.recording_path.is_not(None), "failed"),
                else_="unavailable",
            )
        )
    )
    await db.commit()
