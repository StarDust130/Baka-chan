"""Create agent drafts and immutable publication snapshots."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001_agents"
down_revision = None


def upgrade() -> None:
    op.execute("REVOKE ALL ON SCHEMA baka_chan FROM PUBLIC")
    op.create_table(
        "agents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("draft", JSONB(), nullable=False),
        sa.Column("draft_revision", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("archived_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("draft_revision > 0", name="ck_agents_draft_revision"),
        schema="baka_chan",
    )
    op.create_index(
        "ix_agents_owner_created",
        "agents",
        ["owner_id", "created_at", "id"],
        schema="baka_chan",
    )
    op.create_table(
        "agent_versions",
        sa.Column(
            "agent_id",
            sa.Uuid(),
            sa.ForeignKey("baka_chan.agents.id", ondelete="RESTRICT"),
            primary_key=True,
        ),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("definition", JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("version > 0", name="ck_agent_versions_version"),
        schema="baka_chan",
    )
    op.execute("""
        CREATE FUNCTION baka_chan.reject_version_changes() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Published agent versions are immutable' USING ERRCODE = '23514';
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER agent_versions_immutable
        BEFORE UPDATE OR DELETE OR TRUNCATE ON baka_chan.agent_versions
        FOR EACH STATEMENT EXECUTE FUNCTION baka_chan.reject_version_changes()
    """)


def downgrade() -> None:
    op.drop_table("agent_versions", schema="baka_chan")
    op.execute("DROP FUNCTION baka_chan.reject_version_changes()")
    op.drop_table("agents", schema="baka_chan")
