"""Structural level breaks in one price series: PELT (ruptures) with an l2 cost on log prices.

screening/stats provides no change-point method yet, so it lives here. The penalty is beta * sigma^2 * ln(n), a
BIC-style choice, where sigma is a robust noise scale of the log series (MAD of first differences / 0.6745 / sqrt 2)
floored at `sigma_floor_pct`, because exchange prices often stay exactly flat for weeks (MAD = 0) and a zero penalty
would split at every observation. A break is reported only when the level shift between the adjacent segments is at
least `min_shift_pct`: shift = 100 * (exp(mean log after - mean log before) - 1), a ratio of geometric means."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import ruptures as rpt


@dataclass(frozen=True)
class Break:
    index: int  # first point of the new segment
    before_start: int  # first point of the segment before the break
    after_end: int  # last point of the segment after the break
    shift_pct: float
    level_before: float  # geometric mean price of the segment before
    level_after: float


def robust_sigma(log_prices: np.ndarray) -> float:
    diffs = np.diff(log_prices)
    if diffs.size == 0:
        return 0.0
    mad = float(np.median(np.abs(diffs - np.median(diffs))))
    return mad / 0.6745 / math.sqrt(2)


def detect_breaks(
    prices: list[float],
    *,
    penalty_beta: float,
    sigma_floor_pct: float,
    min_segment_obs: int,
    min_observations: int,
    min_shift_pct: float,
) -> tuple[list[Break], dict[str, float]]:
    """Breaks in order; also returns the penalty and the sigma used (for the method record)."""
    n = len(prices)
    if n < max(min_observations, 2 * min_segment_obs):
        return [], {"n": n}
    log_prices = np.log(np.asarray(prices, dtype=float))
    sigma = max(robust_sigma(log_prices), sigma_floor_pct / 100.0)
    penalty = penalty_beta * sigma**2 * math.log(n)
    ends = rpt.Pelt(model="l2", min_size=min_segment_obs, jump=1).fit(log_prices.reshape(-1, 1)).predict(pen=penalty)
    bounds = [0, *ends]
    breaks: list[Break] = []
    for k in range(1, len(bounds) - 1):
        a, b, c = bounds[k - 1], bounds[k], bounds[k + 1]
        before = float(np.mean(log_prices[a:b]))
        after = float(np.mean(log_prices[b:c]))
        shift = 100.0 * (math.exp(after - before) - 1.0)
        if abs(shift) >= min_shift_pct:
            breaks.append(
                Break(
                    index=b,
                    before_start=a,
                    after_end=c - 1,
                    shift_pct=shift,
                    level_before=math.exp(before),
                    level_after=math.exp(after),
                )
            )
    return breaks, {"n": n, "sigma": sigma, "penalty": penalty}
