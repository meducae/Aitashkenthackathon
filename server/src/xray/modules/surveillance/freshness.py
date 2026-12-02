"""Per-series staleness: a series is stale when its newest observation is older, at the snapshot build date, than
twice its source's expected cadence plus 7 days (the rule the public landing uses). Sources without a cadence (static
files, uploads) are never stale. The web never computes staleness itself; it shows these flags."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

import duckdb

from xray.core.timeutil import TASHKENT
from xray.modules.sources.catalog import SOURCES_BY_ID
from xray.modules.surveillance.data import DatasetMeta

CADENCE_DAYS = {"P1D": 1, "P7D": 7, "P1M": 30}  # ISO 8601 durations of sources.catalog expected_cadence
GRACE_DAYS = 7


def stale_after_days(cadence: str | None) -> int | None:
    """Days without a new observation after which a series is stale; None when the source has no cadence."""
    days = CADENCE_DAYS.get(cadence or "")
    return None if days is None else 2 * days + GRACE_DAYS


@dataclass(frozen=True)
class Freshness:
    built_on: date | None  # the snapshot build date (Tashkent)
    limit_days: int | None

    def stale(self, last_observation: date | None) -> bool:
        if self.built_on is None or self.limit_days is None or last_observation is None:
            return False
        return (self.built_on - last_observation).days > self.limit_days


NEVER_STALE = Freshness(None, None)


def snapshot_built_on(con: Any) -> date | None:
    try:
        row = con.execute("SELECT max(built_at) FROM meta.snapshot").fetchone()
    except duckdb.Error:  # an upload's in-memory database has no meta.snapshot
        return None
    value = row[0] if row else None
    if isinstance(value, datetime):
        return (value.astimezone(TASHKENT) if value.tzinfo else value).date()
    return value if isinstance(value, date) else None


def dataset_freshness(con: Any, meta: DatasetMeta) -> Freshness:
    source = SOURCES_BY_ID.get(meta.source_id)
    limit = stale_after_days(source.expected_cadence if source else None)
    return NEVER_STALE if limit is None else Freshness(snapshot_built_on(con), limit)
