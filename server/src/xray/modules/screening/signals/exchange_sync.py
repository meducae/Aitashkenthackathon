"""Exchange weekly synchronization (method `exchange_weekly_sync`, version 2).

Input: consecutive-week seller returns from `ana.seller_week_returns` (start_lr for the start price, price_lr for the
realized unit price), converted to simple percentages. Only consecutive weeks (gap 1) form a move, so a seller that
was absent for some weeks never shows a jump across the gap.

For each product_key, week and direction:
  * group: the largest window of same-direction moves with |r| >= min_move_pct and spread <= max_spread_pp, with at
    least min_group units (grouping.find_group);
  * control: every other unit of the product with a valid move that week. It is fixed before the result is known and
    never contains a candidate;
  * coverage: units with a valid move / units active in the 8 preceding weeks, for the whole product and for the
    control set;
  * d = median(group r) - median(control r) in percentage points, then grouping.assess.

Version 2: a week enters a result only when it is complete, week (its Monday) + 6 days <= date_to. Version 1 let in
the week that contains date_to, i.e. up to six days of deals after it.

Weekly data shows same-week patterns, not simultaneous actions."""

from __future__ import annotations

import bisect
import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import pandas as pd

from xray.modules.screening.signals.grouping import (
    DIRECTIONS,
    EPS,
    SIGN,
    Assessment,
    Direction,
    Group,
    Thresholds,
    assess,
    find_group,
    pct_from_log,
)
from xray.modules.screening.signals.ownership import OwnershipView

METHOD_ID = "exchange_weekly_sync"
METHOD_VERSION = "2"  # 2: complete weeks only up to date_to
EXPECTED_WINDOW_WEEKS = 8  # a unit is expected in week w when it traded in one of the 8 preceding weeks

FRAME_COLUMNS = (
    "product_key",
    "seller_inn",
    "week",
    "prev_week",
    "consecutive",
    "lr",
    "price_before",
    "price_after",
    "deals",
)


@dataclass(frozen=True)
class SyncEvent:
    product_key: str
    week: date
    direction: Direction
    group: Group
    control: tuple[str, ...]  # sorted unit ids
    control_moves: tuple[float, ...]
    assessment: Assessment
    n_valid: int  # units with a valid move this week
    n_expected: int  # units active in the 8 preceding weeks
    coverage: float
    control_coverage: float | None

    @property
    def classification(self) -> str:
        return self.assessment.classification


def load_weekly_moves(
    con: Any,
    dataset_id: str,
    *,
    product_keys: Sequence[str],
    measure: str,
    date_from: date | None,
    date_to: date | None,
    region_ids: Sequence[str] = (),
) -> pd.DataFrame:
    """Seller-week rows with the log return of the chosen measure and the prices on both sides of it.

    Rows from EXPECTED_WINDOW_WEEKS before date_from are loaded for the activity baseline. Only complete weeks are
    read (week + 6 days <= date_to), so no deal after date_to enters a result."""
    lr_col, price_col = (
        ("start_lr", "start_median") if measure == "start_price" else ("price_lr", "price_median")
    )
    where = ["r.dataset_id = ?"]
    params: list[Any] = [dataset_id]
    if product_keys:
        where.append(f"r.product_key IN ({', '.join('?' * len(product_keys))})")
        params.extend(product_keys)
    if date_from is not None:
        where.append("r.week >= ?")
        params.append(date_from - timedelta(weeks=EXPECTED_WINDOW_WEEKS + 1))
    if date_to is not None:
        where.append("r.week <= ?")  # the week's Monday: complete weeks only
        params.append(date_to - timedelta(days=6))
    if region_ids:
        where.append(
            "r.seller_inn IN (SELECT inn FROM norm.participants WHERE dataset_id = ? "
            f"AND region_id IN ({', '.join('?' * len(region_ids))}))"
        )
        params.extend([dataset_id, *region_ids])
    sql = f"""
        SELECT r.product_key, r.seller_inn, r.week, r.prev_week, r.consecutive, r.{lr_col} AS lr,
               prv.{price_col} AS price_before, cur.{price_col} AS price_after, cur.deals AS deals
        FROM ana.seller_week_returns r
        JOIN ana.seller_week cur
          ON cur.dataset_id = r.dataset_id AND cur.product_key = r.product_key
         AND cur.seller_inn = r.seller_inn AND cur.week = r.week
        LEFT JOIN ana.seller_week prv
          ON prv.dataset_id = r.dataset_id AND prv.product_key = r.product_key
         AND prv.seller_inn = r.seller_inn AND prv.week = r.prev_week
        WHERE {" AND ".join(where)}
        ORDER BY r.product_key, r.week, r.seller_inn
    """
    frame = con.execute(sql, params).df()
    if frame.empty:
        return pd.DataFrame(columns=list(FRAME_COLUMNS))
    for col in ("week", "prev_week"):
        frame[col] = pd.to_datetime(frame[col]).dt.date
    return frame


def valid_moves(frame: pd.DataFrame) -> pd.DataFrame:
    """Rows that form a valid move: consecutive week and a finite log return. Adds `r` (simple percent)."""
    ok = frame["consecutive"].astype(bool) & frame["lr"].map(lambda v: v is not None and math.isfinite(v))
    valid = frame.loc[ok].copy()
    valid["r"] = valid["lr"].map(pct_from_log)
    return valid


def exclusion_counts(frame: pd.DataFrame) -> dict[str, int]:
    first = frame["prev_week"].isna()
    gap = ~first & ~frame["consecutive"].astype(bool)
    missing = frame["consecutive"].astype(bool) & ~frame["lr"].map(
        lambda v: v is not None and math.isfinite(v)
    )
    counts = {
        "first_observation": int(first.sum()),
        "non_consecutive_week": int(gap.sum()),
        "missing_price": int(missing.sum()),
    }
    return {k: v for k, v in counts.items() if v}


def detect_weekly_sync(
    frame: pd.DataFrame,
    thresholds: Thresholds,
    ownership: OwnershipView,
    *,
    date_from: date | None = None,
) -> list[SyncEvent]:
    """All groups (any classification) per product_key, week and direction, in a deterministic order."""
    if frame.empty:
        return []
    frame = frame.assign(unit=frame["seller_inn"].map(ownership.unit))
    valid = valid_moves(frame)
    events: list[SyncEvent] = []
    for product_key in sorted(frame["product_key"].unique()):
        product_rows = frame[frame["product_key"] == product_key]
        activity: dict[str, list[date]] = {
            unit: sorted(set(weeks)) for unit, weeks in product_rows.groupby("unit")["week"]
        }
        product_valid = valid[valid["product_key"] == product_key]
        for week, rows in product_valid.groupby("week", sort=True):
            if date_from is not None and week < date_from:
                continue
            moves = {str(u): float(r) for u, r in rows.groupby("unit")["r"].median().items()}
            for direction in DIRECTIONS:
                group = find_group(
                    moves,
                    direction,
                    min_move=thresholds.min_move,
                    max_spread=thresholds.max_spread,
                    min_group=thresholds.min_group,
                )
                if group is None:
                    continue
                events.append(_assess_week(product_key, week, group, moves, activity, thresholds))
    return events


def _assess_week(
    product_key: str,
    week: date,
    group: Group,
    moves: dict[str, float],
    activity: dict[str, list[date]],
    thresholds: Thresholds,
) -> SyncEvent:
    start, end = week - timedelta(weeks=EXPECTED_WINDOW_WEEKS), week - timedelta(weeks=1)
    expected = {u for u, weeks in activity.items() if _active_between(weeks, start, end)}
    members = set(group.members)
    control = tuple(sorted(u for u in moves if u not in members))
    control_moves = tuple(moves[u] for u in control)
    valid_expected = {u for u in moves if u in expected}
    coverage = len(valid_expected) / len(expected) if expected else 0.0
    expected_control = expected - members
    control_coverage = (
        len([u for u in control if u in expected_control]) / len(expected_control)
        if expected_control
        else None
    )
    sign = SIGN[group.direction]
    all_valid_moved = all(sign * r >= thresholds.min_move - EPS for r in moves.values())
    assessment = assess(
        group,
        control_moves,
        coverage=coverage,
        control_coverage=control_coverage,
        all_valid_moved=all_valid_moved,
        n_valid=len(moves),
        thresholds=thresholds,
    )
    return SyncEvent(
        product_key=product_key,
        week=week,
        direction=group.direction,
        group=group,
        control=control,
        control_moves=control_moves,
        assessment=assessment,
        n_valid=len(moves),
        n_expected=len(expected),
        coverage=coverage,
        control_coverage=control_coverage,
    )


def _active_between(weeks: list[date], start: date, end: date) -> bool:
    i = bisect.bisect_left(weeks, start)
    return i < len(weeks) and weeks[i] <= end
