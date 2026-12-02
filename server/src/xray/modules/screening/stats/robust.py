"""Pure numerical routines of the statistical screens (no I/O, deterministic, unit-tested on their own).

Conventions: inputs are float arrays; NaN marks a missing value (a gap or the first period). Outputs never carry
infinities; the services convert NaN to null at the wire."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import ruptures as rpt
from ruptures.base import BaseCost

MAD_SCALE = 1.4826  # 1 / Phi^-1(0.75): makes the MAD a consistent estimate of sigma under normality
NORMAL_Q3 = 0.6745  # Phi^-1(0.75)
NORMAL_IQR = 1.349  # interquartile range of N(0, 1)
MATERIAL_LOG_CHANGE = (
    0.05  # minimum |deviation| of a log return to count (about 5 %), as in the team detector spec
)
MATERIAL_SHIFT = 0.01  # minimum sustained shift of the price path at a structural change (about 1 %)
MIN_GLOBAL_RETURNS = 12  # robust_z / iqr: median and MAD of fewer returns are too unstable
MIN_WINDOW_RETURNS = 8  # rolling_mad: never fewer valid returns than this in a trailing window
SIGMA_FLOOR = (
    0.001  # lower bound of the noise scale (log units) so that a constant series keeps a positive penalty
)
PELT_PARAMS_PER_SEGMENT = 2  # intercept and slope
HAMPEL_THRESHOLD = 3.5
CUSUM_K = 0.5  # reference value in sigma units: tuned to a one-sigma shift in the mean return
CUSUM_H = (
    5.0  # decision interval: two-sided in-control ARL about 465 periods under normality (Montgomery 9.1)
)


def mad(values: np.ndarray) -> float:
    """Median absolute deviation from the median (unscaled)."""
    if values.size == 0:
        return math.nan
    return float(np.median(np.abs(values - np.median(values))))


def robust_scale(values: np.ndarray) -> float:
    return MAD_SCALE * mad(values)


def iqr_multiplier(threshold: float) -> float:
    """Tukey fence multiplier that matches a robust-z threshold under normality.

    Q3 + c * IQR = sigma * (0.6745 + 1.349 c); setting it equal to threshold * sigma gives
    c = (threshold - 0.6745) / 1.349. threshold 2.698 is Tukey's classic c = 1.5."""
    return (threshold - NORMAL_Q3) / NORMAL_IQR


@dataclass
class ReturnFlags:
    """Evaluation of each log return of a series against its bounds (log units)."""

    center: np.ndarray
    scale: np.ndarray
    lower: np.ndarray
    upper: np.ndarray
    score: np.ndarray
    window_n: np.ndarray
    evaluated: np.ndarray
    flag: np.ndarray

    @classmethod
    def empty(cls, n: int) -> ReturnFlags:
        nan = np.full(n, np.nan)
        return cls(
            center=nan.copy(),
            scale=nan.copy(),
            lower=nan.copy(),
            upper=nan.copy(),
            score=nan.copy(),
            window_n=np.zeros(n, dtype=np.int64),
            evaluated=np.zeros(n, dtype=bool),
            flag=np.zeros(n, dtype=bool),
        )


def _score(deviation: float, scale: float) -> float:
    return deviation / scale if scale > 0 else math.nan


def robust_z_flags(returns: np.ndarray, threshold: float, floor: float = MATERIAL_LOG_CHANGE) -> ReturnFlags:
    """Global robust z on log returns: |r - median| >= max(floor, threshold * 1.4826 * MAD)."""
    out = ReturnFlags.empty(len(returns))
    valid = np.isfinite(returns)
    sample = returns[valid]
    if sample.size < MIN_GLOBAL_RETURNS:
        return out
    center = float(np.median(sample))
    scale = robust_scale(sample)
    bound = max(floor, threshold * scale)
    for i in np.flatnonzero(valid):
        deviation = float(returns[i] - center)
        out.center[i], out.scale[i] = center, scale
        out.lower[i], out.upper[i] = center - bound, center + bound
        out.score[i] = _score(deviation, scale)
        out.window_n[i] = sample.size
        out.evaluated[i] = True
        out.flag[i] = abs(deviation) >= bound
    return out


def iqr_flags(returns: np.ndarray, threshold: float, floor: float = MATERIAL_LOG_CHANGE) -> ReturnFlags:
    """Tukey fences on log returns with the multiplier matched to `threshold`, plus the materiality floor."""
    out = ReturnFlags.empty(len(returns))
    valid = np.isfinite(returns)
    sample = returns[valid]
    if sample.size < MIN_GLOBAL_RETURNS:
        return out
    q1, center, q3 = (float(v) for v in np.percentile(sample, [25, 50, 75]))
    spread = q3 - q1
    c = iqr_multiplier(threshold)
    lower = min(q1 - c * spread, center - floor)
    upper = max(q3 + c * spread, center + floor)
    scale = spread / NORMAL_IQR
    for i in np.flatnonzero(valid):
        value = float(returns[i])
        out.center[i], out.scale[i] = center, scale
        out.lower[i], out.upper[i] = lower, upper
        out.score[i] = _score(value - center, scale)
        out.window_n[i] = sample.size
        out.evaluated[i] = True
        out.flag[i] = value < lower or value > upper
    return out


def min_window_returns(window: int) -> int:
    """A trailing window counts only with at least half its periods holding a valid return (the team spec asks for
    14 of 28 days), and never fewer than MIN_WINDOW_RETURNS."""
    return max(MIN_WINDOW_RETURNS, math.ceil(window / 2))


def rolling_mad_flags(
    returns: np.ndarray,
    index: np.ndarray,
    window: int,
    threshold: float,
    floor: float = MATERIAL_LOG_CHANGE,
) -> ReturnFlags:
    """Rolling MAD on log returns over the trailing `window` calendar periods, excluding the current one.

    r_t is flagged when |r_t - m| >= max(floor, threshold * 1.4826 * MAD) with m and MAD from the window. The current
    point never enters its own reference distribution, so a jump cannot mask itself."""
    out = ReturnFlags.empty(len(returns))
    needed = min_window_returns(window)
    for i in range(len(returns)):
        if not math.isfinite(returns[i]):
            continue
        lo = int(np.searchsorted(index, index[i] - window, side="left"))
        hi = int(np.searchsorted(index, index[i], side="left"))  # strictly earlier periods only
        sample = returns[lo:hi]
        sample = sample[np.isfinite(sample)]
        out.window_n[i] = sample.size
        if sample.size < needed:
            continue
        center = float(np.median(sample))
        scale = robust_scale(sample)
        bound = max(floor, threshold * scale)
        deviation = float(returns[i] - center)
        out.center[i], out.scale[i] = center, scale
        out.lower[i], out.upper[i] = center - bound, center + bound
        out.score[i] = _score(deviation, scale)
        out.evaluated[i] = True
        out.flag[i] = abs(deviation) >= bound
    return out


# ------------------------------------------------------------------------------------------ change points


def noise_sigma(log_level: np.ndarray, index: np.ndarray) -> float:
    """Robust noise scale of a level series: 1.4826 * MAD(first differences) / sqrt(2).

    Differences of adjacent periods remove a smooth trend (its slope sits in the median); the MAD ignores the few
    large differences at genuine breaks and spikes (Killick, Fearnhead and Eckley 2012 scale data this way)."""
    if log_level.size < 3:
        return SIGMA_FLOOR
    steps = np.diff(log_level)
    adjacent = np.diff(index) <= 1
    if adjacent.sum() >= 3:
        steps = steps[adjacent]
    sigma = robust_scale(steps) / math.sqrt(2.0)
    return max(sigma, SIGMA_FLOOR) if math.isfinite(sigma) else SIGMA_FLOOR


def hampel_width(min_segment: int) -> int:
    """Half-width of the Hampel window: removes impulses narrower than a segment, at most 3 periods each side."""
    return max(1, min(3, (min_segment - 1) // 2))


def hampel(
    log_level: np.ndarray, half_width: int, sigma: float, threshold: float = HAMPEL_THRESHOLD
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Hampel identifier: a point farther than max(threshold * sigma, MATERIAL_SHIFT) from the median of its centred
    window is replaced by that median. A running median keeps steps (level shifts) and removes impulses up to
    `half_width` wide. Edge points without a full window are left unchanged.

    Returns (cleaned, replaced mask, local medians)."""
    n = log_level.size
    cleaned = log_level.copy()
    replaced = np.zeros(n, dtype=bool)
    local = np.full(n, np.nan)
    bound = max(threshold * sigma, MATERIAL_SHIFT)
    for i in range(half_width, n - half_width):
        med = float(np.median(log_level[i - half_width : i + half_width + 1]))
        local[i] = med
        if abs(log_level[i] - med) > bound:
            cleaned[i] = med
            replaced[i] = True
    return cleaned, replaced, local


class LinearTrendCost(BaseCost):
    """Segment cost for ruptures: residual sum of squares of an OLS line y = a + b t fitted inside the segment.

    Closed form from cumulative sums, so each evaluation is O(1). Columns of the signal: y, t."""

    model = "linear_trend"
    min_size = 3

    def fit(self, signal: np.ndarray) -> LinearTrendCost:
        self.signal = signal  # ruptures reads the sample count from here
        y = signal[:, 0] - signal[:, 0].mean()
        t = signal[:, 1] - signal[:, 1].mean()

        def cumulative(values: np.ndarray) -> np.ndarray:
            return np.concatenate(([0.0], np.cumsum(values)))

        self._n = cumulative(np.ones_like(y))
        self._t = cumulative(t)
        self._tt = cumulative(t * t)
        self._y = cumulative(y)
        self._ty = cumulative(t * y)
        self._yy = cumulative(y * y)
        return self

    def error(self, start: int, end: int) -> float:
        n = self._n[end] - self._n[start]
        st = self._t[end] - self._t[start]
        sy = self._y[end] - self._y[start]
        sxx = (self._tt[end] - self._tt[start]) - st * st / n
        sxy = (self._ty[end] - self._ty[start]) - st * sy / n
        syy = (self._yy[end] - self._yy[start]) - sy * sy / n
        sse = syy - (sxy * sxy / sxx if sxx > 1e-12 else 0.0)
        return float(max(sse, 0.0))


def bic_penalty(sigma: float, n: int) -> float:
    """BIC penalty per change point for segment-wise lines: (2 parameters + 1 location) * sigma^2 * ln n.

    BIC(K) = SSE/sigma^2 + (3K + 2) ln n, so minimising SSE + K * 3 sigma^2 ln n is the BIC choice of K
    (Schwarz 1978); for a mean-only model the same reasoning gives the familiar 2 sigma^2 ln n."""
    return (PELT_PARAMS_PER_SEGMENT + 1) * sigma * sigma * math.log(max(n, 2))


def pelt_linear(log_level: np.ndarray, index: np.ndarray, min_segment: int, penalty: float) -> list[int]:
    """Exact PELT (ruptures, jump=1) with the piecewise-linear cost. Returns the first position of each new segment."""
    signal = np.column_stack([log_level, index.astype(float)])
    algo = rpt.Pelt(custom_cost=LinearTrendCost(), min_size=min_segment, jump=1).fit(signal)
    breakpoints = algo.predict(pen=penalty)
    return [int(b) for b in breakpoints[:-1]]


@dataclass(frozen=True)
class CusumAlarm:
    position: int  # first position of the new regime (level series index)
    alarm_position: int  # where the statistic crossed h
    direction: int  # +1 up, -1 down
    statistic: float


def page_cusum(z: np.ndarray, k: float = CUSUM_K, h: float = CUSUM_H) -> list[CusumAlarm]:
    """Two-sided tabular CUSUM (Page 1954) on standardized returns z (NaN = no return, skipped).

    The change is dated at the start of the run that produced the alarm (the last time the statistic was zero),
    the usual CUSUM estimate of the change time; both statistics restart after an alarm."""
    alarms: list[CusumAlarm] = []
    s_up = s_down = 0.0
    start_up = start_down = 0
    for i, value in enumerate(z):
        if not math.isfinite(value):
            continue
        if s_up == 0.0:
            start_up = i
        if s_down == 0.0:
            start_down = i
        s_up = max(0.0, s_up + value - k)
        s_down = max(0.0, s_down - value - k)
        if s_up > h:
            alarms.append(CusumAlarm(start_up, i, 1, s_up))
            s_up = s_down = 0.0
        elif s_down > h:
            alarms.append(CusumAlarm(start_down, i, -1, s_down))
            s_up = s_down = 0.0
    return alarms


def enforce_min_segment(positions: list[int], n: int, min_segment: int) -> list[int]:
    """Keep change points that leave every segment at least `min_segment` long (earliest first)."""
    kept: list[int] = []
    last = 0
    for pos in sorted(set(positions)):
        if pos - last >= min_segment and n - pos >= min_segment:
            kept.append(pos)
            last = pos
    return kept


@dataclass(frozen=True)
class SegmentFit:
    start: int  # first position
    end: int  # exclusive
    intercept: float
    slope: float  # log units per calendar period

    def at(self, t: float) -> float:
        return self.intercept + self.slope * t


def fit_segments(log_level: np.ndarray, index: np.ndarray, breakpoints: list[int]) -> list[SegmentFit]:
    """OLS line per segment on (calendar index, log level); segments come from the change points."""
    edges = [0, *breakpoints, log_level.size]
    fits = []
    for start, end in zip(edges[:-1], edges[1:], strict=True):
        t = index[start:end].astype(float)
        y = log_level[start:end]
        if end - start >= 2 and np.ptp(t) > 0:
            slope, intercept = np.polyfit(t, y, 1)
        else:
            slope, intercept = 0.0, float(np.mean(y))
        fits.append(SegmentFit(start, end, float(intercept), float(slope)))
    return fits


def shift_size(
    before: SegmentFit, after: SegmentFit, t_break: float, min_segment: int
) -> tuple[float, float]:
    """(jump at the break, divergence after min_segment periods), both in log units: the new segment's line minus the
    old segment's line extrapolated. The first captures level shifts, the second trend changes."""
    jump = after.at(t_break) - before.at(t_break)
    later = t_break + min_segment - 1
    return jump, after.at(later) - before.at(later)


def prune_immaterial(
    log_level: np.ndarray, index: np.ndarray, breakpoints: list[int], min_segment: int
) -> tuple[list[int], list[int]]:
    """Drop change points whose sustained shift stays below MATERIAL_SHIFT, the weakest first, refitting each time.

    A low-noise series can make statistically detectable but economically empty breaks (for example the curvature
    of a trend that is linear in levels, seen in logs). Returns (kept, dropped)."""
    kept = sorted(breakpoints)
    dropped: list[int] = []
    while kept:
        fits = fit_segments(log_level, index, kept)
        sizes = [
            max(abs(v) for v in shift_size(a, b, float(index[b.start]), min_segment))
            for a, b in zip(fits[:-1], fits[1:], strict=True)
        ]
        weakest = int(np.argmin(sizes))
        if sizes[weakest] >= MATERIAL_SHIFT:
            break
        dropped.append(kept.pop(weakest))
    return kept, sorted(dropped)


def refine_positions(
    log_level: np.ndarray, index: np.ndarray, candidates: list[tuple[int, int]], min_segment: int
) -> list[int]:
    """Least-squares dating of detected changes: each (lo, hi) search range gets the split that minimises the
    piecewise-linear residual sum of squares between its neighbouring change points (CUSUM detects, LS dates)."""
    cost = LinearTrendCost().fit(np.column_stack([log_level, index.astype(float)]))
    n = log_level.size
    positions = [lo for lo, _ in candidates]
    for k, (lo, hi) in enumerate(candidates):
        left = positions[k - 1] if k > 0 else 0
        right = positions[k + 1] if k + 1 < len(positions) else n
        options = [s for s in range(lo, hi + 1) if s - left >= min_segment and right - s >= min_segment]
        if options:
            positions[k] = min(options, key=lambda s: cost.error(left, s) + cost.error(s, right))
    return positions
