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
        assert q(  # ids are the keyed codes too: no INN leaves raw.* and norm.*
            "SELECT count(*) FROM obs.entities WHERE dataset_id = 'uzex_registry_sample' "
            "AND (entity_id <> display_label OR owner_id <> display_label)"
        ) == [(0,)]
        assert q(
            "SELECT count(*) FROM obs.price_observations WHERE dataset_id = 'uzex_registry_sample' "
            "AND (NOT starts_with(entity_id, 'S-') OR NOT starts_with(owner_id, 'S-'))"
        ) == [(0,)]
        assert q(
            "SELECT DISTINCT data_class FROM obs.factor_observations WHERE dataset_id = 'uzex_registry_sample'"
        ) == [("synthetic_evaluation",)]
        assert q("SELECT calendar_id FROM meta.datasets WHERE dataset_id = 'uzex_registry_sample'") == [
            ("uzex_registry_sample:observed",)
        ]
        assert q("SELECT count(*) FROM norm.participants WHERE name NOT SIMILAR TO '[SB]-[0-9a-f]{8}'") == [
            (0,)
        ]
        # one auction type per series; no seller "offer" from a reverse auction; deal volume is not offered supply
        assert q(
            "SELECT count(*) FROM (SELECT product_key FROM norm.deals WHERE dataset_id = 'uzex_registry_sample' "
            "GROUP BY 1 HAVING count(DISTINCT auction_type) > 1)"
        ) == [(0,)]
        assert q(
            "SELECT count(*) FROM obs.price_observations o JOIN norm.deals d ON d.deal_id || ':initial_offered' = "
            "o.observation_id WHERE o.dataset_id = 'uzex_registry_sample' AND d.auction_type = 'reverse'"
        ) == [(0,)]
        assert q(
            "SELECT count(offered_qty), count(sold_qty) > 0 FROM obs.supply_observations "
            "WHERE dataset_id = 'uzex_registry_sample'"
        ) == [(0, True)]
    finally:
        con.close()


def test_build_time_and_size(built: Any) -> None:
    assert built.stats["wall_seconds"] <= 120
    assert built.tables["norm.deals"] == 500_000 and built.bytes > 0


def test_record_decision_applies_in_the_next_snapshot(
    client: Any, users: Any, engine: Any, built: Any
) -> None:
    import os

    from sqlalchemy import delete, select

    from xray.db.schema import src
    from xray.modules.sources import service as sources_service
    from xray.warehouse.access import invalidate_cache

    settings = get_settings().model_copy(update={"registry_dir": Path(os.environ["XRAY_REGISTRY_DIR"])})
    with engine.connect() as conn:
        previous = conn.execute(select(ana.snapshots.c.id).where(ana.snapshots.c.is_current)).scalar()
    sources_service.promote(built.snapshot_id)
    record = None
    try:
        users.login(client, ["data_operator"])
        page = client.get(
            "/api/v1/sources/quarantine",
            params={"dataset_id": "uzex_registry_sample", "rule_id": "U01_late_delivery", "limit": 1},
        ).json()
        assert page["total"] == 17_805 and page["items"][0]["resulting_state"] == "accepted"
        record = page["items"][0]["record_id"]
        r = client.post(
            "/api/v1/sources/quarantine/decisions",
            json={"dataset_id": "uzex_registry_sample", "record_id": record, "rule_id": "U01_late_delivery",
                  "decision": "reject", "rationale": "Sinov: yozuv rad etiladi"},
        )  # fmt: skip
        assert r.status_code == 201 and r.json()["applies_from"] == "next_snapshot"
        lineage = client.get(
            "/api/v1/sources/lineage",
            params={"dataset_id": "uzex_registry_sample", "observation_id": f"{record}:executed"},
        ).json()
        seller = lineage["raw"]["ИНН продавца"]
        assert (
            seller == lineage["entity_label"] and len(seller) == 10
        )  # S- + 8 hex, the code the snapshot shows
        assert lineage["raw"]["ИНН покупателя"].startswith("B-")
        assert lineage["file"]["name"].startswith("deals_")

        rebuilt = build_snapshot(engine, promote=False, settings=settings)
        con = duckdb.connect(rebuilt.path, read_only=True)
        try:
            state = con.execute(
                "SELECT reliability_state, eligible FROM norm.deals WHERE deal_id = ?", [record]
            ).fetchone()
            decision = con.execute(
                "SELECT decision, resulting_state FROM meta.quality_findings WHERE record_id = ? AND rule_id = ?",
                [record, "U01_late_delivery"],
            ).fetchone()
        finally:
            con.close()
        assert state == ("rejected", False) and decision == ("reject", "rejected")
        before = built.stats["registry"]["reconciliation"]["eligible"]
        assert rebuilt.stats["registry"]["reconciliation"]["eligible"] == before - 1
    finally:
        with engine.begin() as conn:
            if record is not None:
                conn.execute(delete(src.record_decisions).where(src.record_decisions.c.record_id == record))
            conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
            if previous:
                conn.execute(
                    update(ana.snapshots).where(ana.snapshots.c.id == previous).values(is_current=True)
                )
        invalidate_cache()


def test_codes_are_keyed_unique_and_no_detail_carries_an_inn(built: Any) -> None:
    from xray.warehouse.access import open_snapshot

    con = open_snapshot(built.snapshot_id, str(built.path))  # the app may hold this file open already
    try:
        inns, codes = con.execute(
            "SELECT count(DISTINCT inn), count(DISTINCT name) FROM norm.participants "
            "WHERE dataset_id = 'uzex_registry_sample'"
        ).fetchone()
        leaked = con.execute(
            r"SELECT count(*) FROM meta.quality_findings WHERE regexp_matches(detail, '\d{9}')"
        ).fetchone()[0]
        unkeyed = con.execute(
            "SELECT count(*) FROM norm.participants WHERE dataset_id = 'uzex_registry_sample' "
            "AND substr(name, 3) = substr(sha256(inn), 1, 8)"
        ).fetchone()[0]
    finally:
        con.close()
    assert inns == codes == 14_392 and leaked == 0 and unkeyed == 0
