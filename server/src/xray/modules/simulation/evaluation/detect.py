"""Production detectors on simulated observations.

This module sees only what an analyst would see: the obs.* tables of a run artefact (prices, owners where disclosed,
promotion flags, regions) and the calendar (sim.dates). It never imports the truth store, never names the truth
table and never reads simulation internals (tests/simulation/test_truth_boundary.py). The cards it writes into the
artefact (eval.cards) are what the scoring step later compares with the hidden truth.

Detectors (each the unchanged production code, fed through a series adapter):
  exchange_weekly_sync@2   weekly synchronized moves (screening.signals.exchange_sync) over ObservationWeeklySource;
                           disclosed owners merge their branches into one unit, undisclosed branches stay separate.
  retail_daily_sync@1      the AI-11 daily retail detector (screening.signals.retail_sync); one search set of all
                           regions, the control is the rest of the set; unknown owners have no vote.
  naive_comovement@1       a simple statistical baseline: per product and day, every agent with |r| >= 3 % in one
                           direction; a card when at least three agents moved; no spread, control or ownership rule.
                           Baseline B of the detector benchmark (synchronised movement without economic controls).
  threshold_move@1         Baseline A of the detector benchmark, never screened by default (BENCHMARK_ONLY): a fixed
                           percentage-change threshold, production's minimum move of 3 %, set in advance. Per product,
                           day and direction, every agent whose price changed by at least that much since the day
                           before; one agent is enough (no synchronisation, spread, control or ownership rule). The
                           grouping by day is what lets its cards meet the matching rule at all: a single-store alert
                           could never reach the owner ratio of 0.75 against a multi-owner event.
  daily_surveillance@1     the surveillance engine (modules.surveillance.service.compute_dataset, default rules, no
                           base-rate table, no market-level supply or auction signals) on a contract-shaped scratch copy
                           of the replicate's observations. Its signals are per-series leads (sudden moves, persistent
                           episodes, deviations from the market): scored like cards, so group-target precision is low by
                           construction; the attribution of its unmatched signals shows what it reacts to. Runs only up
                           to SURVEILLANCE_MAX_SERIES entity-product series; a larger run records the skip and its
                           reason in the detection summary.

Card ranks: retail cards keep the AI-11 queue order; weekly cards are ordered by |d| desc, group size desc, then week,
product and members; naive cards by the number of movers desc, then day and product; threshold cards by the median
size of the change desc, then the number of movers desc, then day, product and direction. A rank is an order, never a
probability.

run_detectors_on_artifact records, per detector, its version, card count and the seconds its detection took over the
observation replicates (time.perf_counter; loading the observations is not included)."""

from __future__ import annotations

import time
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
    "exchange_weekly_sync": "2",  # complete weeks only (no effect here: the whole run is screened)
    "retail_daily_sync": "1",
    "naive_comovement": "1",
    "daily_surveillance": "1",
}
# Baseline A of the detector benchmark: callable by name (benchmark, evaluation request), never a default, so runs and
# the lab's evaluations screen only DETECTORS.
BENCHMARK_ONLY: dict[str, str] = {"threshold_move": "1"}
VERSIONS: dict[str, str] = {**DETECTORS, **BENCHMARK_ONLY}
THRESHOLD_MIN_MOVE = Thresholds().min_move  # production's minimum move (3 %), fixed in advance, never tuned
SURVEILLANCE_MAX_SERIES = 2000
SIM_CALENDAR = "simulation_calendar"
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
        "SELECT * EXCLUDE (replicate) FROM obs.price_observations WHERE replicate = ? ORDER BY _line",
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
    # the statistical DOUBLE (price_value) feeds the detector; the exact DECIMAL column is dropped
    return obs.drop(columns=["price"], errors="ignore").rename(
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


def daily_changes(obs: pd.DataFrame) -> pd.DataFrame:
    """Eligible day-on-day changes r (percent) of each entity and product; a pair across a missing day is skipped."""
    df = obs.loc[obs["eligible"].astype(bool), ["entity_id", "product_key", "obs_date", "price_value"]]
    df = df.sort_values(["entity_id", "product_key", "obs_date"])
    g = df.groupby(["entity_id", "product_key"], sort=False)
    prev_date, prev_price = g["obs_date"].shift(1), g["price_value"].shift(1)
    gap = (pd.to_datetime(df["obs_date"]) - pd.to_datetime(prev_date)).dt.days
    return df.assign(r=100.0 * (df["price_value"] / prev_price - 1.0))[gap == 1]


def naive_cards(obs: pd.DataFrame, start: date, replicate: int) -> list[Card]:
    if obs.empty:
        return []
    df = daily_changes(obs)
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


def threshold_cards(obs: pd.DataFrame, start: date, replicate: int) -> list[Card]:
    """Baseline A: per product, day and direction, the agents whose price moved by at least THRESHOLD_MIN_MOVE % since
    the day before; one mover makes a card. Ranked by the median size of the change, largest first."""
    if obs.empty:
        return []
    df = daily_changes(obs)
    regions = tuple(sorted(obs["region_id"].dropna().unique()))
    found = []
    for direction, sign in (("up", 1.0), ("down", -1.0)):
        movers = df[sign * df["r"] >= THRESHOLD_MIN_MOVE]
        for (product, day), rows in movers.groupby(["product_key", "obs_date"], sort=True):
            size = float((sign * rows["r"]).median())
            found.append((product, day, direction, tuple(sorted(map(str, rows["entity_id"]))), size))
    found.sort(key=lambda f: (-f[4], -len(f[3]), f[1], f[0], f[2]))
    return [
        Card(
            detector="threshold_move",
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
            score=size,
            control_moved=False,
            repeated=False,
        )
        for rank, (product, day, direction, agents, size) in enumerate(found, start=1)
    ]


def surveillance_cards(obs: pd.DataFrame, start: date, replicate: int) -> list[Card]:
    """The surveillance engine over one replicate. `obs` must carry every obs.price_observations contract column."""
    from xray.modules.surveillance.data import dataset_meta
    from xray.modules.surveillance.engine import RateTable
    from xray.modules.surveillance.rules import default_rules
    from xray.modules.surveillance.service import compute_dataset
    from xray.warehouse.contract import create_contract_tables

    if obs.empty:
        return []
    ds = str(obs["dataset_id"].iloc[0])
    scratch = duckdb.connect()
    try:
        create_contract_tables(scratch)
        columns = [
            str(r[0])
            for r in scratch.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_schema = 'obs' "
                "AND table_name = 'price_observations' ORDER BY ordinal_position"
            ).fetchall()
        ]
        scratch.register("o_v", obs[columns])
        scratch.execute("INSERT INTO obs.price_observations BY NAME SELECT * FROM o_v")
        entities = obs[["entity_id", "owner_id", "region_id"]].drop_duplicates("entity_id")
        scratch.register("e_v", entities)
        scratch.execute(
            """INSERT INTO obs.entities SELECT ?, entity_id, 'virtual_agent', entity_id, owner_id,
               owner_id IS NOT NULL, region_id, NULL, false FROM e_v""",
            [ds],
        )
        last = max(obs["obs_date"])
        scratch.register("d_v", pd.DataFrame({"cal_date": pd.date_range(start, last, freq="D").date}))
        scratch.execute(
            "INSERT INTO obs.trading_calendar SELECT ?, cal_date, true, 'simulation_calendar' FROM d_v",
            [SIM_CALENDAR],
        )
        scratch.execute(
            "INSERT INTO meta.datasets VALUES (?, 'simulation', 'Simulyatsiya (virtual bozor)', ?, "
            "'retail_observations', ?, ?, ?, '{}', ?)",
            [ds, DATA_CLASS, start, last, len(obs), SIM_CALENDAR],
        )
        meta = dataset_meta(scratch, ds)
        assert meta is not None
        comp = compute_dataset(scratch, meta, default_rules(), RateTable(()), market_signals=False)
    finally:
        scratch.close()
    regions = tuple(sorted(obs["region_id"].dropna().unique()))
    cards: list[Card] = []
    for signal in comp.signals:  # already ranked: tier, |magnitude|, stable key
        if not (signal.entity_id and signal.product_key and signal.direction in ("up", "down")):
            continue
        extra = {e["entity_id"] for e in signal.extra_entities if "entity_id" in e}
        agents = tuple(sorted({signal.entity_id, *extra}))
        cards.append(
            Card(
                detector="daily_surveillance",
                replicate=replicate,
                rank=len(cards) + 1,
                product_key=signal.product_key,
                direction=signal.direction,
                regions=regions,
                start_day=_day(signal.start_date, start),
                end_day=_day(signal.end_date, start),
                available_day=_day(signal.end_date, start),
                agents=agents,
                units=agents,
                d_pp=None,
                score=abs(signal.magnitude),
                control_moved=False,
                repeated=False,
            )
        )
    return cards


RUNNERS = {
    "exchange_weekly_sync": weekly_cards,
    "retail_daily_sync": retail_cards,
    "naive_comovement": naive_cards,
    "daily_surveillance": surveillance_cards,
    "threshold_move": threshold_cards,
}


def series_count(obs: pd.DataFrame) -> int:
    return int(obs[["entity_id", "product_key"]].drop_duplicates().shape[0]) if len(obs) else 0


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


def surveillance_skip_reason(n_series: int) -> str | None:
    """Why daily surveillance is not screened in-run on an observation replicate with this many series (None: it is
    screened). The run and the benchmark apply this one rule."""
    if n_series <= SURVEILLANCE_MAX_SERIES:
        return None
    return f"{n_series} ta seriya > {SURVEILLANCE_MAX_SERIES}: kunlik kuzatuv hisob ichida tekshirilmadi"


def run_detectors_on_artifact(
    con: duckdb.DuckDBPyConnection, detectors: tuple[str, ...] = tuple(DETECTORS)
) -> dict[str, Any]:
    """Screen every observation replicate of an open (not yet stored) artefact and write eval.cards."""
    start = calendar_start(con)
    cards: list[Card] = []
    skipped: dict[str, str] = {}
    seconds: dict[str, float] = dict.fromkeys(detectors, 0.0)
    for replicate in observation_replicates(con):
        obs = load_observations(con, replicate)
        active = detectors
        n_series = series_count(obs)
        reason = surveillance_skip_reason(n_series) if "daily_surveillance" in detectors else None
        if reason is not None:
            active = tuple(d for d in detectors if d != "daily_surveillance")
            skipped["daily_surveillance"] = reason
        for name in active:
            t0 = time.perf_counter()
            cards.extend(detect_cards(obs, start, replicate, (name,)))
            seconds[name] += time.perf_counter() - t0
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
        [v for d in detectors for v in (d, VERSIONS[d])],
    )
    counts = frame.groupby("detector").size().to_dict() if len(frame) else {}
    return {
        "detectors": {
            d: {"version": VERSIONS[d], "cards": int(counts.get(d, 0)), "seconds": round(seconds[d], 3)}
            for d in detectors
        },
        "replicates_screened": len(observation_replicates(con)),
        "skipped": skipped,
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
