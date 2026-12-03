"""The benchmark's entries in session data's registries: the market-watch provider (decision 66) and the record-decision
queue feed (decision 69), with the reviewers' decisions applied at the next read."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from xray.contracts.intl import VERDICT_TERMS, IntlBenchmarkRequest, IntlOverviewRequest, IntlSeriesRequest
from xray.contracts.observations import MarketWatchRequest
from xray.modules.intl import providers, service
from xray.modules.intl.quality import QUALITY_RULES
from xray.modules.intl.testing import SNAPSHOT_ID, build_world
from xray.modules.observations import market_watch as mw
from xray.warehouse.access import AnalyticsContextImpl, fixture_context

ENTRY = mw.Provider(
    "intl.benchmark", "intl", "xray.modules.intl.providers:market_watch", fields=("benchmark",)
)
FAR_OCTOBER = {"sugar": {date(2026, 10, 1): Decimal("30000000")}}


def watch(ctx: AnalyticsContextImpl, monkeypatch: pytest.MonkeyPatch, **kw: object) -> mw.MarketWatchOut:
    monkeypatch.setattr(mw, "PROVIDERS", (ENTRY,))
    return mw.market_watch(ctx.duck(), SNAPSHOT_ID, MarketWatchRequest(**kw))  # type: ignore[arg-type]


def test_market_watch_rows_carry_the_benchmark_of_their_own_series(
    intl_world: AnalyticsContextImpl, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = watch(intl_world, monkeypatch, market="retail")
    assert [(p.provider_id, p.status) for p in out.providers] == [("intl.benchmark", "ok")]
    rows = {r.product_id: r for g in out.groups for r in g.rows}
    overview = service.overview(intl_world.duck(), SNAPSHOT_ID, IntlOverviewRequest(country="KZ"))
    for product_id in ("sugar", "onions"):
        cell = rows[product_id].benchmark
        same = next(r for r in overview.observed if r.product_id == product_id)
        assert cell is not None and rows[product_id].dataset_id in same.dataset_ids
        assert (cell.deviation_pct, cell.period, cell.data_class) == (
            same.deviation_pct,
            same.period,
            same.data_class,
        )
        assert cell.benchmark_id == "intl.benchmark_deviation:KZ:kz-astana" and "Astana" in cell.label
    assert rows["sugar"].benchmark is not None and rows["sugar"].benchmark.deviation_pct == 33.88
    assert rows["rice"].benchmark is None  # its match waits for review: no figure on the row
    assert VERDICT_TERMS.search(out.model_dump_json()) is None


def test_demo_and_other_rows_get_nothing(
    intl_world: AnalyticsContextImpl, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = watch(intl_world, monkeypatch, market="retail")
    rows = [r for g in out.groups for r in g.rows]
    as_demo = [r.model_copy(update={"group": "demo"}) for r in rows]
    assert providers.market_watch(intl_world.duck(), MarketWatchRequest(), as_demo).cells == {}
    other = [r.model_copy(update={"dataset_id": "narxstat_weekly"}) for r in rows]
    assert providers.market_watch(intl_world.duck(), MarketWatchRequest(), other).cells == {}


def test_without_the_layer_the_provider_is_empty(
    no_intl_layer: AnalyticsContextImpl, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = watch(no_intl_layer, monkeypatch, market="retail")
    assert [p.status for p in out.providers] == ["ok"]
    assert all(r.benchmark is None for g in out.groups for r in g.rows)
    assert providers.quality_findings(no_intl_layer.duck(), "kz_stat_retail_monthly") == []


def test_without_a_verified_foreign_price_the_provider_computes_nothing(
    demo_only: AnalyticsContextImpl, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The demo layer alone gives no cell (cells take non-demo comparisons only), so no benchmark is computed."""

    def fail(*_: object, **__: object) -> None:
        raise AssertionError("a benchmark was computed without a verified foreign price")

    monkeypatch.setattr(service, "benchmarks", fail)
    out = watch(demo_only, monkeypatch)
    assert [p.status for p in out.providers] == ["ok"]
    assert any(
        r.group == "observed" for g in out.groups for r in g.rows
    )  # the matched products are on screen
    assert all(r.benchmark is None for g in out.groups for r in g.rows)


def test_quality_feed(far_sugar: AnalyticsContextImpl, intl_world: AnalyticsContextImpl) -> None:
    found = providers.quality_findings(far_sugar.duck(), "kz_stat_retail_monthly")
    assert [rule for rule, _, _ in found] == ["intl.extreme_deviation"]
    item = next(
        r for r in service.quality_items(far_sugar.duck(), SNAPSHOT_ID, "KZ") if r.product_id == "sugar"
    )
    assert found[0][1] == item.comparison_id and "Shakar" in found[0][2] and "10.2026" in found[0][2]
    assert providers.quality_findings(far_sugar.duck(), "intl_demo") == []  # generated rows are never queued
    assert providers.quality_findings(intl_world.duck(), "kz_stat_retail_monthly") == []
    assert {r["rule_id"] for r in providers.quality_rules()} == {r.rule_id for r in QUALITY_RULES}
    assert all(r["classification"] == "B" and r["excludes"] is False for r in providers.quality_rules())


@pytest.fixture
def decided(tmp_path: Path) -> Iterator[object]:
    """A far-sugar world with one recorded decision on its finding, as data's build writes it back."""

    def make(decision: str) -> AnalyticsContextImpl:
        path = tmp_path / f"{decision}.duckdb"
        build_world(path, domestic=FAR_OCTOBER)
        con = duckdb.connect(str(path))
        try:
            (rule_id, record_id, detail), *_ = providers.quality_findings(con, "kz_stat_retail_monthly")
            con.execute(
                "INSERT INTO meta.quality_findings VALUES (?, 'kz_stat_retail_monthly', ?, ?, ?, now(), 'reviewed')",
                [rule_id, record_id, detail, decision],
            )
        finally:
            con.close()
        ctx = fixture_context(str(path), snapshot_id=SNAPSHOT_ID)
        opened.append(ctx)
        return ctx

    opened: list[AnalyticsContextImpl] = []
    yield make
    for ctx in opened:
        ctx.close()


def _october_sugar(ctx: AnalyticsContextImpl):  # type: ignore[no-untyped-def]
    out = service.benchmarks(
        ctx.duck(),
        SNAPSHOT_ID,
        IntlBenchmarkRequest(product_id="sugar", country=["KZ"], period=date(2026, 10, 1)),
    )
    return next(c for c in out.comparisons if c.foreign.geography_id == "kz-astana")


@pytest.mark.parametrize("decision", ["reject", "keep_quarantined"])
def test_a_rejected_comparison_has_no_deviation(decided, decision: str) -> None:  # type: ignore[no-untyped-def]
    ctx = decided(decision)
    c = _october_sugar(ctx)
    assert not c.eligible and c.difference_pct is None and c.difference_uzs is None
    assert c.reasons[0].startswith("Ma’lumot sifati ko‘rigi") and VERDICT_TERMS.search(c.reasons[0]) is None
    assert c.foreign_price_uzs is not None  # the inputs stay visible; only the deviation is withheld
    series = service.series(ctx.duck(), SNAPSHOT_ID, IntlSeriesRequest(product_id="sugar", country="KZ"))
    assert date(2026, 10, 1) not in {p.period for p in series.points}
    assert next(o for o in series.omitted if o.period == date(2026, 10, 1)).reason_uz == c.reasons[0]
    row = next(
        r
        for r in service.overview(ctx.duck(), SNAPSHOT_ID, IntlOverviewRequest(country="KZ")).observed
        if r.product_id == "sugar"
    )
    assert not row.eligible and row.deviation_pct is None
    # the finding is still sent, so the decision keeps applying at the next build
    assert [f[1] for f in providers.quality_findings(ctx.duck(), "kz_stat_retail_monthly")] == [
        c.comparison_id
    ]


@pytest.mark.parametrize(
    ("decision", "text"),
    [("accept", "haqiqiy deb qabul qilingan"), ("accept_with_limitations", "cheklov bilan qabul qilingan")],
)
def test_an_accepted_comparison_keeps_its_figure(decided, decision: str, text: str) -> None:  # type: ignore[no-untyped-def]
    c = _october_sugar(decided(decision))
    assert c.eligible and c.difference_pct is not None and c.difference_pct > 60
    assert any(text in limitation for limitation in c.limitations)
