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
