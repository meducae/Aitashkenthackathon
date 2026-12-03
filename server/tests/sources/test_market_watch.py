"""GET /observations/market-watch (directive 11 §8-9, decision 66) over a snapshot built from the committed reference
files, the synthetic uzex.uz monitoring fixture, the synthetic weekly quotes page and the narx.stat.uz excerpts
(tests/sources/fixtures/README.md), plus the web's fixtures (web/src/features/sources/fixtures)."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select, update

from xray.contracts.observations import (
    RANGE_PAIR,
    MarketWatchBenchmark,
    MarketWatchCount,
    MarketWatchOut,
    MarketWatchRow,
)
from xray.core.objectstore import LocalObjectStore
from xray.core.schemas import Provenance
from xray.db.schema import ana
from xray.modules.observations import market_watch as mw
from xray.modules.regulatory import service as regulatory
from xray.modules.regulatory.cli import reference_dir
from xray.modules.regulatory.reference import read_reference
from xray.modules.sources import ingest, regions
from xray.settings import get_settings
from xray.warehouse.access import context_for, invalidate_cache
from xray.warehouse.build import build_snapshot, observed

BASE = "/api/v1/observations"
PRICE_CSV = (get_settings().reference_dir / "examples" / "price-observations-v1.csv").read_bytes()
WEB_FIXTURES = Path(__file__).parents[3] / "web" / "src" / "features" / "sources" / "fixtures"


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
        row, created = ingest.register_file(
            conn, store, "price_observation_csv", data=PRICE_CSV, original_name="price-observations-v1.csv",
            origin="upload", data_class="observed_authorized",
        )  # fmt: skip
        if created or row.status == "received":
            ingest.ingest_file(conn, store, row.id)
        previous = conn.execute(select(ana.snapshots.c.id).where(ana.snapshots.c.is_current)).scalar()
    result = build_snapshot(engine, promote=True, settings=settings)
    yield result.snapshot_id
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        if previous:
            conn.execute(update(ana.snapshots).where(ana.snapshots.c.id == previous).values(is_current=True))
    invalidate_cache()


def _rows(body: dict[str, Any]) -> list[dict[str, Any]]:
    return [r for g in body["groups"] for r in g["rows"]]


def _invariants(out: MarketWatchOut) -> None:
    """The contract's truth rules, on any response."""
    seen: set[str] = set()
    for group in out.groups:
        pcts = [
            c.pct_change
            for r in group.rows
            for c in r.changes
            if c.interval == "previous" and c.comparable and c.pct_change is not None
        ]
        assert (group.scale.min, group.scale.max) == ((min(pcts), max(pcts)) if pcts else (None, None))
        for row in group.rows:
            assert row.group == group.group and row.row_id not in seen
            seen.add(row.row_id)
            assert (row.unit is None) == (row.price_unit_label is None)  # a lot price never gets a unit label
            if row.price_type == RANGE_PAIR:
                assert (
                    row.latest.value is None
                    and row.latest.value_min is not None
                    and row.bound in ("min", "max")
                )
                assert row.latest.value_min <= row.latest.value_max  # type: ignore[operator]
            else:
                assert row.latest.value is not None and row.bound == "value"
            assert [c.interval for c in row.changes] == list(mw.INTERVALS[row.freq])
            for c in row.changes:
                if c.comparable:
                    assert c.from_period is not None and c.from_period < c.to_period == row.latest.period
                    assert c.from_value is not None and c.to_value is not None and c.entities >= 1
                    assert c.abs_change == c.to_value - c.from_value
                    assert c.missing_periods is not None and c.missing_periods >= 0
                else:
                    assert c.reason and c.pct_change is None and c.missing_periods is None
            periods = [p.period for p in row.sparkline]
            assert periods == sorted(periods) and periods[-1] == row.latest.period  # recorded periods only
            assert row.coverage.periods_with_data == len(periods) <= row.coverage.periods_in_window
            assert row.latest.ref == mw._ref(row.latest.observation_ids)
    assert {c.dataset_id for c in out.contexts} == {r.dataset_id for g in out.groups for r in g.rows}


def test_requires_market_read(client: Any, users: Any, snapshot: str) -> None:
    client.cookies.clear()
    assert client.get(f"{BASE}/market-watch").status_code == 401


def test_a_row_agrees_with_its_series(client: Any, users: Any, snapshot: str) -> None:
    users.login(client, ["analyst"])
    body = client.get(f"{BASE}/market-watch", params={"product_id": "sugar"}).json()
    out = MarketWatchOut.model_validate(body)
    _invariants(out)
    assert [g.group for g in out.groups] == ["observed"]
    row = next(r for r in _rows(body) if r["dataset_id"] == "uzex_monitoring")
    assert row["price_type"] == RANGE_PAIR and row["bound"] == "min" and row["price_unit_label"] == "so‘m/t"
    series = client.get(
        f"{BASE}/series",
        params={"dataset_id": "uzex_monitoring", "product_key": row["product_key"], "price_type": "range"},
    ).json()["tables"][0]["rows"]
    recorded = [r for r in series if r[3] > 0]
    assert row["latest"]["period"] == recorded[-1][0]
    assert (row["latest"]["value_min"], row["latest"]["value_max"]) == (recorded[-1][1], recorded[-1][2])
    assert [p["period"] for p in row["sparkline"]] == [r[0] for r in recorded][-30:]
    previous = next(c for c in row["changes"] if c["interval"] == "previous")
    assert previous["comparable"] and previous["from_period"] == recorded[-2][0]
    assert previous["basis"] == "trading_day"  # the monitoring calendar
    assert row["source"]["source_id"] == "uzex_monitoring" and row["source"]["url"]
    assert row["product_label"] and row["category"]
    # the upper bound on request
    upper = client.get(f"{BASE}/market-watch", params={"product_id": "sugar", "range_bound": "max"}).json()
    assert next(r for r in _rows(upper) if r["row_id"] == row["row_id"])["bound"] == "max"


def test_geography_keys(client: Any, users: Any, snapshot: str) -> None:
    users.login(client, ["analyst"])
    national = _rows(client.get(f"{BASE}/market-watch", params={"dataset_id": "narxstat_weekly"}).json())
    sugar = next(r for r in national if r["product_id"] == "sugar" and r["geography"] == "region")
    assert sugar["region"] is None and sugar["dispersion"]["level"] == "region"
    assert all(r["geography"] != "district" for r in national)  # district rows only with a district
    # SOATO 1726 (Toshkent shahri): the region's own value, compared week on week
    body = client.get(
        f"{BASE}/market-watch", params={"dataset_id": "narxstat_weekly", "region": "1726"}
    ).json()
    own = next(r for r in _rows(body) if r["product_id"] == "sugar")
    assert own["region"] == "toshkent_shahri" and own["latest"]["entities"] == 1 and own["dispersion"] is None
    assert next(c for c in own["changes"] if c["interval"] == "previous")["basis"] == "week"
    district = _rows(
        client.get(
            f"{BASE}/market-watch", params={"dataset_id": "narxstat_weekly", "district": "1726290"}
        ).json()
    )
    assert district and all(r["district"] == "1726290" and r["geography"] == "district" for r in district)
    unknown = client.get(f"{BASE}/market-watch", params={"region": "9999"}).json()
    assert unknown["notes"] and all(r["geography"] == "national" for r in _rows(unknown))


def test_scope_and_gaps(client: Any, users: Any, snapshot: str) -> None:
    users.login(client, ["analyst"])
    body = client.get(f"{BASE}/market-watch", params={"registry": "essential_goods"}).json()
    out = MarketWatchOut.model_validate(body)
    _invariants(out)
    rows = _rows(body)
    assert rows and all(r["registry_entry_ids"] for r in rows)
    have = {r["product_id"] for r in rows}
    assert all(g["product_id"] not in have and g["reason"] for g in body["unavailable"])
    assert {c["dataset_id"] for c in body["contexts"]} == {r["dataset_id"] for r in rows}
    assert body["method"]["method_id"] == "observations.market_watch"
    # the curated default, never an upload; an upload appears only when selected
    everything = client.get(f"{BASE}/market-watch").json()
    assert everything["default_dataset_id"] == "uzex_monitoring"
    assert {r["dataset_id"] for r in _rows(everything) if r["primary"]} == {
        "uzex_monitoring",
        "narxstat_weekly",
    }
    assert not any(r["dataset_id"].startswith("csv_") for r in _rows(everything))
    assert any("yuklangan fayl" in n for n in everything["notes"])
    retail = client.get(f"{BASE}/market-watch", params={"market": "retail"}).json()
    assert retail["default_dataset_id"] == "narxstat_weekly"
    # this module's own upload (other modules' uploads may share the database and are not in this snapshot)
    upload = observed.upload_dataset_id(hashlib.sha256(PRICE_CSV).hexdigest())
    chosen = client.get(f"{BASE}/market-watch", params={"dataset_id": upload}).json()
    assert _rows(chosen) and {r["dataset_id"] for r in _rows(chosen)} == {upload}
    assert chosen["default_dataset_id"] == upload and not any(r["primary"] for r in _rows(chosen))
    # synthetic origin: no observed row, and the organizer's sample is not in this test build; the generated demo
    # datasets (decision 53) are their own group
    synthetic = _rows(client.get(f"{BASE}/market-watch", params={"origin": "synthetic"}).json())
    assert [r for r in synthetic if r["group"] != "demo"] == []
    assert all(r["data_class"] == "synthetic_evaluation" for r in synthetic)


def test_providers_fill_only_their_fields_and_never_break_the_view(snapshot: str, monkeypatch: Any) -> None:
    def episodes(con: Any, req: Any, rows: list[MarketWatchRow]) -> mw.ProviderResult:
        cell = MarketWatchCount(count=2, event_keys=["episode:e1", "episode:e2"])
        return mw.ProviderResult(cells={rows[0].row_id: {"episodes": cell, "signals": cell}})

    def benchmarks(con: Any, req: Any, rows: list[MarketWatchRow]) -> mw.ProviderResult:
        def cell(data_class: str) -> MarketWatchBenchmark:
            return MarketWatchBenchmark(
                benchmark_id="kz",
                label="KZ",
                deviation_pct=1.0,
                period=None,
                data_class=Provenance(data_class),
            )

        # a synthetic benchmark never lands on an observed row
        return mw.ProviderResult(
            cells={rows[0].row_id: {"benchmark": cell("synthetic_evaluation")},
                   rows[1].row_id: {"benchmark": cell("observed_public")}}
        )  # fmt: skip

    def broken(con: Any, req: Any, rows: list[MarketWatchRow]) -> mw.ProviderResult:
        raise RuntimeError("provider down")

    monkeypatch.setattr(mw, "_test_episodes", episodes, raising=False)
    monkeypatch.setattr(mw, "_test_broken", broken, raising=False)
    monkeypatch.setattr(mw, "_test_benchmarks", benchmarks, raising=False)
    monkeypatch.setattr(
        mw,
        "PROVIDERS",
        (
            mw.Provider(
                "surveillance.episodes", "surveillance", f"{mw.__name__}:_test_episodes", ("episodes",)
            ),
            mw.Provider("intl.benchmark", "intl", f"{mw.__name__}:_test_broken", ("benchmark",)),
            mw.Provider("intl.kz", "intl", f"{mw.__name__}:_test_benchmarks", ("benchmark",)),
            mw.Provider("fiscal.retail", "fiscal", "xray.modules.no_such_module:rows", adds_rows=True),
        ),
    )
    ctx = context_for(None, snapshot)
    out = mw.market_watch(ctx.duck(), snapshot, mw.MarketWatchRequest(product_id="sugar"))
    status = {p.provider_id: (p.status, p.cells_filled) for p in out.providers}
    assert status == {
        "surveillance.episodes": ("ok", 1),
        "intl.benchmark": ("failed", 0),
        "intl.kz": ("ok", 1),
        "fiscal.retail": ("unavailable", 0),
    }
    first = out.groups[0].rows[0]
    assert first.episodes is not None and first.episodes.count == 2
    assert first.signals is None  # not a field this provider may fill
    assert first.benchmark is None  # another class
    assert out.groups[0].rows[1].benchmark is not None


@pytest.mark.parametrize("name", ["market-watch.retail.json", "market-watch.urea.json"])
def test_web_fixtures_follow_the_contract(name: str) -> None:
    out = MarketWatchOut.model_validate_json((WEB_FIXTURES / name).read_text(encoding="utf-8"))
    _invariants(out)
    rows = [r for g in out.groups for r in g.rows]
    assert rows and all(r.group == "observed" and not r.demo for r in rows)
    if name.endswith("urea.json"):
        bands = [r for r in rows if r.unit == "t"]
        assert bands and all(r.price_type == RANGE_PAIR for r in bands)
        lots = [r for r in rows if r.unit is None]
        assert lots and all(any(f.startswith(mw.LOT_NOTE) for f in r.quality.flags) for r in lots)
        assert all(Decimal(r.latest.value_min) > 1_000_000 for r in bands)  # type: ignore[arg-type]


def test_every_row_names_its_own_place(client: Any, users: Any, snapshot: str) -> None:
    """2026-12-03 audit: SIAT's Toshkent-city row read «Respublika» in the overview and «toshkent_shahri» in the Toshkent
    view. Each row names the place its prices describe: a city price is never shown as the national one."""
    users.login(client, ["analyst"])
    rows = _rows(client.get(f"{BASE}/market-watch", params={"origin": "observed"}).json())
    places = {(r["dataset_id"], r["place"]) for r in rows}
    assert {p for d, p in places if d == "siat_3780"} == {"Toshkent shahri"}
    # a series of several regions is «Barcha hududlar»; a series of one region (as in this fixture) is that region
    allowed = {r.uz for r in regions.REGIONS} | {"Barcha hududlar"}
    assert {p for d, p in places if d == "narxstat_weekly"} <= allowed
    assert {p for d, p in places if d == "uzex_monitoring"} == {"Respublika"}
    tashkent = _rows(
        client.get(f"{BASE}/market-watch", params={"origin": "observed", "region": "1726"}).json()
    )
    assert {r["place"] for r in tashkent if r["dataset_id"] in ("siat_3780", "narxstat_weekly")} == {
        "Toshkent shahri"
    }
    assert not any(r["place"] and "_" in r["place"] for r in tashkent)  # never a raw id


def test_each_row_reads_in_its_own_unit(client: Any, users: Any, snapshot: str) -> None:
    """Directive 14 §4: one series shows one unit everywhere, the published one. SIAT publishes sugar per kg and eggs
    per 10 pieces (siat-3780-2026-11-16.csv: «Shakar» 2026-M10 = 12211.0); the snapshot stores them per t and per
    piece. Retail keys read in the published unit, exchange keys keep theirs, in the same response."""
    users.login(client, ["analyst"])
    rows = _rows(client.get(f"{BASE}/market-watch", params={"origin": "observed"}).json())
    siat = {r["product_id"]: r for r in rows if r["dataset_id"] == "siat_3780"}
    sugar, eggs = siat["sugar"], siat["eggs"]
    assert (sugar["unit"], sugar["price_unit_label"]) == ("kg", "so‘m/kg")
    assert sugar["latest"]["period"] == "2026-10-01" and Decimal(sugar["latest"]["value"]) == Decimal("12211")
    assert (eggs["unit"], eggs["price_unit_label"]) == ("10pcs", "so‘m/10 dona")
    exchange = [r for r in rows if r["dataset_id"] == "uzex_monitoring" and r["unit"] == "t"]
    assert exchange and all(
        r["price_unit_label"] == "so‘m/t" for r in exchange
    )  # exchange keys stay per tonne
    # the series behind /tovarlar and /grafik says the same
    key = sugar["product_key"]
    series = client.get(
        "/api/v1/observations/series",
        params={"dataset_id": "siat_3780", "product_key": key, "price_type": "average_market"},
    ).json()
    table = series["tables"][0]
    value = next(c for c in table["columns"] if c["name"] == "value")
    assert value["unit"] == "so‘m/kg"
    names = [c["name"] for c in table["columns"]]
    last = next(r for r in reversed(table["rows"]) if r[names.index("value")] is not None)
    assert last[0] == "2026-10-01" and Decimal(last[names.index("value")]) == Decimal("12211")
