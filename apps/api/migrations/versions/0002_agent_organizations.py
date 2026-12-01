"""Scope new agents and snapshots to Clerk organizations."""

import sqlalchemy as sa
from alembic import op

revision = "0002_agent_organizations"
down_revision = "0001_agents"


def upgrade() -> None:
    schema = "baka_chan"
    for table in ("agents", "agent_versions"):
        op.add_column(
            table, sa.Column("organization_id", sa.String(128)), schema=schema
        )
        # Existing rows stay quarantined until an explicit organization mapping is available.
        op.create_check_constraint(
            f"ck_{table}_organization_required",
            table,
            "organization_id IS NOT NULL",
            schema=schema,
            postgresql_not_valid=True,
        )
    op.alter_column("agents", "owner_id", nullable=True, schema=schema)
    op.drop_index("ix_agents_owner_created", table_name="agents", schema=schema)
    op.create_index(
        "ix_agents_organization_created",
        "agents",
        ["organization_id", "created_at", "id"],
        schema=schema,
    )
    op.create_unique_constraint(
        "uq_agents_org_id", "agents", ["organization_id", "id"], schema=schema
    )
    op.create_foreign_key(
        "fk_agent_versions_org_agent",
        "agent_versions",
        "agents",
        ["organization_id", "agent_id"],
        ["organization_id", "id"],
        source_schema=schema,
        referent_schema=schema,
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    schema = "baka_chan"
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM baka_chan.agents WHERE organization_id IS NOT NULL) THEN
                RAISE EXCEPTION 'Cannot downgrade while organization-owned agents exist';
            END IF;
        END $$;
    """)
    op.drop_constraint(
        "fk_agent_versions_org_agent",
        "agent_versions",
        schema=schema,
        type_="foreignkey",
    )
    op.drop_constraint("uq_agents_org_id", "agents", schema=schema, type_="unique")
    op.drop_index("ix_agents_organization_created", table_name="agents", schema=schema)
    op.create_index(
        "ix_agents_owner_created",
        "agents",
        ["owner_id", "created_at", "id"],
        schema=schema,
    )
    op.alter_column("agents", "owner_id", nullable=False, schema=schema)
    for table in ("agents", "agent_versions"):
        op.drop_constraint(
            f"ck_{table}_organization_required", table, schema=schema, type_="check"
        )
        op.drop_column(table, "organization_id", schema=schema)
