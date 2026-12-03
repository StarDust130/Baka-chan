from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.engine import URL, Connection, Dialect
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import ConnectionPoolEntry

from baka_chan.core.config import DatabaseSettings

_connection_phase: ContextVar[Callable[[str], None] | None] = ContextVar(
    "connection_phase", default=None
)


@contextmanager
def observe_connection(enter_phase: Callable[[str], None]) -> Iterator[None]:
    token = _connection_phase.set(enter_phase)
    try:
        yield
    finally:
        _connection_phase.reset(token)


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

    @event.listens_for(engine.sync_engine, "do_connect")
    def observe_new_connection(
        dialect: Dialect,
        _entry: ConnectionPoolEntry,
        args: list[Any],
        kwargs: dict[str, Any],
    ) -> DBAPIConnection | None:
        enter_phase = _connection_phase.get()
        if enter_phase is None:
            return None
        enter_phase("driver_connect")
        connection = dialect.connect(*args, **kwargs)
        enter_phase("pool_acquisition")
        return connection

    @event.listens_for(engine.sync_engine, "begin")
    def set_transaction_timeouts(connection: Connection) -> None:
        enter_phase = _connection_phase.get()
        if enter_phase is not None:
            enter_phase("transaction_init")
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
