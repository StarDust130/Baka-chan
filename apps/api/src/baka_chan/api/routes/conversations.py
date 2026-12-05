"""Conversation history and private recordings, scoped to the verified owner."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from tempfile import SpooledTemporaryFile
from time import perf_counter
from typing import Annotated, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict
from sqlalchemy import case, column, func, literal, or_, select, true, update
from sqlalchemy import cast as sql_cast
from sqlalchemy.dialects.postgresql import JSONB, aggregate_order_by
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer
from sqlalchemy.sql.elements import ColumnElement

from baka_chan.api.dependencies import (
    Session,
    bearer,
    organization_access_from_claims,
    unauthorized,
    verified_claims,
)
from baka_chan.persistence.conversations import DEMO_ORGANIZATION
from baka_chan.persistence.models import ConversationRecord as Record
from baka_chan.persistence.recordings import (
    MAX_RECORDING_BYTES,
    PLAYBACK_TTL_SECONDS,
    RecordingStorage,
    RecordingStorageError,
)

router = APIRouter(prefix="/conversations", tags=["conversations"])
MIME_EXTENSIONS = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a"}


@dataclass(frozen=True)
class Owner:
    user_id: str
    organizations: tuple[str, ...]
    verification_ms: float

    def scope(self) -> ColumnElement[bool]:
        return (Record.user_id == self.user_id) & Record.organization_id.in_(
            self.organizations
        )


async def get_owner(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Owner:
    if credentials is None:
        raise unauthorized()
    started = perf_counter()
    claims, _ = await verified_claims(request, credentials.credentials)
    if claims.get("sts") not in (None, "active"):
        raise HTTPException(403, "An active Clerk session is required")
    organizations = (DEMO_ORGANIZATION,)
    if claims.get("o") is not None or claims.get("org_id") is not None:
        access = organization_access_from_claims(claims)
        organizations += (access.organization_id,)
    return Owner(
        cast(str, claims["sub"]), organizations, (perf_counter() - started) * 1000
    )


VerifiedOwner = Annotated[Owner, Depends(get_owner)]


class RecordingMetadata(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    recording_status: str
    recording_consented: bool
    recording_mime_type: str | None
    recording_size: int | None
    recording_duration_ms: int | None


class ConversationSummary(RecordingMetadata):
    id: UUID
    channel: Literal["browser", "phone"]
    direction: str | None
    masked_caller: str | None
    organization_id: str
    agent_id: UUID
    agent_name: str
    agent_version: int
    model: str | None
    voice: str | None
    language: str
    started_at: datetime
    connected_at: datetime | None
    ended_at: datetime | None
    duration_ms: int | None
    status: str
    termination_reason: str | None
    transcript_complete: bool
    content_truncated: bool
    business_outcome: str | None = None


class ConversationDetails(ConversationSummary):
    transcripts: list[dict[str, object]]
    events: list[dict[str, object]]
    facts: dict[str, object]
    outcome: dict[str, object]
    metrics: dict[str, object]
    consent_at: datetime | None
    consent_source: str | None
    consent_disclosure_version: str | None


class ConversationTotals(BaseModel):
    calls: int
    completed: int
    duration_ms: int | None
    playable_recordings: int


class ConversationPage(BaseModel):
    totals: ConversationTotals
    items: list[ConversationSummary]
    next_offset: int | None


class SignedPlayback(BaseModel):
    url: str
    expires_in: int


class RecordingFailure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["failed", "unavailable"]


def private(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"


async def owned(
    db: AsyncSession, scope: ColumnElement[bool], *, content: bool = False
) -> Record:
    statement = select(Record).where(scope).execution_options(populate_existing=True)
    if not content:
        statement = statement.options(
            defer(Record.transcripts),
            defer(Record.events),
            defer(Record.facts),
            defer(Record.outcome),
            defer(Record.metrics),
        )
    record = await db.scalar(statement)
    if record is None:
        raise HTTPException(404, "Conversation not found")
    return record


class AnalyticsCall(ConversationSummary):
    metrics: dict[str, object]
    outcome: dict[str, object]


class AnalyticsPage(BaseModel):
    calls: list[AnalyticsCall]
    history_capped: bool


# Keep the list projection independent from the large review payloads.
summary_columns = [
    getattr(Record, name)
    for name in ConversationSummary.model_fields
    if name != "business_outcome"
]
outcome_result = Record.outcome["result"].as_string().label("business_outcome")
# Analytics renders latency and write health only; do not ship unrelated metrics.
observation = (
    func.jsonb_array_elements(Record.metrics["response_observations"])
    .table_valued(column("value", JSONB), with_ordinality="ordinality")
    .alias("observation")
)
observation_columns = [
    "turn_number",
    "response_latency_ms",
    "audio_forwarding_ms",
]
reduced_observations = (
    select(
        func.jsonb_agg(
            aggregate_order_by(
                func.jsonb_build_object(
                    *[
                        item
                        for name in observation_columns
                        for item in (name, observation.c.value[name])
                    ]
                ),
                observation.c.ordinality,
            )
        )
    )
    .select_from(observation)
    .scalar_subquery()
)
analytics_metrics = func.jsonb_build_object(
    "response_observations",
    case(
        (
            func.jsonb_typeof(Record.metrics["response_observations"]) == "array",
            func.coalesce(reduced_observations, sql_cast(literal("[]"), JSONB)),
        ),
        else_=sql_cast(literal("[]"), JSONB),
    ),
    "persistence_failed_attempts",
    Record.metrics["persistence_failed_attempts"],
    "average_response_latency_ms",
    Record.metrics["average_response_latency_ms"],
).label("metrics")


def timing(response: Response, **phases: float) -> None:
    phases["app"] = sum(phases.values())
    response.headers["Server-Timing"] = ", ".join(
        f"{name};dur={elapsed:.2f}" for name, elapsed in phases.items()
    )


@router.get("")
async def history(
    owner: VerifiedOwner,
    db: Session,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: Annotated[str | None, Query(max_length=32)] = None,
    recording: Annotated[str | None, Query(max_length=32)] = None,
    channel: Literal["browser", "phone"] | None = None,
    organization_id: Annotated[str | None, Query(max_length=128)] = None,
    started_from: datetime | None = None,
    started_before: datetime | None = None,
) -> ConversationPage:
    private(response)
    scope = owner.scope()
    started = perf_counter()
    await db.connection()
    connected = perf_counter()
    conditions = [scope]
    if organization_id is not None:
        conditions.append(Record.organization_id == organization_id)
    if channel is not None:
        conditions.append(Record.channel == channel)
    if q and (query := q.strip()):
        matches = [
            Record.agent_name.icontains(query, autoescape=True),
            outcome_result.icontains(query, autoescape=True),
        ]
        try:
            matches.append(Record.id == UUID(query))
        except ValueError:
            pass
        conditions.append(or_(*matches))
    if status:
        conditions.append(Record.status == status)
    if recording == "playable":
        conditions.append(Record.recording_status.in_(("available", "partial")))
    elif recording:
        conditions.append(Record.recording_status == recording)
    if started_from:
        conditions.append(Record.started_at >= started_from)
    if started_before:
        conditions.append(Record.started_at < started_before)
    totals_query = (
        select(
            func.count().label("calls"),
            func.count().filter(Record.status == "completed").label("completed"),
            func.sum(Record.duration_ms).label("total_duration_ms"),
            func.count()
            .filter(Record.recording_status.in_(("available", "partial")))
            .label("playable_recordings"),
        )
        .where(*conditions)
        .subquery("totals")
    )
    page_query = (
        select(*summary_columns, outcome_result)
        .where(*conditions)
        .order_by(Record.started_at.desc(), Record.id.desc())
        .limit(limit + 1)
        .offset(offset)
        .subquery("page")
    )
    # A single round trip returns the page and totals, including when the page
    # is empty. The left join keeps the aggregate row for out-of-range offsets.
    rows = (
        (
            await db.execute(
                select(*page_query.c, *totals_query.c)
                .select_from(totals_query)
                .outerjoin(page_query, true())
                .order_by(page_query.c.started_at.desc(), page_query.c.id.desc())
            )
        )
        .mappings()
        .all()
    )
    page_rows = [row for row in rows if row["id"] is not None]
    queried = perf_counter()
    page = ConversationPage(
        totals=ConversationTotals(
            calls=rows[0]["calls"],
            completed=rows[0]["completed"],
            duration_ms=rows[0]["total_duration_ms"],
            playable_recordings=rows[0]["playable_recordings"],
        ),
        items=[ConversationSummary.model_validate(row) for row in page_rows[:limit]],
        next_offset=offset + limit if len(page_rows) > limit else None,
    )
    timing(
        response,
        clerk=owner.verification_ms,
        db_init=(connected - started) * 1000,
        query=(queried - connected) * 1000,
        prepare=(perf_counter() - queried) * 1000,
    )
    return page


@router.get("/analytics")
async def analytics(
    owner: VerifiedOwner,
    db: Session,
    response: Response,
    start: datetime,
    end: datetime,
    channel: Literal["browser", "phone"] | None = None,
) -> AnalyticsPage:
    private(response)
    if start.tzinfo is None or end.tzinfo is None or start >= end:
        raise HTTPException(422, "Supply an ordered range with time zones")
    started = perf_counter()
    await db.connection()
    connected = perf_counter()
    cap = 500
    rows = (
        (
            await db.execute(
                select(*summary_columns, outcome_result, analytics_metrics)
                .where(
                    owner.scope(),
                    or_(
                        Record.channel == "phone",
                        Record.organization_id == DEMO_ORGANIZATION,
                    ),
                    Record.channel == channel if channel else true(),
                    Record.started_at >= start,
                    Record.started_at < end,
                )
                .order_by(Record.started_at.desc(), Record.id.desc())
                .limit(cap + 1)
            )
        )
        .mappings()
        .all()
    )
    queried = perf_counter()
    page = AnalyticsPage(
        calls=[
            AnalyticsCall.model_validate(
                {**row, "outcome": {"result": row["business_outcome"]}}
            )
            for row in rows[:cap]
        ],
        history_capped=len(rows) > cap,
    )
    timing(
        response,
        clerk=owner.verification_ms,
        db_init=(connected - started) * 1000,
        query=(queried - connected) * 1000,
        prepare=(perf_counter() - queried) * 1000,
    )
    return page


@router.get("/{conversation_id}")
async def details(
    conversation_id: UUID, owner: VerifiedOwner, db: Session, response: Response
) -> ConversationDetails:
    private(response)
    scope = owner.scope() & (Record.id == conversation_id)
    started = perf_counter()
    await db.connection()
    connected = perf_counter()
    row = await owned(db, scope, content=True)
    queried = perf_counter()
    payload = ConversationDetails.model_validate(row)
    timing(
        response,
        clerk=owner.verification_ms,
        db_init=(connected - started) * 1000,
        query=(queried - connected) * 1000,
        prepare=(perf_counter() - queried) * 1000,
    )
    return payload


class SaveState(BaseModel):
    ended_at: datetime | None
    recording_status: str


@router.get("/{conversation_id}/save-state")
async def save_state(
    conversation_id: UUID, owner: VerifiedOwner, db: Session, response: Response
) -> SaveState:
    private(response)
    row = (
        (
            await db.execute(
                select(Record.ended_at, Record.recording_status).where(
                    owner.scope(), Record.id == conversation_id
                )
            )
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "Conversation not found")
    return SaveState.model_validate(row)


@router.get("/{conversation_id}/recording")
async def playback(
    conversation_id: UUID,
    owner: VerifiedOwner,
    db: Session,
    request: Request,
    response: Response,
) -> SignedPlayback:
    private(response)
    record = await owned(db, owner.scope() & (Record.id == conversation_id))
    if (
        record.recording_status not in ("available", "partial")
        or not record.recording_path
    ):
        raise HTTPException(404, "Recording not available")
    path = record.recording_path
    await db.commit()
    try:
        url = await RecordingStorage(request.app.state.settings).sign_playback(path)
    except RecordingStorageError:
        raise HTTPException(503, "Recording playback unavailable") from None
    return SignedPlayback(url=url, expires_in=PLAYBACK_TTL_SECONDS)


@router.post("/{conversation_id}/recording/status", status_code=204)
async def recording_failure(
    conversation_id: UUID,
    owner: VerifiedOwner,
    db: Session,
    body: RecordingFailure,
) -> Response:
    scope = owner.scope() & (Record.id == conversation_id)
    record = await owned(db, scope)
    if record.channel != "browser" or not record.recording_consented:
        raise HTTPException(409, "Recording consent was not given")
    scope &= Record.recording_status.in_(("pending", "unavailable"))
    if body.status == "unavailable":
        scope &= Record.recording_path.is_(None)
    await db.execute(update(Record).where(scope).values(recording_status=body.status))
    await db.commit()
    return Response(status_code=204)


def audio_header_matches(mime_type: str, head: bytes) -> bool:
    if mime_type == "audio/webm":
        return head.startswith(b"\x1a\x45\xdf\xa3") and b"webm" in head[:64]
    if mime_type == "audio/ogg":
        return head.startswith(b"OggS") and b"OpusHead" in head
    return head[4:8] == b"ftyp"


async def receive_recording(
    request: Request, file: SpooledTemporaryFile[bytes], mime_type: str
) -> tuple[int, str]:
    length = request.headers.get("content-length")
    if length and (not length.isascii() or not length.isdecimal()):
        raise HTTPException(400, "Invalid recording length")
    # Compare decimal string lengths before parsing arbitrarily large headers.
    if length and (len(length) > 10 or int(length) > MAX_RECORDING_BYTES):
        raise HTTPException(413, "Recording exceeds the upload limit")
    size = 0
    digest = sha256()
    head = bytearray()
    try:
        async with asyncio.timeout(30):
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_RECORDING_BYTES:
                    raise HTTPException(413, "Recording exceeds the upload limit")
                if len(head) < 256:
                    head.extend(chunk[: 256 - len(head)])
                digest.update(chunk)
                await run_in_threadpool(file.write, chunk)
    except TimeoutError:
        raise HTTPException(408, "Recording upload timed out") from None
    if length and size != int(length):
        raise HTTPException(400, "Recording length does not match the upload")
    if not audio_header_matches(mime_type, bytes(head)):
        raise HTTPException(415, "Recording does not match its declared audio type")
    await run_in_threadpool(file.seek, 0)
    return size, digest.hexdigest()


async def recording_chunks(file: SpooledTemporaryFile[bytes]) -> AsyncIterator[bytes]:
    while chunk := await run_in_threadpool(file.read, 64 * 1024):
        yield chunk


@router.put("/{conversation_id}/recording", max_body_size=MAX_RECORDING_BYTES)
async def upload_recording(
    conversation_id: UUID,
    owner: VerifiedOwner,
    db: Session,
    request: Request,
    response: Response,
    duration_ms: Annotated[int | None, Query(ge=0, le=3_660_000)] = None,
    partial: bool = False,
) -> RecordingMetadata:
    private(response)
    scope = owner.scope() & (Record.id == conversation_id)
    record = await owned(db, scope)
    if record.channel != "browser" or not record.recording_consented:
        raise HTTPException(409, "Recording consent was not given")
    await db.commit()
    mime_type = (
        request.headers.get("content-type", "").partition(";")[0].strip().lower()
    )
    extension = MIME_EXTENSIONS.get(mime_type)
    if extension is None:
        raise HTTPException(415, "Recording audio type is not supported")
    slots: asyncio.Semaphore = request.app.state.recording_uploads
    if slots.locked():
        raise HTTPException(429, "Recording uploads are busy")
    async with slots:
        with SpooledTemporaryFile(max_size=256 * 1024, mode="w+b") as file:
            size, digest = await receive_recording(request, file, mime_type)
            path = f"{conversation_id}/{digest}.{extension}"
            await db.execute(
                update(Record)
                .where(scope, Record.recording_path.is_(None))
                .values(
                    recording_path=path,
                    recording_status="pending",
                    recording_mime_type=mime_type,
                    recording_size=size,
                    recording_duration_ms=duration_ms,
                )
            )
            record = await owned(db, scope)
            if record.recording_path != path:
                raise HTTPException(409, "Conflicting recording for this conversation")
            metadata = RecordingMetadata.model_validate(record)
            await db.commit()
            if metadata.recording_status in ("available", "partial"):
                return metadata
            try:
                storage = RecordingStorage(request.app.state.settings)
                await storage.upload(path, mime_type, size, recording_chunks(file))
            except RecordingStorageError:
                await db.execute(
                    update(Record)
                    .where(scope, Record.recording_status == "pending")
                    .values(recording_status="failed")
                )
                await db.commit()
                raise HTTPException(503, "Recording upload failed") from None
            await db.execute(
                update(Record)
                .where(
                    scope,
                    or_(
                        Record.recording_status == "pending",
                        Record.recording_status == "failed",
                        Record.recording_status == "unavailable",
                    ),
                )
                .values(recording_status="partial" if partial else "available")
            )
            record = await owned(db, scope)
            await db.commit()
            return RecordingMetadata.model_validate(record)
