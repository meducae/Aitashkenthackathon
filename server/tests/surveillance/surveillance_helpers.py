"""Shared values for the surveillance tests (imported as a top-level module, like tests/analyst/analyst_fakes)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from xray.modules.surveillance.engine import RateTable
from xray.warehouse.testing import TRUTH, trading_days

DAYS = trading_days(120, TRUTH.daily_start, TRUTH.holiday_index)
NO_RATES = RateTable(())
SYNTHETIC_FIXTURE = Path(__file__).parent / "fixtures" / "synthetic_sugar_v1.csv"  # a test fixture, not data


def synthetic_fixture_bytes() -> bytes:
    """The hand-made CSV v1 fixture without its # comment lines (CSV v1 has no comments)."""
    text = SYNTHETIC_FIXTURE.read_text(encoding="utf-8")
    return "".join(line for line in text.splitlines(keepends=True) if not line.startswith("#")).encode()


def rates(pct: float) -> RateTable:
    return RateTable(((date(2024, 1, 1), None, pct, "https://cbu.uz/uz/monetary-policy/"),))
