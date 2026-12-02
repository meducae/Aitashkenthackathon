"""Shared state for the sources tests in the per-run test database.

- The real CBU base-rate history these tests load is removed when the module ends, so other modules' own test rates
  (e.g. surveillance's 5 % test rate) are the only rates they see.
- uzex.uz monitoring data comes from a synthetic fixture (fixtures/uzex-synthetic-monitoring.csv, README there), never
  from a real export. Entitlement rules stay on: the quarantined 2024 files the seed still registers contribute
  nothing, and the fixture counts as received on 17.10.2026, so its open 28 days cover all of it.
- narx.stat.uz rows come from two 8-row excerpts of the user's downloads (fixtures/README.md).
- uzex.uz weekly quotes come from a synthetic two-row page (fixtures/weekly_quotes_sintetik.html)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import delete, update

from xray.core.objectstore import LocalObjectStore
from xray.db.schema import reg, src
from xray.modules.sources import ingest
from xray.settings import get_settings

FIXTURES = Path(__file__).parent / "fixtures"
SYNTHETIC_MONITORING = FIXTURES / "uzex-synthetic-monitoring.csv"
SYNTHETIC_RECEIVED = datetime(2026, 10, 17, 6, tzinfo=UTC)  # 11:00 in Tashkent: open window from 19.09.2026
NARXSTAT_EXCERPTS = ("narxstat-2026-11-18-excerpt.csv", "narxstat-2026-11-25-excerpt.csv")
SYNTHETIC_WEEKLY = FIXTURES / "weekly_quotes_sintetik.html"


@pytest.fixture(scope="module", autouse=True)
def _drop_loaded_reference_rates(engine: Any) -> Iterator[None]:
    yield
    with engine.begin() as conn:
        conn.execute(
            delete(reg.reference_rates).where(reg.reference_rates.c.source_url.startswith("https://cbu.uz/"))
        )


def _register(
    conn: Any, store: LocalObjectStore, source_id: str, path: Path, received: datetime | None
) -> UUID:
    row, created = ingest.register_file(
        conn, store, source_id, data=path.read_bytes(), original_name=path.name, origin="upload"
    )
    if created or row.status == "received":
        if received is not None:
            conn.execute(
                update(src.source_files).where(src.source_files.c.id == row.id).values(received_at=received)
            )
        ingest.ingest_file(conn, store, row.id)
    return row.id


@pytest.fixture(scope="module")
def synthetic_monitoring(engine: Any) -> UUID:
    """The synthetic uzex.uz monitoring file, seeded catalogue first; idempotent across modules (same sha256)."""
    settings = get_settings().model_copy(update={"registry_dir": None})
    store = LocalObjectStore(settings.objects_dir)
    with engine.begin() as conn:
        ingest.seed(conn, store, settings)
        return _register(conn, store, "uzex_monitoring", SYNTHETIC_MONITORING, SYNTHETIC_RECEIVED)


@pytest.fixture(scope="module")
def narxstat_excerpts(engine: Any) -> list[UUID]:
    """The two narx.stat.uz excerpts through the manual path a person's download takes."""
    settings = get_settings().model_copy(update={"registry_dir": None})
    store = LocalObjectStore(settings.objects_dir)
    with engine.begin() as conn:
        ingest.seed(conn, store, settings)
        return [
            _register(conn, store, "narxstat_weekly", FIXTURES / name, None) for name in NARXSTAT_EXCERPTS
        ]


@pytest.fixture(scope="module")
def synthetic_weekly_quotes(engine: Any) -> UUID:
    """The synthetic uzex.uz WeeklyQuotes page: one sugar and one cement specification, invented prices."""
    settings = get_settings().model_copy(update={"registry_dir": None})
    store = LocalObjectStore(settings.objects_dir)
    with engine.begin() as conn:
        ingest.seed(conn, store, settings)
        return _register(conn, store, "uzex_weekly_quotes", SYNTHETIC_WEEKLY, None)
