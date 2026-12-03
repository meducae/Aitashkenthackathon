"""GET /observations/datasets, /series and /factors over a snapshot built from the committed reference files, the
synthetic uzex.uz monitoring fixture, the synthetic weekly quotes page and the narx.stat.uz excerpts
(tests/sources/fixtures/README.md)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select, update

from xray.contracts.retail import DATASETS as RETAIL_DATASETS
from xray.core.objectstore import LocalObjectStore
from xray.db.schema import ana
from xray.modules.fiscal.mxik import DATASET_BY_SOURCE as FISCAL_DATASETS
from xray.modules.observations import service as observations
from xray.modules.regulatory import service as regulatory
from xray.modules.regulatory.cli import reference_dir
from xray.modules.regulatory.reference import read_reference
from xray.modules.sources import ingest, products
from xray.settings import get_settings
from xray.warehouse import asof
from xray.warehouse.access import context_for, invalidate_cache
from xray.warehouse.build import build_snapshot
from xray.warehouse.contract import CONTRACT_VERSION

# Datasets other modules' snapshot hooks register (warehouse/build/snapshot.py HOOKS)
HOOK_DATASETS = (*RETAIL_DATASETS, *FISCAL_DATASETS.values())
BASE = "/api/v1/observations"


@pytest.fixture(scope="module")
def snapshot(
    engine: Any, synthetic_monitoring: Any, narxstat_excerpts: Any, synthetic_weekly_quotes: Any
) -> Iterator[str]:
    settings = get_settings().model_copy(update={"registry_dir": None})
    store = LocalObjectStore(settings.objects_dir)
    pages, rates = regulatory.pages_from_reference(read_reference(reference_dir()))
    with engine.begin() as conn:
        regulatory.load(conn, store, pages, rates)
        ingest.seed(conn, store, settings)
        previous = conn.execute(select(ana.snapshots.c.id).where(ana.snapshots.c.is_current)).scalar()
    result = build_snapshot(engine, promote=True, settings=settings)
    yield result.snapshot_id
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        if previous:
            conn.execute(update(ana.snapshots).where(ana.snapshots.c.id == previous).values(is_current=True))
    invalidate_cache()


def _sugar(client: Any) -> dict[str, Any]:
    items = client.get(f"{BASE}/datasets", params={"product_id": "sugar"}).json()
    return {d["dataset_id"]: d for d in items}


def test_requires_market_read(client: Any, users: Any, snapshot: str) -> None:
    client.cookies.clear()
    assert client.get(f"{BASE}/datasets").status_code == 401


def test_datasets_for_a_product(client: Any, users: Any, snapshot: str) -> None:
    users.login(client, ["analyst"])
    ds = _sugar(client)
    assert {"uzex_monitoring", "siat_3780", "narxstat_weekly"} <= set(ds)
    assert "narxtahlil_districts" not in ds  # tuman-kuzatuv.csv is quarantined: no rows
    uzex = ds["uzex_monitoring"]
    assert (uzex["data_class"], uzex["market_type"], uzex["entity_level"], uzex["freq"]) == (
        "observed_public", "exchange", "seller", "day",
    )  # fmt: skip
    assert [t["price_type"] for t in uzex["price_types"] if t["primary"]] == ["range"]
    assert uzex["price_unit_label"] == "so‘m/t" and "uzex.uz" in uzex["source_url"]
    assert ds["narxstat_weekly"]["price_unit_label"] == "so‘m/kg"  # 'birlik' kg, as published (stored per t)
    every = {d["dataset_id"]: d for d in client.get(f"{BASE}/datasets").json()}
    assert every["siat_3780"]["price_unit_label"].startswith("birliklar har xil")  # kg, l and 10 dona overall
    # district and region averages (district_aggregate, region_aggregate) are statistics, never sellers
    assert ds["narxstat_weekly"]["entity_level"] == "product"
    assert ds["narxstat_weekly"]["data_class"] == "aggregated_observations"
    assert ds["siat_3780"]["geography"] == "city" and ds["siat_3780"]["freq"] == "month"
    # the real narx.stat.uz shape: sugar at region (viloyat) and district (tuman) level, never "national"
    nx = ds["narxstat_weekly"]
    assert nx["geography"] == "region"
    assert {t["price_type"]: (t["geography"], t["primary"]) for t in nx["price_types"]} == {
        "average_market": ("region", True), "district_average": ("district", False),
    }  # fmt: skip
    assert [t["geography"] for t in ds["siat_3780"]["price_types"]] == ["city"]
    assert {t["geography"] for t in uzex["price_types"]} == {"national"}  # the exchange: one national market
    assert {t["geography"] for t in every["uzex_weekly_quotes"]["price_types"]} == {"national"}
    only = client.get(
        f"{BASE}/datasets", params={"product_id": "sugar", "data_class": "observed_public"}
    ).json()
    assert {d["data_class"] for d in only} == {"observed_public"}


def test_every_listed_combination_serves_a_series(client: Any, users: Any, snapshot: str) -> None:
    users.login(client, ["analyst"])
    for d in _sugar(client).values():
        for key in d["product_keys"]:
            for t in d["price_types"]:
                r = client.get(
                    f"{BASE}/series",
                    params={
                        "dataset_id": d["dataset_id"],
                        "product_key": key["product_key"],
                        "price_type": t["price_type"],
                    },
                )
                assert r.status_code == 200, (d["dataset_id"], t["price_type"], r.text)
                body = r.json()
                assert body["context"]["provenance"] == d["data_class"]
                assert body["tables"][0]["name"] == "series"


def test_demo_datasets_are_flagged(client: Any, users: Any, snapshot: str) -> None:
    """Decision 53: the builder's demo datasets are listed with demo=true; observed datasets and the organizer's sample
    are not."""
    users.login(client, ["analyst"])
    listed = {d["dataset_id"]: d for d in client.get(f"{BASE}/datasets").json()}
    assert (
        listed["demo_retail"]["demo"] is True
        and listed["demo_retail"]["data_class"] == "synthetic_evaluation"
    )
    assert not any(d["demo"] for k, d in listed.items() if k != "demo_retail")
    series = client.get(f"{BASE}/datasets", params={"data_class": "synthetic_evaluation"}).json()
    assert {d["dataset_id"] for d in series if d["demo"]} == {"demo_retail"}


def test_labels_are_latin_with_the_source_text_beside_them(client: Any, users: Any, snapshot: str) -> None:
    users.login(client, ["analyst"])
    ds = _sugar(client)
    [quote] = ds["uzex_weekly_quotes"]["product_keys"]
    assert (quote["label"], quote["source_label"], quote["label_basis"]) == (
        "Shakar (TS-2 toifali)", "Shakar (TS-2 toifali)", "source",
    )  # fmt: skip
    stat = {k["source_label"]: k for k in ds["narxstat_weekly"]["product_keys"]}
    assert (stat["Shakar"]["label"], stat["Shakar"]["label_basis"]) == ("Shakar", "catalogue")
    cement = {
        d["dataset_id"]: d for d in client.get(f"{BASE}/datasets", params={"product_id": "cement"}).json()
    }["uzex_weekly_quotes"]
    [key] = cement["product_keys"]
    # Cyrillic converted letter by letter and marked; the source's Latin "H" is left as it is
    assert key["label"] == "Portlandsement PS II/A-O 42,5H (qoplarda)"
    assert key["source_label"] == "Портландцемент PS II/A-O 42,5H (qoplarda)"
    assert key["label_basis"] == "transliteration"
    assert [(t["price_type"], t["label_uz"]) for t in cement["price_types"]] == [
        ("exchange_quote", "Birja kotirovkasi (joriy narx)")
    ]


def test_an_exchange_quote_series_says_the_source_does_not_tell_offer_from_deal(
    client: Any, users: Any, snapshot: str
) -> None:
    users.login(client, ["analyst"])
    key = _sugar(client)["uzex_weekly_quotes"]["product_keys"][0]["product_key"]
    body = client.get(
        f"{BASE}/series",
        params={"dataset_id": "uzex_weekly_quotes", "product_key": key, "price_type": "exchange_quote"},
    ).json()
    assert observations.EXCHANGE_QUOTE_TEXT in body["quality"]["limitations"]
    row = body["tables"][0]["rows"][0]
    assert (row[0], row[1]) == ("2026-11-16", "11111000")  # the week's Monday; the price as published


def test_range_series_on_trading_days_with_gaps(client: Any, users: Any, snapshot: str) -> None:
    users.login(client, ["analyst"])
    key = _sugar(client)["uzex_monitoring"]["product_keys"][0]["product_key"]
    body = client.get(
        f"{BASE}/series",
        params={"dataset_id": "uzex_monitoring", "product_key": key, "price_type": "range",
                "date_from": "2026-10-02", "date_to": "2026-10-09"},
    ).json()  # fmt: skip
    table = body["tables"][0]
    assert [c["name"] for c in table["columns"]] == [
        "period",
        "value_min",
        "value_max",
        "observations",
        "entities",
    ]
    periods = [r[0] for r in table["rows"]]
    assert "2026-10-03" not in periods and "2026-10-04" not in periods  # weekend, not a trading day
    gap = next(r for r in table["rows"] if r[0] == "2026-10-07")
    assert gap[1:] == [None, None, 0, 0]  # a trading day without observations is a gap, not unchanged
    assert any("dushanba–juma" in text for text in body["quality"]["limitations"])
    assert (
        observations.EXCHANGE_QUOTE_TEXT not in body["quality"]["limitations"]
    )  # a range is not a quotation
    assert table["columns"][1]["unit"] == "so‘m/t" and table["columns"][1]["currency"] == "UZS"
    facts = {f["name"]: f["value"] for f in body["facts"]}
    assert facts["product"] == products.BY_ID["sugar"].uz  # the Uzbek name, never the raw id
    assert body["source_refs"][0]["source_files"]


def test_frequency_never_finer_than_the_source(client: Any, users: Any, snapshot: str) -> None:
    users.login(client, ["analyst"])
    key = _sugar(client)["siat_3780"]["product_keys"][0]["product_key"]
    r = client.get(
        f"{BASE}/series",
        params={
            "dataset_id": "siat_3780",
            "product_key": key,
            "price_type": "average_market",
            "freq": "week",
        },
    )
    assert r.status_code == 422 and r.json()["code"] == "freq_finer_than_source"
    r = client.get(
        f"{BASE}/series", params={"dataset_id": "siat_3780", "product_key": key, "price_type": "executed"}
    )
    assert r.status_code == 422 and r.json()["code"] == "unknown_price_type"
    r = client.get(
        f"{BASE}/series", params={"dataset_id": "nope", "product_key": key, "price_type": "executed"}
    )
    assert r.status_code == 422 and r.json()["code"] == "unknown_dataset"


def test_monthly_aggregation_counts_entities(client: Any, users: Any, snapshot: str) -> None:
    users.login(client, ["analyst"])
    key = _sugar(client)["uzex_monitoring"]["product_keys"][0]["product_key"]
    body = client.get(
        f"{BASE}/series",
        params={
            "dataset_id": "uzex_monitoring",
            "product_key": key,
            "price_type": "range_min",
            "freq": "month",
        },
    ).json()
    rows = body["tables"][0]["rows"]
    assert [r[0] for r in rows] == ["2026-09-01", "2026-10-01"]
    assert max(r[3] for r in rows) == 2 and sum(r[2] for r in rows) == 29  # (19 + 10) minima


def test_factors_default_to_the_official_source(client: Any, users: Any, snapshot: str) -> None:
    users.login(client, ["analyst"])
    usd = client.get(f"{BASE}/factors", params={"factor_id": "usd_uzs"}).json()
    assert any("tugaydi" in text for text in usd["quality"]["limitations"])  # 3 July 2024 days, built later
    assert usd["context"]["dataset_id"] == "cbu_rates" and usd["context"]["provenance"] == "observed_public"
    assert usd["tables"][0]["rows"][0][:2] == ["2024-07-08", 12603.72]
    rate = client.get(
        f"{BASE}/factors",
        params={"factor_id": "cbu_base_rate", "date_from": "2025-03-23", "date_to": "2025-03-24"},
    ).json()
    assert [r[1] for r in rate["tables"][0]["rows"]] == [13.5, 14.0]
    missing = client.get(f"{BASE}/factors", params={"factor_id": "cpi_food"})
    assert missing.status_code == 422 and missing.json()["code"] == "no_observed_factor_source"


def test_window_span_is_refused_before_periods_are_generated(client: Any, users: Any, snapshot: str) -> None:
    users.login(client, ["analyst"])
    key = _sugar(client)["uzex_monitoring"]["product_keys"][0]["product_key"]
    r = client.get(
        f"{BASE}/series",
        params={"dataset_id": "uzex_monitoring", "product_key": key, "price_type": "range", "freq": "week",
                "date_from": "0001-01-01", "date_to": "9999-12-31"},
    )  # fmt: skip
    assert r.status_code == 422 and r.json()["code"] == "window_too_long"


def test_a_snapshot_built_before_label_bases_keeps_its_label() -> None:
    """norm.product_keys without source_label and label_basis (built before them): label as stored, no basis."""
    key = observations._product_key("sugar~0", ("Shakar · Shakar", "Shakar", None, None))
    assert (key.label, key.source_label, key.label_basis) == ("Shakar · Shakar", "Shakar", None)


def test_contract_2_4_tables_in_a_built_snapshot(snapshot: str) -> None:
    ctx = context_for(None)
    try:
        con = ctx.duck()
        assert con.execute("SELECT contract_version FROM meta.snapshot").fetchone() == (CONTRACT_VERSION,)
        publication = {
            r[0]: r[1:]
            for r in con.execute(
                "SELECT dataset_id, publication_lag_days, lag_kind FROM meta.dataset_publication"
            ).fetchall()
        }
        assert set(publication) == {
            r[0] for r in con.execute("SELECT dataset_id FROM meta.datasets").fetchall()
        }
        assert publication["narxstat_weekly"] == (2, "lower_bound")
        assert publication["siat_3780"] == (46, "observed")
        assert publication["uzex_monitoring"] == (0, "lower_bound")
        # the sources' files; other modules' hook datasets (retail exports, fiscal receipts) keep their own records
        no_receipt = con.execute(
            "SELECT f.name FROM meta.source_files f ANTI JOIN meta.source_file_receipts r USING (file_id) "
            "WHERE f.dataset_id <> 'cbu_base_rate'"  # the base rate comes from reg.reference_rates, not a file row
            " AND f.dataset_id NOT IN (SELECT unnest(?))",
            [list(HOOK_DATASETS)],
        ).fetchall()
        assert no_receipt == []
        stated = con.execute(
            "SELECT count(*), count(DISTINCT e.soato), any_value(e.source_column) FROM obs.price_observations o "
            "JOIN obs.observation_evidence e USING (dataset_id, observation_id) WHERE o.dataset_id = 'narxstat_weekly'"
        ).fetchone()
        total = con.execute(
            "SELECT count(*) FROM obs.price_observations WHERE dataset_id = 'narxstat_weekly'"
        ).fetchone()
        assert stated is not None and total is not None
        assert stated[0] == total[0] > 0 and stated[2] == "narx_som"
        # as of: the narx.stat.uz week of 16.11 counts from the next Monday, and says it is a reconstruction
        week = con.execute(
            f"SELECT DISTINCT {asof.available_from_sql()}, {asof.retrospective_sql()} FROM obs.price_observations o "
            f"{asof.publication_join()} WHERE o.dataset_id = 'narxstat_weekly' AND o.obs_date = DATE '2026-11-16'"
        ).fetchall()
        assert week == [(date(2026, 11, 23), True)]
        coverage = dict(con.execute("SELECT product_id, status FROM obs.exchange_coverage").fetchall())
        # exchange prices from the synthetic monitoring and weekly page; no listing is stored, so nothing is absent
        assert coverage == {"sugar": "observed", "cement": "observed"}
    finally:
        ctx.close()


def test_registry_entries_carry_periods_and_the_exchange_check(
    client: Any, users: Any, snapshot: str
) -> None:
    users.login(client, ["analyst"])
    listed = client.get("/api/v1/regulatory/products", params={"registry_id": "exchange_listed"}).json()
    sugar = [e for e in listed if "sugar" in e["product_ids"]]
    assert sugar, "a Registry A entry is mapped to sugar"
    check = sugar[0]["exchange_check"]
    assert check["status"] == "observed" and check["contracts_listed"] is None  # no listing stored: unknown
    assert "uzex_monitoring" in check["note_uz"] and "uzex_weekly_quotes" in check["note_uz"]
    others = [e for e in listed if e["product_ids"] and not {"sugar", "cement"} & set(e["product_ids"])]
    assert others and all(e["exchange_check"] is None for e in others)  # not checked, never "absent"
    goods = client.get("/api/v1/regulatory/products", params={"registry_id": "essential_goods"}).json()
    assert all(e["exchange_check"] is None for e in goods)  # exchange_listed entries only
    shakar = next(e for e in goods if "sugar" in e["product_ids"])
    periods = {c["dataset_id"]: (c["period_start"], c["period_end"]) for c in shakar["coverage"]}
    assert periods["narxstat_weekly"] == ("2026-11-16", "2026-11-23")


def test_data_freshness_and_exchange_coverage(
    client: Any, users: Any, snapshot: str, monkeypatch: Any
) -> None:
    import xray.modules.sources.service as sources_service

    monkeypatch.setattr(sources_service, "tashkent_today", lambda: date(2026, 12, 2))
    users.login(client, ["analyst"])
    out = client.get("/api/v1/sources/data-freshness").json()
    assert (out["snapshot_id"], out["contract_version"], out["as_of"]) == (
        snapshot,
        CONTRACT_VERSION,
        "2026-12-02",
    )
    ds = {d["dataset_id"]: d for d in out["datasets"]}
    nx = ds["narxstat_weekly"]  # newest file 25.11 = the week of Monday 23.11; lag at least 2 days
    assert (nx["freq"], nx["newest_obs_date"], nx["lag_kind"], nx["publication_lag_days"]) == (
        "week", "2026-11-23", "lower_bound", 2,
    )  # fmt: skip
    assert (nx["available_from"], nx["retrospective_basis"], nx["age_days"]) == ("2026-11-30", True, 9)
    assert (nx["next_period_available_from"], nx["overdue"]) == ("2026-12-07", False)
    assert nx["newest_receipt_at"] is not None and nx["publication_basis"]
    wq = ds["uzex_weekly_quotes"]  # the week of 16.11; the next week was due from 30.11 and is not stored
    assert (wq["newest_obs_date"], wq["next_period_available_from"], wq["overdue"]) == (
        "2026-11-16", "2026-11-30", True,
    )  # fmt: skip
    daily = ds["uzex_monitoring"]
    assert daily["freq"] == "day" and daily["next_period_available_from"] is None and daily["overdue"] is None
    classes = {c["data_class"]: c for c in out["classes"]}
    assert set(classes) == {d["data_class"] for d in out["datasets"]}  # one entry per class, never pooled
    for data_class, c in classes.items():
        members = [d for d in out["datasets"] if d["data_class"] == data_class]
        assert (c["datasets"], c["rows"]) == (len(members), sum(d["rows"] for d in members))
        assert c["overdue"] == sum(1 for d in members if d["overdue"])
    # decision 53: the builder's demo datasets are flagged, so screens can leave them out without naming ids
    assert {k for k, d in ds.items() if d["demo"]} == {"demo_retail"}
    assert ds["demo_retail"]["data_class"] == "synthetic_evaluation"

    cov = client.get("/api/v1/sources/exchange-coverage").json()
    assert (cov["snapshot_id"], cov["data_class"], cov["supported"]) == (snapshot, "observed_public", True)
    assert {i["product_id"]: i["status"] for i in cov["items"]} == {"sugar": "observed", "cement": "observed"}
    sugar = next(i for i in cov["items"] if i["product_id"] == "sugar")
    assert sugar["product_label"] and sugar["contracts_listed"] is None  # no listing stored: unknown, not 0
    assert "wheat" in cov["not_checked"] and "sugar" not in cov["not_checked"]  # not checked is not absent


def series_all(client: Any, params: dict[str, str]) -> list[list[Any]]:
    body = client.get(f"{BASE}/series", params={**params, "price_type": "average_market"}).json()
    return body["tables"][0]["rows"]


def test_regions_one_week_across_regions_and_districts(client: Any, users: Any, snapshot: str) -> None:
    """GET /observations/regions over the narx.stat.uz excerpts: sugar in the weeks of 16.11 and 23.11, Toshkent shahri
    (viloyat row) and Yashnobod (tuman row)."""
    users.login(client, ["analyst"])
    ds = _sugar(client)["narxstat_weekly"]
    [key] = [k["product_key"] for k in ds["product_keys"]]
    params = {"dataset_id": "narxstat_weekly", "product_key": key}
    out = client.get(f"{BASE}/regions", params={**params, "price_type": "average_market"}).json()
    assert (out["context"]["provenance"], out["params"]["level"]) == ("aggregated_observations", "region")
    assert (out["params"]["period"], out["params"]["previous_period"]) == ("2026-11-23", "2026-11-16")
    table = out["tables"][0]
    assert [c["name"] for c in table["columns"]][:3] == ["region_id", "region", "value"]
    rows = {r[0]: r for r in table["rows"]}
    assert len(rows) == 14  # every region, empty where the source gives no value
    tsh = rows[
        "toshkent_shahri"
    ]  # shown in the source's own unit, so‘m/kg (stored per t; observations/units.py)
    assert (tsh[2], tsh[3], tsh[4], tsh[5]) == ("12419.2640693", "12335.9307359", "83.3333334", "0.68")
    assert next(c for c in table["columns"] if c["name"] == "value")["unit"] == "so‘m/kg"
    assert rows["andijon"][2] is None and rows["andijon"][6] == 0
    facts = {f["name"]: f["value"] for f in out["facts"]}
    assert (facts["units_with_data"], facts["available_from"]) == (1, "2026-11-30")
    # one fixed domain over every period of the series at this level (maps and replays)
    assert (facts["series_value_min"], facts["series_value_max"], facts["series_change_pct_abs_max"]) == (
        "12335.9307359", "12419.2640693", "0.68",
    )  # fmt: skip
    assert any("13 ta hududda" in s for s in out["quality"]["limitations"])
    # the same number as the region's series for that week
    series = client.get(
        f"{BASE}/series", params={**params, "price_type": "average_market", "date_from": "2026-11-23"}
    ).json()
    assert series["tables"][0]["rows"][-1][1] == tsh[2]
    # the source's own text, unit and published Wednesday beside the snapshot value (one observation, one cell)
    named = dict(zip([c["name"] for c in table["columns"]], tsh, strict=True))
    assert named["published_unit"] == "so‘m/kg" and named["source_day"] == "2026-11-25"
    assert named["published_value"] == "12419.264069264069"  # verbatim; the shown value is it, rounded
    assert named["previous_source_day"] == "2026-11-18" and named["observation_id"].startswith("1726:")
    assert Decimal(named["published_change"]) == Decimal(named["published_value"]) - Decimal(
        named["previous_published_value"]
    )
    empty = dict(zip([c["name"] for c in table["columns"]], rows["andijon"], strict=True))
    assert empty["published_value"] is None and empty["observation_id"] is None  # no value, nothing guessed
    periods = next(t for t in out["tables"] if t["name"] == "periods")
    assert [r[0] for r in periods["rows"]] == [r[0] for r in series_all(client, params) if r[3] > 0]
    assert periods["rows"][-1] == ["2026-11-23", "2026-11-25", 1]
    # district level: one row per district entity, with its region
    out = client.get(
        f"{BASE}/regions", params={**params, "price_type": "district_average", "period": "2026-11-25"}
    ).json()
    assert (out["params"]["level"], out["params"]["period"]) == ("district", "2026-11-23")
    [yashnobod] = [r for r in out["tables"][0]["rows"] if "Yashnobod" in r[1]]
    assert (yashnobod[2], yashnobod[4], yashnobod[5], yashnobod[7]) == (
        "toshkent_shahri", "12916.6666667", "13000", "-0.64",
    )  # fmt: skip
    district = dict(zip([c["name"] for c in out["tables"][0]["columns"]], yashnobod, strict=True))
    assert (district["published_unit"], district["source_day"], district["previous_source_day"]) == (
        "so‘m/kg", "2026-11-25", "2026-11-18",
    )  # fmt: skip
    assert Decimal(district["published_change"]) == Decimal(district["published_value"]) - Decimal(
        district["previous_published_value"]
    )
    # exchange quotes are one national market: not mapped by region
    quote = _sugar(client)["uzex_weekly_quotes"]
    r = client.get(
        f"{BASE}/regions",
        params={"dataset_id": "uzex_weekly_quotes", "product_key": quote["product_keys"][0]["product_key"],
                "price_type": "exchange_quote"},
    )  # fmt: skip
    assert r.status_code == 422 and r.json()["code"] == "not_regional"
