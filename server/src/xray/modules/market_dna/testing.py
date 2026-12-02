"""Test-only snapshots for Market DNA, price explanation and local markets. Never used outside tests.

build_dna_world(path): a synthetic (`synthetic_evaluation`) world with a documented ground truth:
  dataset `dna_world`, product `oil`:
    * exchange series W1..W3 (`executed`, weekly, 120 weeks from 2024-01-01): a common wholesale index that follows
      a deterministic pseudo-random walk (weekly sd ≈ 2 %);
    * retail stores (`retail_shelf`, weekly) with TRUE pass-through Δlog P_t = 0.6 Δlog W_t + 0.3 Δlog W_(t−1) (+0.2 %
      noise), so the long-run wholesale pass-through is 0.9 and the response lag is 0:
        R1, R2  verified owner OWN-A (one competitor, identical changes: centralized pricing), district Mirobod
        R3      verified owner OWN-B, district Chilonzor
        R4      unverified owner, district Mirobod
        R5      unverified owner, district Yashnobod
    * a district aggregate DIST-MIROBOD (`district_average`, weekly) = mean of R1, R2, R4;
    * a city aggregate CITY (`average_market`, monthly) = mean of all stores in the month;
    * the world's own USD/UZS rates (`usd_uzs`, weekly), independent of every price (true elasticity 0);
    * an event: R5 +6 % in week 100 with nothing else moving (an idiosyncratic retail move), and a common wholesale
      shock of +8 % in week 90 that passes through to every store.

build_reference_snapshot(path, reference_dir): the public files of data/reference loaded into the obs layer with
their observed classes: CBU USD/UZS (observed_public, 3 days), SIAT 3780 monthly Tashkent averages
(aggregated_observations) and narxtahlil weekly district prices (aggregated_observations); beside them a synthetic
uzex.uz-shaped monitoring set (`synthetic_monitoring_rows`: two coded sellers, daily min/max, no real value) stands in
for an observed_public exchange source. Dataset ids here are test ids; the services never hard-code them."""

from __future__ import annotations

import csv
import hashlib
import json
import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

from xray.warehouse.contract import CONTRACT_VERSION, create_contract_tables

WORLD = "dna_world"
WORLD_START = date(2024, 1, 1)  # a Monday
WORLD_WEEKS = 120
WHOLESALE_KEY = "oil~ws000001"
RETAIL_KEY = "oil~rt000001"
CITY_KEY = "oil~ct000001"
TRUE_PASS_THROUGH = (0.6, 0.3)
COMMON_SHOCK_WEEK = 90
IDIOSYNCRATIC_WEEK = 100
IDIOSYNCRATIC_ENTITY = "R5"


@dataclass(frozen=True)
class WorldTruth:
    dataset_id: str = WORLD
    wholesale_key: str = WHOLESALE_KEY
    retail_key: str = RETAIL_KEY
    city_key: str = CITY_KEY
    pass_through_long_run: float = sum(TRUE_PASS_THROUGH)
    common_shock_week: date = WORLD_START + timedelta(weeks=COMMON_SHOCK_WEEK)
    idiosyncratic_week: date = WORLD_START + timedelta(weeks=IDIOSYNCRATIC_WEEK)
    idiosyncratic_entity: str = IDIOSYNCRATIC_ENTITY
    chain_owner: str = "OWN-A"
    chain_entities: tuple[str, ...] = ("R1", "R2")
    district_aggregate: str = "DIST-MIROBOD"


TRUTH = WorldTruth()
STORES = {
    "R1": ("OWN-A", True, "Mirobod", 21_000.0),
    "R2": ("OWN-A", True, "Mirobod", 21_000.0),
    "R3": ("OWN-B", True, "Chilonzor", 21_600.0),
    "R4": (None, False, "Mirobod", 20_400.0),
    "R5": (None, False, "Yashnobod", 22_200.0),
}


def _u(*parts: object) -> float:
    """Deterministic uniform(−1, 1) from a hash (no RNG state shared with other fixtures)."""
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**63 - 1.0


def _wholesale_steps() -> list[float]:
    steps = [0.0]
    for week in range(1, WORLD_WEEKS):
        step = 0.034 * _u("w", week)  # uniform(−3.4 %, 3.4 %): sd ≈ 2 %
        if week == COMMON_SHOCK_WEEK:
            step += math.log(1.08)
        steps.append(step)
    return steps


def _meta(con: duckdb.DuckDBPyConnection, snapshot: str) -> None:
    con.execute(
        "INSERT INTO meta.snapshot VALUES (?, ?, 'test', ?, ?, '{}')",
        [snapshot, datetime(2026, 12, 2, tzinfo=UTC), CONTRACT_VERSION, json.dumps({"fixture": True})],
    )


def _price(con: duckdb.DuckDBPyConnection, row: dict[str, Any]) -> None:
    defaults: dict[str, Any] = {
        "obs_ts": None,
        "owner_id": None,
        "branch_id": None,
        "contract_type": None,
        "auction_type": None,
        "segment": None,
        "region_id": "toshkent_shahri",
        "district": None,
        "currency": "UZS",
        "quantity": None,
        "quantity_unit": None,
        "promo": None,
        "reliability_state": "accepted",
        "eligible": True,
    }
    r = {**defaults, **row}
    con.execute(
        "INSERT INTO obs.price_observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [
            r["dataset_id"],
            r["data_class"],
            r["source_id"],
            r["observation_id"],
            r["obs_date"],
            r["obs_ts"],
            r["freq"],
            r["entity_id"],
            r["owner_id"],
            r["branch_id"],
            r["product_id"],
            r["product_key"],
            r["spec_label"],
            r["market_type"],
            r["contract_type"],
            r["auction_type"],
            r["segment"],
            r["region_id"],
            r["district"],
            r["price_type"],
            Decimal(str(round(r["price"], 4))),
            float(r["price"]),
            r["currency"],
            r["unit"],
            r["price_unit_label"],
            r["quantity"],
            r["quantity_unit"],
            r["promo"],
            r["reliability_state"],
            r["eligible"],
            r["file_id"],
            r["line"],
        ],
    )


def build_dna_world(path: Path) -> WorldTruth:
    if path.exists():
        path.unlink()
    con = duckdb.connect(str(path))
    create_contract_tables(con)
    _meta(con, "snp_dna_world")
    end = WORLD_START + timedelta(weeks=WORLD_WEEKS - 1)
    con.execute(
        "INSERT INTO meta.datasets VALUES (?, 'test', 'Sinov: DNK olami (sun’iy)', 'synthetic_evaluation',"
        " 'retail_observations', ?, ?, 0, ?, NULL)",
        [WORLD, WORLD_START, end, json.dumps(["Faqat avtomatik testlar uchun sun’iy ma’lumot."])],
    )
    entities: list[tuple[str, str, str, str | None, bool, str | None]] = [
        ("W1", "enterprise", "W1", "W-OWN-1", True, None),
        ("W2", "enterprise", "W2", "W-OWN-2", True, None),
        ("W3", "enterprise", "W3", "W-OWN-3", True, None),
    ]
    for store, (owner, verified, district, _) in STORES.items():
        entities.append((store, "store", f"Do‘kon {store}", owner, verified, district))
    entities.append(
        (TRUTH.district_aggregate, "district_aggregate", "Mirobod tumani (o‘rtacha)", None, False, "Mirobod")
    )
    entities.append(("CITY", "city_aggregate", "Toshkent shahri (o‘rtacha)", None, False, None))
    for row in entities:
        con.execute(
            "INSERT INTO obs.entities VALUES (?, ?, ?, ?, ?, ?, 'toshkent_shahri', ?, false)", [WORLD, *row]
        )
    steps = _wholesale_steps()
    log_w = [sum(steps[: i + 1]) for i in range(WORLD_WEEKS)]
    line = 0
    base = {
        "dataset_id": WORLD,
        "data_class": "synthetic_evaluation",
        "source_id": "test",
        "file_id": "world",
        "product_id": "oil",
    }
    for entity_id, level in (("W1", 15_000_000.0), ("W2", 15_300_000.0), ("W3", 14_800_000.0)):
        for week in range(WORLD_WEEKS):
            line += 1
            price = level * math.exp(log_w[week] + 0.002 * _u(entity_id, week))
            _price(
                con,
                {
                    **base,
                    "observation_id": f"{entity_id}:{week}",
                    "obs_date": WORLD_START + timedelta(weeks=week),
                    "freq": "week",
                    "entity_id": entity_id,
                    "owner_id": f"W-OWN-{entity_id[1]}",
                    "product_key": WHOLESALE_KEY,
                    "spec_label": "Yog‘ (birja, sinov)",
                    "market_type": "exchange",
                    "price_type": "executed",
                    "price": price,
                    "unit": "t",
                    "price_unit_label": "so‘m/t",
                    "line": line,
                },
            )
    beta0, beta1 = TRUE_PASS_THROUGH
    store_logs: dict[str, list[float]] = {}
    for store, (owner, _, district, level) in STORES.items():
        value = math.log(level)
        path_values = [value]
        for week in range(1, WORLD_WEEKS):
            shared = store in TRUTH.chain_entities  # one owner sets one price for both branches
            noise = 0.002 * _u("chain" if shared else store, week)
            value += beta0 * steps[week] + beta1 * steps[week - 1] + noise
            if store == IDIOSYNCRATIC_ENTITY and week == IDIOSYNCRATIC_WEEK:
                value += math.log(1.06)
            path_values.append(value)
        store_logs[store] = path_values
        for week, v in enumerate(path_values):
            line += 1
            _price(
                con,
                {
                    **base,
                    "observation_id": f"{store}:{week}",
                    "obs_date": WORLD_START + timedelta(weeks=week),
                    "freq": "week",
                    "entity_id": store,
                    "owner_id": owner,
                    "product_key": RETAIL_KEY,
                    "spec_label": "Yog‘, 1 l (chakana, sinov)",
                    "market_type": "retail",
                    "price_type": "retail_shelf",
                    "price": round(math.exp(v), 0),
                    "unit": "l",
                    "price_unit_label": "so‘m/l",
                    "district": district,
                    "line": line,
                },
            )
    for week in range(WORLD_WEEKS):
        line += 1
        mean = sum(math.exp(store_logs[s][week]) for s in ("R1", "R2", "R4")) / 3
        _price(
            con,
            {
                **base,
                "observation_id": f"DIST:{week}",
                "obs_date": WORLD_START + timedelta(weeks=week),
                "freq": "week",
                "entity_id": TRUTH.district_aggregate,
                "product_key": RETAIL_KEY,
                "spec_label": "Yog‘, 1 l (tuman o‘rtacha, sinov)",
                "market_type": "retail",
                "price_type": "district_average",
                "price": round(mean, 0),
                "unit": "l",
                "price_unit_label": "so‘m/l",
                "district": "Mirobod",
                "line": line,
            },
        )
    months: dict[date, list[float]] = {}
    for week in range(WORLD_WEEKS):
        day = WORLD_START + timedelta(weeks=week)
        months.setdefault(day.replace(day=1), []).extend(math.exp(store_logs[s][week]) for s in STORES)
    for month, values in sorted(months.items()):
        line += 1
        _price(
            con,
            {
                **base,
                "observation_id": f"CITY:{month}",
                "obs_date": month,
                "freq": "month",
                "entity_id": "CITY",
                "product_key": CITY_KEY,
                "spec_label": "Yog‘ (shahar o‘rtacha, sinov)",
                "market_type": "retail",
                "price_type": "average_market",
                "price": round(sum(values) / len(values)),
                "unit": "l",
                "price_unit_label": "so‘m/l",
                "line": line,
            },
        )
    fx = 12_500.0
    for week in range(WORLD_WEEKS):
        fx *= math.exp(0.02 * _u("fx", week))
        con.execute(
            "INSERT INTO obs.factor_observations VALUES (?, 'synthetic_evaluation', 'usd_uzs', ?, 'week', ?,"
            " 'UZS per USD', NULL, 'world_fx', ?)",
            [WORLD, WORLD_START + timedelta(weeks=week), round(fx, 2), week + 1],
        )
    con.execute("UPDATE meta.datasets SET rows = ? WHERE dataset_id = ?", [line, WORLD])
    con.close()
    return TRUTH


# ------------------------------------------------------------------------------------------------ real reference

UZEX = "ref_uzex_sugar"
CBU = "ref_cbu_usd"
SIAT = "ref_siat_3780"
NARX = "ref_narxtahlil"
SUGAR_EXCHANGE_KEY = "sugar~uzexts2"
SIAT_PRODUCTS = {"073": ("sugar", "Shakar"), "001": ("rice", "Guruch"), "034": ("eggs", "Tuxum (10 dona)")}
NARX_PRODUCTS = {
    "Shakar": "sugar",
    "Guruch": "rice",
    "Tuxum": "eggs",
    "Kungaboqar yog‘i": "sunflower_oil",
    "Paxta yog‘i": "cotton_oil",
    "Mol go‘shti": "beef",
    "Parranda go‘shti": "poultry",
    "Bug‘doy va un": "wheat_flour",
}


def _key(product: str, spec: str) -> str:
    return f"{product}~{hashlib.sha256(spec.encode()).hexdigest()[:8]}"


def _dataset(
    con: duckdb.DuckDBPyConnection,
    dataset_id: str,
    source: str,
    label: str,
    cls: str,
    kind: str,
    calendar: str | None = None,
) -> None:
    con.execute(
        "INSERT INTO meta.datasets VALUES (?, ?, ?, ?, ?, NULL, NULL, 0, ?, ?)",
        [dataset_id, source, label, cls, kind, json.dumps([f"Manba: {source}"]), calendar],
    )


# (new entity, copied from, region, district, owner, owner verified, price factor)
TWINS: tuple[tuple[str, str, str, str, str | None, bool, float], ...] = (
    ("R6", "R3", "samarqand", "Mirobod", None, False, 1.5),  # another region's district with the same name
    ("R7", "R1", "toshkent_shahri", "Chilonzor", "OWN-A", True, 1.5),  # chain branches outside Mirobod
    ("R9", "R1", "toshkent_shahri", "Chilonzor", "OWN-A", True, 1.5),
    ("R8", "R5", "toshkent_shahri", "Mirobod", None, False, 1.0),  # a second independent store in Mirobod
)


def build_twin_world(path: Path) -> WorldTruth:
    """The DNA world plus the geography traps of TWINS: a district name repeated in another region, and branches of
    a verified chain outside the district of its other branches. Prices are copies of existing stores (scaled)."""
    build_dna_world(path)
    con = duckdb.connect(str(path))
    for new, source, region, district, owner, verified, factor in TWINS:
        con.execute(
            "INSERT INTO obs.entities SELECT * REPLACE (? AS entity_id, ? AS display_label, ? AS owner_id,"
            " ? AS owner_verified, ? AS region_id, ? AS district) FROM obs.entities"
            " WHERE dataset_id = ? AND entity_id = ?",
            [new, new, owner, verified, region, district, WORLD, source],
        )
        con.execute(
            "INSERT INTO obs.price_observations SELECT * REPLACE (? || '-' || observation_id AS observation_id,"
            " ? AS entity_id, ? AS owner_id, ? AS region_id, ? AS district,"
            " CAST(round(price_value * ?, 2) AS DECIMAL(18, 4)) AS price, round(price_value * ?, 2) AS price_value)"
            " FROM obs.price_observations WHERE dataset_id = ? AND entity_id = ?",
            [new, new, owner, region, district, factor, factor, WORLD, source],
        )
        added = con.execute(
            "SELECT count(*) FROM obs.price_observations WHERE dataset_id = ? AND entity_id = ?", [WORLD, new]
        ).fetchone()
        assert added is not None and added[0] > 0, new
    con.close()
    return TRUTH


def add_posted_copy(path: Path, dataset_id: str, source_type: str, posted_type: str) -> int:
    """Copy one price type of a built test snapshot as a posted price type (same rows and prices), so rigidity is
    exercised on a daily posted series. Returns the rows added."""
    con = duckdb.connect(str(path))
    con.execute(
        "INSERT INTO obs.price_observations SELECT * REPLACE (? || ':' || observation_id AS observation_id,"
        " ? AS price_type) FROM obs.price_observations WHERE dataset_id = ? AND price_type = ?",
        [posted_type, posted_type, dataset_id, source_type],
    )
    added = con.execute(
        "SELECT count(*) FROM obs.price_observations WHERE dataset_id = ? AND price_type = ?",
        [dataset_id, posted_type],
    ).fetchone()
    con.close()
    assert added is not None and added[0] > 0, (dataset_id, posted_type)
    return int(added[0])


# Synthetic uzex.uz-shaped monitoring (decision 13: no real file in the repository), with its own parameters: 120
# weekday trading days from 2024-05-06, so the three CBU July 2024 days overlap; each seller's minimum changes on the
# listed trading days and its maximum moves with it at a fixed spread.
SYNTHETIC_MONITORING_START = date(2024, 5, 6)
SYNTHETIC_MONITORING_DAYS = 120
SYNTHETIC_SELLERS: dict[str, tuple[str, float, dict[int, float]]] = {
    "uzex-s01": (
        "S-01 (sintetik)",
        11_850_000.0,
        {
            7: 40_000,
            18: -20_000,
            33: 35_000,
            47: 10_000,
            61: -30_000,
            74: 55_000,
            88: -15_000,
            101: 25_000,
            112: 20_000,
        },
    ),  # fmt: skip
    "uzex-s02": (
        "S-02 (sintetik)",
        11_975_000.0,
        {12: 25_000, 39: -15_000, 66: 30_000, 95: 10_000, 108: -20_000},
    ),
}
SYNTHETIC_SPREAD = 3_000.0


def synthetic_monitoring_rows() -> list[tuple[date, str, str, float]]:
    """(day, entity_id, price_type, price) of the synthetic monitoring set, deterministic."""
    days: list[date] = []
    day = SYNTHETIC_MONITORING_START
    while len(days) < SYNTHETIC_MONITORING_DAYS:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    rows: list[tuple[date, str, str, float]] = []
    for entity_id, (_label, start, steps) in SYNTHETIC_SELLERS.items():
        level = start
        for i, d in enumerate(days):
            level += steps.get(i, 0.0)
            rows.append((d, entity_id, "range_min", level))
            rows.append((d, entity_id, "range_max", level + SYNTHETIC_SPREAD))
    return rows


def create_evidence_table(con: duckdb.DuckDBPyConnection) -> None:
    """obs.observation_evidence as snapshot contract 2.4.0 (option B) describes it, for tests: at most one row per
    (dataset_id, observation_id); a missing row means "not stated"."""
    con.execute(
        "CREATE TABLE obs.observation_evidence (dataset_id VARCHAR NOT NULL, observation_id VARCHAR NOT NULL,"
        " source_column VARCHAR, source_sheet VARCHAR, source_url VARCHAR, soato VARCHAR, event_type VARCHAR,"
        " event_note VARCHAR, event_source VARCHAR, PRIMARY KEY (dataset_id, observation_id))"
    )


def build_reference_snapshot(path: Path, reference_dir: Path) -> None:
    if path.exists():
        path.unlink()
    con = duckdb.connect(str(path))
    create_contract_tables(con)
    _meta(con, "snp_reference")
    line = 0
    # Synthetic uzex.uz-shaped monitoring: daily min and max per seller, never averaged.
    _dataset(
        con,
        UZEX,
        "uzex.uz",
        "uzex.uz monitoring shakli (sintetik test qatori): shakar TS-2 (kunlik min/maks)",
        "observed_public",
        "exchange_price_range",
        "uzex_observed",
    )
    for entity, (name, _start, _steps) in SYNTHETIC_SELLERS.items():
        con.execute(
            "INSERT INTO obs.entities VALUES (?, ?, 'enterprise', ?, NULL, false, NULL, NULL, true)",
            [UZEX, entity, name],
        )
    days: set[date] = set()
    for day, entity, price_type, price in synthetic_monitoring_rows():
        line += 1
        days.add(day)
        _price(
            con,
            {
                "dataset_id": UZEX,
                "data_class": "observed_public",
                "source_id": "uzex.uz",
                "observation_id": f"{entity}:{day}:{price_type}",
                "obs_date": day,
                "freq": "day",
                "entity_id": entity,
                "product_id": "sugar",
                "product_key": SUGAR_EXCHANGE_KEY,
                "spec_label": "TS-2 · 50 kg qop",
                "market_type": "exchange",
                "price_type": price_type,
                "price": price,
                "unit": "t",
                "price_unit_label": "so‘m/t",
                "region_id": None,
                "file_id": "uzex-sintetik-monitoring",
                "line": line,
            },
        )
    for day in sorted(days):
        con.execute(
            "INSERT INTO obs.trading_calendar VALUES ('uzex_observed', ?, true, 'observed_activity')", [day]
        )
    # CBU USD/UZS (seed: three days).
    _dataset(con, CBU, "cbu.uz", "CBU: USD/UZS rasmiy kursi", "observed_public", "exchange_rates")
    with (reference_dir / "usd-iyul-2024.csv").open(encoding="utf-8") as fh:
        for i, row in enumerate(csv.DictReader(fh), start=1):
            con.execute(
                "INSERT INTO obs.factor_observations VALUES (?, 'observed_public', 'usd_uzs', ?, 'day', ?, 'UZS per USD',"
                " ?, 'usd-iyul-2024.csv', ?)",
                [CBU, date.fromisoformat(row["sana"]), float(row["usd_uzs"]), row["manba"], i],
            )
    # SIAT 3780: monthly Tashkent averages; zero cells are missing values.
    _dataset(
        con,
        SIAT,
        "siat.stat.uz",
        "SIAT 3780: Toshkent shahri o‘rtacha bozor narxlari (oylik)",
        "aggregated_observations",
        "average_market_prices",
    )
    con.execute(
        "INSERT INTO obs.entities VALUES (?, 'siat-toshkent', 'city_aggregate', 'Toshkent shahri (SIAT o‘rtacha)',"
        " NULL, false, 'toshkent_shahri', NULL, false)",
        [SIAT],
    )
    with (reference_dir / "siat-3780-2026-11-16.csv").open(encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            code = row["Code"].lstrip("0").zfill(3)
            if code not in SIAT_PRODUCTS:
                continue
            product, label = SIAT_PRODUCTS[code]
            for column, raw in row.items():
                if not column or "-M" not in column or raw in ("", None):
                    continue
                line += 1
                value = float(raw)
                if value <= 0:
                    continue  # zero is a missing value in SIAT, never a price
                year, month = column.split("-M")
                _price(
                    con,
                    {
                        "dataset_id": SIAT,
                        "data_class": "aggregated_observations",
                        "source_id": "siat",
                        "observation_id": f"{code}:{column}",
                        "obs_date": date(int(year), int(month), 1),
                        "freq": "month",
                        "entity_id": "siat-toshkent",
                        "product_id": product,
                        "product_key": _key(product, f"siat:{code}"),
                        "spec_label": label,
                        "market_type": "retail",
                        "price_type": "average_market",
                        "price": value,
                        "unit": "birlik ko‘rsatilmagan",
                        "price_unit_label": "so‘m/birlik ko‘rsatilmagan",
                        "file_id": "siat-3780-2026-11-16.csv",
                        "line": line,
                    },
                )
    # narxtahlil.uz weekly district prices.
    _dataset(
        con,
        NARX,
        "narxtahlil.uz",
        "narxtahlil.uz: Toshkent tumanlari (haftalik)",
        "aggregated_observations",
        "district_retail_prices",
    )
    districts: set[str] = set()
    narx_series: set[str] = set()
    with (reference_dir / "tuman-kuzatuv.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            line += 1
            district = row["tuman"]
            entity = f"narx-{district.lower()}"
            if district not in districts:
                districts.add(district)
                con.execute(
                    "INSERT INTO obs.entities VALUES (?, ?, 'district_aggregate', ?, NULL, false, 'toshkent_shahri',"
                    " ?, false)",
                    [NARX, entity, f"{district} tumani (o‘rtacha)", district],
                )
            product = NARX_PRODUCTS[row["mahsulot"]]
            published = date.fromisoformat(row["sana"])
            # As the build: the period is the Monday of the published week.
            day = published - timedelta(days=published.weekday())
            # The published date and text stay in ref.observations, joined to the price row by file and line; the
            # published unit label in ref.series (as the build writes them).
            series = f"narxtahlil:{district.lower()}:{row['manba_ustuni']}"
            if series not in narx_series:
                narx_series.add(series)
                con.execute(
                    "INSERT INTO ref.series VALUES (?, ?, 'aggregated_observations', ?, NULL, NULL, 'ko‘rsatilmagan',"
                    " 'UZS', 'week', 'toshkent_shahri', ?, NULL, 'district_retail', NULL, ?, '{}')",
                    [series, NARX, f"{row['mahsulot']} — {district}", district, row["manba"]],
                )
            con.execute(
                "INSERT INTO ref.observations VALUES (?, ?, ?, false, ?, 'tuman-kuzatuv.csv', ?)",
                [series, published, Decimal(row["qiymat"]), row["qiymat"], line],
            )
            _price(
                con,
                {
                    "dataset_id": NARX,
                    "data_class": "aggregated_observations",
                    "source_id": "narxtahlil",
                    "observation_id": f"{entity}:{day}:{row['manba_ustuni']}",
                    "obs_date": day,
                    "freq": "week",
                    "entity_id": entity,
                    "product_id": product,
                    "product_key": _key(product, f"narxtahlil:{row['manba_ustuni']}"),
                    "spec_label": f"{row['mahsulot']} ({row['manba_ustuni']})",
                    "market_type": "retail",
                    "price_type": "district_average",
                    "price": float(row["qiymat"]),
                    "unit": "birlik ko‘rsatilmagan",
                    "price_unit_label": "so‘m/birlik ko‘rsatilmagan",
                    "district": district,
                    "file_id": "tuman-kuzatuv.csv",
                    "line": line,
                },
            )
    for dataset_id in (UZEX, SIAT, NARX):
        con.execute(
            "UPDATE meta.datasets SET rows = (SELECT count(*) FROM obs.price_observations WHERE dataset_id = ?),"
            " coverage_start = (SELECT min(obs_date) FROM obs.price_observations WHERE dataset_id = ?),"
            " coverage_end = (SELECT max(obs_date) FROM obs.price_observations WHERE dataset_id = ?)"
            " WHERE dataset_id = ?",
            [dataset_id, dataset_id, dataset_id, dataset_id],
        )
    con.close()
