from sqlalchemy import event, text
from sqlalchemy.engine import URL, Connection
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from baka_chan.core.config import DatabaseSettings


def make_engine(url: URL, settings: DatabaseSettings) -> AsyncEngine:
    engine = create_async_engine(
        url,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        connect_args={"connect_timeout": settings.db_connect_timeout_seconds},
        hide_parameters=True,
    )

    @event.listens_for(engine.sync_engine, "begin")
    def set_transaction_timeouts(connection: Connection) -> None:
        connection.execute(
            text(
                "SELECT set_config('statement_timeout', :statement, true), "
                "set_config('lock_timeout', :lock, true)"
            ),
            {
                "statement": f"{settings.db_statement_timeout_ms}ms",
                "lock": f"{settings.db_lock_timeout_ms}ms",
            },
        )

    return engine
