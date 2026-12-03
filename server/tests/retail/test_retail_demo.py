"""The labelled retail demo through the real engines and snapshot writer: determinism, class separation, and the
Workflow C and D rules on its scenarios (directive 09 §21)."""

from __future__ import annotations

import hashlib
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import duckdb
import pytest
from retail_helpers import ANCHOR, Ctx

from xray.contracts.retail import DEMO_DATASET, retail_snapshot_tables
from xray.modules.retail import analytics, demo
from xray.warehouse.contract import create_contract_tables

START = ANCHOR - timedelta(days=demo.DAYS - 1)


def day(d: int) -> date:
    return START + timedelta(days=d)


@pytest.fixture(scope="module")
def con(tmp_path_factory: pytest.TempPathFactory) -> duckdb.DuckDBPyConnection:
    c = duckdb.connect(str(tmp_path_factory.mktemp("retail_demo") / "snap.duckdb"))
    create_contract_tables(c)
    c.execute(
        "INSERT INTO obs.entities VALUES ('other', 'x', 'enterprise', 'x', NULL, false, NULL, NULL, false)"
    )
    out = demo.write_demo(c, Ctx())
    assert out["dataset_id"] == DEMO_DATASET
    c.execute("CREATE TEMP TABLE reported AS SELECT ? AS rows", [out["rows"]])
    return c


def _fingerprint(c: duckdb.DuckDBPyConnection) -> str:
    h = hashlib.sha256()
    for table in [*retail_snapshot_tables(), "obs.price_observations", "obs.entities", "norm.product_keys"]:
        for row in c.execute(f"SELECT * FROM {table} ORDER BY ALL").fetchall():  # noqa: S608
            h.update(repr(row).encode())
    return h.hexdigest()


def _rows(result: Any, table: int = 0) -> list[dict[str, Any]]:
    t = result.tables[table]
    return [dict(zip([c.name for c in t.columns], r, strict=True)) for r in t.rows]


def test_the_demo_is_deterministic(con: duckdb.DuckDBPyConnection, tmp_path: Path) -> None:
    other = duckdb.connect(str(tmp_path / "again.duckdb"))
    create_contract_tables(other)
    other.execute(
        "INSERT INTO obs.entities VALUES ('other', 'x', 'enterprise', 'x', NULL, false, NULL, NULL, false)"
    )
    demo.write_demo(other, Ctx())
    assert _fingerprint(other) == _fingerprint(con)


def test_the_demo_is_its_own_synthetic_dataset(con: duckdb.DuckDBPyConnection) -> None:
    classes = con.execute(
        "SELECT DISTINCT dataset_id, data_class, source_id FROM obs.price_observations"
    ).fetchall()
    assert classes == [(DEMO_DATASET, "synthetic_evaluation", demo.SOURCE_ID)]
    assert con.execute("SELECT DISTINCT data_class, data_origin FROM retail.listings").fetchall() == [
        ("synthetic_evaluation", "demo")
    ]
    reported = con.execute("SELECT rows FROM reported").fetchone()
    assert reported is not None
    assert con.execute("SELECT count(*) FROM obs.price_observations").fetchone() == (reported[0],)
    # the other dataset's entity is untouched; demo entities are never real identities
    assert con.execute("SELECT count(*) FROM obs.entities WHERE dataset_id = 'other'").fetchone() == (1,)
    assert con.execute(
        "SELECT bool_or(real_identity) FROM obs.entities WHERE dataset_id = ?", [DEMO_DATASET]
    ).fetchone() == (False,)
    # every GTIN is under the GS1 demonstration prefix and every retailer is a NAMUNA- code
    gtins = con.execute("SELECT DISTINCT gtin FROM retail.source_products WHERE gtin IS NOT NULL").fetchall()
    assert gtins and all(g[0].lstrip("0").startswith("952") for g in gtins)
    assert con.execute(
        "SELECT bool_and(retailer_id LIKE 'NAMUNA-%') FROM retail.source_products"
    ).fetchone() == (True,)


def _product(con: duckdb.DuckDBPyConnection, sku: str) -> tuple[Any, ...]:
    row = con.execute(
        "SELECT relation, identity_id, product_id, norm_unit, product_key FROM retail.source_products "
        "WHERE source_sku = ?",
        [sku],
    ).fetchone()
    assert row is not None
    return row


def test_workflow_c_identical_products_match_across_chains_and_scripts(
    con: duckdb.DuckDBPyConnection,
) -> None:
    latin, cyrillic = _product(con, "A100"), _product(con, "B-17")
    assert latin[0] == cyrillic[0] == "EXACT_PRODUCT_MATCH"
    assert latin[1] == cyrillic[1] == "gtin:09520000010010"
    assert (
        latin[4] == cyrillic[4] and latin[4] is not None
    )  # one price series key for the GTIN in the dataset
    oil_a, oil_b = _product(con, "A200"), _product(con, "B-21")
    assert oil_a[1] == oil_b[1] and oil_a[2] == oil_b[2] == "sunflower_oil"


def test_workflow_c_other_package_sizes_are_not_the_same_product(con: duckdb.DuckDBPyConnection) -> None:
    one, five = _product(con, "A100"), _product(con, "A101")
    assert one[1] != five[1] and one[4] != five[4]  # two identities, two series
    assert one[2] == five[2] == "sugar" and one[3] == five[3] == "t"  # comparable per tonne, never merged
    conflict = _product(con, "c2")  # the 1 kg GTIN listed as 900 g
    assert conflict[0] == "UNRESOLVED_MATCH" and conflict[4] is None
    link = con.execute(
        "SELECT status, evidence FROM retail.identity_links WHERE source_product_id = 'namuna:NAMUNA-C:c2' "
        "AND relation = 'EXACT_PRODUCT_MATCH'"
    ).fetchone()
    assert link is not None and link[0] == "proposed" and "package_conflict_with" in link[1]


def test_workflow_c_missing_identifiers_end_in_controlled_ambiguity(con: duckdb.DuckDBPyConnection) -> None:
    assert (
        _product(con, "c1")[0] == "COMPARABLE_UNIT_PRICE"
    )  # no GTIN: a reviewed rule match, its own SKU identity
    assert _product(con, "c1")[1] == "sku:demo:fiscal.retail_demo:NAMUNA-C:c1"
    assert _product(con, "c3")[0] == "COMPARABLE_UNIT_PRICE"  # an invalid check digit is not an identity
    for sku in (
        "A900",
        "B-51",
        "B-60",
        "c4",
    ):  # ambiguous name, no package, rejected rule match, open fuzzy match
        relation, _, product_id, _, key = _product(con, sku)
        assert (relation, product_id, key) == ("UNRESOLVED_MATCH", None, None), sku
    unresolved_in_series = con.execute(
        "SELECT count(*) FROM retail.listings l JOIN retail.source_products p USING (dataset_id, source_product_id) "
        "WHERE p.relation = 'UNRESOLVED_MATCH' AND l.in_series"
    ).fetchone()
    assert unresolved_in_series == (0,)
    result = analytics.identity_links(con, "snp", DEMO_DATASET)
    precision = {r["method"]: r for r in _rows(result, 1)}
    assert precision["attribute_rules"]["rejected"] == 1 and precision["attribute_rules"]["precision"] < 1
    assert precision["gtin"]["reviewed"] == 0  # GTIN links nobody reviewed are not in the sample


def test_chain_prices_are_never_assigned_to_branches(con: duckdb.DuckDBPyConnection) -> None:
    rows = con.execute(
        "SELECT DISTINCT p.entity_id, p.branch_id, e.entity_type FROM obs.price_observations p "
        "JOIN obs.entities e USING (dataset_id, entity_id) WHERE p.entity_id LIKE 'NAMUNA-B%' OR p.entity_id LIKE "
        "'NAMUNA-C%'"
    ).fetchall()
    assert sorted(rows) == [
        ("NAMUNA-B", None, "enterprise"),
        ("NAMUNA-C@toshkent_viloyati", None, "enterprise"),
    ]


def test_workflow_d_a_promotion_ending_is_not_a_structural_increase(con: duckdb.DuckDBPyConnection) -> None:
    result = analytics.promotions(con, "snp", DEMO_DATASET)
    episodes = {(r["source_product_id"], r["entity_id"]): r for r in _rows(result)}
    lazer = episodes[("namuna:NAMUNA-A:A400", "NAMUNA-A:A-01")]
    devzira = episodes[("namuna:NAMUNA-A:A401", "NAMUNA-A:A-01")]
    assert (lazer["start"], lazer["end"]) == (day(20), day(26)) == (devzira["start"], devzira["end"])
    assert lazer["after"] == "returned_to_regular"
    assert devzira["after"] == "structural_increase"
    eggs = episodes[("namuna:NAMUNA-B:B-30", "NAMUNA-B")]
    assert "inflated_reference" in eggs["signals"] and "discount_not_below_reference" in eggs["signals"]
    assert eggs["stated_discount_pct"] > 18 and eggs["discount_vs_reference_pct"] < 2


def test_workflow_d_a_failed_collection_is_not_a_stockout(con: duckdb.DuckDBPyConnection) -> None:
    failed = con.execute(
        "SELECT DISTINCT availability_status, availability_basis FROM retail.listings "
        "WHERE retailer_id = 'NAMUNA-B' AND obs_date = ?",
        [day(demo.B_FAILED_DAY)],
    ).fetchall()
    assert failed == [("COLLECTION_FAILED", "failed_run")]
    result = analytics.availability_events(con, "snp", DEMO_DATASET)
    events = _rows(result)
    assert not [e for e in events if e["retailer_id"] == "NAMUNA-B" and e["day"] == day(demo.B_FAILED_DAY)]
    assert not [e for e in events if e["day"] == day(demo.B_FAILED_DAY + 1) and e["event"] == "returned"]
    butter = [e for e in events if e["source_product_id"] == "namuna:NAMUNA-B:B-44"]
    assert [(e["day"], e["event"], e["to_state"]) for e in butter] == [
        (day(demo.BUTTER_DELISTED_FROM), "disappeared", "NOT_LISTED")
    ]
    oil = [(e["day"], e["event"]) for e in events if e["source_product_id"] == "namuna:NAMUNA-A:A200"
           and e["entity_id"] == "NAMUNA-A:A-03"]  # fmt: skip
    assert oil == [(day(10), "disappeared"), (day(13), "returned")]
    flour = [e for e in events if e["event"] == "decline_before_increase"]
    assert [(e["source_product_id"], e["entity_id"], e["day"]) for e in flour] == [
        ("namuna:NAMUNA-A:A300", "NAMUNA-A:A-02", day(demo.FLOUR_UP_FROM))
    ]
    facts = {f.name: f.value for f in result.facts}
    assert facts["collection_failed"] == 7 and facts["unknown"] == 3  # the partial run's missing products


def test_history_and_overview_carry_the_demo_class(con: duckdb.DuckDBPyConnection) -> None:
    key = _product(con, "A100")[4]
    result = analytics.history(con, "snp", DEMO_DATASET, product_key=key)
    assert result.context.provenance == "synthetic_evaluation"
    rows = _rows(result)
    assert {r["retailer_id"] for r in rows} == {"NAMUNA-A", "NAMUNA-B"}
    assert {r["availability_status"] for r in rows if r["retailer_id"] == "NAMUNA-B" and r["obs_date"] == day(45)} \
        == {"COLLECTION_FAILED"}  # fmt: skip
    a01 = [r for r in rows if r["entity_id"] == "NAMUNA-A:A-01" and r["in_series"]]
    assert a01 and all(r["unit_price"] == float(r["shelf_price"]) for r in a01)  # 1 kg: so‘m/kg = shelf price
    overview = analytics.overview(con, "snp", DEMO_DATASET)
    facts = {f.name: f.value for f in overview.facts}
    assert (facts["exact"], facts["comparable"], facts["unresolved"]) == (11, 3, 5)
    assert analytics.overview(con, "snp", "retail_authorized_export").eligibility.eligible is False
