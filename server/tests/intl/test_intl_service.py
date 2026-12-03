"""GET /intl/benchmarks over a snapshot: matching, the month's exchange rate, demo all-or-nothing, the empty state and
one comparison checked by hand."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from xray.contracts.intl import DEMO_DATASET, VERDICT_TERMS, IntlBenchmarkRequest
from xray.core.errors import NotFound
from xray.core.schemas import Provenance
from xray.modules.intl import demo, service
from xray.modules.intl.testing import SNAPSHOT_ID, FakeDemoContext, kzt_rate
from xray.warehouse.access import AnalyticsContextImpl


def run(ctx: AnalyticsContextImpl, product_id: str, **kw: object):  # type: ignore[no-untyped-def]
    return service.benchmarks(ctx.duck(), SNAPSHOT_ID, IntlBenchmarkRequest(product_id=product_id, **kw))  # type: ignore[arg-type]


def test_sugar_astana_october_checked_by_hand(intl_world: AnalyticsContextImpl) -> None:
    """Foreign side real (stat.gov.kz T-15-03-M, October 2026, «Сахар-песок», Астана: 439 tenge per kg, read in the
    published sheet). Domestic side and KZT rates are test fixtures (14 200 000 so‘m/t; 24.00 + 0.01 × day).
    By hand: mean rate = 24 + 0.01 × (1 + … + 31) / 31 = 24.16; 439 × 24.16 = 10 606.24 so‘m/kg;
    14 200 000 × 0.001 = 14 200 so‘m/kg; difference 3 593.76; 14 200 / 10 606.24 − 1 = 33.88 %."""
    out = run(intl_world, "sugar", period=date(2026, 10, 15), country=["KZ"])
    astana = next(c for c in out.comparisons if c.foreign.geography_id == "kz-astana")
    assert not astana.demo and astana.data_class == Provenance.aggregated_observations
    assert astana.foreign.published_price == Decimal(439) and astana.foreign.currency == "KZT"
    assert astana.foreign.dataset_id == "kz_stat_retail_monthly" and astana.foreign.source_line is not None
    mean = sum(kzt_rate(date(2026, 10, d)) for d in range(1, 32)) / 31
    assert mean == Decimal("24.16")
    assert astana.foreign_price_uzs == Decimal("10606.24")
    assert astana.domestic.price_per_unit == Decimal("14200.00")
    assert astana.difference_uzs == Decimal("3593.76") and astana.difference_pct == 33.88
    assert astana.match is not None and astana.match.status == "approved"
    assert out.requested_period == date(2026, 10, 1)
    assert {s.dataset_id for s in out.sources} == {"kz_stat_retail_monthly"}
    assert "stat.gov.kz" in out.sources[0].attribution_uz


def test_currency_is_the_observation_months_rate_never_another_months(
    intl_world: AnalyticsContextImpl,
) -> None:
    sept = run(intl_world, "sugar", period=date(2026, 9, 1), country=["KZ"])
    astana = next(c for c in sept.comparisons if c.foreign.geography_id == "kz-astana")
    conversion = next(s for s in astana.steps if s.kind == "currency_conversion")
    assert conversion.factor == Decimal("30.000000")  # September's fixture rate, not October's
    assert astana.foreign_price_uzs == Decimal("14130.00")  # 471 × 30
    # August: the foreign and domestic prices exist, the rate does not: no difference, and the reason says so.
    aug = run(intl_world, "sugar", period=date(2026, 8, 1), country=["KZ"])
    assert aug.comparisons and all(not c.eligible and c.difference_uzs is None for c in aug.comparisons)
    assert all("08.2026" in c.reasons[0] for c in aug.comparisons)
    assert not any(c.demo for c in aug.comparisons)  # a verified country never falls back to demo


def test_only_approved_matches_are_compared(intl_world: AnalyticsContextImpl) -> None:
    rice = run(intl_world, "rice", country=["KZ"])
    assert [(m.status, m.foreign_item) for m in rice.pending_review] == [
        ("needs_review", "Рис шлифованный, полированный")
    ]
    assert all(c.demo for c in rice.comparisons)  # real KZ rice prices exist but wait for review: never used
    milk = run(intl_world, "milk_fresh", country=["KZ"])
    assert [m.status for m in milk.pending_review] == ["rejected"]
    assert all(c.demo for c in milk.comparisons) or milk.comparisons == []


def test_never_matched_by_name_similarity(near_name: AnalyticsContextImpl) -> None:
    """A match naming «Сахар песок» does not pick up the published «Сахар-песок»."""
    out = run(near_name, "sugar", country=["KZ"])
    assert out.comparisons and all(c.demo for c in out.comparisons)
    assert out.pending_review == []


def test_demo_comparisons_are_wholly_demo(intl_world: AnalyticsContextImpl) -> None:
    out = run(intl_world, "sugar")
    real = [c for c in out.comparisons if not c.demo]
    demo_rows = [c for c in out.comparisons if c.demo]
    assert {c.country for c in real} == {"KZ"} and {c.country for c in demo_rows} == {"KG", "RU", "TJ"}
    for c in demo_rows:
        assert c.domestic.demo and c.foreign.demo
        assert c.domestic.dataset_id == c.foreign.dataset_id == DEMO_DATASET
        assert (
            c.data_class == c.domestic.data_class == c.foreign.data_class == Provenance.synthetic_evaluation
        )
        assert "namuna" in c.domestic.geography_label.lower() or "namuna" in c.domestic.item_label.lower()
        conversion = next(s for s in c.steps if s.kind == "currency_conversion")
        assert conversion.source and DEMO_DATASET in conversion.source
    for c in real:
        assert not c.domestic.demo and c.domestic.dataset_id == "siat_3780"
    assert [c.demo for c in out.comparisons] == sorted(c.demo for c in out.comparisons)  # real first


def test_demo_only_build_compares_every_country_on_demo(demo_only: AnalyticsContextImpl) -> None:
    out = run(demo_only, "sugar")
    assert {c.country for c in out.comparisons} == {"KZ", "KG", "RU", "TJ"}
    assert all(c.demo and c.eligible for c in out.comparisons)
    assert [s.dataset_id for s in out.sources] == [DEMO_DATASET]
    assert out.sources[0].demo


def test_demo_generator_is_deterministic(tmp_path: Path) -> None:
    def rows(seed: int) -> list[tuple[object, ...]]:
        path = tmp_path / f"demo-{seed}-{len(list(tmp_path.iterdir()))}.duckdb"  # a new file per call
        con = duckdb.connect(str(path))
        demo.write_demo(con, FakeDemoContext(anchor=date(2026, 11, 16), seed=seed))
        out = con.execute("SELECT * FROM intl.price_observations ORDER BY observation_id").fetchall()
        con.close()
        return out

    first, again, other = rows(1), rows(1), rows(2)
    assert first == again and first != other
    periods = sorted({r[8] for r in first})
    assert periods[0] == date(2025, 11, 1) and periods[-1] == date(2026, 10, 1) and len(periods) == 12
    assert all(r[1] == "synthetic_evaluation" and r[2] is True for r in first)


def test_a_country_without_any_comparison_is_stated(intl_world: AnalyticsContextImpl) -> None:
    out = run(intl_world, "sugar", period=date(2024, 1, 1), country=["KG"])
    assert out.comparisons == []
    assert out.limitations == ["Qirg‘iziston: 01.2024 uchun taqqoslash hisoblanmadi."]


def test_snapshot_before_the_layer_has_a_stated_empty_state(no_intl_layer: AnalyticsContextImpl) -> None:
    out = run(no_intl_layer, "sugar")
    assert out.comparisons == [] and out.pending_review == []
    assert out.limitations and "keyingi qurishda" in out.limitations[0]


def test_unknown_product_is_not_found(intl_world: AnalyticsContextImpl) -> None:
    with pytest.raises(NotFound):
        run(intl_world, "no_such_product")


def test_no_text_in_the_response_carries_a_verdict(intl_world: AnalyticsContextImpl) -> None:
    for product in ("sugar", "onions", "rice", "salt"):
        body = run(intl_world, product).model_dump_json()
        assert VERDICT_TERMS.search(body) is None, product
