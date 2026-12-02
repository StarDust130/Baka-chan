"""Add per-model scoped search material."""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = "0004_retrieval"
down_revision = "0003_knowledge"


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "knowledge_chunks",
        sa.Column("organization_id", sa.String(128), primary_key=True),
        sa.Column("agent_id", sa.Uuid(), primary_key=True),
        sa.Column("revision", sa.String(64), primary_key=True),
        sa.Column("model", sa.String(160), primary_key=True),
        sa.Column("position", sa.Integer(), primary_key=True),
        sa.Column("body", sa.String(), nullable=False),
        sa.Column("embedding", Vector()),
        sa.ForeignKeyConstraint(
            ["organization_id", "agent_id", "revision"],
            [
                "baka_chan.knowledge_revisions.organization_id",
                "baka_chan.knowledge_revisions.agent_id",
                "baka_chan.knowledge_revisions.revision",
            ],
        ),
        schema="baka_chan",
    )


def downgrade():
    op.drop_table("knowledge_chunks", schema="baka_chan")
