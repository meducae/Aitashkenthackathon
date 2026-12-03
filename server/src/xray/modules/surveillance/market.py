"""Surveillance's market-watch provider (decision 66): episode and signal counts for the rows of data's
GET /observations/market-watch, from the latest succeeded surveillance run of each daily dataset on the snapshot.

Counts, not verdicts: a row's count is how many leads the rules have raised for that product and price type, never a
finding about the market. Episodes are the ongoing ones; signals are those still open (not dismissed), without the
data-quality signals (they are data issues, never market leads). A row the rules do not cover gets no cell rather
than a zero: a weekly or monthly row (the rules run on daily series), a regional or district row (surveillance's daily
series are enterprise-level and their market rows national), and a dataset without a run (said in the note).

`counts_for_rows` holds the logic over a structural row; data's protocol adapter (`market_watch_counts(con, request,
rows) -> ProviderResult`) is added when data's market_watch module reaches this branch.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from sqlalchemy import Connection, func, select

from xray.db.schema import ana
from xray.modules.surveillance import store

MAX_EVENT_KEYS = 10  # data's MarketWatchCount.event_keys
RANGE_PAIR = "range"  # data's price_type for a dataset's range_min/range_max pair
RANGE_TYPES = ("range_min", "range_max")
OPEN_SIGNAL_STATES = ("new", "reviewing", "escalated")


class WatchRow(Protocol):
    """The fields of data's MarketWatchRow this provider reads."""

    @property
    def row_id(self) -> str: ...
    @property
    def dataset_id(self) -> str: ...
    @property
    def product_key(self) -> str: ...
    @property
    def price_type(self) -> str: ...
    @property
    def freq(self) -> str: ...
    @property
    def geography(self) -> str | None: ...


@dataclass(frozen=True)
class Counts:
    count: int
    event_keys: list[str]  # terminal `event` values: "episode:<episode_key>", "signal:<signal_key>"
    as_of: date | None  # the newest end date among the counted items


def _counts(items: list[tuple[str, date]], prefix: str) -> Counts:
    return Counts(
        count=len(items),
        event_keys=[f"{prefix}:{key}" for key, _ in items[:MAX_EVENT_KEYS]],
        as_of=max((d for _, d in items), default=None),
    )


def counts_for_rows(
    conn: Connection, snapshot_id: str, rows: Sequence[WatchRow]
) -> tuple[dict[str, tuple[Counts, Counts]], list[str]]:
    """Row id -> (episodes, signals) for the rows the rules cover, and the datasets of such rows without a run."""
    covered: dict[str, list[WatchRow]] = defaultdict(list)
    for r in rows:
        if r.freq == "day" and r.geography in (None, "national"):
            covered[r.dataset_id].append(r)
    cells: dict[str, tuple[Counts, Counts]] = {}
    without_run: list[str] = []
    e, s, st = ana.price_episodes.c, ana.signals.c, ana.signal_states.c
    for dataset_id, mine in sorted(covered.items()):
        run_id = store.latest_run_id(conn, dataset_id, snapshot_id)
        if run_id is None:
            without_run.append(dataset_id)
            continue
        products = sorted({r.product_key for r in mine})
        episodes: dict[tuple[str, str], list[tuple[str, date]]] = defaultdict(list)
        for product_key, price_type, key, end in conn.execute(
            select(e.product_key, e.price_type, e.episode_key, e.end_date)
            .where(e.run_id == run_id, e.status == "ongoing", e.product_key.in_(products))
            .order_by(e.end_date.desc(), e.episode_key)
        ):
            episodes[(product_key, price_type)].append((key, end))
        signals: dict[tuple[str, str], list[tuple[str, date]]] = defaultdict(list)
        for product_key, price_type, key, end in conn.execute(
            select(s.product_key, s.metrics["price_type"].astext, s.signal_key, s.period_end)
            .select_from(ana.signals.outerjoin(ana.signal_states, st.signal_key == s.signal_key))
            .where(
                s.run_id == run_id,
                s.kind != "insufficient_data",
                func.coalesce(st.status, "new").in_(OPEN_SIGNAL_STATES),
                s.product_key.in_(products),
            )
            .order_by(s.priority_rank, s.signal_key)
        ):
            if price_type:  # a market-level signal (no price type) belongs to no single row
                signals[(product_key, price_type)].append((key, end))
        for r in mine:
            types = RANGE_TYPES if r.price_type == RANGE_PAIR else (r.price_type,)
            eps = sorted(
                (i for t in types for i in episodes[(r.product_key, t)]),
                key=lambda x: (-x[1].toordinal(), x[0]),
            )
            sigs = [i for t in types for i in signals[(r.product_key, t)]]
            cells[r.row_id] = (_counts(eps, "episode"), _counts(sigs, "signal"))
    return cells, without_run
