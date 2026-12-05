import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import URL, Dialect
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.exc import DisconnectionError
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
        # Idle connections are checked on checkout; healthy recent connections
        # are not, so warm requests do not spend a round trip on pre-ping.
        pool_pre_ping=False,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        pool_recycle=settings.db_pool_recycle_seconds,
        connect_args={"connect_timeout": settings.db_connect_timeout_seconds},
        hide_parameters=True,
    )

    @event.listens_for(engine.sync_engine, "do_connect")
    def observe_new_connection(
        dialect: Dialect,
        entry: ConnectionPoolEntry,
        args: list[Any],
        kwargs: dict[str, Any],
    ) -> DBAPIConnection | None:
        enter_phase = _connection_phase.get()
        if enter_phase is not None:
            enter_phase("driver_connect")
        connection = dialect.connect(*args, **kwargs)
        cursor = connection.cursor()
        try:
            # Supabase's Session Pooler silently ignores startup-packet options
            # and resets them when the client disconnects. Apply the timeouts
            # once per physical connection instead, so they survive pool reuse.
            cursor.execute(
                "SELECT set_config('statement_timeout', %s, false), "
                "set_config('lock_timeout', %s, false)",
                (
                    str(settings.db_statement_timeout_ms),
                    str(settings.db_lock_timeout_ms),
                ),
            )
            cursor.fetchone()
            connection.commit()
        finally:
            cursor.close()
        entry.info["last_checkin"] = time.monotonic()
        if enter_phase is not None:
            enter_phase("pool_acquisition")
        return connection

    @event.listens_for(engine.sync_engine, "checkout")
    def ping_idle_connection(
        dbapi_connection: DBAPIConnection,
        connection_record: ConnectionPoolEntry,
        _connection_proxy: Any,
    ) -> None:
        last_checkin = connection_record.info.get("last_checkin")
        idle_seconds = settings.db_pre_ping_idle_seconds
        if last_checkin is not None and time.monotonic() - last_checkin < idle_seconds:
            return
        enter_phase = _connection_phase.get()
        if enter_phase is not None:
            enter_phase("pre_ping")
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        except Exception as exc:
            raise DisconnectionError("The pooled database connection is stale") from exc
        finally:
            cursor.close()

    @event.listens_for(engine.sync_engine, "checkin")
    def record_checkin(
        _dbapi_connection: DBAPIConnection, connection_record: ConnectionPoolEntry
    ) -> None:
        connection_record.info["last_checkin"] = time.monotonic()

    return engine
