import asyncio

from alembic import context
from sqlalchemy import Connection, pool, text
from sqlalchemy.ext.asyncio import create_async_engine

from baka_chan.core.config import DatabaseSettings
from baka_chan.persistence.models import Base

url = DatabaseSettings().postgres_url()
if url is None:
    raise RuntimeError("Set DATABASE_URL before running migrations")


def migrate(connection: Connection | None = None) -> None:
    context.configure(
        connection=connection,
        url=url,
        target_metadata=Base.metadata,
        include_schemas=True,
        include_name=lambda name, kind, _: kind != "schema" or name == "baka_chan",
        version_table_schema="baka_chan",
    )
    with context.begin_transaction():
        context.execute(text("CREATE SCHEMA IF NOT EXISTS baka_chan"))
        context.run_migrations()


async def migrate_online() -> None:
    assert url is not None
    engine = create_async_engine(
        url,
        poolclass=pool.NullPool,
        connect_args={"connect_timeout": 5},
        hide_parameters=True,
    )
    try:
        async with engine.connect() as connection:
            await connection.run_sync(migrate)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    migrate()
else:
    asyncio.run(migrate_online())
