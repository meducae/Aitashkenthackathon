"""Product availability over time (directive 09 §6.4).

States: AVAILABLE, UNAVAILABLE, LIMITED_AVAILABILITY (stated by the source), UNKNOWN (stated, or derived from a
partial listing), NOT_LISTED (derived: absent from a complete listing), COLLECTION_FAILED (derived: the attempt
failed). A failed attempt is never evidence about the product: COLLECTION_FAILED and UNKNOWN are gaps, they neither
start nor end an availability episode, and no signal counts them. Online availability is what the source lists, not
verified physical inventory.

A product is expected in a run once it was listed in an earlier run of the same retailer: from then on every run
gives it a state (stated, or derived from the run). Nothing is derived for a run before the product's first listing.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

EVIDENCE = ("AVAILABLE", "UNAVAILABLE", "LIMITED_AVAILABILITY", "NOT_LISTED")
GAPS = ("UNKNOWN", "COLLECTION_FAILED")
OUT = ("UNAVAILABLE", "NOT_LISTED")
DECLINE = ("UNAVAILABLE", "LIMITED_AVAILABILITY", "NOT_LISTED")
LOOKBACK_DAYS = 14
MIN_INCREASE_PCT = Decimal(5)


@dataclass(frozen=True)
class RunFacts:
    run_id: str
    retailer_id: str
    run_date: date
    status: str  # complete | partial | failed
    listing_complete: bool


@dataclass(frozen=True)
class Stated:
    run_id: str
    source_product_id: str
    entity_id: str


@dataclass(frozen=True)
class Derived:
    run_id: str
    source_product_id: str
    entity_id: str
    status: str
    basis: str  # complete_listing | partial_listing | failed_run


def derived_state(run: RunFacts) -> tuple[str, str]:
    if run.status == "failed":
        return "COLLECTION_FAILED", "failed_run"
    if run.status == "complete" and run.listing_complete:
        return "NOT_LISTED", "complete_listing"
    return "UNKNOWN", "partial_listing"


def derive(runs: Iterable[RunFacts], stated: Iterable[Stated]) -> list[Derived]:
    """A state for every expected (product, entity) a run did not list."""
    by_run: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for s in stated:
        by_run[s.run_id].add((s.source_product_id, s.entity_id))
    known: dict[str, set[tuple[str, str]]] = defaultdict(set)
    out: list[Derived] = []
    for run in sorted(runs, key=lambda r: (r.run_date, r.run_id)):
        here = by_run.get(run.run_id, set())
        status, basis = derived_state(run)
        for sp, entity in sorted(known[run.retailer_id] - here):
            out.append(Derived(run.run_id, sp, entity, status, basis))
        known[run.retailer_id] |= here
    return out


@dataclass(frozen=True)
class Point:
    day: date
    status: str
    regular_price: Decimal | None = None  # the regular shelf price when the product was not on promotion
    on_promotion: bool = False


def evidence(points: Sequence[Point]) -> list[Point]:
    return [p for p in sorted(points, key=lambda p: p.day) if p.status in EVIDENCE]


def transitions(points: Sequence[Point]) -> list[tuple[date, str, str]]:
    """State changes between consecutive evidence points; gaps (UNKNOWN, COLLECTION_FAILED) are skipped."""
    ev = evidence(points)
    return [(b.day, a.status, b.status) for a, b in zip(ev, ev[1:], strict=False) if a.status != b.status]


def disappearances(points: Sequence[Point]) -> list[date]:
    """Days a listed, available product went out (UNAVAILABLE or NOT_LISTED)."""
    return [
        day for day, a, b in transitions(points) if a in ("AVAILABLE", "LIMITED_AVAILABILITY") and b in OUT
    ]


@dataclass(frozen=True)
class DeclineBeforeIncrease:
    increase_day: date
    previous_price: Decimal
    new_price: Decimal
    increase_pct: Decimal
    decline_days: tuple[date, ...]  # evidence of decline within the lookback window
    gap_days: tuple[date, ...]  # failed or unknown days in the window: stated, never counted


def declines_before_increases(points: Sequence[Point]) -> list[DeclineBeforeIncrease]:
    """Regular-price increases of at least MIN_INCREASE_PCT preceded, within LOOKBACK_DAYS, by stated or derived
    decline (UNAVAILABLE, LIMITED_AVAILABILITY, NOT_LISTED). A lead about supply conditions, never a finding of
    deliberate restriction."""
    ordered = sorted(points, key=lambda p: p.day)
    priced = [p for p in ordered if p.regular_price is not None and not p.on_promotion]
    out = []
    for a, b in zip(priced, priced[1:], strict=False):
        assert a.regular_price is not None and b.regular_price is not None
        pct = (b.regular_price - a.regular_price) / a.regular_price * 100
        if pct < MIN_INCREASE_PCT:
            continue
        window = [p for p in ordered if b.day - timedelta(days=LOOKBACK_DAYS) <= p.day < b.day]
        declines = tuple(p.day for p in window if p.status in DECLINE)
        if declines:
            gaps = tuple(p.day for p in window if p.status in GAPS)
            out.append(DeclineBeforeIncrease(b.day, a.regular_price, b.regular_price, pct.quantize(Decimal("0.1")),
                                             declines, gaps))  # fmt: skip
    return out


def assortment_changes(
    runs: Iterable[RunFacts], listed: Iterable[Stated]
) -> list[tuple[str, date, frozenset[str], frozenset[str]]]:
    """Per retailer, between consecutive complete listings: (retailer, day, products added, products removed)."""
    by_run: dict[str, set[str]] = defaultdict(set)
    for s in listed:
        by_run[s.run_id].add(s.source_product_id)
    out = []
    previous: dict[str, set[str]] = {}
    for run in sorted(runs, key=lambda r: (r.run_date, r.run_id)):
        if run.status != "complete" or not run.listing_complete:
            continue
        now = by_run.get(run.run_id, set())
        if run.retailer_id in previous:
            before = previous[run.retailer_id]
            if now != before:
                out.append((run.retailer_id, run.run_date, frozenset(now - before), frozenset(before - now)))
        previous[run.retailer_id] = now
    return out
