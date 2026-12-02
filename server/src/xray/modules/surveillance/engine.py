"""Pure surveillance logic: series, daily changes, upward episodes and the 30-day swing (no I/O).

Definitions (fixed by xray.contracts.surveillance):
  * A series is dataset x entity x product_key x price_type x unit x market type x contract type. Price types are
    never mixed; range_min and range_max are separate series and are never averaged.
  * A point is one observed day of a series. When a day has several observations, the day's value is the minimum for
    range_min, the maximum for range_max and the median otherwise (not a volume-weighted price); every observation id
    of the day stays attached to the point.
  * A change is measured between consecutive observed points: r = 100 * (P_t / P_prev - 1), abs = P_t - P_prev.
    Trading days in between without an observation are counted as `missing_between`; they are never filled.
  * Episode start = the first increase after the last non-increase; before = the point preceding it;
    R = 100 * (P_end / P_before - 1), never a sum of daily percentages. end = the last increase of the episode.

Episode modes (min_move m: an increase needs r > 0 and r >= m; |r| < m is "below_min" and counts as no move):
  strict            any non-increase ends the episode.
  non_decreasing    no-move changes do not end it; a decrease does.
  flat_interrupted  up to max_flat_run no-move changes in a row are tolerated; one more, or a decrease, ends it.
In both tolerant modes small moves are tolerated only while the price stays within m % of the episode's running high:
a drift of m % or more below it ends the episode (so several below-minimum decreases cannot turn an upward episode
into a fall, and R stays positive).
In every mode a change across more than max_gap_trading_days missing trading days ends the running episode (such a
change may still start a new one, whose missing days are recorded). An episode is `ongoing` when nothing has ended it
by the evaluation date, and the series has at most max_gap_trading_days missing trading days after its last point."""

from __future__ import annotations

import bisect
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from xray.contracts.surveillance import EpisodeMode

ChangeKind = Literal["up", "down", "unchanged", "below_min"]
WEEKDAY_RULE = "weekday_rule"  # calendar basis when no official schedule is stored
EpisodeStatus = Literal["ongoing", "closed"]
HUNDRED = Decimal(100)


@dataclass(frozen=True)
class SeriesKey:
    dataset_id: str
    entity_id: str
    product_key: str
    price_type: str
    unit: str
    market_type: str
    contract_type: str | None
    region_id: str | None = (
        None  # a seller's regional rows are separate series, never a median across regions
    )
    district: str | None = None

    @property
    def key(self) -> str:
        parts = [
            self.dataset_id,
            self.entity_id,
            self.product_key,
            self.price_type,
            self.unit,
            self.market_type,
            self.contract_type or "-",
        ]
        if self.region_id is not None or self.district is not None:
            parts += [self.region_id or "-", self.district or "-"]  # national series keep their shorter key
        return "|".join(parts)


@dataclass(frozen=True)
class DayPoint:
    obs_date: date
    price: Decimal
    observation_ids: tuple[str, ...]


@dataclass
class Series:
    key: SeriesKey
    data_class: str
    entity_label: str
    owner_id: str | None
    owner_verified: bool
    spec_label: str
    price_unit_label: str
    points: list[DayPoint]
    excluded_rows: int = 0  # ineligible rows, and rows with a price <= 0 (never divided by)
    region_label: str | None = None


class TradingCalendar:
    """Trading days of one calendar. Dates outside [start, end] are unknown, never assumed trading or stable."""

    def __init__(self, days: dict[date, bool], basis: str, calendar_id: str | None) -> None:
        self.days = days
        self.basis = basis
        self.calendar_id = calendar_id
        self.trading = sorted(d for d, t in days.items() if t)
        self.start = min(days) if days else None
        self.end = max(days) if days else None

    @classmethod
    def weekday_rule(cls, observed: set[date]) -> TradingCalendar:
        """Fallback when no official schedule is stored: over the observed span, Monday to Friday and every day with an
        observation are trading days. A weekday without any row is therefore *missing*, never non-trading (a public
        holiday is counted as missing too, which overstates gaps rather than hiding them)."""
        if not observed:
            return cls({}, WEEKDAY_RULE, None)
        days: dict[date, bool] = {}
        d, last = min(observed), max(observed)
        while d <= last:
            days[d] = d.weekday() < 5 or d in observed
            d += timedelta(days=1)
        return cls(days, WEEKDAY_RULE, None)

    def is_trading(self, d: date) -> bool | None:
        return self.days.get(d)

    def trading_between(self, a: date, b: date) -> int:
        """Trading days strictly between a and b."""
        if b <= a:
            return 0
        return max(0, bisect.bisect_left(self.trading, b) - bisect.bisect_right(self.trading, a))

    def trading_after(self, a: date, until: date) -> int:
        """Trading days in (a, until]."""
        if until <= a:
            return 0
        return max(0, bisect.bisect_right(self.trading, until) - bisect.bisect_right(self.trading, a))

    def trading_in(self, a: date, b: date) -> list[date]:
        """Trading days in [a, b]."""
        return self.trading[bisect.bisect_left(self.trading, a) : bisect.bisect_right(self.trading, b)]


@dataclass(frozen=True)
class Change:
    index: int  # index of the later point
    obs_date: date
    prev_date: date
    price: Decimal
    prev_price: Decimal
    pct: float
    abs_change: Decimal
    missing_between: int
    kind: ChangeKind


def pct_change(new: Decimal, old: Decimal) -> float:
    return float((new / old - 1) * HUNDRED)


def classify(new: Decimal, old: Decimal, min_move_pct: float) -> ChangeKind:
    if new == old:
        return "unchanged"
    pct = pct_change(new, old)
    if abs(pct) < min_move_pct:
        return "below_min"
    return "up" if pct > 0 else "down"


def compute_changes(points: list[DayPoint], calendar: TradingCalendar, min_move_pct: float) -> list[Change]:
    """One change per pair of consecutive observed points; the kind is classify()'s, with the ratio computed once."""
    changes: list[Change] = []
    kind: ChangeKind
    for i in range(1, len(points)):
        prev, cur = points[i - 1], points[i]
        if cur.price == prev.price:
            pct, kind = 0.0, "unchanged"
        else:
            pct = pct_change(cur.price, prev.price)
            kind = "below_min" if abs(pct) < min_move_pct else ("up" if pct > 0 else "down")
        changes.append(
            Change(
                index=i,
                obs_date=cur.obs_date,
                prev_date=prev.obs_date,
                price=cur.price,
                prev_price=prev.price,
                pct=pct,
                abs_change=cur.price - prev.price,
                missing_between=calendar.trading_between(prev.obs_date, cur.obs_date),
                kind=kind,
            )
        )
    return changes


@dataclass(frozen=True)
class EpisodeParams:
    mode: EpisodeMode = "strict"
    min_move_pct: float = 0.0
    max_gap_trading_days: int = 2
    max_flat_run: int = 2


def resets_episodes(c: Change, params: EpisodeParams) -> bool:
    """After this change find_episodes' state no longer depends on earlier points: a decrease or a gap always ends an
    episode (and a gap followed by an increase starts one at this change), and in strict mode so does any non-increase.
    A bounded load is exact for every episode that starts at or after such a change."""
    return (
        c.kind == "down"
        or c.missing_between > params.max_gap_trading_days
        or (params.mode == "strict" and c.kind != "up")
    )


@dataclass(frozen=True)
class EpisodeSpan:
    before_index: int
    start_index: int
    end_index: int
    before_date: date
    start_date: date
    end_date: date
    before_price: Decimal
    end_price: Decimal
    cumulative_pct: float
    increases: int
    observed_days: int  # points in [start_date, end_date]
    calendar_days: int  # end_date - start_date + 1
    missing_trading_days: int  # trading days in (before_date, end_date] without an observation
    status: EpisodeStatus
    observation_ids: tuple[str, ...]  # the before point and every point of the episode


def find_episodes(
    points: list[DayPoint],
    changes: list[Change],
    calendar: TradingCalendar,
    params: EpisodeParams,
    as_of: date | None = None,
) -> list[EpisodeSpan]:
    """Upward episodes of one series in date order; each change belongs to at most one episode."""
    spans: list[EpisodeSpan] = []
    cur: dict[str, int] | None = None

    def close(state: dict[str, int], status: EpisodeStatus) -> None:
        spans.append(_span(points, changes, state, status))

    for c in changes:
        if cur is not None and c.missing_between > params.max_gap_trading_days:
            close(cur, "closed")
            cur = None
        if c.kind == "up":
            if cur is None:
                cur = {
                    "before": c.index - 1,
                    "start": c.index,
                    "last_up": c.index,
                    "increases": 1,
                    "flat": 0,
                    "high": c.index,
                }
            else:
                cur["last_up"] = c.index
                cur["increases"] += 1
                cur["flat"] = 0
                if c.price > points[cur["high"]].price:
                    cur["high"] = c.index
        elif c.kind == "down":
            if cur is not None:
                close(cur, "closed")
                cur = None
        elif cur is not None:  # unchanged or below the minimum move
            if params.mode == "strict":
                close(cur, "closed")
                cur = None
            else:
                cur["flat"] += 1
                floor = points[cur["high"]].price * (1 - Decimal(str(params.min_move_pct)) / 100)
                drifted = params.min_move_pct > 0 and c.price <= floor
                if drifted or (params.mode == "flat_interrupted" and cur["flat"] > params.max_flat_run):
                    close(cur, "closed")
                    cur = None
    if cur is not None:
        last = points[-1].obs_date
        trailing = calendar.trading_after(last, as_of) if as_of is not None else 0
        close(cur, "ongoing" if trailing <= params.max_gap_trading_days else "closed")
    return spans


def _span(
    points: list[DayPoint], changes: list[Change], s: dict[str, int], status: EpisodeStatus
) -> EpisodeSpan:
    before, start, end = points[s["before"]], points[s["start"]], points[s["last_up"]]
    ids: list[str] = []
    for p in points[s["before"] : s["last_up"] + 1]:
        ids.extend(p.observation_ids)
    return EpisodeSpan(
        before_index=s["before"],
        start_index=s["start"],
        end_index=s["last_up"],
        before_date=before.obs_date,
        start_date=start.obs_date,
        end_date=end.obs_date,
        before_price=before.price,
        end_price=end.price,
        cumulative_pct=pct_change(end.price, before.price),
        increases=s["increases"],
        observed_days=s["last_up"] - s["start"] + 1,
        calendar_days=(end.obs_date - start.obs_date).days + 1,
        missing_trading_days=sum(c.missing_between for c in changes[s["start"] - 1 : s["last_up"]]),
        status=status,
        observation_ids=tuple(ids),
    )


@dataclass(frozen=True)
class RateTable:
    """Reference rate history (percent per year), e.g. the CBU base rate: (effective_from, effective_to, value, url)."""

    rows: tuple[tuple[date, date | None, float, str | None], ...]

    def at(self, d: date) -> tuple[float, date, str | None] | None:
        best: tuple[float, date, str | None] | None = None
        for start, end, value, url in self.rows:
            if start <= d and (end is None or d <= end) and (best is None or start > best[1]):
                best = (value, start, url)
        return best

    @property
    def empty(self) -> bool:
        return not self.rows


@dataclass(frozen=True)
class SwingPoint:
    index: int
    obs_date: date
    ref_index: int
    ref_date: date
    rise_pct: float
    base_rate: float | None  # None: no rate in force on that day (the rule cannot be evaluated)
    rate_effective_from: date | None
    flagged: bool


def sharp_swings(
    points: list[DayPoint], rates: RateTable, window_days: int, max_reference_lag_days: int
) -> list[SwingPoint]:
    """For every point with a reference: rise = 100 * (P_t / P_ref - 1), where P_ref is the last observation on or
    before t - window_days and at most max_reference_lag_days older than that day. Flagged when rise >= the base
    rate in force on t."""
    out: list[SwingPoint] = []
    dates = [p.obs_date for p in points]
    for i, p in enumerate(points):
        target = p.obs_date - timedelta(days=window_days)
        j = bisect.bisect_right(dates, target) - 1
        if j < 0 or (target - dates[j]).days > max_reference_lag_days:
            continue
        rise = pct_change(p.price, points[j].price)
        rate = rates.at(p.obs_date)
        out.append(
            SwingPoint(
                index=i,
                obs_date=p.obs_date,
                ref_index=j,
                ref_date=dates[j],
                rise_pct=rise,
                base_rate=rate[0] if rate else None,
                rate_effective_from=rate[1] if rate else None,
                flagged=rate is not None and rise >= rate[0],
            )
        )
    return out
