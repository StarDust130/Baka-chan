import asyncio
import os

from alembic import context
from pydantic_settings import SettingsConfigDict
from sqlalchemy import Connection, pool, text
from sqlalchemy.ext.asyncio import create_async_engine

from baka_chan.core.config import DatabaseSettings
from baka_chan.persistence.models import Base


class ProductionDatabaseSettings(DatabaseSettings):
    model_config = SettingsConfigDict(env_file=None)


IS_HEROKU = bool(os.getenv("DYNO"))

IS_PRODUCTION = IS_HEROKU or os.getenv("APP_ENV", "").lower() == "production"

settings: DatabaseSettings

if IS_PRODUCTION:
    settings = ProductionDatabaseSettings(app_env="production")
else:
    settings = DatabaseSettings()

url = settings.postgres_url()

if url is None:
    raise RuntimeError("DATABASE_URL must be configured before running migrations.")

host = url.host or ""

# Prevent IPv6-only Supabase connections on Heroku.
if IS_HEROKU:
    if host.startswith("db.") and host.endswith(".supabase.co"):
        raise RuntimeError(
            "Direct Supabase connection detected. "
            "Use the Supabase Session Pooler on port 5432."
        )

    if host.endswith(".pooler.supabase.com") and url.port != 5432:
        raise RuntimeError(
            "Supabase migrations require the configured Session Pooler on port 5432."
        )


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

    timeout = settings.db_connect_timeout_seconds

    if IS_PRODUCTION:
        timeout = max(timeout, 15)

    # Safe diagnostics without credentials.
    print(
        f"[Migration] Environment: {settings.app_env}",
        flush=True,
    )
    print(
        f"[Migration] Host: {url.host}:{url.port or 5432}",
        flush=True,
    )
    print(
        f"[Migration] SSL: {url.query.get('sslmode', 'default')}",
        flush=True,
    )

    engine = create_async_engine(
        url,
        poolclass=pool.NullPool,
        connect_args={
            "connect_timeout": timeout,
        },
        hide_parameters=True,
    )

    try:
        async with engine.connect() as connection:
            print(
                "[Migration] Database connected successfully",
                flush=True,
            )

            await connection.run_sync(migrate)

            print(
                "[Migration] Completed successfully",
                flush=True,
            )
    finally:
        await engine.dispose()


if context.is_offline_mode():
    migrate()
else:
    asyncio.run(migrate_online())
