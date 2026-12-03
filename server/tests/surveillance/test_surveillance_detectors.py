"""Supply, auction-premium and insufficient-data rules on hand-built inputs with hand-computed results."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from xray.modules.surveillance.detectors import (
    AuctionDeal,
    SupplyPoint,
    insufficient_series_signals,
    premium_signals,
    supply_signals,
)
from xray.modules.surveillance.engine import DayPoint, Series, SeriesKey, TradingCalendar
from xray.modules.surveillance.rules import default_rules, uz_decimal

D0 = date(2025, 1, 1)


def day(n: int) -> date:
    return D0 + timedelta(days=n - 1)


def test_generated_numbers_use_a_decimal_comma_and_a_true_minus() -> None:
    """Signal titles print numbers as every screen does: 4,15 not 4.15; −0,57 not -0.57; no «−0,00»."""
    assert uz_decimal(4.154) == "4,15"
    assert uz_decimal(-0.574) == "−0,57"
    assert uz_decimal(0.57, signed=True) == "+0,57"
    assert uz_decimal(-0.001) == "0,00" and uz_decimal(0.001, signed=True) == "0,00"
    assert uz_decimal(25.6249, 1) == "25,6"


def test_supply_reduction_one_signal_per_run() -> None:
    points = [SupplyPoint(day(n), 100.0 if n <= 28 else 50.0, (f"s{n}",)) for n in range(1, 57)]
    out = supply_signals(
        "ds",
        "synthetic_evaluation",
        {("A", "p~1", "t", "exchange"): points},
        {"A": "S-aaaaaa"},
        default_rules(),
    )
    assert len(out) == 1
    s = out[0]
    assert s.observed["reduction_pct"] == pytest.approx(-50.0)
    assert s.observed["evaluated_on"] == day(56).isoformat()
    assert (s.observed["prior_offered"], s.observed["recent_offered"]) == (2800.0, 1400.0)
    assert s.entity_label == "S-aaaaaa" and s.priority_tier == "medium" and s.direction == "down"
    assert s.title.startswith("Taklif hajmi qisqardi −50,0% — ")  # Uzbek number style, as on the screens
    assert s.evidence_ids[0] == "s1" and len(s.evidence_ids) == 56


def test_supply_days_without_rows_are_not_zero_offers() -> None:
    only_prior = [SupplyPoint(day(n), 100.0, (f"s{n}",)) for n in range(1, 29)]
    sparse_recent = only_prior + [
        SupplyPoint(day(n), 10.0, (f"r{n}",)) for n in (54, 55, 56)
    ]  # 3 < 4 active days
    rules = default_rules()
    assert supply_signals("ds", "synthetic_evaluation", {("A", "p", "t", "x"): only_prior}, {}, rules) == []
    assert (
        supply_signals("ds", "synthetic_evaluation", {("A", "p", "t", "x"): sparse_recent}, {}, rules) == []
    )


def test_supply_small_reduction_is_not_flagged() -> None:
    points = [SupplyPoint(day(n), 100.0 if n <= 28 else 80.0, (f"s{n}",)) for n in range(1, 57)]
    assert (
        supply_signals("ds", "synthetic_evaluation", {("A", "p", "t", "x"): points}, {}, default_rules())
        == []
    )


def _deals(n: int, premium: float = 1.0) -> list[AuctionDeal]:
    return [
        AuctionDeal(f"E{i % 3}", "p~1", day(1 + i), 100.0, 100.0 + premium, (f"start{i}", f"final{i}"))
        for i in range(n)
    ]


def test_unusual_auction_premium() -> None:
    deals = [*_deals(30), AuctionDeal("E9", "p~1", day(40), 100.0, 120.0, ("start-x", "final-x"))]
    out = premium_signals("ds", "synthetic_evaluation", deals, {"E9": "S-999999"}, default_rules())
    assert len(out) == 1
    s = out[0]
    assert s.entity_id == "E9" and s.observed["max_premium_pct"] == pytest.approx(20.0)
    assert s.title.startswith("G‘ayrioddiy auksion ustamasi 20,0% — ")
    assert s.baseline["product_median_premium_pct"] == pytest.approx(1.0)
    assert s.baseline["product_robust_scale_pp"] == 0.5  # MAD = 0: the floor applies
    assert s.evidence_ids == ["start-x", "final-x"] and s.priority_tier == "low"


def test_auction_premium_needs_enough_deals() -> None:
    deals = [*_deals(10), AuctionDeal("E9", "p~1", day(40), 100.0, 120.0, ("a", "b"))]
    assert premium_signals("ds", "synthetic_evaluation", deals, {}, default_rules()) == []


def _series(entity: str, dates: list[date]) -> Series:
    return Series(
        key=SeriesKey("ds", entity, "p~1", "range_min", "t", "exchange", None),
        data_class="observed_public",
        entity_label=entity,
        owner_id=None,
        owner_verified=False,
        spec_label="Shakar",
        price_unit_label="so‘m/t",
        points=[DayPoint(d, Decimal(100), (f"{entity}:{d}",)) for d in dates],
    )


def test_insufficient_series_grouped_per_product_and_price_type() -> None:
    days = [day(n) for n in range(1, 41)]
    cal = TradingCalendar(dict.fromkeys(days, True), "official_schedule", "c")
    full = _series("A", days)
    short = _series("B", days[:5])  # 5 observed days < 10
    sparse = _series("C", days[::3])  # 14 observed of 40 trading days: 26/40 = 65 % missing > 50 %
    out = insufficient_series_signals([full, short, sparse], cal, default_rules(), days[-1])
    assert len(out) == 1
    s = out[0]
    assert s.kind == "insufficient_data" and s.priority_tier == "info"
    assert (s.observed["series_insufficient"], s.observed["series_total"]) == (2, 3)
    assert s.observed["entities"] == "B;C" and s.observed["min_observed_days"] == 5
    assert s.observed["max_missing_share"] == pytest.approx(26 / 40, abs=1e-4)


def test_supply_and_premium_keys_are_unique_per_entity() -> None:
    """Review M4: two sellers with the same supply cut, or the same premium in the same week, get distinct keys."""
    cut = [SupplyPoint(day(n), 100.0 if n <= 28 else 50.0, (f"s{n}",)) for n in range(1, 57)]
    rules = default_rules()
    supply = supply_signals(
        "ds", "synthetic_evaluation", {("A", "p", "t", "x"): cut, ("B", "p", "t", "x"): cut}, {}, rules
    )
    assert len(supply) == 2 and len({s.signal_key for s in supply}) == 2
    deals = [
        *_deals(30),
        AuctionDeal("E8", "p~1", day(40), 100.0, 120.0, ("a", "b")),
        AuctionDeal("E9", "p~1", day(40), 100.0, 120.0, ("c", "d")),
    ]
    premium = premium_signals("ds", "synthetic_evaluation", deals, {}, rules)
    assert len(premium) == 2 and len({s.signal_key for s in premium}) == 2
