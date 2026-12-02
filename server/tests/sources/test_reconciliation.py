"""The organizer registry (XRAY_REGISTRY_DIR) built into a snapshot reconciles to the organizer's validated totals.

Targets from the organizer's engine and the earlier attempt: 500,000 deals, 33,719 annulled, 6,590 in USD,
≈220.477 trn UZS all and ≈205.739 trn realised (the registry's own fictional USD rates), the 26 class-A rules plus
F01 with no violation, and the class-C counts U01 17,805, U02 4,562, U03 120.
"""

from __future__ import annotations

import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb
import pytest
from sqlalchemy import update

from xray.core.objectstore import LocalObjectStore
from xray.db.schema import ana
from xray.modules.sources import ingest
from xray.settings import get_settings
from xray.warehouse.build import build_snapshot

pytestmark = [pytest.mark.dataset, pytest.mark.slow]


@pytest.fixture(scope="module")
def built(engine: Any) -> Any:
    import os

    settings = get_settings().model_copy(update={"registry_dir": Path(os.environ["XRAY_REGISTRY_DIR"])})
    with engine.begin() as conn:
        ingest.seed(conn, LocalObjectStore(settings.objects_dir), settings)
    started = time.perf_counter()
    result = build_snapshot(engine, promote=False, settings=settings)
    result.stats["wall_seconds"] = time.perf_counter() - started
    yield result
    with engine.begin() as conn:
        conn.execute(
            update(ana.snapshots).where(ana.snapshots.c.id == result.snapshot_id).values(status="retired")
        )


def test_reconciliation_totals(built: Any) -> None:
    rec = built.stats["registry"]["reconciliation"]
    assert (rec["deals"], rec["annulled"], rec["usd_deals"]) == (500_000, 33_719, 6_590)
    assert abs(Decimal(rec["amount_uzs_all"]) - Decimal("220477e9")) < Decimal("1e9")
    assert abs(Decimal(rec["amount_uzs_realized"]) - Decimal("205739e9")) < Decimal("1e9")
    assert (rec["first_date"], rec["last_date"]) == ("2022-01-03", "2026-10-30")


def test_quality_rules(built: Any) -> None:
    rules = {r["rule_id"]: r for r in built.stats["registry"]["rules"]}
    class_a = [r for r in rules.values() if r["classification"] == "A"]
    assert len(class_a) == 27 and all(r["violations"] == 0 for r in class_a)
    assert rules["U01_late_delivery"]["violations"] == 17_805
    assert rules["U02_same_broker_both_sides"]["violations"] == 4_562
    assert rules["U03_paid_delivery_overdue"]["violations"] == 120


def test_registry_layers(built: Any) -> None:
    con = duckdb.connect(built.path, read_only=True)
    try:
        q = lambda sql: con.execute(sql).fetchall()  # noqa: E731
        assert q("SELECT count(*) FROM raw.registry_deals") == [(500_000,)]
        assert q(
            "SELECT count(*) FROM obs.price_observations WHERE dataset_id = 'uzex_registry_sample' "
            "AND price_type = 'executed'"
        ) == [(466_281,)]
        labels = q(
            "SELECT count(*) FILTER (WHERE display_label NOT LIKE 'S-%' OR real_identity), count(*) FROM obs.entities "
            "WHERE dataset_id = 'uzex_registry_sample'"
        )
        assert labels[0][0] == 0 and labels[0][1] > 0
        assert q(
            "SELECT DISTINCT data_class FROM obs.factor_observations WHERE dataset_id = 'uzex_registry_sample'"
        ) == [("synthetic_evaluation",)]
        assert q("SELECT calendar_id FROM meta.datasets WHERE dataset_id = 'uzex_registry_sample'") == [
            ("uzex_registry_sample:observed",)
        ]
        assert q("SELECT count(*) FROM norm.participants WHERE name NOT SIMILAR TO '[SB]-[0-9a-f]{6}'") == [
            (0,)
        ]
    finally:
        con.close()


def test_build_time_and_size(built: Any) -> None:
    assert built.stats["wall_seconds"] <= 120
    assert built.tables["norm.deals"] == 500_000 and built.bytes > 0
