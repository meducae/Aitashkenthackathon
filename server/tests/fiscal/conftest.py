"""Fiscal tests share the per-run database. The module fixture registers both fiscal sources (soliq_receipt_check is
added when the catalog lacks it), loads the real Registry A/B reference so MXIK codes can map to registry goods, and
removes every fiscal row, MXIK mapping and the loaded CBU rates when the module ends, so other modules never see
receipts."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import delete, insert, select

from xray.db.schema import fiscal, ref, reg, src

FIXTURES = Path(__file__).parent / "fixtures"
SOURCES = ("soliq_fiscal", "soliq_receipt_check")


def _cleanup(conn: Any, drop_check_source: bool) -> None:
    for table in (
        fiscal.review_decisions,
        fiscal.reliability_history,
        fiscal.integrity_signals,
        fiscal.verifications,
        fiscal.refunds,
        fiscal.corrections,
        fiscal.cashback_claims,
        fiscal.receipt_lines,
        fiscal.receipt_observations,
        fiscal.receipts,
        fiscal.merchant_branches,
        fiscal.merchants,
    ):
        conn.execute(delete(table))
    conn.execute(delete(ref.product_mappings).where(ref.product_mappings.c.dataset_id == "fiscal_mxik"))
    conn.execute(delete(src.checkpoints).where(src.checkpoints.c.source_id.in_(SOURCES)))
    runs = select(src.ingestion_runs.c.id).where(src.ingestion_runs.c.source_id.in_(SOURCES))
    conn.execute(delete(src.ingestion_errors).where(src.ingestion_errors.c.run_id.in_(runs)))
    conn.execute(delete(src.ingestion_runs).where(src.ingestion_runs.c.source_id.in_(SOURCES)))
    conn.execute(delete(src.source_files).where(src.source_files.c.source_id.in_(SOURCES)))
    if drop_check_source:
        conn.execute(delete(src.sources).where(src.sources.c.id == "soliq_receipt_check"))


@pytest.fixture(scope="module")
def fiscal_db(engine: Any) -> Iterator[Any]:
    from xray.core.objectstore import LocalObjectStore
    from xray.modules.regulatory import service as regulatory
    from xray.modules.regulatory.cli import reference_dir
    from xray.modules.regulatory.reference import read_reference
    from xray.modules.sources import ingest
    from xray.settings import get_settings

    with engine.begin() as conn:
        ingest.seed_sources(conn)
        added = (
            conn.execute(select(src.sources.c.id).where(src.sources.c.id == "soliq_receipt_check")).first()
            is None
        )
        if added:
            conn.execute(
                insert(src.sources).values(
                    id="soliq_receipt_check",
                    name="Ochiq chek tekshiruvi (test)",
                    kind="upload_contract",
                    provenance="observed_public",
                    adapter="none",
                    adapter_version="0",
                    integration_state="manual_upload",
                    description="Test: tahlilchi yuborgan cheklar.",
                )
            )
        pages, rates = regulatory.pages_from_reference(read_reference(reference_dir()))
        regulatory.load(conn, LocalObjectStore(get_settings().objects_dir), pages, rates)
    yield engine
    with engine.begin() as conn:
        # fiscal history tables are append-only (DB trigger), so receipts stay in this per-run database
        conn.execute(
            delete(reg.reference_rates).where(reg.reference_rates.c.source_url.startswith("https://cbu.uz/"))
        )
