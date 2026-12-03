"""Promotion intelligence (directive 09 §6.5) over one product's observed shelf prices at one entity.

An episode is a maximal run of observed days on promotion. For each episode:
  stated regular price   the regular price the source shows during the promotion
  regular before         the last observed regular shelf price before the episode
  reference price        the mean observed shelf price over the 30 days before the start, promotions included (the
                         PosoKanei reference, docs/research/posokanei-keyvoto.md), with the number of observed days;
                         missing days are not filled
  after                  returned_to_regular: the first regular prices after the end are within the tolerance of the
                         price before the promotion (a promotion ending, not a price increase);
                         structural_increase: they stay above it (the price level moved while the promotion ran);
                         lower_regular, ongoing, or insufficient_after (fewer than AFTER_DAYS regular observations)
Review signals (leads, never legal findings):
  inflated_reference            the stated regular price is above every regular price observed in the 30 days before
  discount_not_below_reference  the promotional price is not below the 30-day reference price
  repeated_discount             promotions on at least half of the observed days of the 90 days to the episode's end,
                                in at least three episodes (a "permanent promotion")
Regular-price changes outside promotions are reported by `regular_changes`, so a structural increase is never read as
a promotion ending and the other way round.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from statistics import median

TOLERANCE = Decimal("0.02")
REFERENCE_DAYS = 30
AFTER_DAYS = 2  # regular observations needed after the end
AFTER_WINDOW = 21
REPEAT_WINDOW = 90
REPEAT_SHARE = Decimal("0.5")
REPEAT_EPISODES = 3
PCT = Decimal("0.1")


@dataclass(frozen=True)
class Point:
    day: date
    shelf_price: Decimal  # the price the shopper pays that day (promotional when on promotion)
    regular_price: Decimal | None  # the regular price as the source states it (also during a promotion)
    on_promotion: bool


@dataclass(frozen=True)
class Episode:
    start: date
    end: date
    days: int
    promo_price: Decimal
    stated_regular: Decimal | None
    regular_before: Decimal | None
    stated_discount_pct: Decimal | None
    reference_price: Decimal | None
    reference_days: int
    discount_vs_reference_pct: Decimal | None
    after: str
    after_price: Decimal | None
    signals: list[str] = field(default_factory=list)


def _pct(base: Decimal, value: Decimal) -> Decimal:
    return ((base - value) / base * 100).quantize(PCT)


def _episodes_raw(points: Sequence[Point]) -> list[list[Point]]:
    runs: list[list[Point]] = []
    current: list[Point] = []
    for p in points:
        if p.on_promotion:
            current.append(p)
        elif current:
            runs.append(current)
            current = []
    if current:
        runs.append(current)
    return runs


def episodes(points: Sequence[Point]) -> list[Episode]:
    ordered = sorted(points, key=lambda p: p.day)
    raw = _episodes_raw(ordered)
    out = []
    for run in raw:
        start, end = run[0].day, run[-1].day
        before = [p for p in ordered if start - timedelta(days=REFERENCE_DAYS) <= p.day < start]
        regular_obs = [p for p in before if not p.on_promotion]
        regular_before = regular_obs[-1].shelf_price if regular_obs else None
        stated = [p.regular_price for p in run if p.regular_price is not None]
        stated_regular = Decimal(median(stated)) if stated else None
        promo = min(p.shelf_price for p in run)
        reference = (sum((p.shelf_price for p in before), Decimal(0)) / len(before)).quantize(Decimal("0.01")) \
            if before else None  # fmt: skip
        after_points = [p for p in ordered if end < p.day <= end + timedelta(days=AFTER_WINDOW)]
        regular_after = [p.shelf_price for p in after_points if not p.on_promotion][:AFTER_DAYS]
        base = regular_before if regular_before is not None else stated_regular
        after_price: Decimal | None = None
        if end == ordered[-1].day:
            after = "ongoing"
        elif len(regular_after) < AFTER_DAYS or base is None:
            after = "insufficient_after"
        else:
            after_price = Decimal(median(regular_after))
            if after_price > base * (1 + TOLERANCE):
                after = "structural_increase"
            elif after_price < base * (1 - TOLERANCE):
                after = "lower_regular"
            else:
                after = "returned_to_regular"
        signals = []
        if (
            stated_regular is not None
            and regular_obs
            and stated_regular > max(p.shelf_price for p in regular_obs) * (1 + TOLERANCE)
        ):
            signals.append("inflated_reference")
        if reference is not None and promo >= reference * (1 - TOLERANCE):
            signals.append("discount_not_below_reference")
        window = [p for p in ordered if end - timedelta(days=REPEAT_WINDOW) < p.day <= end]
        in_window = [r for r in raw if r[-1].day > end - timedelta(days=REPEAT_WINDOW) and r[0].day <= end]
        if window and len(in_window) >= REPEAT_EPISODES:
            share = Decimal(sum(1 for p in window if p.on_promotion)) / len(window)
            if share >= REPEAT_SHARE:
                signals.append("repeated_discount")
        out.append(Episode(
            start, end, len(run), promo, stated_regular, regular_before,
            _pct(stated_regular, promo) if stated_regular else None, reference, len(before),
            _pct(reference, promo) if reference else None, after, after_price, signals,
        ))  # fmt: skip
    return out


@dataclass(frozen=True)
class RegularChange:
    day: date
    previous: Decimal
    price: Decimal
    change_pct: Decimal
    persisted: bool  # the next AFTER_DAYS regular observations stay at the new level
    after_promotion: bool  # the previous observation was on promotion (read with the episode's `after`)


def regular_changes(points: Sequence[Point]) -> list[RegularChange]:
    """Changes of the regular shelf price beyond the tolerance, outside promotions."""
    ordered = sorted(points, key=lambda p: p.day)
    regular = [p for p in ordered if not p.on_promotion]
    out = []
    for i in range(1, len(regular)):
        a, b = regular[i - 1], regular[i]
        if abs(b.shelf_price - a.shelf_price) <= a.shelf_price * TOLERANCE:
            continue
        nxt = regular[i + 1 : i + 1 + AFTER_DAYS]
        persisted = len(nxt) == AFTER_DAYS and all(
            abs(p.shelf_price - b.shelf_price) <= b.shelf_price * TOLERANCE for p in nxt
        )
        prior = [p for p in ordered if a.day < p.day < b.day]
        out.append(RegularChange(b.day, a.shelf_price, b.shelf_price,
                                 ((b.shelf_price - a.shelf_price) / a.shelf_price * 100).quantize(PCT), persisted,
                                 any(p.on_promotion for p in prior)))  # fmt: skip
    return out
