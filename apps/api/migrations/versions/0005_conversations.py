"""Persist authenticated voice conversations and recording metadata."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005_conversations"
down_revision = "0004_retrieval"


def upgrade():
    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.String(256), nullable=False),
        sa.Column("organization_id", sa.String(128), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("agent_name", sa.String(120), nullable=False),
        sa.Column("agent_version", sa.Integer(), nullable=False),
        sa.Column("model", sa.String(160)),
        sa.Column("voice", sa.String(160)),
        sa.Column("language", sa.String(35), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("connected_at", sa.DateTime(timezone=True)),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("duration_ms", sa.Integer()),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("termination_reason", sa.String(120)),
        sa.Column("transcripts", JSONB(), nullable=False),
        sa.Column("events", JSONB(), nullable=False),
        sa.Column("facts", JSONB(), nullable=False),
        sa.Column("outcome", JSONB(), nullable=False),
        sa.Column("metrics", JSONB(), nullable=False),
        sa.Column("transcript_complete", sa.Boolean(), nullable=False),
        sa.Column("content_truncated", sa.Boolean(), nullable=False),
        sa.Column("recording_consented", sa.Boolean(), nullable=False),
        sa.Column("recording_status", sa.String(16), nullable=False),
        sa.Column("recording_path", sa.String(256), unique=True),
        sa.Column("recording_mime_type", sa.String(32)),
        sa.Column("recording_size", sa.Integer()),
        sa.Column("recording_duration_ms", sa.Integer()),
        sa.CheckConstraint("agent_version > 0", name="ck_conversations_agent_version"),
        sa.CheckConstraint(
            "status IN ('started', 'connected', 'completed', 'interrupted', "
            "'cancelled', 'failed', 'disconnected')",
            name="ck_conversations_status",
        ),
        sa.CheckConstraint(
            "recording_status IN ('pending', 'available', 'partial', 'failed', 'unavailable')",
            name="ck_conversations_recording_status",
        ),
        sa.CheckConstraint(
            "(status IN ('started', 'connected')) = (ended_at IS NULL)",
            name="ck_conversations_ended",
        ),
        sa.CheckConstraint("duration_ms >= 0", name="ck_conversations_duration"),
        sa.CheckConstraint(
            "recording_size > 0", name="ck_conversations_recording_size"
        ),
        sa.CheckConstraint(
            "recording_duration_ms >= 0", name="ck_conversations_recording_duration"
        ),
        sa.CheckConstraint(
            "octet_length(transcripts::text) <= 1048576 AND "
            "octet_length(events::text) <= 1048576 AND "
            "octet_length(facts::text) <= 262144 AND "
            "octet_length(outcome::text) <= 262144 AND "
            "octet_length(metrics::text) <= 262144",
            name="ck_conversations_content_bounds",
        ),
        schema="baka_chan",
    )
    op.execute("ALTER TABLE baka_chan.conversations ENABLE ROW LEVEL SECURITY")
    op.create_index(
        "ix_conversations_owner_started",
        "conversations",
        ["user_id", "started_at", "id"],
        schema="baka_chan",
    )
    op.create_index(
        "ix_conversations_stale",
        "conversations",
        ["status", "started_at"],
        schema="baka_chan",
    )


def downgrade():
    op.drop_table("conversations", schema="baka_chan")
