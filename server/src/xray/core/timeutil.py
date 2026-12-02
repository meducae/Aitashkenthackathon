"""Time. Storage is UTC (timestamptz); calendar logic (trading days, report dates) uses Asia/Tashkent."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

TASHKENT = ZoneInfo("Asia/Tashkent")


def utcnow() -> datetime:
    return datetime.now(tz=UTC)


def tashkent_today() -> date:
    return datetime.now(tz=TASHKENT).date()


def parse_ddmmyyyy(text: str | None) -> date | None:
    if text is None or text.strip() == "":
        return None
    return datetime.strptime(text.strip(), "%d.%m.%Y").replace(tzinfo=TASHKENT).date()


def week_start(day: date) -> date:
    """ISO week starting Monday."""
    return day - timedelta(days=day.weekday())
