"""Directive 11 views of the benchmark deviation: one row per product (market watch, heatmap), the monthly series
(price chart overlay) and the data-quality flags (decision 69 feed)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from xray.contracts.intl import (
    DEVIATION_DEFINITION_UZ,
    VERDICT_TERMS,
    IntlBenchmarkRequest,
    IntlOverviewOut,
    IntlOverviewRequest,
    IntlSeriesRequest,
)
from xray.core.errors import NotFound, UnprocessableData
from xray.modules.intl import service
from xray.modules.intl.testing import SNAPSHOT_ID
from xray.warehouse.access import AnalyticsContextImpl


def overview(ctx: AnalyticsContextImpl, **kw: object):  # type: ignore[no-untyped-def]
    return service.overview(ctx.duck(), SNAPSHOT_ID, IntlOverviewRequest(**kw))  # type: ignore[arg-type]


def series(ctx: AnalyticsContextImpl, product_id: str, **kw: object):  # type: ignore[no-untyped-def]
    return service.series(ctx.duck(), SNAPSHOT_ID, IntlSeriesRequest(product_id=product_id, **kw))  # type: ignore[arg-type]


def test_overview_keeps_observed_and_demo_rows_apart(intl_world: AnalyticsContextImpl) -> None:
    out = overview(intl_world, country="KZ")
    assert out.definition_uz == DEVIATION_DEFINITION_UZ and out.unit == "%"
    assert [r.product_id for r in out.observed] == ["onions", "sugar"]
    assert {r.product_id for r in out.demo} == {"rice", "salt"}  # rice waits for review, salt has no match
    assert all(not r.demo and r.data_class.value == "aggregated_observations" for r in out.observed)
    assert all(r.demo and r.data_class.value == "synthetic_evaluation" for r in out.demo)
    sugar = next(r for r in out.observed if r.product_id == "sugar")
    assert (sugar.geography_id, sugar.period, sugar.deviation_pct) == ("kz-astana", date(2026, 10, 1), 33.88)
    assert sugar.foreign_price_uzs == Decimal("10606.24") and sugar.domestic_price_uzs == Decimal("14200.00")
    assert sugar.dataset_ids == ["kz_stat_retail_monthly", "siat_3780"]
    assert {s.dataset_id for s in out.sources} == {
        "kz_stat_retail_monthly",
        "intl_demo",
    }  # the intl datasets used
    assert VERDICT_TERMS.search(out.model_dump_json()) is None


def test_overview_matches_the_full_comparison(intl_world: AnalyticsContextImpl) -> None:
    row = next(r for r in overview(intl_world, country="KZ").observed if r.product_id == "onions")
    full = service.benchmarks(
        intl_world.duck(), SNAPSHOT_ID, IntlBenchmarkRequest(product_id="onions", country=["KZ"])
    )
    same = next(c for c in full.comparisons if c.comparison_id == row.comparison_id)
    assert (same.difference_pct, same.foreign_price_uzs) == (row.deviation_pct, row.foreign_price_uzs)


def test_overview_city_and_month_choice(intl_world: AnalyticsContextImpl) -> None:
    almaty = overview(intl_world, country="KZ", geography_id="kz-almaty")
    assert {r.geography_id for r in almaty.observed} == {"kz-almaty"}
    assert almaty.demo == []  # the demo has no Almaty: never substituted by another city
    september = overview(intl_world, country="KZ", period=date(2026, 9, 20))
    assert september.requested_period == date(2026, 9, 1)
    assert {r.period for r in september.observed} == {date(2026, 9, 1)}
    demo_only = overview(intl_world, country="RU")
    assert (
        demo_only.observed == []
        and demo_only.demo
        and all(r.geography_id == "ru-moskva" for r in demo_only.demo)
    )


def test_overview_groups_are_enforced_by_the_contract(intl_world: AnalyticsContextImpl) -> None:
    out = overview(intl_world, country="KZ")
    with pytest.raises(ValidationError, match="separate groups"):
        IntlOverviewOut.model_validate(
            {**out.model_dump(), "observed": [*out.model_dump()["observed"], out.model_dump()["demo"][0]]}
        )


def test_series_is_recorded_months_only(intl_world: AnalyticsContextImpl) -> None:
    out = series(intl_world, "sugar", country="KZ")
    assert (out.geography_id, out.demo, out.freq, out.currency, out.comparison_unit) == (
        "kz-astana",
        False,
        "month",
        "KZT",
        "kg",
    )
    assert [(p.period, p.deviation_pct) for p in out.points] == [
        (date(2026, 9, 1), 0.14),
        (date(2026, 10, 1), 33.88),
    ]
    october = out.points[-1]
    assert (october.fx_uzs_per_unit, october.fx_rates, october.foreign_price_local) == (
        Decimal("24.160000"), 31, Decimal("439.00"),
    )  # fmt: skip
    assert [(o.period, "08.2026" in o.reason_uz) for o in out.omitted] == [(date(2026, 8, 1), True)]
    window = series(intl_world, "sugar", country="KZ", date_from=date(2026, 10, 5))
    assert [p.period for p in window.points] == [date(2026, 10, 1)] and window.omitted == []


def test_series_on_demo_is_wholly_demo(intl_world: AnalyticsContextImpl) -> None:
    out = series(intl_world, "sugar", country="RU")
    assert out.demo and out.data_class is not None and out.data_class.value == "synthetic_evaluation"
    assert len(out.points) == 12 and out.omitted == []
    assert [p.period for p in out.points] == sorted(p.period for p in out.points)
    assert {s.dataset_id for s in out.sources} == {"intl_demo"}
    assert out.limitations and "Namuna" in out.limitations[0]


def test_series_errors_and_empty_state(
    intl_world: AnalyticsContextImpl, no_intl_layer: AnalyticsContextImpl
) -> None:
    with pytest.raises(NotFound):
        series(intl_world, "no_such_product")
    with pytest.raises(UnprocessableData):
        series(intl_world, "sugar", date_from=date(2026, 10, 1), date_to=date(2026, 9, 1))
    empty = series(no_intl_layer, "sugar")
    assert empty.points == [] and "keyingi qurishda" in empty.limitations[0]
    assert overview(no_intl_layer).observed == []


def test_extreme_deviation_goes_to_the_quality_review(far_sugar: AnalyticsContextImpl) -> None:
    items = service.quality_items(far_sugar.duck(), SNAPSHOT_ID, "KZ")
    sugar = next(r for r in items if r.product_id == "sugar")
    assert sugar.deviation_pct is not None and sugar.deviation_pct > 60
    flag = next(f for f in sugar.quality_flags if f.code == "extreme_deviation")
    assert "tekshiruviga" in flag.message_uz and VERDICT_TERMS.search(flag.message_uz) is None
    assert all(not r.demo for r in items)  # generated rows are never sent for review
    point = series(far_sugar, "sugar", country="KZ").points[-1]
    assert [f.code for f in point.quality_flags] == ["extreme_deviation"]


def test_no_flags_for_ordinary_or_demo_rows(intl_world: AnalyticsContextImpl) -> None:
    assert service.quality_items(intl_world.duck(), SNAPSHOT_ID, "KZ") == []
    assert all(r.quality_flags == [] for r in overview(intl_world, country="RU").demo)
