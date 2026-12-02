"""Production detectors on simulated observations.

This module sees only what an analyst would see: the obs.* tables of a run artefact (prices, owners where disclosed,
promotion flags, regions) and the calendar (sim.dates). It never imports the truth store, never names the truth
table and never reads simulation internals (tests/simulation/test_truth_boundary.py). The cards it writes into the
artefact (eval.cards) are what the scoring step later compares with the hidden truth.

Detectors (each the unchanged production code, fed through a series adapter):
  exchange_weekly_sync@1   weekly synchronized moves (screening.signals.exchange_sync) over ObservationWeeklySource;
                           disclosed owners merge their branches into one unit, undisclosed branches stay separate.
  retail_daily_sync@1      the AI-11 daily retail detector (screening.signals.retail_sync); one search set of all
                           regions, the control is the rest of the set; unknown owners have no vote.
  naive_comovement@1       a simple statistical baseline: per product and day, every agent with |r| >= 3 % in one
                           direction; a card when at least three agents moved; no spread, control or ownership rule.

Card ranks: retail cards keep the AI-11 queue order; weekly cards are ordered by |d| desc, group size desc, then week,
product and members; naive cards by the number of movers desc, then day and product. A rank is an order, never a
probability."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

import duckdb
import numpy as np
import pandas as pd

from xray.modules.screening.signals.exchange_sync import detect_weekly_sync
from xray.modules.screening.signals.grouping import GROUP_SPECIFIC, Thresholds
from xray.modules.screening.signals.ownership import build_view
from xray.modules.screening.signals.retail_sync import detect as detect_retail
from xray.modules.screening.signals.series import ObservationWeeklySource

DATA_CLASS = "simulation_output"
DETECTORS: dict[str, str] = {
    "exchange_weekly_sync": "1",
    "retail_daily_sync": "1",
    "naive_comovement": "1",
}
NAIVE_MIN_MOVE = 3.0
NAIVE_MIN_AGENTS = 3


@dataclass(frozen=True)
class Card:
    detector: str
    replicate: int
    rank: int
    product_key: str
    direction: str
    regions: tuple[str, ...]
    start_day: int
    end_day: int
    available_day: int  # first day on which the detector could have raised the card
    agents: tuple[str, ...]  # entity ids behind the card
    units: tuple[str, ...]  # the detector's own units (owners, merged sellers or entities)
    d_pp: float | None
    score: float
    control_moved: bool
    repeated: bool


CARD_COLUMNS = tuple(Card.__dataclass_fields__)


def calendar_start(con: duckdb.DuckDBPyConnection) -> date:
    row = con.execute("SELECT CAST(min(obs_date) AS DATE) FROM sim.dates").fetchone()
    if row is None or row[0] is None:
        raise ValueError("artefact has no calendar")
    first: date = row[0]
    return first


def observation_replicates(con: duckdb.DuckDBPyConnection) -> list[int]:
    rows = con.execute("SELECT DISTINCT replicate FROM obs.price_observations ORDER BY 1").fetchall()
    return [int(r[0]) for r in rows]


def load_observations(con: duckdb.DuckDBPyConnection, replicate: int) -> pd.DataFrame:
    obs = con.execute(
        """SELECT data_class, CAST(obs_date AS DATE) AS obs_date, entity_id, owner_id, product_key, region_id,
                  price_value, promo, eligible, observation_id, _file_id, _line
           FROM obs.price_observations WHERE replicate = ? ORDER BY _line""",
        [replicate],
    ).df()
    obs["obs_date"] = pd.to_datetime(obs["obs_date"]).dt.date
    obs["owner_id"] = obs["owner_id"].astype(object).where(obs["owner_id"].notna(), None)
    return obs


def _day(d: date, start: date) -> int:
    return (d - start).days


def weekly_cards(obs: pd.DataFrame, start: date, replicate: int) -> list[Card]:
    frame = ObservationWeeklySource(obs).weekly_moves([], None, None)
    if frame.empty:
        return []
    disclosed = obs.loc[obs["owner_id"].notna(), ["owner_id", "entity_id"]].drop_duplicates()
    links = [(str(o), str(e), "owner") for o, e in disclosed.itertuples(index=False)]
    view = build_view(frame["seller_inn"].unique(), links, None)
    regions = tuple(sorted(obs["region_id"].dropna().unique()))
    events = [e for e in detect_weekly_sync(frame, Thresholds(), view) if e.classification == GROUP_SPECIFIC]
    events.sort(
        key=lambda e: (
            -round(abs(e.assessment.d_pp or 0.0), 9),
            -len(e.group.members),
            e.week,
            e.product_key,
            e.group.members,
        )
    )
    cards = []
    for rank, e in enumerate(events, start=1):
        first = max(0, _day(e.week, start))
        agents = tuple(sorted({s for u in e.group.members for s in view.members(u)}))
        cards.append(
            Card(
                detector="exchange_weekly_sync",
                replicate=replicate,
                rank=rank,
                product_key=e.product_key,
                direction=e.direction,
                regions=regions,
                start_day=first,
                end_day=_day(e.week, start) + 6,
                available_day=_day(e.week, start) + 6,
                agents=agents,
                units=e.group.members,
                d_pp=e.assessment.d_pp,
                score=abs(e.assessment.d_pp or 0.0),
                control_moved=e.assessment.control_moved,
                repeated=False,
            )
        )
    return cards


def retail_frame(obs: pd.DataFrame) -> pd.DataFrame:
    return obs.rename(
        columns={
            "price_value": "price",
            "observation_id": "row_id",
            "_file_id": "source_file_id",
            "_line": "source_line",
        }
    )


def retail_cards(obs: pd.DataFrame, start: date, replicate: int) -> list[Card]:
    regions = sorted(obs["region_id"].dropna().unique())
    if obs.empty or not regions:
        return []
    result = detect_retail(
        retail_frame(obs), data_class=DATA_CLASS, search_regions=regions, control_regions=[]
    )
    entities = obs.loc[obs["owner_id"].notna(), ["owner_id", "entity_id"]].drop_duplicates()
    branches: dict[str, list[str]] = {
        str(o): sorted(map(str, g["entity_id"])) for o, g in entities.groupby("owner_id", sort=False)
    }
    cards = []
    for rank, ep in enumerate(result.episodes, start=1):
        gd = ep.selected
        cards.append(
            Card(
                detector="retail_daily_sync",
                replicate=replicate,
                rank=rank,
                product_key=ep.product_key,
                direction=ep.direction,
                regions=tuple(regions),
                start_day=_day(ep.start, start),
                end_day=_day(ep.end, start),
                available_day=_day(ep.start, start),
                agents=tuple(sorted(a for owner in ep.members for a in branches.get(owner, []))),
                units=ep.members,
                d_pp=gd.assessment.d_pp,
                score=ep.abs_d,
                control_moved=gd.assessment.control_moved,
                repeated=ep.repeated,
            )
        )
    return cards


def naive_cards(obs: pd.DataFrame, start: date, replicate: int) -> list[Card]:
    if obs.empty:
        return []
    df = obs.loc[obs["eligible"].astype(bool), ["entity_id", "product_key", "obs_date", "price_value"]]
    df = df.sort_values(["entity_id", "product_key", "obs_date"])
    g = df.groupby(["entity_id", "product_key"], sort=False)
    prev_date, prev_price = g["obs_date"].shift(1), g["price_value"].shift(1)
    gap = (pd.to_datetime(df["obs_date"]) - pd.to_datetime(prev_date)).dt.days
    df = df.assign(r=100.0 * (df["price_value"] / prev_price - 1.0))[gap == 1]
    regions = tuple(sorted(obs["region_id"].dropna().unique()))
    found = []
    for direction, sign in (("up", 1.0), ("down", -1.0)):
        movers = df[sign * df["r"] >= NAIVE_MIN_MOVE]
        for (product, day), rows in movers.groupby(["product_key", "obs_date"], sort=True):
            if len(rows) >= NAIVE_MIN_AGENTS:
                found.append(
                    (
                        product,
                        day,
                        direction,
                        tuple(sorted(map(str, rows["entity_id"]))),
                        float(rows["r"].median()),
                    )
                )
    found.sort(key=lambda f: (-len(f[3]), f[1], f[0], f[2]))
    return [
        Card(
            detector="naive_comovement",
            replicate=replicate,
            rank=rank,
            product_key=str(product),
            direction=direction,
            regions=regions,
            start_day=_day(day, start),
            end_day=_day(day, start),
            available_day=_day(day, start),
            agents=agents,
            units=agents,
            d_pp=None,
            score=float(len(agents)),
            control_moved=False,
            repeated=False,
        )
        for rank, (product, day, direction, agents, _median) in enumerate(found, start=1)
    ]


RUNNERS = {
    "exchange_weekly_sync": weekly_cards,
    "retail_daily_sync": retail_cards,
    "naive_comovement": naive_cards,
}


def detect_cards(obs: pd.DataFrame, start: date, replicate: int, detectors: tuple[str, ...]) -> list[Card]:
    classes = set(obs["data_class"].dropna().unique())
    if classes - {DATA_CLASS}:
        raise ValueError(f"only {DATA_CLASS} observations are screened here, got {sorted(classes)}")
    cards: list[Card] = []
    for name in detectors:
        cards.extend(RUNNERS[name](obs, start, replicate))
    return cards


def cards_frame(cards: list[Card]) -> pd.DataFrame:
    rows = [asdict(c) for c in cards]
    frame = pd.DataFrame(rows, columns=list(CARD_COLUMNS))
    for column in ("regions", "agents", "units"):
        frame[column] = [list(v) for v in frame[column]]
    return frame


def run_detectors_on_artifact(
    con: duckdb.DuckDBPyConnection, detectors: tuple[str, ...] = tuple(DETECTORS)
) -> dict[str, Any]:
    """Screen every observation replicate of an open (not yet stored) artefact and write eval.cards."""
    start = calendar_start(con)
    cards: list[Card] = []
    for replicate in observation_replicates(con):
        cards.extend(detect_cards(load_observations(con, replicate), start, replicate, detectors))
    frame = cards_frame(cards)
    con.execute("CREATE SCHEMA IF NOT EXISTS eval")
    con.execute(
        """CREATE TABLE eval.cards (detector VARCHAR, replicate INTEGER, rank INTEGER, product_key VARCHAR,
           direction VARCHAR, regions VARCHAR[], start_day INTEGER, end_day INTEGER, available_day INTEGER,
           agents VARCHAR[], units VARCHAR[], d_pp DOUBLE, score DOUBLE, control_moved BOOLEAN, repeated BOOLEAN)"""
    )
    if len(frame):
        con.register("cards_v", frame)
        con.execute("INSERT INTO eval.cards SELECT * FROM cards_v")
        con.unregister("cards_v")
    con.execute(
        "CREATE TABLE eval.detectors AS SELECT * FROM (VALUES "
        + ", ".join("(?, ?)" for _ in detectors)
        + ") t(detector, version)",
        [v for d in detectors for v in (d, DETECTORS[d])],
    )
    counts = frame.groupby("detector").size().to_dict() if len(frame) else {}
    return {
        "detectors": {d: {"version": DETECTORS[d], "cards": int(counts.get(d, 0))} for d in detectors},
        "replicates_screened": len(observation_replicates(con)),
        "data_class": DATA_CLASS,
    }


def read_cards(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    tables = {
        r[0]
        for r in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'eval'"
        ).fetchall()
    }
    if "cards" not in tables:
        return pd.DataFrame(columns=list(CARD_COLUMNS))
    frame = con.execute("SELECT * FROM eval.cards ORDER BY detector, replicate, rank").df()
    for column in ("regions", "agents", "units"):
        frame[column] = [tuple(v) for v in frame[column]]
    frame["d_pp"] = frame["d_pp"].astype(float).where(np.isfinite(frame["d_pp"].astype(float)), None)
    return frame
