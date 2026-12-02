"""Store immutable scoped knowledge snapshots."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003_knowledge"
down_revision = "0002_agent_organizations"


def upgrade():
    op.create_table(
        "knowledge_revisions",
        sa.Column("organization_id", sa.String(128), primary_key=True),
        sa.Column("agent_id", sa.Uuid(), primary_key=True),
        sa.Column("revision", sa.String(64), primary_key=True),
        sa.Column("content", JSONB(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "agent_id"],
            ["baka_chan.agents.organization_id", "baka_chan.agents.id"],
            ondelete="RESTRICT",
        ),
        schema="baka_chan",
    )

    op.execute("""
        CREATE TRIGGER knowledge_revisions_immutable
        BEFORE UPDATE OR DELETE OR TRUNCATE ON baka_chan.knowledge_revisions
        FOR EACH STATEMENT EXECUTE FUNCTION baka_chan.reject_version_changes()
    """)


def downgrade():
    op.drop_table("knowledge_revisions", schema="baka_chan")
