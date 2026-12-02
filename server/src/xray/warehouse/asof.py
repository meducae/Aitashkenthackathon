"""As-of availability: from which date an observation could have been known (directive 07: no future data).

One definition for every reader (Market DNA, simulation, hypotheses), from meta.dataset_publication (contract 2.4.0):

* lag_kind `stated` (a published release schedule) or `observed` (measured releases) with a lag:
  available_from = obs_date + publication_lag_days.
* lag_kind `lower_bound` (the lag is at least this many days) or `unknown` (or no row, or no lag):
  available_from = max(obs_date + lower bound, the end of the observation's own period), where a period ends at the
  start of the next one: day -> next day, week -> next Monday, month -> 1st of next month, quarter -> 1st of next
  quarter. `retrospective_basis` is then true: the date is a conservative reconstruction, not a known release.

A missing meta.dataset_publication row reads as `unknown`, never as 0. An as-of date before a file's retrieval date
(meta.source_file_receipts.received_at) is a retrospective reconstruction as well; callers record it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

KNOWN_KINDS = ("stated", "observed")
LAG_KINDS = ("stated", "observed", "lower_bound", "unknown")
UNKNOWN_BASIS = "nashr sanasi noma’lum: davr tugashidan"


@dataclass(frozen=True)
class Availability:
    available_from: date
    retrospective_basis: bool  # true when the period end or a lower bound decided the date


def period_end(obs_date: date, freq: str) -> date:
    """The first day after the observation's period (contract: week = Monday, month/quarter = first day)."""
    if freq == "week":
        return obs_date + timedelta(days=7 - obs_date.weekday())
    if freq == "month":
        return date(obs_date.year + obs_date.month // 12, obs_date.month % 12 + 1, 1)
    if freq == "quarter":
        first = (obs_date.month - 1) // 3 * 3 + 1
        nxt = first + 3
        return date(obs_date.year + (nxt > 12), (nxt - 1) % 12 + 1, 1)
    return obs_date + timedelta(days=1)  # day, and any finer or unknown granularity read as a day


def available_from(
    obs_date: date, freq: str, lag_days: int | None, lag_kind: str | None = "unknown"
) -> Availability:
    if lag_kind in KNOWN_KINDS and lag_days is not None:
        return Availability(obs_date + timedelta(days=lag_days), False)
    bound = obs_date + timedelta(days=max(lag_days or 0, 0))
    return Availability(max(bound, period_end(obs_date, freq)), True)


def _period_end_sql(obs: str, freq: str) -> str:
    return (
        f"CASE {freq} WHEN 'week' THEN {obs} + CAST(8 - isodow({obs}) AS INTEGER)"
        f" WHEN 'month' THEN CAST(date_trunc('month', {obs}) + INTERVAL 1 MONTH AS DATE)"
        f" WHEN 'quarter' THEN CAST(date_trunc('quarter', {obs}) + INTERVAL 3 MONTH AS DATE)"
        f" ELSE {obs} + 1 END"
    )


def available_from_sql(obs: str = "o.obs_date", freq: str = "o.freq", pub: str = "p") -> str:
    """A DuckDB DATE expression for available_from; `pub` aliases meta.dataset_publication, LEFT JOINed on dataset_id
    (see publication_join), so a missing row is `unknown`."""
    known = f"{pub}.lag_kind IN ('stated', 'observed') AND {pub}.publication_lag_days IS NOT NULL"
    bound = f"{obs} + CAST(greatest(coalesce({pub}.publication_lag_days, 0), 0) AS INTEGER)"
    return (
        f"(CASE WHEN {known} THEN {obs} + CAST({pub}.publication_lag_days AS INTEGER)"
        f" ELSE greatest({bound}, {_period_end_sql(obs, freq)}) END)"
    )


def retrospective_sql(pub: str = "p") -> str:
    """A DuckDB BOOLEAN expression: true when the period end or a lower bound decided available_from."""
    return f"NOT coalesce({pub}.lag_kind IN ('stated', 'observed') AND {pub}.publication_lag_days IS NOT NULL, false)"


def publication_join(obs_alias: str = "o", pub: str = "p") -> str:
    return f"LEFT JOIN meta.dataset_publication {pub} ON {pub}.dataset_id = {obs_alias}.dataset_id"
