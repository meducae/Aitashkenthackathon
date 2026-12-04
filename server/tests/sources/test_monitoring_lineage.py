"""Live F2g: on /uzex, contract 424896's «Asl satrlarni ochish» was empty and «Xom qatorga mosligi» read
«tekshirilmagan»: lineage rebuilt the raw row only for CSV files and the organizer registry. A stored uzex.uz
monitoring page now gives its row back, parsed again from the stored page (never fetched); a synthetic page here."""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from xray.core.objectstore import LocalObjectStore
from xray.modules.sources import ingest
from xray.modules.sources import service as sources_service
from xray.settings import get_settings
from xray.warehouse.build import build_snapshot

NAME = "monitoring_999001_2026-12-03.html"  # the collector's naming: the contract is read from it
PAGE = (
    "<html><body><table><tr><th>Savdoga qo'yish sanasi</th><th>Minimal narx</th><th>Maksimal narx</th></tr>"
    "<tr><td>Davr: 05.11.2026 - 04.12.2026 Shartnoma nomi: Сжиженный газ (sinov) MChJ «SINOV»</td></tr>"
    "<tr><td>2026.11.17</td><td>11550000.00 сум</td><td>15550999.00 сум</td></tr>"
    "<tr><td>2026.11.16</td><td>11499999.00 сум</td><td>11525000.00 сум</td></tr>"
    "</table></body></html>"
).encode()


@pytest.fixture(scope="module")
def built(engine: Any) -> Iterator[Any]:
    """The page is ingested and a snapshot built for this module only: both are removed afterwards, so the shared test
    database's later builds (test_observations_api and others) never see the synthetic contract."""
    settings = get_settings().model_copy(update={"registry_dir": None})
    store = LocalObjectStore(settings.objects_dir)
    with engine.begin() as conn:
        ingest.seed(conn, store, settings)
        row, created = ingest.register_file(
            conn, store, "uzex_monitoring", data=PAGE, original_name=NAME, origin="upload", data_class=None
        )
        if created or row.status == "received":
            ingest.ingest_file(conn, store, row.id)
    result = build_snapshot(engine, promote=False, settings=settings)
    try:
        yield result
    finally:
        with engine.begin() as conn:
            params = {"id": row.id}
            conn.execute(text("DELETE FROM src.ingestion_errors WHERE source_file_id = :id"), params)
            conn.execute(text("DELETE FROM src.ingestion_runs WHERE :id = ANY(file_ids)"), params)
            conn.execute(text("DELETE FROM src.source_files WHERE id = :id"), params)
        try:
            with engine.begin() as conn:
                conn.execute(
                    text("DELETE FROM ana.snapshots WHERE id = :s AND NOT is_current"),
                    {"s": result.snapshot_id},
                )
        except IntegrityError:
            pass  # referenced elsewhere: a non-current snapshot no later build reads
        Path(result.path).unlink(missing_ok=True)


def test_a_monitoring_observation_gives_back_its_page_row(engine: Any, built: Any) -> None:
    con = duckdb.connect(built.path, read_only=True)
    try:
        oid = con.execute(
            "SELECT observation_id FROM obs.price_observations WHERE observation_id LIKE '999001:2026-11-17:range_max%'"
        ).fetchone()
        assert oid is not None
        with engine.connect() as conn:
            out = sources_service.lineage(conn, con, built.snapshot_id, "uzex_monitoring", oid[0])
    finally:
        con.close()
    assert out.raw is not None and out.file is not None and out.file.name == NAME
    # the same date and the same value as the stored observation: the screen's check reads «mos»
    assert out.raw["sana"] == "2026-11-17" == out.obs_date.isoformat()
    assert out.value is not None and Decimal(out.raw["narx"]) == Decimal(out.value) == Decimal("15550999")
    assert out.raw["narx_turi"] == "range_max" and "15550999" in out.raw["sahifadagi_qiymat"]
    assert out.raw["manba"].startswith("https://uzex.uz/home/monitoring?contractid=999001")
