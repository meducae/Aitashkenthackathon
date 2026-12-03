"""Pure engine: changes, the three episode modes, gaps, calendars and the 30-day swing, with hand-computed values."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from xray.modules.surveillance.engine import (
    DayPoint,
    EpisodeParams,
    RateTable,
    TradingCalendar,
    compute_changes,
    find_episodes,
    sharp_swings,
)

MON = date(2025, 3, 3)  # a Monday


def weekdays(n: int, start: date = MON, skip: tuple[date, ...] = ()) -> list[date]:
    out: list[date] = []
    d = start
    while len(out) < n:
        if d.weekday() < 5 and d not in skip:
            out.append(d)
        d += timedelta(days=1)
    return out


def calendar_for(days: list[date], holidays: tuple[date, ...] = ()) -> TradingCalendar:
    table: dict[date, bool] = {}
    d = days[0]
    while d <= days[-1]:
        table[d] = d.weekday() < 5 and d not in holidays
        d += timedelta(days=1)
    return TradingCalendar(table, "official_schedule", "test")


def pts(days: list[date], prices: list[str | None]) -> list[DayPoint]:
    """None = no observation that day (missing)."""
    return [
        DayPoint(d, Decimal(p), (f"o{i}",))
        for i, (d, p) in enumerate(zip(days, prices, strict=True))
        if p is not None
    ]


def run(
    prices: list[str | None], mode: str = "strict", min_move: float = 0.0, max_gap: int = 2, max_flat: int = 2
):  # type: ignore[no-untyped-def]
    days = weekdays(len(prices))
    cal = calendar_for(days)
    points = pts(days, prices)
    changes = compute_changes(points, cal, min_move)
    params = EpisodeParams(
        mode=mode, min_move_pct=min_move, max_gap_trading_days=max_gap, max_flat_run=max_flat
    )  # type: ignore[arg-type]
    return days, points, changes, find_episodes(points, changes, cal, params, as_of=days[-1])


def test_daily_change_is_ratio_between_consecutive_observed_days() -> None:
    _, _, changes, _ = run(["100", "110", "99"])
    assert [c.pct for c in changes] == pytest.approx([10.0, -10.0])
    assert [c.abs_change for c in changes] == [Decimal("10"), Decimal("-11")]
    assert [c.kind for c in changes] == ["up", "down"]


def test_strict_episode_start_before_and_cumulative_ratio_not_sum() -> None:
    days, _, _, eps = run(["100", "100", "110", "121", "133.1", "133.1"])
    assert len(eps) == 1
    ep = eps[0]
    assert (ep.before_date, ep.start_date, ep.end_date) == (days[1], days[2], days[4])
    assert ep.before_price == Decimal("100") and ep.end_price == Decimal("133.1")
    assert ep.cumulative_pct == pytest.approx(33.1)  # the sum of daily changes would be 30.0
    assert ep.increases == 3 and ep.observed_days == 3
    assert ep.calendar_days == (days[4] - days[2]).days + 1
    assert ep.missing_trading_days == 0
    assert ep.status == "closed"  # ended by the unchanged last day
    assert ep.observation_ids == ("o1", "o2", "o3", "o4")


def test_ongoing_when_the_series_ends_inside_the_episode() -> None:
    _, _, _, eps = run(["100", "101", "102"])
    assert [e.status for e in eps] == ["ongoing"]


def test_modes_differ_on_flat_interruptions() -> None:
    prices = ["100", "101", "101", "102", "102", "102", "102", "103", "99"]
    _, _, _, strict = run(prices, "strict")
    _, _, _, nondec = run(prices, "non_decreasing")
    _, _, _, flat = run(prices, "flat_interrupted", max_flat=2)
    # strict: 100->101, then 101->102, then 102->103: three one-increase episodes
    assert [(e.increases, e.before_price, e.end_price) for e in strict] == [
        (1, Decimal("100"), Decimal("101")),
        (1, Decimal("101"), Decimal("102")),
        (1, Decimal("102"), Decimal("103")),
    ]
    # non_decreasing: one episode from 100 to 103, closed by the drop to 99
    assert [(e.increases, e.before_price, e.end_price, e.status) for e in nondec] == [
        (3, Decimal("100"), Decimal("103"), "closed")
    ]
    assert nondec[0].cumulative_pct == pytest.approx(3.0)
    # flat_interrupted (max 2 flat): 101,101 tolerated; then 102 x3 flat breaks it after the third flat
    assert [(e.increases, e.before_price, e.end_price) for e in flat] == [
        (2, Decimal("100"), Decimal("102")),
        (1, Decimal("102"), Decimal("103")),
    ]


def test_no_double_counting_each_change_in_at_most_one_episode() -> None:
    prices = ["100", "101", "102", "101", "102", "103", "104", "104", "105"]
    for mode in ("strict", "non_decreasing", "flat_interrupted"):
        _, _, changes, eps = run(prices, mode)
        covered: list[int] = []
        for e in eps:
            covered.extend(range(e.start_index, e.end_index + 1))
        assert len(covered) == len(set(covered)), mode
        ups = sum(1 for c in changes if c.kind == "up")
        assert sum(e.increases for e in eps) == ups, mode


def test_min_move_threshold_makes_small_moves_no_move() -> None:
    _, _, changes, eps = run(["100", "100.2", "100.4", "102"], min_move=0.5)
    assert [c.kind for c in changes] == ["below_min", "below_min", "up"]
    assert len(eps) == 1 and eps[0].before_price == Decimal("100.4") and eps[0].increases == 1


def test_reductions_and_stable_prices_produce_no_episode() -> None:
    _, _, changes, eps = run(["100", "100", "97", "97", "97"])
    assert [c.kind for c in changes] == ["unchanged", "down", "unchanged", "unchanged"]
    assert eps == []


def test_missing_trading_day_is_not_unchanged_and_is_counted() -> None:
    days, points, changes, eps = run(["100", "101", None, "102", "103"])
    assert len(points) == 4
    assert [c.missing_between for c in changes] == [0, 1, 0]
    assert len(eps) == 1 and eps[0].increases == 3 and eps[0].missing_trading_days == 1
    assert days[2] not in [p.obs_date for p in points]


def test_gap_longer_than_allowed_ends_the_episode() -> None:
    _, _, changes, eps = run(["100", "101", None, None, None, "102", "103"], max_gap=2)
    assert changes[1].missing_between == 3
    assert [(e.before_price, e.end_price, e.status) for e in eps] == [
        (Decimal("100"), Decimal("101"), "closed"),
        (Decimal("102"), Decimal("103"), "ongoing"),
    ]
    # review B-1: the change across the gap is in no episode; the next one starts from the first point after it
    assert (eps[1].missing_trading_days, eps[1].largest_gap_trading_days) == (0, 0)


def test_an_episode_never_opens_across_a_long_gap() -> None:
    """Review B-1: S-0e742e4a's shape. One point, ten months unobserved, then three rises: the episode is the three
    rises from the first point after the gap (R = 140/110 − 1), not 57 % "in 9 days" from a price ten months old."""
    _, _, changes, eps = run(["100", *([None] * 208), "110", "120", "130", "140"])
    assert changes[0].missing_between == 208 and changes[0].kind == "up"
    [ep] = eps
    assert (ep.before_price, ep.end_price, ep.increases) == (Decimal("110"), Decimal("140"), 3)
    assert ep.cumulative_pct == pytest.approx(100 * (140 / 110 - 1))
    assert (ep.missing_trading_days, ep.largest_gap_trading_days) == (0, 0)


def test_short_gaps_inside_an_episode_are_summed_and_the_largest_kept() -> None:
    """Each change may cross at most max_gap missing trading days; their sum may be larger and is disclosed."""
    _, _, _, eps = run(["100", "101", None, None, "102", None, None, "103", None, "104"], max_gap=2)
    [ep] = eps
    assert (ep.increases, ep.missing_trading_days, ep.largest_gap_trading_days) == (4, 5, 2)


def test_weekend_and_holiday_are_not_missing_and_not_stable_days() -> None:
    days = weekdays(10)
    holiday = days[4]  # a Friday
    trading = [d for d in days if d != holiday]
    cal = calendar_for(days, holidays=(holiday,))
    points = pts(trading, ["100", "101", "102", "103", "104", "105", "106", "107", "108"])
    changes = compute_changes(points, cal, 0.0)
    assert all(c.missing_between == 0 for c in changes)  # weekend and holiday are not trading days
    eps = find_episodes(points, changes, cal, EpisodeParams(), as_of=trading[-1])
    assert len(eps) == 1 and eps[0].increases == 8 and eps[0].missing_trading_days == 0
    assert cal.is_trading(holiday) is False and cal.is_trading(days[5] - timedelta(days=1)) is False


def test_trailing_missing_days_close_an_open_episode() -> None:
    days = weekdays(8)
    cal = calendar_for(days)
    points = pts(days[:4], ["100", "101", "102", "103"])
    changes = compute_changes(points, cal, 0.0)
    assert find_episodes(points, changes, cal, EpisodeParams(), as_of=days[5])[0].status == "ongoing"
    assert find_episodes(points, changes, cal, EpisodeParams(), as_of=days[7])[0].status == "closed"


def test_weekday_rule_calendar() -> None:
    days = weekdays(10)  # two weeks, Monday 2024-01-01 .. Friday 2024-01-12
    saturday = days[4] + timedelta(days=1)
    cal = TradingCalendar.weekday_rule({days[0], days[2], saturday, days[9]})
    assert cal.basis == "weekday_rule" and cal.calendar_id is None
    assert cal.is_trading(days[1]) is True  # a weekday without rows is a trading day, so it counts as missing
    assert cal.is_trading(saturday) is True and cal.is_trading(saturday + timedelta(days=1)) is False
    assert cal.trading_between(days[0], days[9]) == 9  # 8 weekdays + the observed Saturday
    points = pts([days[0], days[9]], ["100", "106"])
    [change] = compute_changes(points, cal, 0.0)
    assert change.missing_between == 9  # a gap is never a run of consecutive trading days


def test_several_observations_on_one_day_keep_all_ids() -> None:
    days = weekdays(2)
    points = [DayPoint(days[0], Decimal("10"), ("a", "b")), DayPoint(days[1], Decimal("11"), ("c",))]
    cal = calendar_for(days)
    eps = find_episodes(points, compute_changes(points, cal, 0.0), cal, EpisodeParams(), as_of=days[1])
    assert eps[0].observation_ids == ("a", "b", "c")


def test_sharp_swing_uses_the_rate_in_force_and_the_window_reference() -> None:
    start = date(2024, 1, 1)
    days = [start + timedelta(days=i) for i in range(70)]
    prices = ["100"] * 30 + ["114"] * 40  # from 31 January: +14 % against the price 30 days earlier
    points = pts(days, prices)
    rates = RateTable(
        ((date(2023, 1, 1), date(2024, 1, 31), 15.0, None), (date(2024, 2, 1), None, 13.5, None))
    )
    swings = sharp_swings(points, rates, window_days=30, max_reference_lag_days=7)
    by_day = {s.obs_date: s for s in swings}
    assert days[29] not in by_day  # no observation 30 days earlier
    jan31 = by_day[date(2024, 1, 31)]
    assert jan31.ref_date == date(2024, 1, 1) and jan31.rise_pct == pytest.approx(14.0)
    assert jan31.base_rate == 15.0 and not jan31.flagged  # 14 < 15
    feb1 = by_day[date(2024, 2, 1)]
    assert feb1.base_rate == 13.5 and feb1.flagged  # 14 >= 13.5
    mar1 = by_day[date(2024, 3, 1)]
    assert mar1.ref_date == date(2024, 1, 31) and mar1.rise_pct == pytest.approx(0.0) and not mar1.flagged


def test_sharp_swing_without_a_stored_rate_is_never_flagged() -> None:
    days = [date(2024, 1, 1) + timedelta(days=i) for i in range(40)]
    points = pts(days, ["100"] * 30 + ["150"] * 10)
    swings = sharp_swings(points, RateTable(()), 30, 7)
    assert swings and all(s.base_rate is None and not s.flagged for s in swings)


def test_sharp_swing_reference_too_old_is_skipped() -> None:
    points = [
        DayPoint(date(2024, 1, 1), Decimal("100"), ("a",)),
        DayPoint(date(2024, 2, 20), Decimal("130"), ("b",)),
    ]
    assert sharp_swings(points, RateTable(((date(2020, 1, 1), None, 10.0, None),)), 30, 7) == []


@pytest.mark.parametrize("mode", ["non_decreasing", "flat_interrupted"])
def test_small_decreases_cannot_drift_an_episode_downwards(mode: str) -> None:
    """Review M1 (min_move 1 %): +1.5 %, then eight -0.9 % days (each below the minimum move), then +1.95 %. The
    second -0.9 % takes the price 1.79 % below the episode's high, which ends it; no episode has R <= 0."""
    prices = [Decimal("100"), Decimal("101.5")]
    for _ in range(8):
        prices.append((prices[-1] * Decimal("0.991")).quantize(Decimal("0.0001")))
    prices.append((prices[-1] * Decimal("1.0195")).quantize(Decimal("0.0001")))
    days = weekdays(len(prices))
    points = pts(days, [str(p) for p in prices])
    cal = calendar_for(days)
    params = EpisodeParams(mode=mode, min_move_pct=1.0, max_flat_run=20)  # type: ignore[arg-type]
    eps = find_episodes(points, compute_changes(points, cal, 1.0), cal, params, as_of=days[-1])
    assert all(e.cumulative_pct > 0 for e in eps)
    first = eps[0]
    assert (first.start_date, first.end_date, first.increases, first.status) == (
        days[1],
        days[1],
        1,
        "closed",
    )
    assert first.cumulative_pct == pytest.approx(1.5)
    assert eps[-1].start_date == days[-1] and eps[-1].cumulative_pct == pytest.approx(1.95, abs=1e-3)


def test_dips_within_the_minimum_move_are_tolerated() -> None:
    days = weekdays(5)
    points = pts(
        days, ["100", "102", "101.5", "101.2", "103"]
    )  # dips of 0.49 % and 0.30 % from the high of 102
    cal = calendar_for(days)
    params = EpisodeParams(mode="non_decreasing", min_move_pct=1.0)
    [e] = find_episodes(points, compute_changes(points, cal, 1.0), cal, params, as_of=days[-1])
    assert (e.start_date, e.end_date, e.increases) == (days[1], days[4], 2)
    assert e.cumulative_pct == pytest.approx(3.0)
