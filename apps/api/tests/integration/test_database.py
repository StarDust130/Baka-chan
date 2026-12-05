import asyncio
import os

import pytest
from sqlalchemy import event, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from baka_chan.core.config import DatabaseSettings
from baka_chan.persistence.database import make_engine, observe_connection

pytestmark = [pytest.mark.postgres, pytest.mark.asyncio]


async def test_pool_bounds_timeouts_and_recovers_after_cancellation() -> None:
    dsn = os.environ.get("TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Set TEST_DATABASE_URL to a migrated test database")
    settings = DatabaseSettings.model_validate(
        {
            "database_url": dsn,
            "db_pool_size": 1,
            "db_pool_timeout_seconds": 1,
            "db_statement_timeout_ms": 250,
            "db_lock_timeout_ms": 100,
        }
    )
    url = settings.postgres_url()
    assert url is not None
    engine = make_engine(url, settings)
    sessions = async_sessionmaker(engine)
    try:
        cold_phases: list[str] = []
        warm_phases: list[str] = []
        async with sessions() as session:
            with observe_connection(cold_phases.append):
                await session.connection()
            assert cold_phases == ["driver_connect", "pool_acquisition"]
            assert await session.scalar(text("SHOW statement_timeout")) == "250ms"
            assert await session.scalar(text("SHOW lock_timeout")) == "100ms"
            with pytest.raises(PoolTimeout):
                async with engine.connect():
                    pytest.fail("The single pooled connection is already checked out")
            with pytest.raises(DBAPIError) as timeout:
                await session.execute(text("SELECT pg_sleep(1)"))
            assert getattr(timeout.value.orig, "sqlstate", None) == "57014"

        statements: list[str] = []

        @event.listens_for(engine.sync_engine, "before_cursor_execute")
        def record(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement)

        async with sessions() as session:
            with observe_connection(warm_phases.append):
                await session.connection()
            assert warm_phases == []
            assert await session.scalar(text("SHOW statement_timeout")) == "250ms"
            assert await session.scalar(text("SHOW lock_timeout")) == "100ms"
        assert not any("set_config" in statement for statement in statements)
        statements.clear()

        with pytest.raises(TimeoutError):
            async with sessions() as session:
                await session.execute(text("SELECT 1"))
                async with asyncio.timeout(0.05):
                    await session.execute(text("SELECT pg_sleep(1)"))

        async with sessions() as session:
            assert await session.scalar(text("SELECT 1")) == 1
    finally:
        await engine.dispose()


async def test_idle_checkout_ping_recovers_a_closed_connection() -> None:
    dsn = os.environ.get("TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Set TEST_DATABASE_URL to a migrated test database")
    settings = DatabaseSettings.model_validate(
        {
            "database_url": dsn,
            "db_pool_size": 1,
            "db_pool_timeout_seconds": 2,
            "db_pre_ping_idle_seconds": 0,
        }
    )
    url = settings.postgres_url()
    assert url is not None
    engine = make_engine(url, settings)
    killer = create_async_engine(dsn)
    sessions = async_sessionmaker(engine)
    try:
        async with sessions() as session:
            backend = await session.scalar(text("SELECT pg_backend_pid()"))
            await session.commit()
        assert backend is not None
        async with killer.connect() as connection:
            await connection.execute(
                text("SELECT pg_terminate_backend(:backend)"), {"backend": backend}
            )
            await connection.commit()
        async with sessions() as session:
            assert await session.scalar(text("SELECT 1")) == 1
            assert await session.scalar(text("SHOW statement_timeout")) == "10s"
            assert await session.scalar(text("SHOW lock_timeout")) == "3s"
    finally:
        await engine.dispose()
        await killer.dispose()


async def test_readiness_requires_columns_and_tables(client, app):
    from contextlib import asynccontextmanager
    from types import SimpleNamespace

    engine = app.state.engine
    url = "/api/v1/ready"
    assert (await client.get(url)).status_code == 200

    async with engine.connect() as conn:

        @asynccontextmanager
        async def checkout():
            yield conn

        # The disposable transaction hides the model column only from this connection.
        app.state.engine = SimpleNamespace(connect=checkout)
        try:
            await conn.execute(
                text("ALTER TABLE baka_chan.agents RENAME COLUMN draft TO hidden_draft")
            )
            response = await client.get(url)
            assert response.status_code == 503, response.text
            await conn.rollback()
            await conn.execute(
                text("ALTER TABLE baka_chan.knowledge_chunks RENAME TO hidden_chunks")
            )
            response = await client.get(url)
            assert response.status_code == 503, response.text
        finally:
            app.state.engine = engine
            await conn.rollback()
    assert (await client.get(url)).status_code == 200
