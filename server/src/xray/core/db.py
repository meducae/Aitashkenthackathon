"""PostgreSQL access (SQLAlchemy Core, psycopg 3). One engine per process. Request handlers get a Connection inside
a transaction that commits when the handler returns and rolls back on any exception, so a 2xx response is only sent
after its writes are durable."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from fastapi import Depends
from sqlalchemy import Connection, Engine, create_engine, event, text

from xray.settings import Settings, get_settings


def make_engine(settings: Settings) -> Engine:
    engine = create_engine(
        settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_pool_size,
        pool_pre_ping=True,
        pool_recycle=1800,
        future=True,
    )
    timeout = int(settings.db_statement_timeout_ms)

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_conn, _record):
        with dbapi_conn.cursor() as cur:
            cur.execute(f"SET statement_timeout = {timeout}")
            cur.execute("SET TIME ZONE 'UTC'")
        dbapi_conn.commit()

    return engine


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    return make_engine(get_settings())


def get_conn() -> Iterator[Connection]:
    """A transactional connection for one request. Use it through `DB`, never `Depends(get_conn)` directly."""
    engine = get_engine()
    with engine.begin() as conn:
        yield conn


# Function scope: the transaction commits (or rolls back) when the endpoint returns, BEFORE the response is sent.
# FastAPI's default for dependencies with `yield` is request scope, whose exit runs after the response, which would
# send a 2xx before its writes are durable and keep the transaction (and its row locks) open for a whole SSE stream.
# tests/test_foundation.py::test_every_route_commits_before_responding enforces this for every route.
DB = Depends(get_conn, scope="function")


@contextmanager
def transaction(engine: Engine | None = None) -> Iterator[Connection]:
    with (engine or get_engine()).begin() as conn:
        yield conn


def ping(engine: Engine | None = None) -> bool:
    with (engine or get_engine()).connect() as conn:
        return conn.execute(text("SELECT 1")).scalar_one() == 1
