"""Single-series and market-structure screens on constructed inputs, and the full cartel-screening computation on
the shared fixture snapshot (ground truth in xray.warehouse.testing)."""

from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd
from test_signals_residual_parallel import START, weekly_frame

from xray.modules.screening.signals import screens
from xray.modules.screening.signals.screening_run import compute, signal_key
from xray.warehouse.access import AnalyticsContextImpl
from xray.warehouse.testing import CEMENT, DATASET, FLOUR, TRUTH


def test_single_jump_one_signal_with_reversal_noted() -> None:
    rng = np.random.default_rng(2)
    log_prices = {f"S{i}": np.log(500.0) + rng.normal(0, 0.003, 30) for i in range(5)}
    log_prices["S0"][15] += np.log(1.2)  # +20 % for one week, back the week after
    log_prices["S1"][20:] += np.log(1.15)  # +15 % that stays
    hits = screens.single_jumps(weekly_frame(log_prices))
    by_seller = {h.entities[0]["entity_id"]: h for h in hits}
    assert set(by_seller) == {"S0", "S1"}
    s0, s1 = by_seller["S0"], by_seller["S1"]
    assert s0.selected_date == START + timedelta(weeks=15) and s0.direction == "up"
    assert s0.metrics["reversal"]["week"] == (START + timedelta(weeks=16)).isoformat()
    assert s0.period_end == START + timedelta(weeks=16)
    assert s1.metrics["reversal"] is None and s1.period_end == s1.period_start
    assert (
        sum(1 for h in hits if h.entities[0]["entity_id"] == "S0") == 1
    )  # the reversal is not a second signal


def test_common_moves_below_the_jump_threshold_are_not_jumps() -> None:
    log_prices = {f"S{i}": np.log(500.0) + np.r_[np.zeros(15), np.full(15, np.log(1.08))] for i in range(5)}
    assert screens.single_jumps(weekly_frame(log_prices)) == []


def _market_week(cv: list[float]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "product_key": "p",
            "week": [START + timedelta(weeks=i) for i in range(len(cv))],
            "seller_cv": cv,
            "sellers": 6,
        }
    )


def test_dispersion_drop_merges_consecutive_weeks() -> None:
    cv = [0.10 + 0.002 * (i % 3) for i in range(20)] + [0.03, 0.04, 0.10, 0.10]
    hits = screens.dispersion_drops(_market_week(cv))
    assert len(hits) == 1
    h = hits[0]
    assert (h.period_start, h.period_end) == (START + timedelta(weeks=20), START + timedelta(weeks=21))
    assert h.selected_date == START + timedelta(weeks=20) and h.metrics["weeks"] == 2
    assert screens.dispersion_drops(_market_week(cv[:11] + [0.01])) == []  # 11 weeks of history, 12 needed


def _seller_week(values: dict[str, list[float]], **cols: list[float]) -> pd.DataFrame:
    rows = []
    for seller, series in values.items():
        for i, v in enumerate(series):
            rows.append(
                {
                    "product_key": "p",
                    "seller_inn": seller,
                    "week": START + timedelta(weeks=i),
                    "deals": 2,
                    "value_uzs": v,
                    "buyers": cols.get("buyers", [3.0] * len(series))[i],
                    "closed_at_start_share": cols.get("closed", [0.3] * len(series))[i],
                }
            )
    return pd.DataFrame(rows)


def test_concentration_needs_level_and_rise_over_six_full_months() -> None:
    weeks = 52
    even = {f"S{i}": [100.0] * weeks for i in range(5)}  # HHI 2000
    shift = {k: list(v) for k, v in even.items()}
    for w in range(40, weeks):  # from October: S0 takes most of the value
        shift["S0"][w] = 600.0
    hits = screens.concentration(_seller_week(shift))
    assert len(hits) == 1 and hits[0].entities[0]["entity_id"] == "S0"
    assert hits[0].metrics["peak"]["hhi"] >= screens.HHI_LEVEL
    assert screens.concentration(_seller_week(even)) == []


def test_auction_competition_needs_consecutive_closed_weeks_with_few_buyers() -> None:
    n = 10
    closed = [1.0] * n
    buyers = [1.0] * n
    sw = _seller_week({"S0": [100.0] * n}, closed=closed, buyers=buyers)
    hits = screens.auction_competition(sw)
    assert len(hits) == 1 and hits[0].metrics["windows"] == n - screens.AUCTION_WEEKS + 1
    contested = _seller_week({"S0": [100.0] * n}, closed=closed, buyers=[3.0] * n)
    assert screens.auction_competition(contested) == []
    gappy = sw[sw["week"] != START + timedelta(weeks=2)]
    gappy = gappy[gappy["week"] != START + timedelta(weeks=6)]
    assert screens.auction_competition(gappy) == []  # no four consecutive observed weeks


def test_signal_key_is_stable_and_specific() -> None:
    h = screens.single_jumps(
        weekly_frame(
            {
                "S0": np.log(500.0) + np.r_[np.zeros(12), np.log(1.3), np.zeros(3)],
                "S1": np.full(16, np.log(500.0)),
            }
        )
    )[0]
    assert signal_key(DATASET, h) == signal_key(DATASET, h)
    assert signal_key(DATASET, h) != signal_key("other", h)


def test_fixture_screening_matches_the_ground_truth(sync_ctx: AnalyticsContextImpl) -> None:
    info, signals, stats = compute(sync_ctx, DATASET)
    assert info.provenance.value == "synthetic_evaluation"
    kinds = {(s.hit.kind, s.hit.product_key, s.hit.selected_date) for s in signals}
    jump = [s for s in signals if s.hit.kind == "single_jump"]
    assert [(s.hit.entities[0]["entity_id"], s.hit.selected_date) for s in jump] == [
        (TRUTH.single_jump_seller, TRUTH.single_jump_week)
    ]
    assert (
        jump[0].hit.metrics["reversal"]["week"] == (TRUTH.single_jump_week + timedelta(weeks=1)).isoformat()
    )
    assert jump[0].tier == "info"  # a jump that reverses the next week is noted, not escalated
    sync = sorted(s.hit.selected_date for s in signals if s.hit.kind == "group_sync")
    assert sync == list(TRUTH.group_weeks)
    assert ("repeated_parallel_movement", CEMENT, TRUTH.group_weeks[1]) in kinds
    assert not any(
        s.hit.selected_date == TRUTH.common_shock_week for s in signals if s.hit.kind == "group_sync"
    )
    assert not any(s.hit.product_key == FLOUR for s in signals if s.hit.kind in ("group_sync", "single_jump"))
    similarity = [s for s in signals if s.hit.kind == "price_similarity"]
    assert similarity and all(s.tier == "low" for s in similarity)  # carried by two shared weeks, said so
    ranks = [("high", "medium", "low", "info").index(s.tier) for s in signals]
    assert ranks == sorted(ranks)
    assert stats["by_kind"]["group_sync"] == 2 and stats["independence"] == "not_verified"
    group = next(s for s in signals if s.hit.kind == "group_sync")
    assert group.evidence_count > 0 and group.evidence_ids
    assert {e["entity_id"] for e in group.hit.entities if e["role"] == "group"} == set(TRUTH.group_sellers)
    assert len({s.signal_key for s in signals}) == len(signals)
    _, again, _ = compute(sync_ctx, DATASET)
    assert [s.signal_key for s in again] == [s.signal_key for s in signals]
