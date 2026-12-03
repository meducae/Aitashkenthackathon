"""price_data_guard's findings for data's quality feed (decision 69, agreed with xray-data on 2026-12-03).

Data's snapshot build calls `quality_items(con, dataset_id)` on the snapshot under construction, after its own checks
and after the recorded decisions have been applied to `eligible`, and before it marks the new findings. It returns
`(rule_id, record_id, detail)` rows; data registers the two rules (classification B suspicious) and keeps a decided
record's finding visible. Reads only `con`: eligible rows with a positive price, every stored frequency.

- price_data_guard.scale_break (excludes=false): each observation of the later point of a step of max_ratio times
  or more, or 1/max_ratio or less. The row stays (a scale break is often a level shift, so quarantining the row would
  move the break one row on); the engine keeps the step out of every rule until a reviewer accepts it as a valid
  extreme (data.reviewed_extremes), and a rejected row is quarantined by data's build.
- price_data_guard.data_conflict (excludes=true): every row of a day with several different prices for one series,
  where the source publishes one (not executed_transactions); accepting one row and rejecting the others leaves
  that row as the day's price.

max_ratio is price_data_guard v1's default: the build has no access to the rule versions stored in Postgres.
"""

from __future__ import annotations

from typing import Any, get_args

from xray.modules.surveillance import data
from xray.modules.surveillance.data import DATA_CONFLICT_RULE, SCALE_BREAK_RULE, SeriesFilter
from xray.modules.surveillance.engine import Frequency, compute_changes
from xray.modules.surveillance.rules import default_rules

TITLES = {
    SCALE_BREAK_RULE: "Narx miqyosi uzilishi: oldingi kuzatuvning 10 baravari yoki 1/10 qismi",
    DATA_CONFLICT_RULE: "Bir kunda bir qatorda bir nechta har xil narx",
}


def _money(value: Any) -> str:
    return format(value.normalize(), "f")


def quality_items(con: Any, dataset_id: str) -> list[tuple[str, str, str]]:
    meta = data.dataset_meta(con, dataset_id)
    if meta is None:
        return []
    max_ratio = default_rules().f("price_data_guard", "max_ratio")
    calendar = data.load_calendar(con, meta)
    stored = {
        str(r[0])
        for r in con.execute(
            "SELECT DISTINCT freq FROM obs.price_observations WHERE dataset_id = ? AND eligible AND price > 0",
            [dataset_id],
        ).fetchall()
    }
    out: list[tuple[str, str, str]] = []
    for freq in get_args(Frequency):
        if freq not in stored:
            continue
        for s in data.load_series(con, meta, SeriesFilter(freq=freq)):
            unit = s.price_unit_label
            for c in compute_changes(s.points, calendar, 0.0, max_ratio):
                if c.kind != "scale_break":
                    continue
                detail = (
                    f"×{float(c.price / c.prev_price):.4g}: {_money(c.prev_price)} → {_money(c.price)} {unit} "
                    f"({c.prev_date.isoformat()} → {c.obs_date.isoformat()})"
                )
                out.extend((SCALE_BREAK_RULE, oid, detail) for oid in s.points[c.index].observation_ids)
            for day, prices, ids in s.conflict_days:
                detail = f"{len(prices)} narx bir kunda: {'; '.join(_money(p) for p in prices)} {unit} ({day.isoformat()})"
                out.extend((DATA_CONFLICT_RULE, oid, detail) for oid in ids)
    return out
