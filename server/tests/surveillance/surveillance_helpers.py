"""Shared values for the surveillance tests (imported as a top-level module, like tests/analyst/analyst_fakes)."""

from __future__ import annotations

from datetime import date

from xray.modules.surveillance.engine import RateTable
from xray.warehouse.testing import TRUTH, trading_days

DAYS = trading_days(120, TRUTH.daily_start, TRUTH.holiday_index)
NO_RATES = RateTable(())


def rates(pct: float) -> RateTable:
    return RateTable(((date(2024, 1, 1), None, pct, "https://cbu.uz/uz/monetary-policy/"),))
