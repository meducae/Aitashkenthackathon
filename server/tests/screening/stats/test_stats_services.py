"""The statistical context services against the fixture's documented ground truth: shock breadth, contamination,
forecast, reference benchmarks, economic context, limitations and the method registry."""

from __future__ import annotations

import pytest

from xray.contracts.analytics import (
    AnomalyRequest,
    BenchmarkRequest,
    ContaminationRequest,
    EconomicContextRequest,
    ForecastRequest,
    LimitationsRequest,
    MethodsRequest,
    ShockIndicatorsRequest,
)
from xray.core.errors import UnprocessableData
from xray.modules.screening.stats.benchmarks import unit_factor
from xray.modules.screening.stats.service import (
    analysis_limitations,
    data_contamination,
    detect_anomalies,
    detection_methods,
    economic_context,
    forecast_prices,
    market_benchmarks,
    market_shock_indicators,
)
from xray.modules.screening.stats.shocks import classify
from xray.warehouse.testing import CEMENT, FLOUR, START, TRUTH

DATASET = TRUTH.dataset_id


def _week(n: int) -> str:
    from datetime import timedelta

    return (START + timedelta(weeks=n)).isoformat()


# ------------------------------------------------------------------------------------------------ shock breadth


def test_shock_breadth_separates_market_wide_group_and_single_moves(ctx, wire_clean) -> None:  # type: ignore[no-untyped-def]
    result = market_shock_indicators(ctx, ShockIndicatorsRequest(dataset_id=DATASET, product_key=[CEMENT]))
    wire_clean(result)
    labels = {row[0]: row[8] for row in result.table("periods").rows}
    assert labels[TRUTH.common_shock_week.isoformat()] == "market_wide_up"
    assert labels[TRUTH.single_jump_week.isoformat()] == "single_up"
    assert labels[_week(31)] == "single_down"  # the jump reverses
    for week in TRUTH.group_weeks:
        assert labels[week.isoformat()] == "partial_up"
    moved = {row[0]: row[9] for row in result.table("periods").rows}
    assert moved[TRUTH.group_weeks[0].isoformat()] == ", ".join(TRUTH.group_sellers)
    others = [
        label
        for week, label in labels.items()
        if week
        not in {
            TRUTH.common_shock_week.isoformat(),
            TRUTH.single_jump_week.isoformat(),
            _week(31),
            *(w.isoformat() for w in TRUTH.group_weeks),
        }
    ]
    assert set(others) == {"none"}  # drift and noise stay below 3 %
    assert result.fact("market_wide_periods").value == 1
    assert result.fact("partial_periods").value == 2


def test_shock_breadth_needs_three_active_sellers(ctx) -> None:  # type: ignore[no-untyped-def]
    req = ShockIndicatorsRequest(
        dataset_id=DATASET, product_key=[CEMENT], seller_inn=list(TRUTH.group_sellers[:2])
    )
    result = market_shock_indicators(ctx, req)
    assert not result.eligibility.eligible
    assert {row[8] for row in result.table("periods").rows} == {"insufficient"}


@pytest.mark.parametrize(
    ("active", "up", "down", "expected"),
    [
        (2, 2, 0, "insufficient"),
        (5, 3, 0, "market_wide_up"),
        (5, 0, 3, "market_wide_down"),
        (8, 3, 0, "partial_up"),
        (8, 1, 0, "single_up"),
        (8, 0, 1, "single_down"),
        (8, 1, 1, "mixed"),
        (8, 0, 0, "none"),
    ],
)
def test_classification_rule(active: int, up: int, down: int, expected: str) -> None:
    assert classify(active, up, down) == expected


# ------------------------------------------------------------------------------------------------ contamination


def test_contamination_shows_median_robust_and_mean_sensitive(ctx, wire_clean) -> None:  # type: ignore[no-untyped-def]
    result = data_contamination(ctx, ContaminationRequest(dataset_id=DATASET, product_key=[FLOUR]))
    wire_clean(result)
    assert result.fact("deals_excluded").value == len(TRUTH.quarantined_deals)
    assert result.fact("periods_affected").value == 2
    assert result.fact("max_median_shift_pct").value < 1.0
    assert result.fact("max_mean_shift_pct").value > 50.0  # a 40x price moves the mean of ~40 deals by ~95 %
    assert result.fact("median_sensitive").value is False
    assert result.table("states").rows == [["quarantined", 2]]
    assert result.table("rules").rows == [["Q01_price_outlier", 2]]
    assert set(result.source_refs[0].observation_ids) == set(TRUTH.quarantined_deals)
    assert result.quality.warnings  # the mean is flagged as unsafe


def test_cement_has_nothing_to_contaminate(ctx) -> None:  # type: ignore[no-untyped-def]
    result = data_contamination(ctx, ContaminationRequest(dataset_id=DATASET, product_key=[CEMENT]))
    assert result.fact("deals_excluded").value == 0
    assert result.fact("max_mean_shift_pct").value == 0


def test_reliability_all_never_includes_rejected_deals(mutated) -> None:  # type: ignore[no-untyped-def]
    rejected = mutated(
        f"UPDATE norm.deals SET reliability_state = 'rejected' WHERE deal_id = '{TRUTH.quarantined_deals[0]}'"
    )
    contamination = data_contamination(
        rejected, ContaminationRequest(dataset_id=DATASET, product_key=[FLOUR])
    )
    assert contamination.fact("deals_excluded").value == 1
    assert contamination.fact("deals_rejected").value == 1
    everything = detect_anomalies(
        rejected, AnomalyRequest(dataset_id=DATASET, product_key=[FLOUR], reliability="all")
    )
    eligible = detect_anomalies(rejected, AnomalyRequest(dataset_id=DATASET, product_key=[FLOUR]))
    assert everything.quality.eligible_observations == eligible.quality.eligible_observations + 1


# ------------------------------------------------------------------------------------------------ forecast


def test_forecast_refuses_a_short_monthly_history(ctx, wire_clean) -> None:  # type: ignore[no-untyped-def]
    result = forecast_prices(ctx, ForecastRequest(dataset_id=DATASET, product_key=[CEMENT]))
    wire_clean(result)
    assert not result.eligibility.eligible
    assert "24" in result.eligibility.reasons[0]
    assert [t.name for t in result.tables] == ["history"]  # history shown, no forecast numbers


def test_weekly_forecast_has_intervals_and_a_backtest(ctx, wire_clean) -> None:  # type: ignore[no-untyped-def]
    result = forecast_prices(
        ctx, ForecastRequest(dataset_id=DATASET, product_key=[CEMENT], freq="week", horizon=4)
    )
    wire_clean(result)
    assert result.eligibility.eligible
    rows = result.table("forecast").rows
    assert len(rows) == 4 and [r[1] for r in rows] == [1, 2, 3, 4]
    for _, _, point, lower, upper, _model, n in rows:
        assert lower < point < upper and n >= 20
    widths = [r[4] - r[3] for r in rows]
    assert widths == sorted(widths)  # uncertainty grows with the horizon
    models = {r[0] for r in result.table("backtest").rows}
    assert models == {"naive", "drift"}  # 70 weeks: no two full seasons, so no seasonal model
    assert result.method.parameters["chosen_model"] in models


def test_forecast_uses_only_the_trailing_gap_free_run(ctx) -> None:  # type: ignore[no-untyped-def]
    result = forecast_prices(
        ctx,
        ForecastRequest(dataset_id=DATASET, product_key=[CEMENT], freq="week", seller_inn=[TRUTH.gap_seller]),
    )
    assert not result.eligibility.eligible  # weeks 56..69 after the gap: 14 < 24
    assert "uzilish" in result.eligibility.reasons[0]


# ------------------------------------------------------------------------------------------------ benchmarks


def test_unit_conversion_is_exact_or_refused() -> None:
    assert unit_factor("t", "so‘m/kg") == 1000.0
    assert unit_factor("t", "so‘m/t") == 1.0
    assert unit_factor("l", "so‘m/l") == 1.0
    assert unit_factor("t", "so‘m/l") is None  # litres and tonnes are never converted
    assert unit_factor("t", "so‘m/dona") is None


def test_benchmark_against_a_same_class_reference(ctx, wire_clean) -> None:  # type: ignore[no-untyped-def]
    result = market_benchmarks(ctx, BenchmarkRequest(dataset_id=DATASET, product_key=[FLOUR]))
    wire_clean(result)
    assert result.eligibility.eligible
    (ref,) = result.table("references").rows
    assert ref[0] == "fixture_flour_retail" and ref[2] == "synthetic_evaluation"
    assert ref[9] >= 6 and ref[13] == "birliklar mos"
    # retail 4,800..5,175 so‘m/kg against exchange ~3.6..4.0 million so‘m/t: the reference sits ~25-40 % above
    assert 20.0 < ref[12] < 45.0
    assert any("nazorat guruhi emas" in text for text in result.quality.limitations)


def test_benchmark_never_mixes_classes(mutated) -> None:  # type: ignore[no-untyped-def]
    observed = mutated(
        "INSERT INTO ref.series VALUES ('siat_flour', 'siat', 'aggregated_observations', 'Un (SIAT)', NULL, NULL,"
        " 'so‘m/kg', 'UZS', 'month', 'toshkent_shahri', NULL, NULL, 'average_market', 'flour', NULL, '[]');"
        "INSERT INTO ref.observations SELECT 'siat_flour', period, value * 2, false, NULL, 'x', _line"
        " FROM ref.observations WHERE series_id = 'fixture_flour_retail'"
    )
    result = market_benchmarks(observed, BenchmarkRequest(dataset_id=DATASET, product_key=[FLOUR]))
    assert [r[0] for r in result.table("references").rows] == ["fixture_flour_retail"]
    assert result.fact("references_other_class").value == 1
    assert any("aggregated_observations" in text for text in result.quality.limitations)


def test_benchmark_without_a_mapped_reference_is_not_eligible(ctx) -> None:  # type: ignore[no-untyped-def]
    result = market_benchmarks(ctx, BenchmarkRequest(dataset_id=DATASET, product_key=[CEMENT]))
    assert not result.eligibility.eligible and "product_hint" in result.eligibility.reasons[0]


# ------------------------------------------------------------------------------------------------ economic context


def test_context_refuses_a_slope_from_one_exchange_rate_step(ctx, wire_clean) -> None:  # type: ignore[no-untyped-def]
    result = economic_context(
        ctx, EconomicContextRequest(dataset_id=DATASET, product_key=[CEMENT], freq="week")
    )
    wire_clean(result)
    drivers = {row[0]: row for row in result.table("drivers").rows}
    assert drivers["usd_uzs"][2] == "not_identifiable"
    assert "1 ta davrda" in drivers["usd_uzs"][9]  # the fixture's only FX variation is the 4 % step
    assert drivers["seasonality"][2] == "not_identifiable"  # 70 weeks < two years
    assert drivers["common_market_shock"][2] == "observed"
    assert drivers["reference_prices"][2] == "not_available"
    assert result.method.parameters["fx_datasets"] == [[DATASET, "synthetic_evaluation"]]


_FX_RESPONSE = """
CREATE TEMP TABLE shocks AS
  SELECT week, sum(s) OVER (ORDER BY week) AS cum FROM (
    SELECT DISTINCT week, 0.012 * sin(17.0 * epoch(week) / 604800.0) + 0.009 * cos(5.0 * epoch(week) / 604800.0) AS s
    FROM norm.deals);
UPDATE norm.deals SET unit_price_uzs_norm = unit_price_uzs_norm * exp(0.5 * shocks.cum)
  FROM shocks WHERE norm.deals.week = shocks.week AND norm.deals.product_key = '{cement}';
UPDATE obs.factor_observations SET value = 12600 * exp(shocks.cum)
  FROM shocks WHERE obs.factor_observations.dataset_id = '{dataset}'
   AND date_trunc('week', obs.factor_observations.obs_date)::DATE = shocks.week;
"""


def test_context_recovers_a_known_exchange_rate_elasticity(mutated) -> None:  # type: ignore[no-untyped-def]
    responsive = mutated(_FX_RESPONSE.format(cement=CEMENT, dataset=DATASET))
    result = economic_context(
        responsive, EconomicContextRequest(dataset_id=DATASET, product_key=[CEMENT], freq="week")
    )
    fx = {row[0]: row for row in result.table("drivers").rows}["usd_uzs"]
    assert fx[2] == "associated", fx
    estimate, low, high = fx[3], fx[5], fx[6]
    assert low <= 0.5 <= high  # the true long-run elasticity is inside the 95 % interval
    assert abs(estimate - 0.5) < 0.15
    assert fx[8] > 0  # beats the drift-only forecast out of sample
    assert result.table("fx_lags").rows


def test_unknown_dataset_is_invalid_input(ctx) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(UnprocessableData) as err:
        economic_context(ctx, EconomicContextRequest(dataset_id="missing", product_key=[CEMENT]))
    assert err.value.code == "unknown_dataset"


# ------------------------------------------------------------------------------------------------ limitations, methods


@pytest.mark.parametrize(
    "topic",
    [
        "general",
        "fiscal_receipts",
        "retail_prices",
        "ownership",
        "regional_retail",
        "forecast",
        "concentration",
    ],
)
def test_every_limitation_topic_reports_counted_evidence(ctx, wire_clean, topic: str) -> None:  # type: ignore[no-untyped-def]
    result = analysis_limitations(
        ctx, LimitationsRequest(dataset_id=DATASET, topic=topic, product_key=CEMENT)
    )
    wire_clean(result)
    rows = result.table("prerequisites").rows
    assert rows and all(row[2] in {"met", "partial", "missing"} for row in rows)
    assert all(row[3] and row[4] for row in rows)  # evidence from the snapshot and its consequence


def test_limitations_name_the_missing_fiscal_source(ctx) -> None:  # type: ignore[no-untyped-def]
    result = analysis_limitations(ctx, LimitationsRequest(dataset_id=DATASET, topic="fiscal_receipts"))
    (row,) = result.table("prerequisites").rows
    assert row[2] == "missing" and "awaiting_authorization" in row[4]
    forecast = analysis_limitations(
        ctx, LimitationsRequest(dataset_id=DATASET, topic="forecast", product_key=CEMENT)
    )
    assert forecast.table("prerequisites").rows[0][2] == "partial"  # 17 of 24 months


def test_method_registry_merges_stats_and_signals() -> None:
    methods = detection_methods(None, MethodsRequest())
    ids = [m.method_id for m in methods]
    assert {
        "rolling_mad_returns",
        "shock_breadth",
        "market_dna",
        "price_explanation",
        "district_price_comparison",
        "exchange_weekly_sync",
    } <= set(ids)
    assert len(ids) == len(set(ids))
    assert {m.owner for m in methods} == {"stats", "signals"}
    (one,) = detection_methods(None, MethodsRequest(method_id="shock_breadth"))
    assert one.thresholds["market_wide_share"] == 0.6 and one.version and one.description_uz
    with pytest.raises(UnprocessableData) as refused:
        detection_methods(None, MethodsRequest(method_id="nope"))
    assert refused.value.code == "unknown_method" and "shock_breadth" in str(refused.value.extra)
