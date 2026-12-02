"""Unit and property tests of the pure numerical routines (no snapshot)."""

from __future__ import annotations

import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from xray.modules.screening.stats import robust

SETTINGS = settings(max_examples=60, deadline=None, derandomize=True)


def _returns(seed: int, n: int, sd: float = 0.01) -> np.ndarray:
    rng = np.random.default_rng(seed)
    r = rng.normal(0.002, sd, n)
    r[0] = np.nan
    return r


def _flagger(method: str):  # type: ignore[no-untyped-def]
    def run(r: np.ndarray, k: float) -> robust.ReturnFlags:
        if method == "robust_z":
            return robust.robust_z_flags(r, k)
        if method == "iqr":
            return robust.iqr_flags(r, k)
        return robust.rolling_mad_flags(r, np.arange(r.size), 26, k)

    return run


def test_mad_and_scale_on_known_values() -> None:
    values = np.array([1.0, 2.0, 3.0, 4.0, 100.0])
    assert robust.mad(values) == 1.0
    assert robust.robust_scale(values) == pytest.approx(1.4826)
    assert math.isnan(robust.mad(np.array([])))


def test_iqr_multiplier_matches_tukey_and_normal_quantiles() -> None:
    assert robust.iqr_multiplier(2.698) == pytest.approx(1.5, abs=1e-3)
    # Under N(0,1) the upper fence for threshold k sits at k sigma.
    k = 3.5
    assert 0.6745 + 1.349 * robust.iqr_multiplier(k) == pytest.approx(k)


def test_min_window_returns_follows_half_window_rule() -> None:
    assert robust.min_window_returns(28) == 14  # the team spec: 14 of 28
    assert robust.min_window_returns(26) == 13
    assert robust.min_window_returns(8) == 8  # never fewer than 8


@pytest.mark.parametrize("method", ["robust_z", "iqr", "rolling_mad"])
@SETTINGS
@given(seed=st.integers(0, 10_000), k_low=st.floats(2.0, 10.0), bump=st.floats(0.0, 8.0))
def test_raising_the_threshold_never_adds_flags(method: str, seed: int, k_low: float, bump: float) -> None:
    r = _returns(seed, 80, sd=0.03)
    run = _flagger(method)
    low = run(r, k_low).flag
    high = run(r, min(k_low + bump, 10.0)).flag
    assert not np.any(high & ~low)


@pytest.mark.parametrize("method", ["robust_z", "iqr", "rolling_mad"])
@SETTINGS
@given(seed=st.integers(0, 10_000), k=st.floats(2.0, 10.0))
def test_flags_need_the_materiality_floor(method: str, seed: int, k: float) -> None:
    """Small noise (sd 0.3 %) never produces a flag, whatever the threshold: the 5 % floor guards flat histories."""
    r = _returns(seed, 80, sd=0.003)
    assert not _flagger(method)(r, k).flag.any()


@SETTINGS
@given(seed=st.integers(0, 10_000), i=st.integers(20, 79), value=st.floats(-1.0, 1.0))
def test_rolling_window_excludes_the_current_point(seed: int, i: int, value: float) -> None:
    r = _returns(seed, 80)
    before = robust.rolling_mad_flags(r, np.arange(80), 26, 3.5)
    r2 = r.copy()
    r2[i] = value
    after = robust.rolling_mad_flags(r2, np.arange(80), 26, 3.5)
    assert after.center[i] == before.center[i]
    assert after.scale[i] == before.scale[i]


def test_rolling_window_counts_calendar_periods_and_skips_gaps() -> None:
    r = _returns(1, 40)
    index = np.arange(40)
    index[20:] += 30  # 30 empty periods: the trailing window after the gap is empty
    flags = robust.rolling_mad_flags(r, index, 26, 3.5)
    assert flags.evaluated[19]
    assert not flags.evaluated[20:28].any()


def test_single_jump_is_flagged_with_its_reversal() -> None:
    level = np.log(1_000_000.0) + 0.0015 * np.arange(60)
    level[40] += math.log(1.15)
    r = np.concatenate(([np.nan], np.diff(level)))
    flags = robust.rolling_mad_flags(r, np.arange(60), 26, 3.5)
    assert list(np.flatnonzero(flags.flag)) == [40, 41]


# ---------------------------------------------------------------------------------------------- change points


@SETTINGS
@given(
    n=st.integers(10, 80),
    seed=st.integers(0, 10_000),
    data=st.data(),
)
def test_linear_cost_equals_polyfit_residuals(n: int, seed: int, data: st.DataObject) -> None:
    rng = np.random.default_rng(seed)
    y = np.cumsum(rng.normal(0, 0.01, n)) + 14.0
    t = np.sort(rng.choice(np.arange(5000, 5200), n, replace=False)).astype(float)
    cost = robust.LinearTrendCost().fit(np.column_stack([y, t]))
    start = data.draw(st.integers(0, n - 3))
    end = data.draw(st.integers(start + 3, n))
    coef = np.polyfit(t[start:end], y[start:end], 1)
    sse = float(np.sum((y[start:end] - np.polyval(coef, t[start:end])) ** 2))
    assert cost.error(start, end) == pytest.approx(sse, rel=1e-6, abs=1e-10)


def _planted(seed: int, n: int, at: int, step: float, slope: float = 0.0015, sd: float = 0.004) -> np.ndarray:
    rng = np.random.default_rng(seed)
    y = np.log(2_000_000.0) + slope * np.arange(n) + rng.normal(0, sd, n)
    y[at:] += step
    return y


def _detect(y: np.ndarray, method: str = "pelt", min_segment: int = 8) -> list[int]:
    index = np.arange(y.size)
    sigma = robust.noise_sigma(y, index)
    cleaned, _, _ = robust.hampel(y, robust.hampel_width(min_segment), sigma)
    raw = robust.pelt_linear(cleaned, index, min_segment, robust.bic_penalty(sigma, y.size))
    return robust.prune_immaterial(cleaned, index, raw, min_segment)[0]


@SETTINGS
@given(seed=st.integers(0, 10_000), at=st.integers(12, 48), step=st.sampled_from([-0.06, -0.04, 0.04, 0.06]))
def test_pelt_recovers_a_planted_level_shift(seed: int, at: int, step: float) -> None:
    found = _detect(_planted(seed, 60, at, step))
    assert any(abs(p - at) <= 1 for p in found)


@SETTINGS
@given(seed=st.integers(0, 10_000), scale=st.floats(0.01, 1000.0))
def test_change_points_ignore_the_price_unit(seed: int, scale: float) -> None:
    """Prices in so‘m/kg or so‘m/t give the same breaks: only log changes matter."""
    y = _planted(seed, 60, 30, 0.05)
    assert _detect(y) == _detect(y + math.log(scale))


def test_pelt_false_break_rate_on_smooth_trends_is_low() -> None:
    """BIC is not a zero-error rule: on a smooth trend with Gaussian noise the per-series false-break rate was
    measured at about 2 % for 70 periods (300 simulations; the method description states it). Allow sampling error."""
    false_breaks = sum(bool(_detect(_planted(seed, 70, 0, 0.0))) for seed in range(200))
    assert false_breaks / 200 <= 0.06


def test_hampel_removes_a_spike_and_keeps_a_step() -> None:
    y = _planted(7, 40, 20, 0.05)
    y[10] += 0.15
    cleaned, replaced, _ = robust.hampel(y, 3, robust.noise_sigma(y, np.arange(40)))
    assert replaced[10]
    assert not replaced[19:22].any()
    assert cleaned[25] - cleaned[15] > 0.04


def test_cusum_dates_a_sustained_drift_change_at_its_start() -> None:
    z = np.concatenate(([np.nan], np.zeros(29), np.full(20, 2.0)))
    alarms = robust.page_cusum(z)
    assert alarms and alarms[0].direction == 1 and alarms[0].position == 30
    assert robust.page_cusum(np.zeros(100)) == []


def test_enforce_min_segment_and_pruning() -> None:
    assert robust.enforce_min_segment([3, 10, 12, 40, 47], 50, 8) == [10, 40]
    index = np.arange(40)
    kink = np.log(1000.0) + 0.001 * index
    kink[20:] += 0.0005 * (index[20:] - 20)  # a 0.05 %/period slope change: far below 1 % in 8 periods
    kept, dropped = robust.prune_immaterial(kink, index, [20], 8)
    assert kept == [] and dropped == [20]


def test_noise_sigma_has_a_floor_for_constant_prices() -> None:
    y = np.full(30, math.log(5000.0))
    assert robust.noise_sigma(y, np.arange(30)) == robust.SIGMA_FLOOR
    assert robust.bic_penalty(robust.SIGMA_FLOOR, 30) > 0
