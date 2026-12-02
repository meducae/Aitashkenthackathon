"""Test-only snapshot for the hypothesis engine's validation scenarios (directive 07). Never used outside tests.

build_hypothesis_world(path, fx=..., noise=..., future_weeks=...) writes one `synthetic_evaluation` dataset
`hyp_world` (sellers are codes) with real lineage rows (meta.source_files with sha256), so H14 passes and every
scenario reaches its own evaluator. Weekly series start on Monday 2023-01-02 (130 weeks); the exchange product is
daily on weekdays. Ground truth per scenario (EVENTS):

  oil (scenarios 1, 2, 6, 10, 13, 14): exchange W1-W3 (`executed`) follow a common walk with a +8 % shock in week
      110; stores S1-S6 (verified distinct owners) pass it through, Δlog P = 0.6 Δlog W + 0.3 Δlog W(−1)
      [+ 0.5 Δlog FX(−1) when fx="lagged"; FX shocked +10 % in week 115]. fx="co_move": the rate moves with the
      wholesale walk. S5 alone jumps +6 % in week 120 (an idiosyncratic move). noise: store noise sd.
  sugar (3): V1-V3 (verified distinct owners) share 24 synchronized ±3 % moves; V4-V6 move on their own weeks.
  rice (4): B1, B2 branches of one verified owner CH with identical prices (+5 % in week 100); X1-X3 flat.
  tea (5): P1 on promotion (−15 %, promo = yes) in weeks 95-99, back to its regular price in week 100.
  flour (7): M1's pack changes from 1 kg to 2 kg in week 100 under the same product key.
  salt (8): G1 (Mirobod) +6 % in week 100 with G2 and G5 (Yakkasaroy, 1.0 and 2.0 km away, across the district
      line) moving the same; G3 and G4 (8-10 km) flat. LOCATIONS holds their coordinates.
  cement (H04, H10, H13): exchange sellers E1-E4, 80 weekdays from 2025-03-03, `initial_offered` and `executed`;
      E1 raises its price by 3 % on days 20, 35 and 50 and the others follow the next day; the auction premium is
      2 % (sd 0.2 %) except days 60-62 (9 %), when the offered quantity falls from about 1000 t to 300 t."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

from xray.warehouse.contract import CONTRACT_VERSION, create_contract_tables

WORLD = "hyp_world"
START = date(2023, 1, 2)  # a Monday
WEEKS = 130
DAY_START = date(2025, 3, 3)  # a Monday
DAYS = 80
FILE = "hyp_world_file"
FUTURE_FILE = "hyp_world_future"
SHOCK_WEEK = 110
FX_SHOCK_WEEK = 115
IDIO_WEEK = 120


def week(n: int) -> date:
    return START + timedelta(weeks=n)


def weekday(n: int) -> date:
    return DAY_START + timedelta(days=7 * (n // 5) + n % 5)


@dataclass(frozen=True)
class EventSpec:
    product_key: str
    price_type: str
    entity_ids: tuple[str, ...]
    start: date
    end: date
    market_type: str = "retail"


EVENTS: dict[str, EventSpec] = {
    "common_shock": EventSpec(
        "oil~rt", "retail_shelf", ("S3",), week(SHOCK_WEEK), week(SHOCK_WEEK) + timedelta(6)
    ),
    "fx_move": EventSpec(
        "oil~rt", "retail_shelf", ("S2",), week(FX_SHOCK_WEEK + 1), week(FX_SHOCK_WEEK + 1) + timedelta(6)
    ),
    "idiosyncratic": EventSpec(
        "oil~rt", "retail_shelf", ("S5",), week(IDIO_WEEK), week(IDIO_WEEK) + timedelta(6)
    ),
    "quiet_week": EventSpec("oil~rt", "retail_shelf", ("S4",), week(124), week(124) + timedelta(6)),
    "group_sync": EventSpec(
        "sugar~rt", "retail_shelf", ("V1", "V2", "V3"), week(120), week(120) + timedelta(6)
    ),
    "branches": EventSpec("rice~rt", "retail_shelf", ("B1", "B2"), week(100), week(100) + timedelta(6)),
    "promotion": EventSpec("tea~rt", "retail_shelf", ("P1",), week(100), week(100) + timedelta(6)),
    "pack_change": EventSpec("flour~rt", "retail_shelf", ("M1",), week(100), week(100) + timedelta(6)),
    "local": EventSpec("salt~rt", "retail_shelf", ("G1",), week(100), week(100) + timedelta(6)),
    "auction": EventSpec(
        "cement~ex", "executed", ("E1", "E2", "E3", "E4"), weekday(60), weekday(62), "exchange"
    ),
    "leadership": EventSpec(
        "cement~ex", "executed", ("E1", "E2", "E3", "E4"), weekday(50), weekday(52), "exchange"
    ),
}
LOCATIONS = {  # entity -> (latitude, longitude, district)
    "G1": (41.3000, 69.2800, "Mirobod"),
    "G2": (41.3090, 69.2800, "Yakkasaroy"),  # 1.0 km north
    "G5": (41.3000, 69.3039, "Yakkasaroy"),  # 2.0 km east
    "G3": (41.3900, 69.2800, "Chilonzor"),  # 10 km
    "G4": (41.3000, 69.1840, "Mirobod"),  # 8 km
}


def _u(*parts: object) -> float:
    """Deterministic uniform(−1, 1) from a hash."""
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**63 - 1.0


class _Writer:
    def __init__(self, con: duckdb.DuckDBPyConnection, future_from: date | None) -> None:
        self.con = con
        self.line = 0
        self.future_from = future_from

    def file_for(self, day: date) -> str:
        return FUTURE_FILE if self.future_from is not None and day >= self.future_from else FILE

    def price(
        self,
        oid: str,
        day: date,
        freq: str,
        entity: str,
        owner: str | None,
        product: str,
        key: str,
        spec: str,
        market: str,
        price_type: str,
        price: float,
        unit: str,
        district: str | None = None,
        promo: str | None = None,
    ) -> None:
        self.line += 1
        self.con.execute(
            "INSERT INTO obs.price_observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                WORLD,
                "synthetic_evaluation",
                "test",
                oid,
                day,
                None,
                freq,
                entity,
                owner,
                None,
                product,
                key,
                spec,
                market,
                None,
                None,
                None,
                "toshkent_shahri",
                district,
                price_type,
                Decimal(str(round(price, 4))),
                float(round(price, 4)),
                "UZS",
                unit,
                f"so‘m/{unit}",
                None,
                None,
                promo,
                "accepted",
                True,
                self.file_for(day),
                self.line,
            ],
        )

    def supply(
        self, oid: str, day: date, entity: str, owner: str, key: str, offered: float, sold: float
    ) -> None:
        self.line += 1
        self.con.execute(
            "INSERT INTO obs.supply_observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                WORLD,
                "synthetic_evaluation",
                "test",
                oid,
                day,
                "day",
                entity,
                owner,
                key,
                "exchange",
                Decimal(str(round(offered, 3))),
                Decimal(str(round(sold, 3))),
                "t",
                self.file_for(day),
                self.line,
            ],
        )


def _weekly_store(
    w: _Writer,
    entity: str,
    owner: str,
    product: str,
    key: str,
    spec: str,
    level: float,
    steps: list[float],
    district: str | None = None,
    promo: Sequence[str | None] | None = None,
    specs: Sequence[str] | None = None,
) -> None:
    value = math.log(level)
    for n, step in enumerate(steps):
        value += step
        w.price(
            f"{entity}:{key}:{n}",
            week(n),
            "week",
            entity,
            owner,
            product,
            key,
            specs[n] if specs else spec,
            "retail",
            "retail_shelf",
            round(math.exp(value)),
            "dona",
            district,
            promo[n] if promo else "no",
        )


def build_hypothesis_world(
    path: Path, *, fx: str = "independent", noise: float = 0.002, future_weeks: int = 0
) -> dict[str, EventSpec]:
    if path.exists():
        path.unlink()
    con = duckdb.connect(str(path))
    create_contract_tables(con)
    n_weeks = WEEKS + future_weeks
    w = _Writer(con, week(WEEKS) if future_weeks else None)
    con.execute(
        "INSERT INTO meta.snapshot VALUES (?, ?, 'test', ?, ?, '{}')",
        [
            f"snp_hyp_world_{fx}_{future_weeks}",
            datetime(2026, 12, 2, tzinfo=UTC),
            CONTRACT_VERSION,
            json.dumps({"fixture": True}),
        ],
    )
    con.execute(
        "INSERT INTO meta.datasets VALUES (?, 'test', 'Sinov: gipotezalar olami (sun’iy)', 'synthetic_evaluation',"
        " 'retail_observations', ?, ?, 0, ?, NULL)",
        [
            WORLD,
            START,
            max(week(n_weeks - 1), weekday(DAYS - 1)),
            json.dumps(["Faqat avtomatik testlar uchun sun’iy ma’lumot; sotuvchilar kodlar."]),
        ],
    )
    for file_id in (FILE, FUTURE_FILE) if future_weeks else (FILE,):
        con.execute(
            "INSERT INTO meta.source_files VALUES (?, ?, ?, ?, 0, 0, '[]', 'utf-8', NULL)",
            [file_id, WORLD, f"{file_id}.csv", hashlib.sha256(file_id.encode()).hexdigest()],
        )
    owners: list[tuple[str, str, str | None, bool, str | None]] = []

    # ---- oil: wholesale walk, stores with pass-through, the rate
    walk = [0.0] + [
        0.034 * _u("w", n) + (math.log(1.08) if n == SHOCK_WEEK else 0.0) for n in range(1, n_weeks)
    ]
    fx_steps = [0.0] + [
        0.02 * _u("fx", n) + (math.log(1.10) if fx == "lagged" and n == FX_SHOCK_WEEK else 0.0)
        for n in range(1, n_weeks)
    ]
    if fx == "co_move":
        fx_steps = [0.9 * s + 0.003 * _u("fxc", n) for n, s in enumerate(walk)]
    for entity, level in (("W1", 15_000_000.0), ("W2", 15_300_000.0), ("W3", 14_800_000.0)):
        owners.append((entity, "enterprise", f"OWN-{entity}", True, None))
        value = 0.0
        for n in range(n_weeks):
            value += walk[n]
            w.price(
                f"{entity}:{n}",
                week(n),
                "week",
                entity,
                f"OWN-{entity}",
                "oil",
                "oil~ws",
                "Yog‘ (birja, sinov)",
                "exchange",
                "executed",
                level * math.exp(value + 0.002 * _u(entity, n)),
                "t",
                None,
            )
    for s in range(1, 7):
        entity = f"S{s}"
        owners.append((entity, "store", f"OWN-{entity}", True, "Mirobod"))
        steps = [0.0]
        for n in range(1, n_weeks):
            step = 0.6 * walk[n] + 0.3 * walk[n - 1] + noise * _u(entity, n) * math.sqrt(3)
            if fx == "lagged":
                step += 0.5 * fx_steps[n - 1]
            if entity == "S5" and n == IDIO_WEEK:
                step += math.log(1.06)
            steps.append(step)
        _weekly_store(
            w,
            entity,
            f"OWN-{entity}",
            "oil",
            "oil~rt",
            "Yog‘, 1 l (sinov)",
            21_000.0 + 300 * s,
            steps,
            "Mirobod",
        )
    rate = 11_000.0
    for n in range(n_weeks):
        rate *= math.exp(fx_steps[n])
        w.line += 1
        con.execute(
            "INSERT INTO obs.factor_observations VALUES (?, 'synthetic_evaluation', 'usd_uzs', ?, 'week', ?,"
            " 'UZS per USD', NULL, ?, ?)",
            [WORLD, week(n), round(rate, 2), w.file_for(week(n)), w.line],
        )

    # ---- sugar: V1-V3 synchronized moves
    sync_weeks = sorted({10 + (n * 37) % 105 for n in range(24)} | {120})
    for v in range(1, 7):
        entity = f"V{v}"
        owners.append((entity, "store", f"OWN-{entity}", True, "Chilonzor"))
        own_weeks = {(v * 13 + k * 29) % 125 + 3 for k in range(24)}
        steps = [0.0]
        for n in range(1, n_weeks):
            step = 0.002 * _u(entity, n)
            if v <= 3 and n in sync_weeks:
                step += 0.03 * (1 if n == 120 or _u("sync", n) > 0 else -1)
            if v > 3 and n in own_weeks:
                step += 0.03 * (1 if _u(entity, "dir", n) > 0 else -1)
            steps.append(step)
        _weekly_store(
            w, entity, f"OWN-{entity}", "sugar", "sugar~rt", "Shakar, 1 kg (sinov)", 14_000.0, steps
        )

    # ---- rice: two branches of one owner
    for entity, owner in (
        ("B1", "OWN-CH"),
        ("B2", "OWN-CH"),
        ("X1", "OWN-X1"),
        ("X2", "OWN-X2"),
        ("X3", "OWN-X3"),
    ):
        owners.append((entity, "branch" if owner == "OWN-CH" else "store", owner, True, "Yunusobod"))
        steps = [0.0]
        for n in range(1, n_weeks):
            shared = entity.startswith("B")
            step = 0.002 * _u("CH" if shared else entity, n)
            if shared and n == 100:
                step += math.log(1.05)
            steps.append(step)
        _weekly_store(w, entity, owner, "rice", "rice~rt", "Guruch, 1 kg (sinov)", 18_000.0, steps)

    # ---- tea: a promotion that ends
    for p in range(1, 4):
        entity = f"P{p}"
        owners.append((entity, "store", f"OWN-{entity}", True, "Shayxontohur"))
        steps, promo = [0.0], ["no"]
        for n in range(1, n_weeks):
            step = 0.0
            if entity == "P1" and n == 95:
                step = math.log(0.85)
            if entity == "P1" and n == 100:
                step = -math.log(0.85)
            steps.append(step)
            promo.append("yes" if entity == "P1" and 95 <= n <= 99 else "no")
        _weekly_store(
            w, entity, f"OWN-{entity}", "tea", "tea~rt", "Choy, 100 g (sinov)", 10_000.0, steps, promo=promo
        )

    # ---- flour: a pack change under one key
    for m in range(1, 4):
        entity = f"M{m}"
        owners.append((entity, "store", f"OWN-{entity}", True, "Olmazor"))
        steps = [0.0] + [
            0.002 * _u(entity, n) + (math.log(1.9) if entity == "M1" and n == 100 else 0.0)
            for n in range(1, n_weeks)
        ]
        specs = [
            "Un, 1 kg (sinov)" if (entity != "M1" or n < 100) else "Un, 2 kg (sinov)" for n in range(n_weeks)
        ]
        _weekly_store(
            w, entity, f"OWN-{entity}", "flour", "flour~rt", "Un, 1 kg (sinov)", 9_000.0, steps, specs=specs
        )

    # ---- salt: neighbours across a district line
    for entity, (_, _, district) in LOCATIONS.items():
        owners.append((entity, "store", f"OWN-{entity}", True, district))
        movers = entity in ("G1", "G2", "G5")
        steps = [0.0] + [
            0.002 * _u(entity, n) + (math.log(1.06) if movers and n == 100 else 0.0)
            for n in range(1, n_weeks)
        ]
        _weekly_store(
            w, entity, f"OWN-{entity}", "salt", "salt~rt", "Tuz, 1 kg (sinov)", 4_000.0, steps, district
        )

    # ---- cement: exchange daily (leadership, auction premium, offered quantity)
    leader_days = (20, 35, 50)
    for e in range(1, 5):
        entity = f"E{e}"
        owners.append((entity, "enterprise", f"OWN-{entity}", True, None))
        level = math.log(800_000.0 + 5_000 * e)
        for n in range(DAYS):
            day = weekday(n)
            if any(n == d + (0 if entity == "E1" else 1) for d in leader_days):
                level += math.log(1.03)
            premium = 0.09 if 60 <= n <= 62 else 0.02 + 0.002 * _u(entity, "p", n)
            start = math.exp(level)
            w.price(
                f"{entity}:s:{n}",
                day,
                "day",
                entity,
                f"OWN-{entity}",
                "cement",
                "cement~ex",
                "Sement M400 (birja, sinov)",
                "exchange",
                "initial_offered",
                start,
                "t",
            )
            w.price(
                f"{entity}:x:{n}",
                day,
                "day",
                entity,
                f"OWN-{entity}",
                "cement",
                "cement~ex",
                "Sement M400 (birja, sinov)",
                "exchange",
                "executed",
                start * (1 + premium),
                "t",
            )
            offered = 300.0 if 60 <= n <= 62 else 1000.0 * (1 + 0.05 * _u(entity, "q", n))
            w.supply(f"{entity}:q:{n}", day, entity, f"OWN-{entity}", "cement~ex", offered, offered * 0.8)

    for entity, entity_type, owner_id, verified, entity_district in owners:
        con.execute(
            "INSERT INTO obs.entities VALUES (?, ?, ?, ?, ?, ?, 'toshkent_shahri', ?, false)",
            [WORLD, entity, entity_type, entity, owner_id, verified, entity_district],
        )
    con.execute("UPDATE meta.datasets SET rows = ? WHERE dataset_id = ?", [w.line, WORLD])
    con.close()
    return EVENTS


def location_rows() -> list[dict[str, Any]]:
    return [
        {"kind": "location", "entity_id": e, "latitude": lat, "longitude": lon, "district": d}
        for e, (lat, lon, d) in LOCATIONS.items()
    ]
