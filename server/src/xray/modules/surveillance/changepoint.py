"""Structural level breaks in one daily surveillance series, through the shared change-point method of
`xray.modules.screening.stats` (PELT with a piecewise-linear cost on log price, Hampel filter for isolated spikes, BIC
penalty 3·σ̂²·ln n, immaterial breaks pruned; method `pelt_piecewise_linear`). This adapter only turns the series'
observed days into that method's input (business-day index, so gaps stay visible and nothing is filled) and reports
each kept break whose level jump is at least `min_shift_pct`: shift = 100 * (exp(jump) - 1), where the jump is the new
segment's line minus the old segment's line at the break."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

import numpy as np

from xray.contracts.analytics import Freq, PriceMeasure
from xray.modules.screening.stats import robust
from xray.modules.screening.stats.common import DealFilter
from xray.modules.screening.stats.methods import PELT
from xray.modules.screening.stats.series import PeriodSeries
from xray.modules.screening.stats.structural import analyse_series

METHOD_REF = f"{PELT.method_id} {PELT.version}"


@dataclass(frozen=True)
class Break:
    index: int  # first point of the new segment
    before_start: int  # first point of the segment before the break
    after_end: int  # last point of the segment after the break
    shift_pct: float
    level_before: float  # the old segment's fitted price at the break
    level_after: float  # the new segment's fitted price at the break


def detect_breaks(
    dates: list[date],
    prices: list[float],
    entity_id: str,
    product_key: str,
    *,
    min_segment_obs: int,
    min_observations: int,
    min_shift_pct: float,
) -> tuple[list[Break], dict[str, float]]:
    """Breaks in order, and the method's sigma and penalty (for the signal's threshold record)."""
    n = len(prices)
    if n < max(min_observations, 2 * min_segment_obs):
        return [], {"n": n}
    series = PeriodSeries(
        product_key=product_key,
        seller_inn=entity_id,
        freq=Freq.day,
        measure=PriceMeasure.unit_price,
        periods=list(dates),
        price=np.asarray(prices, dtype=float),
        deals=np.ones(n, dtype=np.int64),
        filter=DealFilter("", []),
    )
    analysis = analyse_series(series, "pelt", min_segment_obs)
    if isinstance(analysis, str):
        return [], {"n": n}
    fits = analysis.fits
    breaks: list[Break] = []
    for before, after in zip(fits[:-1], fits[1:], strict=True):
        t_break = float(series.index[after.start])
        jump, _ = robust.shift_size(before, after, t_break, min_segment_obs)
        shift = 100.0 * (math.exp(jump) - 1.0)
        if abs(shift) >= min_shift_pct:
            breaks.append(
                Break(
                    index=after.start,
                    before_start=before.start,
                    after_end=after.end - 1,
                    shift_pct=shift,
                    level_before=math.exp(before.at(t_break)),
                    level_after=math.exp(after.at(t_break)),
                )
            )
    return breaks, {"n": n, "sigma": analysis.sigma, "penalty": analysis.penalty or 0.0}
