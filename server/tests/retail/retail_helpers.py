"""Retail test helpers: the demo context, snapshot building and activation. Every retailer code in these tests is
a test code (TEST-...) or the demo's NAMUNA- codes."""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert

from xray.db.schema import ana
from xray.warehouse.access import invalidate_cache
from xray.warehouse.contract import create_contract_tables

BASE = "/api/v1"
ANCHOR = date(2026, 11, 30)


@dataclass(frozen=True)
class Ctx:
    """The demo stage's context (xray.warehouse.build.demo.DemoContext) with the same seeding rule."""

    anchor: date = ANCHOR

    def rng(self, *parts: str) -> random.Random:
        key = "\x1f".join(("fiscal.retail_demo", "1", "retail-demo", *parts))
        return random.Random(int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big"))  # noqa: S311


def build_snapshot(path: Path, engine: Any = None, *, demo: bool = True) -> duckdb.DuckDBPyConnection:
    """A contract snapshot with the retail layer from the test database (when engine is given) and the demo."""
    from xray.modules.retail import demo as retail_demo
    from xray.modules.retail import snapshot

    con = duckdb.connect(str(path))
    create_contract_tables(con)
    if engine is not None:
        with engine.connect() as conn:
            snapshot.write(con, snapshot.gather(conn))
    if demo:
        retail_demo.write_demo(con, Ctx())
    return con


def activate(engine: Any, snapshot_id: str, path: Path) -> None:
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        stmt = insert(ana.snapshots).values(id=snapshot_id, status="ready", code_version="test",
                                            inputs={"retail_test": True}, path=str(path), is_current=True)  # fmt: skip
        conn.execute(stmt.on_conflict_do_update(index_elements=[ana.snapshots.c.id],
                                                set_={"status": "ready", "path": str(path), "is_current": True}))  # fmt: skip
    invalidate_cache()


def deactivate(engine: Any, snapshot_id: str) -> None:
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.id == snapshot_id).values(is_current=False))
    invalidate_cache()
