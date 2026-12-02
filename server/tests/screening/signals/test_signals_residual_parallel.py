"""residual_correlation and repeated_parallel_movements: pure cores on constructed weekly frames, and the services on
the shared fixture snapshot (ground truth in xray.warehouse.testing)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd
import pytest

from xray.contracts.analytics import ParallelMovementsRequest, ResidualCorrelationRequest
from xray.contracts.results import AnalyticResult
from xray.modules.screening.signals.exchange_sync import FRAME_COLUMNS, detect_weekly_sync
from xray.modules.screening.signals.grouping import Thresholds
from xray.modules.screening.signals.ownership import build_view
from xray.modules.screening.signals.parallel import build_episodes, link_repetitions
from xray.modules.screening.signals.residual import (
    benjamini_hochberg,
    circular_shift_test,
    residual_pairs,
)
from xray.modules.screening.signals.service import repeated_parallel_movements, residual_correlation
from xray.warehouse.access import AnalyticsContextImpl
from xray.warehouse.testing import CEMENT, DATASET, FLOUR, TRUTH

START = date(2024, 1, 1)


def weekly_frame(
    log_prices: dict[str, np.ndarray], product: str = "p", missing: dict[str, set[int]] | None = None
) -> pd.DataFrame:
    """FRAME_COLUMNS rows from weekly log price paths; `missing` weeks have no row (a gap, never a zero move)."""
    rows = []
    for seller, path in log_prices.items():
        prev = None
        for w, lp in enumerate(path):
            if w in (missing or {}).get(seller, set()):
                continue
            week = START + timedelta(weeks=w)
            price = float(np.exp(lp))
            if prev is None:
                rows.append([product, seller, week, None, False, None, None, price, 2])
            else:
                pw, pp = prev
                consecutive = (week - pw).days == 7
                rows.append([product, seller, week, pw, consecutive, float(np.log(price / pp)), pp, price, 2])
            prev = (week, price)
    return pd.DataFrame(rows, columns=list(FRAME_COLUMNS))


def paths(n_weeks: int, sellers: int, seed: int, pair_sd: float = 0.0) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)
    market = np.cumsum(rng.normal(0.002, 0.02, n_weeks))  # common market moves, removed by the market median
    shared = np.cumsum(rng.normal(0.0, pair_sd, n_weeks)) if pair_sd else np.zeros(n_weeks)
    out = {}
    for i in range(sellers):
        own = np.cumsum(rng.normal(0.0, 0.01, n_weeks))
        out[f"S{i + 1}"] = np.log(1000.0) + market + own + (shared if i < 2 else 0.0)
    return out


def rows_of(result: AnalyticResult, name: str) -> list[dict[str, Any]]:
    t = next(t for t in result.tables if t.name == name)
    names = [c.name for c in t.columns]
    return [dict(zip(names, r, strict=True)) for r in t.rows]


# ------------------------------------------------------------------------------------------------ residual: cores


def test_circular_shift_p_floor_and_alignment() -> None:
    rng = np.random.default_rng(0)
    x = rng.normal(size=30)
    rho, p_exact, p_value, shifts = circular_shift_test(x, x.copy(), 499, rng)
    assert rho == pytest.approx(1.0) and shifts == 29
    assert (
        p_exact == pytest.approx(1 / 30) and p_value < 1e-6
    )  # the rank floor is 1/n; the normal tail is not
    rho, p_exact, p_value, shifts = circular_shift_test(x, rng.normal(size=30), 499, rng)
    assert p_exact > 1 / 30 and p_value > 1e-3
    x = rng.normal(size=600)
    *_, shifts = circular_shift_test(x, x.copy(), 99, rng)
    assert shifts == 99  # sampled distinct shifts when n - 1 exceeds the requested count
    rho, _, _, shifts = circular_shift_test(np.ones(10), rng.normal(size=10), 99, rng)
    assert np.isnan(rho) and shifts == 0


def test_benjamini_hochberg_matches_the_step_up_rule() -> None:
    q = benjamini_hochberg(np.array([0.01, 0.04, 0.03, 0.2]))
    # sorted p: 0.01, 0.03, 0.04, 0.2 -> p*m/rank: 0.04, 0.06, 0.0533, 0.2 -> running minimum from the top
    assert q.tolist() == pytest.approx([0.04, 0.0533333, 0.0533333, 0.2])


def test_pair_with_shared_component_is_flagged_and_common_moves_are_not() -> None:
    frame = weekly_frame(paths(80, 8, seed=3, pair_sd=0.02))
    out = residual_pairs(frame, build_view([], [], None), min_overlap=26, permutations=499, fdr=0.05)
    flagged = [(p.unit_a, p.unit_b) for p in out.pairs if p.flagged]
    assert flagged == [("S1", "S2")]
    assert len(out.pairs) == 28  # every pair of 8 units tested once

    quiet = residual_pairs(
        weekly_frame(paths(80, 8, seed=3)),
        build_view([], [], None),
        min_overlap=26,
        permutations=499,
        fdr=0.05,
    )
    assert not any(p.flagged for p in quiet.pairs)  # the market moves alone flag nothing


def test_verified_owner_link_merges_the_pair_into_one_unit() -> None:
    frame = weekly_frame(paths(80, 8, seed=3, pair_sd=0.02))
    view = build_view(sorted(frame["seller_inn"].unique()), [("S1", "S2", "subsidiary")], None)
    out = residual_pairs(frame, view, min_overlap=26, permutations=499, fdr=0.05)
    units = {p.unit_a for p in out.pairs} | {p.unit_b for p in out.pairs}
    assert len(units) == 7 and not any(p.flagged for p in out.pairs)


def test_missing_weeks_break_returns_and_short_pairs_are_counted() -> None:
    log_prices = paths(40, 5, seed=4)
    frame = weekly_frame(log_prices, missing={"S5": set(range(5, 30))})
    out = residual_pairs(frame, build_view([], [], None), min_overlap=26, permutations=99, fdr=0.05)
    assert all("S5" not in (p.unit_a, p.unit_b) for p in out.pairs)
    assert out.short_pairs == 0  # S5 has too few weeks to be eligible at all
    assert len(out.pairs) == 6


# ------------------------------------------------------------------------------------------------ parallel: cores


def _sync_paths(missing_between: bool) -> pd.DataFrame:
    n = 30
    log_prices = {f"S{i + 1}": np.log(1000.0) + np.zeros(n) for i in range(8)}
    rng = np.random.default_rng(1)
    for s in log_prices:
        log_prices[s] = log_prices[s] + rng.normal(0, 0.001, n)
    for s in ("S1", "S2", "S3"):
        log_prices[s][10:] += np.log(1.06)  # group move in week 10
        log_prices[s][14:] += np.log(1.05)  # again in week 14
    missing = {s: {11, 12, 13} for s in ("S1", "S2", "S3")} if missing_between else None
    return weekly_frame(log_prices, missing=missing)


def test_repetition_needs_an_observed_quiet_week() -> None:
    t = Thresholds()
    for missing, repeated in ((False, True), (True, False)):
        frame = _sync_paths(missing)
        view = build_view(sorted(frame["seller_inn"].unique()), [], None)
        events = detect_weekly_sync(frame, t, view)
        episodes = build_episodes(events, t)
        link_repetitions(episodes, events, frame, view, t, repeat_window_weeks=8)
        if (
            not repeated
        ):  # no valid move in weeks 11-13 and none at week 14 (the return after a gap is not valid)
            assert all(not e.repeated for e in episodes)
            continue
        assert [(e.start, e.units) for e in episodes] == [
            (START + timedelta(weeks=10), ("S1", "S2", "S3")),
            (START + timedelta(weeks=14), ("S1", "S2", "S3")),
        ]
        second = episodes[1]
        assert second.repeats == 1 and second.chain_position == 2
        assert second.quiet_weeks == [START + timedelta(weeks=w) for w in (11, 12, 13)]


def test_outside_the_window_is_not_a_repetition() -> None:
    t = Thresholds()
    frame = _sync_paths(False)
    view = build_view(sorted(frame["seller_inn"].unique()), [], None)
    events = detect_weekly_sync(frame, t, view)
    episodes = build_episodes(events, t)
    link_repetitions(episodes, events, frame, view, t, repeat_window_weeks=3)
    assert len(episodes) == 2 and not episodes[1].repeated


# ---------------------------------------------------------------------------------------- services on the fixture


def test_fixture_weeks_40_and_48_form_a_repeated_episode(sync_ctx: AnalyticsContextImpl) -> None:
    result = repeated_parallel_movements(
        sync_ctx, ParallelMovementsRequest(dataset_id=DATASET, product_key=[CEMENT])
    )
    episodes = rows_of(result, "episodes")
    assert [(e["start_week"], e["units"]) for e in episodes] == [
        (TRUTH.group_weeks[0].isoformat(), ",".join(TRUTH.group_sellers)),
        (TRUTH.group_weeks[1].isoformat(), ",".join(TRUTH.group_sellers)),
    ]
    assert episodes[1]["repeats_episode"] == episodes[0]["episode_id"] and episodes[1]["chain_position"] == 2
    assert (TRUTH.group_weeks[0] + timedelta(weeks=1)).isoformat() in episodes[1]["quiet_weeks"]
    facts = {f.name: f.value for f in result.facts}
    assert facts["repeated_episodes"] == 1
    assert result.context.provenance.value == "synthetic_evaluation"


def test_fixture_flour_and_common_shock_produce_no_episode(sync_ctx: AnalyticsContextImpl) -> None:
    flour = repeated_parallel_movements(
        sync_ctx, ParallelMovementsRequest(dataset_id=DATASET, product_key=[FLOUR])
    )
    assert rows_of(flour, "episodes") == [] and not flour.eligibility.eligible
    cement = rows_of(
        repeated_parallel_movements(
            sync_ctx, ParallelMovementsRequest(dataset_id=DATASET, product_key=[CEMENT])
        ),
        "episodes",
    )
    assert TRUTH.common_shock_week.isoformat() not in {e["start_week"] for e in cement}


def test_fixture_residual_correlation_is_deterministic_and_bounded(sync_ctx: AnalyticsContextImpl) -> None:
    req = ResidualCorrelationRequest(dataset_id=DATASET, product_key=[CEMENT], permutations=99)
    a, b = residual_correlation(sync_ctx, req), residual_correlation(sync_ctx, req)
    pairs = rows_of(a, "pairs")
    assert pairs == rows_of(b, "pairs")
    assert len(pairs) == 28  # 8 cement sellers (S7's gap leaves enough common weeks)
    assert all(0 <= p["p_value"] <= 1 and 0 <= p["q_value"] <= 1 and p["p_exact"] >= 1 / 70 for p in pairs)
    facts = {f.name: f.value for f in a.facts}
    assert facts["pairs_tested"] == 28 and facts["min_attainable_p"] > 0
    flagged = [p for p in pairs if p["flagged"]]
    group_pairs = {
        frozenset(x) for x in [TRUTH.group_sellers[:2], TRUTH.group_sellers[1:], TRUTH.group_sellers[::2]]
    }
    assert {frozenset((p["unit_a"], p["unit_b"])) for p in flagged} == group_pairs
    # ... and the diagnostic shows why: the two shared group moves (weeks 40 and 48) carry the correlation
    for p in flagged:
        assert p["influential_weeks"] == ",".join(w.isoformat() for w in TRUTH.group_weeks)
        assert p["rho"] > 0.9 and abs(p["rho_without_influential"]) < 0.5


def test_unknown_product_is_ineligible(sync_ctx: AnalyticsContextImpl) -> None:
    result = residual_correlation(
        sync_ctx, ResidualCorrelationRequest(dataset_id=DATASET, product_key=["nope"])
    )
    assert not result.eligibility.eligible and "nope" in result.eligibility.reasons[0]
