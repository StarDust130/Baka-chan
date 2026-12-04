"""Add phone channel, provider identity and recording reconciliation state."""

from alembic import op

revision = "0006_phone_conversations"
down_revision = "0005_conversations"


def upgrade() -> None:
    op.execute("""
        ALTER TABLE baka_chan.conversations
        ADD COLUMN channel varchar(8) NOT NULL DEFAULT 'browser',
        ADD COLUMN direction varchar(8),
        ADD COLUMN provider_account_sid varchar(128),
        ADD COLUMN provider_call_sid varchar(128),
        ADD COLUMN provider_stream_sid varchar(128),
        ADD COLUMN masked_caller varchar(8),
        ADD COLUMN consent_at timestamptz,
        ADD COLUMN consent_source varchar(32),
        ADD COLUMN consent_disclosure_version varchar(64),
        ADD COLUMN recording_attempts integer NOT NULL DEFAULT 0,
        ADD COLUMN recording_next_attempt_at timestamptz,
        ADD CONSTRAINT uq_conversations_provider_call UNIQUE (provider_account_sid, provider_call_sid),
        ADD CONSTRAINT ck_conversations_channel CHECK (
            (channel = 'browser' AND direction IS NULL AND provider_account_sid IS NULL
             AND provider_call_sid IS NULL AND provider_stream_sid IS NULL AND masked_caller IS NULL)
            OR
            (channel = 'phone' AND direction IS NOT DISTINCT FROM 'inbound'
             AND provider_account_sid IS NOT NULL AND provider_call_sid IS NOT NULL AND provider_stream_sid IS NOT NULL)
        ),
        ADD CONSTRAINT ck_conversations_phone_consent CHECK (
            channel = 'browser' OR
            (recording_consented AND consent_at IS NOT NULL
             AND consent_source IS NOT DISTINCT FROM 'exotel_ivr_branch'
             AND consent_disclosure_version IS NOT NULL) OR
            (NOT recording_consented AND consent_at IS NULL AND consent_source IS NULL
             AND consent_disclosure_version IS NULL AND recording_status = 'unavailable' AND recording_path IS NULL)
        )
    """)
    op.execute("""
        CREATE INDEX ix_conversations_owner_channel ON baka_chan.conversations
        (user_id, organization_id, channel, started_at, id)
    """)
    op.execute("""
        CREATE INDEX ix_conversations_phone_import ON baka_chan.conversations (recording_next_attempt_at)
        WHERE channel = 'phone' AND recording_status = 'pending'
    """)


def downgrade() -> None:
    # Prevent phone rows from silently becoming browser rows on downgrade.
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM baka_chan.conversations WHERE channel = 'phone') THEN
                RAISE EXCEPTION 'Archive phone conversations before downgrading';
            END IF;
        END $$;
    """)
    op.execute("""
        ALTER TABLE baka_chan.conversations
        DROP COLUMN channel,
        DROP COLUMN direction,
        DROP COLUMN provider_account_sid,
        DROP COLUMN provider_call_sid,
        DROP COLUMN provider_stream_sid,
        DROP COLUMN masked_caller,
        DROP COLUMN consent_at,
        DROP COLUMN consent_source,
        DROP COLUMN consent_disclosure_version,
        DROP COLUMN recording_attempts,
        DROP COLUMN recording_next_attempt_at
    """)
