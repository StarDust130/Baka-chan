from datetime import datetime
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    MetaData,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(schema="baka_chan")


class Agent(Base):
    __tablename__ = "agents"
    __table_args__ = (
        Index("ix_agents_organization_created", "organization_id", "created_at", "id"),
        UniqueConstraint("organization_id", "id", name="uq_agents_org_id"),
        CheckConstraint(
            "organization_id IS NOT NULL", name="ck_agents_organization_required"
        ),
        CheckConstraint("draft_revision > 0", name="ck_agents_draft_revision"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[UUID | None]
    organization_id: Mapped[str | None] = mapped_column(String(128))
    draft: Mapped[dict[str, object]] = mapped_column(JSONB)
    draft_revision: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentVersion(Base):
    __tablename__ = "agent_versions"
    __table_args__ = (
        CheckConstraint("version > 0", name="ck_agent_versions_version"),
        CheckConstraint(
            "organization_id IS NOT NULL",
            name="ck_agent_versions_organization_required",
        ),
        ForeignKeyConstraint(
            ["organization_id", "agent_id"],
            ["baka_chan.agents.organization_id", "baka_chan.agents.id"],
            name="fk_agent_versions_org_agent",
            ondelete="RESTRICT",
        ),
    )

    agent_id: Mapped[UUID] = mapped_column(
        ForeignKey("baka_chan.agents.id", ondelete="RESTRICT"), primary_key=True
    )
    version: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[str | None] = mapped_column(String(128))
    definition: Mapped[dict[str, object]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class KnowledgeRevision(Base):
    __tablename__ = "knowledge_revisions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "agent_id"],
            ["baka_chan.agents.organization_id", "baka_chan.agents.id"],
            ondelete="RESTRICT",
        ),
    )
    organization_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    agent_id: Mapped[UUID] = mapped_column(primary_key=True)
    revision: Mapped[str] = mapped_column(String(64), primary_key=True)
    content: Mapped[dict[str, object]] = mapped_column(JSONB)


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "agent_id", "revision"],
            [
                "baka_chan.knowledge_revisions.organization_id",
                "baka_chan.knowledge_revisions.agent_id",
                "baka_chan.knowledge_revisions.revision",
            ],
        ),
    )
    organization_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    agent_id: Mapped[UUID] = mapped_column(primary_key=True)
    revision: Mapped[str] = mapped_column(String(64), primary_key=True)
    model: Mapped[str] = mapped_column(String(160), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    body: Mapped[str]
    embedding: Mapped[list[float] | None] = mapped_column(Vector())


class ConversationRecord(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        Index("ix_conversations_owner_started", "user_id", "started_at", "id"),
        Index(
            "ix_conversations_owner_channel",
            "user_id",
            "organization_id",
            "channel",
            "started_at",
            "id",
        ),
        Index(
            "ix_conversations_phone_import",
            "recording_next_attempt_at",
            postgresql_where=text("channel = 'phone' AND recording_status = 'pending'"),
        ),
        Index(
            "ix_conversations_browser_recording_pending",
            "ended_at",
            postgresql_where=text(
                "channel = 'browser' AND recording_status = 'pending'"
            ),
        ),
        UniqueConstraint(
            "provider_account_sid",
            "provider_call_sid",
            name="uq_conversations_provider_call",
        ),
        CheckConstraint(
            "(channel = 'browser' AND direction IS NULL AND provider_account_sid IS NULL "
            "AND provider_call_sid IS NULL AND provider_stream_sid IS NULL "
            "AND masked_caller IS NULL) OR "
            "(channel = 'phone' AND direction IS NOT DISTINCT FROM 'inbound' "
            "AND provider_account_sid IS NOT NULL AND provider_call_sid IS NOT NULL "
            "AND provider_stream_sid IS NOT NULL)",
            name="ck_conversations_channel",
        ),
        CheckConstraint(
            "channel = 'browser' OR "
            "(recording_consented AND consent_at IS NOT NULL "
            "AND consent_source IS NOT DISTINCT FROM 'exotel_ivr_branch' "
            "AND consent_disclosure_version IS NOT NULL) OR "
            "(NOT recording_consented AND consent_at IS NULL AND consent_source IS NULL "
            "AND consent_disclosure_version IS NULL AND recording_status = 'unavailable' "
            "AND recording_path IS NULL)",
            name="ck_conversations_phone_consent",
        ),
        Index("ix_conversations_stale", "status", "started_at"),
        CheckConstraint("agent_version > 0", name="ck_conversations_agent_version"),
        CheckConstraint(
            "status IN ('started', 'connected', 'completed', 'interrupted', "
            "'cancelled', 'failed', 'disconnected')",
            name="ck_conversations_status",
        ),
        CheckConstraint(
            "recording_status IN ('pending', 'available', 'partial', 'failed', 'unavailable')",
            name="ck_conversations_recording_status",
        ),
        CheckConstraint(
            "(status IN ('started', 'connected')) = (ended_at IS NULL)",
            name="ck_conversations_ended",
        ),
        CheckConstraint("duration_ms >= 0", name="ck_conversations_duration"),
        CheckConstraint("recording_size > 0", name="ck_conversations_recording_size"),
        CheckConstraint(
            "recording_duration_ms >= 0", name="ck_conversations_recording_duration"
        ),
        CheckConstraint(
            "octet_length(transcripts::text) <= 1048576 AND "
            "octet_length(events::text) <= 1048576 AND "
            "octet_length(facts::text) <= 262144 AND "
            "octet_length(outcome::text) <= 262144 AND "
            "octet_length(metrics::text) <= 262144",
            name="ck_conversations_content_bounds",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(String(256))
    organization_id: Mapped[str] = mapped_column(String(128))
    agent_id: Mapped[UUID]
    agent_name: Mapped[str] = mapped_column(String(120))
    agent_version: Mapped[int]
    model: Mapped[str | None] = mapped_column(String(160))
    voice: Mapped[str | None] = mapped_column(String(160))
    language: Mapped[str] = mapped_column(String(35))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None]
    status: Mapped[str] = mapped_column(String(24))
    termination_reason: Mapped[str | None] = mapped_column(String(120))
    transcripts: Mapped[list[dict[str, object]]] = mapped_column(JSONB)
    events: Mapped[list[dict[str, object]]] = mapped_column(JSONB)
    facts: Mapped[dict[str, object]] = mapped_column(JSONB)
    outcome: Mapped[dict[str, object]] = mapped_column(JSONB)
    metrics: Mapped[dict[str, object]] = mapped_column(JSONB)
    transcript_complete: Mapped[bool]
    content_truncated: Mapped[bool]
    channel: Mapped[str] = mapped_column(String(8), server_default="browser")
    direction: Mapped[str | None] = mapped_column(String(8))
    provider_account_sid: Mapped[str | None] = mapped_column(String(128))
    provider_call_sid: Mapped[str | None] = mapped_column(String(128))
    provider_stream_sid: Mapped[str | None] = mapped_column(String(128))
    masked_caller: Mapped[str | None] = mapped_column(String(8))
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consent_source: Mapped[str | None] = mapped_column(String(32))
    consent_disclosure_version: Mapped[str | None] = mapped_column(String(64))
    recording_attempts: Mapped[int] = mapped_column(server_default="0")
    recording_next_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    recording_consented: Mapped[bool]
    recording_status: Mapped[str] = mapped_column(String(16))
    recording_path: Mapped[str | None] = mapped_column(String(256), unique=True)
    recording_mime_type: Mapped[str | None] = mapped_column(String(32))
    recording_size: Mapped[int | None]
    recording_duration_ms: Mapped[int | None]
