"""Price explanation: residual arithmetic, uncertainty, no double counting, benchmark membership, evidence states,
missing internal data and honest refusals."""

from __future__ import annotations

import dataclasses
import math
from datetime import date, timedelta
from typing import Any

import numpy as np
import pytest

from xray.contracts.dna import ExplanationOut, ExplanationRequest, FactorOut
from xray.core.errors import UnprocessableData
from xray.core.schemas import Provenance
from xray.modules.explanation.engine import (
    DECOMPOSITION_TOL,
    MODEL_VERSION,
    Explainer,
    _Factor,
    evidence_state,
    explain,
    minor_contribution,
    reconcile,
)
from xray.modules.market_dna.testing import TRUTH as WORLD
from xray.modules.market_dna.testing import UZEX
from xray.modules.screening.stats.obs_series import ObsSeries, period_of
from xray.warehouse.access import AnalyticsContextImpl
from xray.warehouse.testing import TRUTH as FX

INTERNAL = {
    "procurement_costs",
    "inventory",
    "operating_costs",
    "distribution_costs",
    "chain_pricing",
    "promotions",
}


def factor(out: ExplanationOut, name: str) -> FactorOut:
    return next(f for f in out.factors if f.factor == name)


def world_week(weeks: int) -> date:
    return date(2024, 1, 1) + timedelta(weeks=weeks)


def world_event(
    ctx: AnalyticsContextImpl, entity: str, start: date, days: int = 6, **kw: object
) -> ExplanationOut:
    req = ExplanationRequest(
        dataset_id=WORLD.dataset_id,
        product_key=WORLD.retail_key,
        entity_id=entity,
        event_start=start,
        event_end=start + timedelta(days=days),
        **kw,
    )  # type: ignore[arg-type]
    return explain(ctx, req).out


def assert_arithmetic(out: ExplanationOut) -> None:
    """log observed = Σ log contributions + log residual (percent values do not add up and are not summed)."""
    assert out.decomposition_valid
    observed = math.log1p(out.observed_change_pct / 100)
    expected = math.log1p((out.expected_change_pct or 0) / 100)
    residual = math.log1p((out.residual_change_pct or 0) / 100)
    contributions = [f.contribution_log for f in out.factors if f.contribution_log is not None]
    assert sum(contributions) == pytest.approx(expected, abs=2e-6)
    assert expected + residual == pytest.approx(observed, abs=2e-6)
    assert abs(out.diagnostics["decomposition_check"]) <= DECOMPOSITION_TOL  # on the values as displayed


def test_idiosyncratic_move_stays_in_the_residual(world: AnalyticsContextImpl) -> None:
    """R5 alone +6 % in week 100; wholesale moved little; competitors did not move beyond it."""
    out = world_event(world, "R5", WORLD.idiosyncratic_week)
    assert_arithmetic(out)
    assert out.residual_change_pct == pytest.approx(6.0, abs=0.4)
    for name in ("common_market_shock", "wholesale_price"):  # both acted the move's way, each < 10 % of it
        small = factor(out, name)
        assert small.evidence_state == "consistent_with_available_data"
        assert 0 < small.details["minor_contribution"] < 0.1  # type: ignore[operator]
    assert out.diagnostics["residual_z"] > 5
    pi = out.prediction_interval
    assert pi is not None and not (pi.ci_low <= out.observed_change_pct <= pi.ci_high)  # type: ignore[operator]
    assert any("kartel" in text for text in out.limitations)  # the residual is explicitly not cartel activity
    assert out.model_version == MODEL_VERSION


def test_common_shock_is_explained_once(world: AnalyticsContextImpl) -> None:
    """Week 90: wholesale +8 % passes to every store. The model explains R1's move; the benchmark moved as much,
    but that move is already explained by wholesale, so the common shock adds (almost) nothing: no double counting."""
    out = world_event(world, "R1", WORLD.common_shock_week, days=13)
    assert_arithmetic(out)
    wholesale = factor(out, "wholesale_price")
    assert wholesale.evidence_state == "supported_by_available_data"
    assert out.observed_change_pct > 4
    pi = out.prediction_interval
    assert pi is not None and pi.ci_low <= out.observed_change_pct <= pi.ci_high  # type: ignore[operator]
    shock = factor(out, "common_market_shock")
    assert out.benchmark["observed_change_pct"] > 3  # the benchmark did move with the shock …
    assert (
        shock.contribution_log is not None and abs(shock.contribution_log) < 0.005
    )  # … but is not counted twice
    assert factor(out, "retail_benchmark").evidence_state == "not_evaluated"


def test_expected_path_reproduces_the_end_point(world: AnalyticsContextImpl) -> None:
    """Every grid period from the base to the end, cumulative from the base: the base is zero, the last step is the
    end-point decomposition (expected, 95 % band, each factor's log contribution) and the observed change."""
    out = world_event(world, "R1", WORLD.common_shock_week, days=13)
    assert_arithmetic(out)
    path = out.path
    assert len(path) == int(out.diagnostics["event_steps"]) + 1  # type: ignore[arg-type]
    assert [s.period for s in path] == sorted({s.period for s in path})
    assert path[0].period.isoformat() == out.diagnostics["base_period"]
    assert path[-1].period.isoformat() == out.diagnostics["end_period"]
    base = path[0]
    assert base.observed_log == 0 and base.expected_log == 0 and base.residual_log == 0
    assert base.expected_low_log == base.expected_high_log == 0 and all(
        c.log == 0 for c in base.contributions
    )
    last = path[-1]
    assert last.observed_log == pytest.approx(math.log1p(out.observed_change_pct / 100), abs=2e-6)
    assert last.expected_log == pytest.approx(math.log1p((out.expected_change_pct or 0) / 100), abs=2e-6)
    assert last.residual_log == pytest.approx(math.log1p((out.residual_change_pct or 0) / 100), abs=2e-6)
    pi = out.prediction_interval
    assert pi is not None and pi.se is not None and last.expected_low_log is not None
    assert last.expected_high_log is not None
    assert last.expected_high_log - last.expected_low_log == pytest.approx(
        2 * 1.959963984540054 * pi.se, rel=1e-5
    )
    contributions = {c.factor: c.log for c in last.contributions}
    for f in out.factors:
        if f.contribution_log is not None:
            assert contributions[f.factor] == pytest.approx(f.contribution_log, abs=2e-6)
    for step in path:  # every step adds up: Σ contributions = expected
        assert sum(c.log for c in step.contributions) == pytest.approx(step.expected_log, abs=1e-6)
    assert out.base_price is not None and out.base_price > 0 and out.unit_label


def test_unit_label_is_stated_only_when_the_rows_carry_one(world_two_units: AnalyticsContextImpl) -> None:
    out = world_event(world_two_units, "R1", WORLD.common_shock_week, days=13)
    assert out.unit_label is None  # two units in the series: none is picked
    assert out.base_price is not None


def _scores(out: ExplanationOut) -> dict[str, object]:
    return {m.model: m for m in out.model_comparison}


def test_models_are_compared_on_the_same_origins(world: AnalyticsContextImpl) -> None:
    """Directive 09 §10: the driver model against simple baselines, chronologically and paired on one set of origins."""
    out = world_event(world, "R1", WORLD.common_shock_week, days=13)
    scores = _scores(out)
    assert list(scores) == [
        "drivers",
        "drivers_robust",
        "drift",
        "zero_change",
        "seasonal_naive",
        "control_median",
    ]
    scored = [m for m in out.model_comparison if m.oos_rmse is not None]
    assert len({m.n for m in scored}) == 1  # the same origins for every scored model
    drivers, drift = scores["drivers"], scores["drift"]
    assert drivers.mse_diff == 0 and drift.mse_diff > drift.mse_diff_se  # type: ignore[attr-defined]
    naive = scores["seasonal_naive"]
    assert naive.oos_rmse is None and "52 davr" in (naive.note_uz or "")  # type: ignore[attr-defined]  # under a year
    assert out.attribution_defensible and out.attribution_note_uz is None
    assert "nowcast" in (scores["control_median"].note_uz or "")  # type: ignore[attr-defined]


def test_huber_irls_matches_statsmodels_and_resists_an_outlier() -> None:
    """The warm-started IRLS gives statsmodels' Huber estimate, and a gross outlier moves it far less than OLS."""
    import statsmodels.api as sm

    from xray.modules.explanation.engine import _huber_fit

    rng = np.random.default_rng(7)
    x = np.column_stack([np.ones(80), rng.normal(size=80)])
    y = 0.2 + 0.5 * x[:, 1] + rng.normal(scale=0.1, size=80)
    y[10] += 5.0
    ols, *_ = np.linalg.lstsq(x, y, rcond=None)
    ours = _huber_fit(x, y, ols)
    ref = sm.RLM(y, x, M=sm.robust.norms.HuberT()).fit().params
    assert ours is not None and np.allclose(ours, ref, atol=2e-3)
    assert abs(ours[0] - 0.2) < abs(ols[0] - 0.2)


def test_a_noise_driver_does_not_earn_the_waterfall(world: AnalyticsContextImpl) -> None:
    """USD/UZS has no effect in this world: its gain over drift is within one standard error, so attributing the move
    to it is not defensible; the decomposition and the expected path stay."""
    out = world_event(world, "R1", WORLD.common_shock_week, days=13, drivers=["usd_uzs"])
    drift = _scores(out)["drift"]
    assert drift.mse_diff <= drift.mse_diff_se  # type: ignore[attr-defined]
    assert not out.attribution_defensible and out.attribution_note_uz in out.limitations
    assert out.decomposition_valid and out.path[-1].expected_log is not None


def test_a_trend_only_model_is_not_judged_and_a_market_has_no_control_group(
    world: AnalyticsContextImpl,
) -> None:
    trend = world_event(world, "R1", WORLD.common_shock_week, days=13, drivers=[])
    scores = _scores(trend)
    assert trend.attribution_defensible and "drivers_robust" not in scores
    assert "drift" not in scores and scores["drivers"].label_uz.startswith("Trend modeli")  # type: ignore[attr-defined]
    market = world_event(world, None, WORLD.common_shock_week, days=13, price_type="retail_shelf")  # type: ignore[arg-type]
    assert "control_median" not in _scores(market)


def test_benchmark_excludes_the_candidate_its_owner_and_aggregates(world: AnalyticsContextImpl) -> None:
    out = world_event(world, "R1", WORLD.idiosyncratic_week)
    units = {m["unit"] for m in out.benchmark["members"]}  # type: ignore[union-attr]
    assert units == {"entity:R4", "entity:R5", "owner:OWN-B"}
    excluded = {e["entity"]: e["reason"] for e in out.benchmark["excluded"]}  # type: ignore[union-attr]
    assert set(excluded) == {"Do‘kon R1", "Do‘kon R2"}
    assert "egaga" in excluded["Do‘kon R2"]
    assert "agregat" in str(out.benchmark["rule"])


def test_seasonality_is_estimated_on_macro_residuals(world: AnalyticsContextImpl) -> None:
    """With two full years before the event, a seasonal profile is estimated after the macro drivers; the world has
    no seasonality, so the seasonal term is not supported, and the arithmetic still closes."""
    out = world_event(world, "R3", world_week(115))
    seasonal = factor(out, "seasonality")
    assert seasonal.contribution_log is not None and "p_value" in seasonal.details
    assert seasonal.evidence_state != "supported_by_available_data"
    assert_arithmetic(out)


def test_missing_internal_data_is_listed_with_its_source(world: AnalyticsContextImpl) -> None:
    out = world_event(world, "R5", WORLD.idiosyncratic_week)
    listed = {u["factor"]: u["missing_source"] for u in out.unavailable_variables}
    assert set(listed) >= INTERNAL
    assert all(listed[name] for name in INTERNAL)
    for name in INTERNAL:
        f = factor(out, name)
        assert (
            f.factor_class == "internal"
            and f.evidence_state == "not_evaluated"
            and f.contribution_log is None
        )
    # Inflation and fuel: no source in the snapshot, so not evaluated even when requested.
    out = world_event(world, "R5", WORLD.idiosyncratic_week, drivers=["usd_uzs", "inflation", "fuel"])
    assert factor(out, "inflation").evidence_state == "not_evaluated"
    assert {"inflation", "fuel"} <= {u["factor"] for u in out.unavailable_variables}
    assert factor(out, "wholesale_price").details["reason"] == "so‘ralmagan"


def test_training_ends_before_the_event(world: AnalyticsContextImpl) -> None:
    out = world_event(world, "R5", WORLD.idiosyncratic_week)
    assert out.diagnostics["base_period"] == (WORLD.idiosyncratic_week - timedelta(weeks=1)).isoformat()
    assert out.diagnostics["training_rows"] == 98  # weeks 1..99 minus the lag rows
    assert out.diagnostics["oos_skill"] > 0


def test_displayed_contributions_and_residual_reconcile(world: AnalyticsContextImpl) -> None:
    out = world_event(world, "R5", WORLD.idiosyncratic_week)
    assert out.decomposition_valid
    shown = [f.contribution_log for f in out.factors if f.contribution_log is not None]
    observed = math.log1p(out.observed_change_pct / 100)
    residual = math.log1p(out.residual_change_pct / 100)
    assert abs(reconcile(observed, shown, residual)) <= DECOMPOSITION_TOL  # what the screen shows adds up
    assert abs(out.diagnostics["decomposition_check"]) <= DECOMPOSITION_TOL
    assert out.diagnostics["decomposition_tolerance"] == DECOMPOSITION_TOL


def test_the_stored_sugar_run_passes_the_check() -> None:
    # Run 01a23b39-e950-79b4-975f-a3c7b47b5e89 (SIAT 3780 sugar, 2026-07-01 – 2026-10-01) as stored and displayed:
    # trend, USD/UZS and seasonality contributions, the observed and the residual change.
    shown = [-0.00157462, -0.00512106, -0.03283487]
    observed, residual = math.log1p(-9.420666 / 100), math.log1p(-5.768301 / 100)
    assert abs(reconcile(observed, shown, residual)) <= DECOMPOSITION_TOL
    assert (
        abs(reconcile(observed, shown[1:], residual)) > DECOMPOSITION_TOL
    )  # one contribution short does not


def test_a_shown_contribution_outside_the_model_total_is_not_decomposed(
    world: AnalyticsContextImpl, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = Explainer._internal_and_competition

    def with_a_stray_contribution(self: Explainer, *args: Any, **kwargs: Any) -> None:
        original(self, *args, **kwargs)
        self.factors["supply_change"] = _Factor(
            "supply_change", "competition", "consistent_with_available_data", 0.01, 0.001, {}
        )

    monkeypatch.setattr(Explainer, "_internal_and_competition", with_a_stray_contribution)
    out = world_event(world, "R5", WORLD.idiosyncratic_week)
    assert out.decomposition_valid is False
    assert out.limitations[0].startswith(
        "Narx o‘zgarishi tarkibiy qismlarga ajratilmadi: ko‘rsatilgan hissalar va qoldiq kuzatilgan o‘zgarishga teng emas"
    )
    assert abs(out.diagnostics["decomposition_check"]) > DECOMPOSITION_TOL


def test_prices_in_the_event_window_do_not_change_the_model(
    world: AnalyticsContextImpl, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No temporal leakage (directive 14 §12): the model, the expected change, its band and every contribution come
    only from data before the event; prices inside the window move only the observed change and the residual."""
    plain = world_event(world, "R5", WORLD.idiosyncratic_week)
    original = Explainer._series
    loaded: list[ObsSeries] = []

    def scaled(self: Explainer, *args: Any, **kwargs: Any) -> ObsSeries:
        series = original(self, *args, **kwargs)
        loaded.append(series)
        first = period_of(self.req.event_start, series.freq)
        factor = np.array([1.5 if p >= first else 1.0 for p in series.periods])
        return dataclasses.replace(series, price=series.price * factor)

    monkeypatch.setattr(Explainer, "_series", scaled)
    moved = world_event(world, "R5", WORLD.idiosyncratic_week)
    assert max(loaded[0].periods) <= WORLD.idiosyncratic_week + timedelta(
        days=6
    )  # nothing after the event loads
    assert moved.observed_change_pct > plain.observed_change_pct + 40  # the window's prices did change
    assert moved.expected_change_pct == pytest.approx(plain.expected_change_pct, abs=1e-9)
    assert moved.prediction_interval == plain.prediction_interval
    assert [f.contribution_log for f in moved.factors] == [f.contribution_log for f in plain.factors]
    for key in ("training_rows", "oos_rmse", "null_oos_rmse", "lags", "base_period"):
        assert moved.diagnostics[key] == plain.diagnostics[key], key
    assert moved.attribution_defensible == plain.attribution_defensible


def test_aggregate_series_is_never_an_enterprise(world: AnalyticsContextImpl) -> None:
    out = world_event(world, WORLD.district_aggregate, WORLD.idiosyncratic_week)
    assert any("Agregat" in text for text in out.limitations)
    assert (
        out.benchmark["members"] == []
    )  # only aggregates are comparable with an aggregate, and there is no other


def test_synthetic_inputs_keep_the_synthetic_class(world: AnalyticsContextImpl) -> None:
    out = world_event(world, "R1", WORLD.common_shock_week)
    assert out.context.provenance == Provenance.synthetic_evaluation


def test_single_seller_jump_in_the_registry_fixture(fixture: AnalyticsContextImpl) -> None:
    req = ExplanationRequest(dataset_id=FX.dataset_id, product_key=FX.cement, entity_id=FX.single_jump_seller,
                             price_type="initial_offered", event_start=FX.single_jump_week,
                             event_end=FX.single_jump_week + timedelta(days=6))  # fmt: skip
    out = explain(fixture, req).out
    assert_arithmetic(out)
    assert out.residual_change_pct == pytest.approx(15.0, abs=1.5)
    assert factor(out, "common_market_shock").evidence_state == "contradicted_by_available_data"
    # The registry's synthetic USD rate steps once (week 30): one jump identifies no slope.
    fx = factor(out, "usd_uzs")
    assert fx.evidence_state == "insufficient_evidence" and fx.contribution_log is None


def test_daily_series_with_a_flat_benchmark_uses_the_cross_check(fixture: AnalyticsContextImpl) -> None:
    req = ExplanationRequest(dataset_id="fixture_uzex_daily", product_key="sugar~fx000003", entity_id="E2",
                             price_type="range_min", event_start=date(2025, 3, 31), event_end=date(2025, 4, 4))  # fmt: skip
    out = explain(fixture, req).out
    assert out.diagnostics["freq"] == "day"
    assert out.observed_change_pct == pytest.approx(8.0, abs=1e-6)
    shock = factor(out, "common_market_shock")
    assert shock.evidence_state == "contradicted_by_available_data" and "cross_check" in shock.details


def test_short_history_gives_no_decomposition(fixture: AnalyticsContextImpl) -> None:
    week = FX.common_shock_week
    req = ExplanationRequest(dataset_id=FX.dataset_id, product_key=FX.cement, price_type="initial_offered",
                             event_start=week, event_end=week + timedelta(days=6))  # fmt: skip
    out = explain(fixture, req).out
    assert not out.decomposition_valid
    assert (
        out.expected_change_pct is None
        and out.residual_change_pct is None
        and out.prediction_interval is None
    )
    assert "24" in str(out.diagnostics["reason"])
    assert out.limitations[0].startswith(
        "Narx o‘zgarishi tarkibiy qismlarga ajratilmadi"
    )  # reason stated first
    assert "24" in out.limitations[0]
    assert all(f.contribution_log is None for f in out.factors)
    assert factor(out, "common_market_shock").details["reason"].startswith("bozor qatori")
    # The path still carries the observed steps; nothing expected is drawn without a decomposition.
    assert out.path and out.path[0].observed_log == 0
    assert all(
        s.expected_log is None and s.expected_low_log is None and not s.contributions for s in out.path
    )


def test_real_exchange_series(reference: AnalyticsContextImpl) -> None:
    """Synthetic uzex.uz-shaped S-01, daily minimum: a price change explained with observed-class inputs only."""
    row = (
        reference.duck()
        .execute(
            "WITH s AS (SELECT obs_date, price_value, lag(price_value) OVER (ORDER BY obs_date) AS prev"
            " FROM obs.price_observations WHERE dataset_id = ? AND entity_id = 'uzex-s01' AND price_type = 'range_min')"
            " SELECT obs_date FROM s WHERE prev IS NOT NULL AND price_value <> prev ORDER BY obs_date OFFSET 6 LIMIT 1",
            [UZEX],
        )
        .fetchone()
    )
    assert row is not None
    req = ExplanationRequest(dataset_id=UZEX, product_key="sugar~uzexts2", entity_id="uzex-s01",
                             price_type="range_min", event_start=row[0], event_end=row[0])  # fmt: skip
    out = explain(reference, req).out
    assert out.context.provenance == Provenance.estimated_parameters
    assert abs(out.observed_change_pct) > 0
    fx = factor(out, "usd_uzs")  # three CBU days in the reference seed: no slope is identifiable
    assert fx.evidence_state == "insufficient_evidence" and fx.contribution_log is None
    assert factor(out, "wholesale_price").evidence_state == "not_evaluated"


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"price_type": None}, "price_type_required"),
        ({"product_key": "nope"}, "unknown_product_key"),
        ({"entity_id": "E9"}, "unknown_entity"),
        ({"price_type": "executed"}, "unknown_price_type"),
        ({"event_start": date(2025, 4, 4), "event_end": date(2025, 3, 31)}, "invalid_event_window"),
        ({"event_start": date(2024, 1, 1), "event_end": date(2024, 1, 5)}, "no_observations"),
        ({"event_start": date(2025, 1, 6), "event_end": date(2025, 1, 6)}, "no_pre_event_observation"),
        ({"dataset_id": "missing"}, "unknown_dataset"),
    ],
)
def test_requests_that_cannot_be_explained_are_422(
    fixture: AnalyticsContextImpl, kwargs: dict, code: str
) -> None:
    base = {"dataset_id": "fixture_uzex_daily", "product_key": "sugar~fx000003", "entity_id": "E2",
            "price_type": "range_min", "event_start": date(2025, 3, 31), "event_end": date(2025, 4, 4)}  # fmt: skip
    with pytest.raises(UnprocessableData) as err:
        explain(fixture, ExplanationRequest(**(base | kwargs)))
    assert err.value.code == code


@pytest.mark.parametrize(
    ("contribution", "se", "observed", "state", "minor"),
    [
        (0.05, 0.01, 0.06, "supported_by_available_data", None),
        (-0.05, 0.01, -0.06, "supported_by_available_data", None),  # signs are aligned with the move
        (
            0.0061,
            0.001,
            0.06,
            "supported_by_available_data",
            None,
        ),  # lo > 0 and c just above 10 % of the move
        (
            0.0059,
            0.001,
            0.06,
            "consistent_with_available_data",
            0.0059 / 0.06,
        ),  # just below: a minor contribution
        (
            0.004,
            0.001,
            0.10,
            "consistent_with_available_data",
            0.04,
        ),  # significant on the move's side, but small
        (-0.004, 0.001, -0.10, "consistent_with_available_data", 0.04),
        (0.03, 0.02, 0.06, "consistent_with_available_data", None),  # interval includes 0, point material
        (
            0.001,
            0.001,
            0.06,
            "consistent_with_available_data",
            0.001 / 0.06,
        ),  # interval includes 0, point small
        (-0.03, 0.01, 0.06, "contradicted_by_available_data", None),  # wholly on the other side
        (-0.01, 0.005, 0.06, "contradicted_by_available_data", None),  # hi just below 0
        (-0.01, 0.0052, 0.06, "insufficient_evidence", None),  # hi just above 0, c < 0
        (-0.01, 0.03, 0.06, "insufficient_evidence", None),
        (
            0.05,
            0.01,
            0.002,
            "contradicted_by_available_data",
            None,
        ),  # predicts a material move that did not happen
        (0.002, 0.003, 0.001, "consistent_with_available_data", None),  # immaterial move: no share of it
    ],
)
def test_evidence_state_rule(
    contribution: float, se: float, observed: float, state: str, minor: float | None
) -> None:
    assert evidence_state(contribution, se, observed) == state
    share = minor_contribution(contribution, se, observed)
    assert share == (None if minor is None else pytest.approx(minor, abs=1e-12))
