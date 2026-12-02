"""Read access to analytical snapshots.

The current snapshot is the `ana.snapshots` row with is_current. Each process keeps one read-only DuckDB connection per
snapshot file and hands every request its own cursor (DuckDB cursors are safe across threads; one connection is not).
A newly promoted snapshot is picked up within CACHE_SECONDS; requests already running finish on the old file, which
is never modified."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import duckdb
from fastapi import Depends
from sqlalchemy import select

from xray.core.db import get_engine
from xray.core.errors import ServiceUnavailable
from xray.db.schema import ana
from xray.modules.iam.deps import current_principal
from xray.modules.iam.service import Principal

CACHE_SECONDS = 5.0
_lock = threading.Lock()
_connections: dict[str, duckdb.DuckDBPyConnection] = {}
_current: tuple[float, str | None, str | None] = (0.0, None, None)  # (fetched_at, snapshot_id, path)


def _lookup_current() -> tuple[str | None, str | None]:
    with get_engine().connect() as conn:
        row = conn.execute(
            select(ana.snapshots.c.id, ana.snapshots.c.path).where(
                ana.snapshots.c.is_current, ana.snapshots.c.status == "ready"
            )
        ).first()
    return (row.id, row.path) if row else (None, None)


def current_snapshot() -> tuple[str | None, str | None]:
    global _current
    fetched_at, snapshot_id, path = _current
    if time.monotonic() - fetched_at < CACHE_SECONDS:
        return snapshot_id, path
    snapshot_id, path = _lookup_current()
    _current = (time.monotonic(), snapshot_id, path)
    return snapshot_id, path


def current_snapshot_id() -> str | None:
    return current_snapshot()[0]


def invalidate_cache() -> None:
    global _current
    _current = (0.0, None, None)


def open_snapshot(snapshot_id: str, path: str) -> duckdb.DuckDBPyConnection:
    with _lock:
        con = _connections.get(snapshot_id)
        if con is None:
            if not Path(path).exists():
                raise ServiceUnavailable("Tahliliy snapshot fayli topilmadi.", code="snapshot_missing")
            con = duckdb.connect(path, read_only=True, config={"threads": 4, "memory_limit": "2GB"})
            _connections[snapshot_id] = con
        return con.cursor()


@dataclass
class AnalyticsContextImpl:
    snapshot_id: str
    path: str
    user_id: str | None
    permissions: frozenset[str]
    _cursor: duckdb.DuckDBPyConnection | None = field(default=None, repr=False)
    extras: dict[str, Any] = field(default_factory=dict)

    def duck(self) -> duckdb.DuckDBPyConnection:
        if self._cursor is None:
            self._cursor = open_snapshot(self.snapshot_id, self.path)
        return self._cursor

    def close(self) -> None:
        if self._cursor is not None:
            self._cursor.close()
            self._cursor = None


def context_for(principal: Principal | None, snapshot_id: str | None = None) -> AnalyticsContextImpl:
    if snapshot_id is None:
        snapshot_id, path = current_snapshot()
    else:
        with get_engine().connect() as conn:
            path = conn.execute(
                select(ana.snapshots.c.path).where(
                    ana.snapshots.c.id == snapshot_id, ana.snapshots.c.status.in_(("ready", "retired"))
                )
            ).scalar_one_or_none()
    if snapshot_id is None or path is None:
        raise ServiceUnavailable(
            "Tahliliy ma’lumot hali tayyor emas: snapshot qurilmagan.", code="no_snapshot"
        )
    return AnalyticsContextImpl(
        snapshot_id=snapshot_id,
        path=path,
        user_id=str(principal.user_id) if principal else None,
        permissions=principal.permissions if principal else frozenset(),
    )


def analytics_context(principal: Principal = Depends(current_principal)) -> Iterator[AnalyticsContextImpl]:
    """FastAPI dependency yielding a context bound to the current snapshot; the cursor closes after the request."""
    ctx = context_for(principal)
    try:
        yield ctx
    finally:
        ctx.close()


def fixture_context(
    path: str,
    snapshot_id: str = "snp_fixture",
    permissions: frozenset[str] | None = None,
) -> AnalyticsContextImpl:
    """Tests: a context over a fixture snapshot file without PostgreSQL."""
    con = duckdb.connect(path, read_only=True)
    ctx = AnalyticsContextImpl(
        snapshot_id=snapshot_id,
        path=path,
        user_id=None,
        permissions=permissions or frozenset({"market.read", "signals.read"}),
    )
    ctx._cursor = con.cursor()
    return ctx
