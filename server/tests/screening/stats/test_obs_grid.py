"""The analysis grid: without a trading calendar a daily grid is Mon-Fri, and a weekend date is off the grid instead of
sharing the next Monday's position."""

from __future__ import annotations

from datetime import date

from xray.modules.screening.stats.obs_series import Grid


def test_weekend_dates_are_off_the_weekday_grid() -> None:
    grid = Grid("day", "weekday_grid")
    friday, saturday, sunday, monday = (date(2025, 3, d) for d in (7, 8, 9, 10))
    positions = grid.index([friday, saturday, sunday, monday]).tolist()
    assert positions[1:3] == [-1, -1]
    assert positions[3] - positions[0] == 1  # Friday and Monday are adjacent trading days
    assert grid.expected_periods(friday, monday) == 2


def test_calendar_grid_keeps_its_own_days() -> None:
    days = (date(2025, 3, 7), date(2025, 3, 8), date(2025, 3, 10))  # a published Saturday is a trading day
    grid = Grid("day", "trading_calendar:x", days, {d: i for i, d in enumerate(days)})
    assert grid.index([date(2025, 3, 8), date(2025, 3, 9), date(2025, 3, 10)]).tolist() == [1, -1, 2]
