"""Add a partial index for stale browser recording cleanup."""

import sqlalchemy as sa
from alembic import op

revision = "0007_conversation_maintenance"
down_revision = "0006_phone_conversations"


def upgrade() -> None:
    op.create_index(
        "ix_conversations_browser_recording_pending",
        "conversations",
        ["ended_at"],
        schema="baka_chan",
        postgresql_where=sa.text(
            "channel = 'browser' AND recording_status = 'pending'"
        ),
    )


def downgrade() -> None:
    op.drop_index(
        "ix_conversations_browser_recording_pending",
        table_name="conversations",
        schema="baka_chan",
    )
