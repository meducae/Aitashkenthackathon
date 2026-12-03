"""Market DNA estimation: observation frequency, ground truth recovery, ownership, aggregates, provenance."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from datetime import date, timedelta

import numpy as np
import pytest

from xray.core.schemas import Provenance
from xray.modules.market_dna.estimate import (
    COMPONENTS,
    MODEL_VERSION,
    Param,
    ProfileDraft,
    _finite,
    km_median,
    not_posted_note,
    unchanged_spells,
)
from xray.modules.market_dna.labels import PARAMETER_LABELS
from xray.modules.market_dna.testing import TRUTH as WORLD
from xray.modules.screening.stats import drivers as dl
from xray.modules.screening.stats.obs_series import Grid, ObsSeries
from xray.warehouse.access import AnalyticsContextImpl

Profiles = dict[tuple[str, str], ProfileDraft]
STATUSES = {"observed", "estimated", "not_identifiable"}


def param(profile: ProfileDraft, parameter_id: str) -> Param:
    matches = [p for p in profile.parameters if p.parameter_id == parameter_id]
    assert len(matches) == 1, (parameter_id, [p.parameter_id for p in profile.parameters])
    return matches[0]


# ------------------------------------------------------------------------------------------------ daily fixture


def test_daily_series_use_the_trading_calendar(daily_profiles: Profiles) -> None:
    """120 trading days with one holiday inside: the holiday is not a gap, so 119 valid intervals."""
    e1 = daily_profiles[("E1", "range_min")]
    assert e1.observation_freq == "day"
    freq = param(e1, "bound_change_frequency")
    assert freq.validation == {"changes": 5, "valid_intervals": 119}
    assert freq.value == pytest.approx(5 / 119, abs=1e-8)
    assert freq.uncertainty and freq.uncertainty["ci_low"] < 5 / 119 < freq.uncertainty["ci_high"]
    assert param(e1, "median_positive_change").value == pytest.approx(1.0, abs=1e-6)
    assert param(e1, "upward_episodes").value == 1
    assert param(e1, "median_negative_change").status == "not_identifiable"


def test_published_bounds_give_no_rigidity(daily_profiles: Profiles) -> None:
    """A daily min or max is not a seller's posted price: its changes are the bound's, and no duration follows."""
    for (_, price_type), profile in daily_profiles.items():
        assert price_type in ("range_min", "range_max")
        ids = {p.parameter_id for p in profile.parameters}
        assert "bound_change_frequency" in ids and "price_change_frequency" not in ids
        assert "sotuvchi e’lon qilgan narx emas" in (param(profile, "bound_change_frequency").note_uz or "")
        for pid in (
            "implied_price_duration",
            "median_unchanged_duration",
            "small_change_share",
            "round_price_share",
        ):
            p = param(profile, pid)
            assert p.component == "rigidity" and p.status == "not_identifiable" and p.value is None
            assert "lotlar tarkibi" in (p.note_uz or "")
        assert "rigidity" in profile.missing_components


def test_posted_daily_series_measure_duration(posted_daily_profiles: Profiles) -> None:
    """The same daily rows as a posted price: implied duration and the Kaplan–Meier median are estimated."""
    e1 = posted_daily_profiles[("E1", "initial_offered")]
    assert param(e1, "price_change_frequency").validation == {"changes": 5, "valid_intervals": 119}
    duration = param(e1, "implied_price_duration")
    assert duration.status == "estimated" and duration.unit == "kun"
    assert duration.value == pytest.approx(-1 / math.log(1 - 5 / 119), abs=1e-6)
    unchanged = param(e1, "median_unchanged_duration")  # five consecutive daily +1 % steps
    assert unchanged.value == 1 and unchanged.component == "rigidity"
    assert unchanged.validation == {
        "completed_spells": 4,
        "censored_spells": 1,
    }  # the last spell runs to the end
    assert "Kaplan–Meier" in unchanged.method


def test_single_jumps_are_measured_exactly(daily_profiles: Profiles, posted_daily_profiles: Profiles) -> None:
    e2 = daily_profiles[("E2", "range_min")]
    assert param(e2, "bound_change_frequency").validation == {"changes": 1, "valid_intervals": 119}
    assert param(e2, "median_positive_change").value == pytest.approx(8.0, abs=1e-6)
    e4 = daily_profiles[("E4", "range_min")]
    assert param(e4, "median_negative_change").value == pytest.approx(-3.0, abs=1e-6)
    unchanged = param(posted_daily_profiles[("E2", "initial_offered")], "median_unchanged_duration")
    assert unchanged.status == "not_identifiable" and "kamida 5" in (unchanged.note_uz or "")  # one change


@pytest.mark.parametrize(
    ("completed", "censored", "median"),
    [
        ([1, 1, 1, 1], [85], 1.0),
        ([1, 1, 9], [30, 40, 50], 9.0),  # completed spells alone give 1: long spells are the censored ones
        ([2], [5, 6, 7], None),  # S(2) = 0.75 and no later event: the median is longer than every spell
        ([3, 3], [], 3.0),
        ([2, 2], [2], 2.0),  # a spell censored at t is still at risk at t: S(2) = 1 − 2/3
        ([2], [2, 2], None),  # S(2) = 1 − 1/3: excluding the tied censored spells would wrongly give 2
    ],
)
def test_kaplan_meier_median_counts_censored_spells(
    completed: list[int], censored: list[int], median: float | None
) -> None:
    assert km_median(completed, censored) == median


def test_spells_are_censored_at_a_gap() -> None:
    """Weekly grid positions 0-4, a gap, 7-10. Changes at 1, 3, 8 and 10. The spell from 3 is cut by the gap after
    position 4 (seen unchanged for 1 period); the spell after the gap starts unseen and is left out; the last spell
    runs to the window end (0 periods seen)."""
    index = np.array([0, 1, 2, 3, 4, 7, 8, 9, 10])
    prices = np.array([10.0, 11.0, 11.0, 12.0, 12.0, 12.0, 13.0, 13.0, 14.0])
    series = ObsSeries(
        dataset_id="t",
        entity_id="E",
        product_key="p",
        price_type="retail_shelf",
        freq="week",
        source_freq="week",
        periods=[date(2025, 1, 6) + timedelta(weeks=int(i)) for i in index],
        price=prices,
        n_obs=np.ones(len(index)),
        index=index,
        grid=Grid(freq="week", basis="calendar_weeks"),
    )
    assert unchanged_spells(series) == ([2, 2], [1, 0])


def test_a_gap_is_missing_not_unchanged(daily_profiles: Profiles) -> None:
    """E3 is missing on trading days 40-44: those intervals are not counted as 'no change'."""
    e3 = daily_profiles[("E3", "range_min")]
    assert param(e3, "observation_coverage").value == pytest.approx(115 / 120, abs=1e-6)
    assert param(e3, "bound_change_frequency").validation == {"changes": 0, "valid_intervals": 113}
    duration = param(e3, "implied_price_duration")
    assert duration.status == "not_identifiable" and duration.value is None


def test_minimum_and_maximum_stay_separate_series(daily_profiles: Profiles) -> None:
    assert {("E1", "range_min"), ("E1", "range_max")} <= set(daily_profiles)
    for (_, price_type), profile in daily_profiles.items():
        assert profile.price_type == price_type
        assert profile.input_datasets[0]["role"] == "prices"


def test_insufficient_history_leaves_parameters_empty_with_a_reason(
    fixture_ctx: AnalyticsContextImpl, estimate: Callable[..., Profiles]
) -> None:
    from datetime import date

    short = estimate(fixture_ctx, "fixture_uzex_daily", entity_id=["E1"], window_end=date(2025, 1, 14))
    profile = short[("E1", "range_min")]
    for pid in ("bound_change_frequency", "volatility", "structural_change_frequency", "level_vs_benchmark"):
        p = param(profile, pid)
        assert p.status == "not_identifiable" and p.value is None and p.note_uz
    assert "price_behavior" not in profile.missing_components  # coverage is still observed


def test_no_rigidity_from_coarser_than_source_rows(
    fixture_ctx: AnalyticsContextImpl, estimate: Callable[..., Profiles]
) -> None:
    """Registry start prices are daily rows analysed in weekly medians: no rigidity at weekly resolution."""
    profiles = estimate(
        fixture_ctx, "fixture_registry", entity_id=["900000001"], product_key=["cement~fx000001"]
    )
    weekly = profiles[("900000001", "initial_offered")]
    assert weekly.observation_freq == "week"
    for pid in ("implied_price_duration", "small_change_share", "round_price_share"):
        p = param(weekly, pid)
        assert p.status == "not_identifiable" and "manba chastotasida" in (p.note_uz or "")
    executed = profiles[("900000001", "executed")]
    assert "sotuvchi e’lon qilgan narx emas" in (param(executed, "implied_price_duration").note_uz or "")


def test_registry_profiles_stay_synthetic(
    fixture_ctx: AnalyticsContextImpl, estimate: Callable[..., Profiles]
) -> None:
    profiles = estimate(
        fixture_ctx, "fixture_registry", entity_id=["900000001"], product_key=["cement~fx000001"]
    )
    for profile in profiles.values():
        assert profile.data_class == Provenance.synthetic_evaluation
        assert {d["data_class"] for d in profile.input_datasets} == {"synthetic_evaluation"}


# ------------------------------------------------------------------------------------------------ DNA world


@pytest.mark.parametrize("store", ["R1", "R2", "R3", "R4", "R5"])
def test_pass_through_recovers_the_true_parameters(world_profiles: Profiles, store: str) -> None:
    profile = world_profiles[(store, "retail_shelf")]
    long_run = param(profile, "wholesale_long_run")
    assert long_run.status == "estimated"
    assert long_run.value == pytest.approx(WORLD.pass_through_long_run, abs=0.03)
    assert long_run.uncertainty is not None
    assert long_run.uncertainty["ci_low"] <= WORLD.pass_through_long_run <= long_run.uncertainty["ci_high"]
    assert param(profile, "wholesale_response_lag").value == 0
    validation = long_run.validation or {}
    assert validation["oos_skill"] > 0.3  # out-of-sample, rolling origin, against a drift null
    assert validation["lags"] == 1
    assert any(d["role"] == "wholesale" for d in profile.input_datasets)


def test_an_unrelated_driver_is_not_reported_as_sensitivity(world_profiles: Profiles) -> None:
    """The world's USD/UZS is independent of every price (true elasticity 0)."""
    for (entity, _), profile in world_profiles.items():
        fx = param(profile, "fx_long_run")
        if fx.status == "estimated":
            assert fx.uncertainty and fx.uncertainty["ci_low"] <= 0 <= fx.uncertainty["ci_high"], entity
        else:
            assert fx.value is None and fx.note_uz


def test_out_of_sample_failure_is_not_a_parameter(world_profiles: Profiles) -> None:
    """The monthly city average has an in-sample FX coefficient that does not survive the rolling-origin test."""
    fx = param(world_profiles[("CITY", "average_market")], "fx_long_run")
    assert fx.status == "not_identifiable" and fx.value is None
    assert "skill" in (fx.note_uz or "") and fx.validation and fx.validation["oos_skill"] <= 0


def test_wholesale_profiles_have_no_retail_pass_through(world_profiles: Profiles) -> None:
    w1 = world_profiles[("W1", "executed")]
    assert w1.profile_type == "wholesale"
    assert param(w1, "wholesale_long_run").status == "not_identifiable"
    assert "pass_through" in w1.missing_components


def test_same_owner_branches_are_one_competitor(world_profiles: Profiles) -> None:
    r1 = world_profiles[("R1", "retail_shelf")]
    # R3, R4, R5 are independent; R2 shares the verified owner; the district aggregate is never a competitor.
    assert param(r1, "independent_competitors").value == 3
    assert param(r1, "level_vs_benchmark").validation == {"benchmark_units": 3, "common_periods": 120}
    r4 = world_profiles[("R4", "retail_shelf")]
    assert param(r4, "independent_competitors").value == 3  # OWN-A (R1 + R2), R3, R5
    assert param(r1, "same_owner_entities").value == 1
    assert param(r1, "centralized_change_share").value == 1.0
    assert param(r1, "branch_deviation").value == pytest.approx(0.0, abs=1e-6)
    chain = param(r4, "same_owner_entities")
    assert chain.status == "not_identifiable" and "tasdiqlanmagan" in (chain.note_uz or "")


def test_local_parameters_use_the_district(world_profiles: Profiles) -> None:
    r4 = world_profiles[("R4", "retail_shelf")]
    local = param(r4, "local_competitors_observed")
    assert local.value == 1 and local.validation == {"scope": "district", "area": "Mirobod"}  # OWN-A only
    assert "bozor chegarasi emas" in (local.note_uz or "")
    position = param(r4, "local_relative_position")
    assert position.status == "not_identifiable"  # one local competitor is not a benchmark


@pytest.mark.parametrize(
    ("entity", "price_type"), [("DIST-MIROBOD", "district_average"), ("CITY", "average_market")]
)
def test_aggregates_never_describe_an_enterprise(
    world_profiles: Profiles, entity: str, price_type: str
) -> None:
    profile = world_profiles[(entity, price_type)]
    assert profile.profile_type == "aggregate"
    assert profile.entity.is_aggregate
    for component in ("rigidity", "competition", "chain", "local"):
        assert component in profile.missing_components
    assert "alohida sotuvchini emas" in (param(profile, "price_change_frequency").note_uz or "")


def test_monthly_aggregate_is_monthly(world_profiles: Profiles) -> None:
    city = world_profiles[("CITY", "average_market")]
    assert city.observation_freq == "month"
    assert param(city, "implied_price_duration").status == "not_identifiable"


def test_every_parameter_carries_its_provenance(world_profiles: Profiles, daily_profiles: Profiles) -> None:
    for profile in [*world_profiles.values(), *daily_profiles.values()]:
        ids = [p.parameter_id for p in profile.parameters]
        # A profile reports either the price's or the published bound's change frequency, never both.
        other = (
            "price_change_frequency"
            if profile.price_type in ("range_min", "range_max")
            else "bound_change_frequency"
        )
        assert len(ids) == len(set(ids)) == len(PARAMETER_LABELS) - 1 and other not in ids
        assert {p.component for p in profile.parameters} == set(COMPONENTS)
        for p in profile.parameters:
            assert p.status in STATUSES
            assert p.model_version == MODEL_VERSION
            assert p.method and p.source_dataset and p.label_uz == PARAMETER_LABELS[p.parameter_id]
            assert p.period_start == profile.window_start and p.period_end == profile.window_end
            assert p.n_obs >= 0
            if p.status == "not_identifiable":
                assert p.value is None and p.uncertainty is None and p.note_uz
            else:
                assert p.value is not None and math.isfinite(p.value)


def test_benchmark_interval_is_reproducible(
    world_ctx: AnalyticsContextImpl, estimate: Callable[..., Profiles]
) -> None:
    a = estimate(world_ctx, "dna_world", entity_id=["R3"])[("R3", "retail_shelf")]
    b = estimate(world_ctx, "dna_world", entity_id=["R3"])[("R3", "retail_shelf")]
    assert param(a, "level_vs_benchmark").uncertainty == param(b, "level_vs_benchmark").uncertainty


# ------------------------------------------------------------------------------------------------ real reference


def test_real_exchange_minimum_counts_the_published_changes(
    reference_ctx: AnalyticsContextImpl, estimate: Callable[..., Profiles]
) -> None:
    """Synthetic uzex.uz-shaped monitoring, S-01: 120 trading days, 9 changes in the daily minimum."""
    profiles = estimate(reference_ctx, "ref_uzex_sugar")
    angren = profiles[("uzex-s01", "range_min")]
    assert angren.data_class == Provenance.estimated_parameters
    assert angren.observation_freq == "day" and len(angren.parameters)
    freq = param(angren, "bound_change_frequency")
    assert freq.validation == {"changes": 9, "valid_intervals": 119}  # the synthetic set has no gaps
    assert freq.status == "observed"
    assert (
        param(angren, "implied_price_duration").status == "not_identifiable"
    )  # a bound is not a posted price
    # Two sellers: no benchmark of at least two other independent units.
    assert param(angren, "level_vs_benchmark").status == "not_identifiable"
    # Three CBU days cannot identify an exchange-rate response.
    assert param(angren, "fx_long_run").status == "not_identifiable"
    assert ("uzex-s01", "range_max") in profiles


def test_real_city_averages_are_aggregate_profiles(
    reference_ctx: AnalyticsContextImpl, estimate: Callable[..., Profiles]
) -> None:
    profiles = estimate(reference_ctx, "ref_siat_3780")
    sugar = next(p for (e, _), p in profiles.items() if p.product_key.startswith("sugar~"))
    assert sugar.profile_type == "aggregate" and sugar.observation_freq == "month"
    assert (
        param(sugar, "observation_coverage").n_obs == 58
    )  # 2022-01..2026-10; earlier zero cells are missing
    pass_through = param(sugar, "wholesale_long_run")
    # The synthetic exchange series spans six months (May-October 2024), so the wholesale factor changes 5 times on
    # the monthly grid: wholesale -> retail is reported as not identifiable, honestly.
    assert pass_through.status == "not_identifiable"
    assert "omil o‘zgarishlari 5 ta" in (pass_through.note_uz or "")
    assert sugar.data_class == Provenance.estimated_parameters


def test_three_weeks_of_district_prices_identify_almost_nothing(
    reference_ctx: AnalyticsContextImpl, estimate: Callable[..., Profiles]
) -> None:
    profiles = estimate(reference_ctx, "ref_narxtahlil")
    assert profiles
    for profile in profiles.values():
        assert profile.profile_type == "aggregate"
        assert param(profile, "price_change_frequency").status == "not_identifiable"
        assert param(profile, "observation_coverage").n_obs <= 3


@pytest.mark.parametrize(
    ("price_type", "fragment"),
    [
        ("executed", "bitim narxlaridan"),
        ("exchange_quote", "taklif yoki bitim"),
        ("range_min", "lotlar tarkibi"),
        ("range_max", "lotlar tarkibi"),
        ("average_market", "tasdiqlanmagan"),
    ],
)
def test_non_posted_price_types_say_why(price_type: str, fragment: str) -> None:
    assert fragment in not_posted_note(price_type)


def test_local_benchmark_stays_inside_the_district(twin_ctx: AnalyticsContextImpl, estimate) -> None:  # type: ignore[no-untyped-def]
    """R6 sits in Samarqand's own "Mirobod" and OWN-A has two branches in Chilonzor at 1.5× its Mirobod price: neither
    is a local price for R4 (Tashkent, Mirobod). Local units: OWN-A's Mirobod branches (R1 = R2) and R8."""
    r4 = estimate(twin_ctx, WORLD.dataset_id, entity_id=["R4"])[("R4", "retail_shelf")]
    assert param(r4, "local_competitors_observed").value == 2
    prices: dict[date, dict[str, float]] = {}
    for day, entity, price in (
        twin_ctx.duck()
        .execute(
            "SELECT obs_date, entity_id, price_value FROM obs.price_observations WHERE dataset_id = ? AND product_key = ?"
            " AND price_type = 'retail_shelf' AND entity_id IN ('R1', 'R2', 'R4', 'R8')",
            [WORLD.dataset_id, WORLD.retail_key],
        )
        .fetchall()
    ):
        prices.setdefault(day, {})[entity] = price
    gaps = [
        math.log(p["R4"] / float(np.median([np.median([p["R1"], p["R2"]]), p["R8"]])))
        for p in prices.values()
        if len(p) == 4
    ]
    position = param(r4, "local_relative_position")
    assert position.status == "observed"
    assert position.value == pytest.approx(100 * math.expm1(float(np.median(gaps))), abs=1e-3)


def test_stored_parameters_are_strict_json(
    world_profiles: Profiles,
    daily_profiles: Profiles,
    reference_ctx: AnalyticsContextImpl,
    estimate,  # type: ignore[no-untyped-def]
) -> None:
    """JSONB and the API reject NaN: every value, uncertainty and validation entry is finite or null."""
    reference = {}
    for dataset in ("ref_uzex_sugar", "ref_siat_3780"):
        reference.update(estimate(reference_ctx, dataset))
    for profiles in (world_profiles, daily_profiles, reference):
        for profile in profiles.values():
            for p in profile.parameters:
                json.dumps([p.value, p.uncertainty, p.validation], allow_nan=False)


def test_non_finite_diagnostics_become_null() -> None:
    assert dl._ljung_box_p(np.zeros(40), 2) is None  # constant residuals: Ljung-Box is undefined
    cleaned = _finite({"a": math.nan, "b": [math.inf, 1.0], "c": {"d": -math.inf}, "e": "x"})
    assert cleaned == {"a": None, "b": [None, 1.0], "c": {"d": None}, "e": "x"}
