"""Test helper: a contract-shaped snapshot holding the committed real reference series (data/reference, see
SOURCES.md) in obs.*, except the quarantined files (the 2024 uzex.uz rows and tuman-kuzatuv.csv), plus a constructed
narx.stat.uz-shaped district block and an optional poisoned synthetic copy that calibration must ignore. Test-only loading: the
product reads snapshots built by the data session's builder."""

from __future__ import annotations

import csv
import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from sqlalchemy import Engine, select, update

from xray.db.schema import ana
from xray.modules.sources.adapters.public import SIAT_PRODUCTS
from xray.warehouse.access import invalidate_cache
from xray.warehouse.contract import create_contract_tables

REF = Path(__file__).resolve().parents[3] / "data" / "reference"
COLUMNS = (
    "dataset_id, data_class, source_id, observation_id, obs_date, obs_ts, freq, entity_id, owner_id, branch_id, "
    "product_id, product_key, spec_label, market_type, contract_type, auction_type, segment, region_id, district, "
    "price_type, price, price_value, currency, unit, price_unit_label, quantity, quantity_unit, promo, "
    "reliability_state, eligible, _file_id, _line"
)


# A CONSTRUCTED block in the shape of narx.stat.uz's weekly file (not real values): 14 regions, 206 SOATO districts
# (Tashkent city 11, the 13 others 15 each), two price types (district_average per district, average_market per
# region, both weekly), 3 products, 9 weeks. Each district has its own price level, common to its products and weeks
# (seeded, standardised so each region's districts have a realised log sd of exactly LEVEL_SD, 0.03: the district cost
# level calibration estimates), and every district-product-week value has its own noise (DISTRICT_SD, 0.012). Region
# levels differ by up to 4x, so a nationwide CV would be large.
# engine_district_rows builds the same shape from the engine itself (the recovery test).
NARXSTAT_DATASET = "narxstat_shaped_test"
NARXSTAT_REGIONS = ("toshkent_shahri", *(f"r{i:02d}" for i in range(1, 14)))
NARXSTAT_DISTRICTS = {r: (11 if r == "toshkent_shahri" else 15) for r in NARXSTAT_REGIONS}
NARXSTAT_WEEKS = tuple(date(2026, 9, 28) + timedelta(weeks=k) for k in range(9))
NARXSTAT_PRODUCTS = ("guruch", "un", "yog")
DISTRICT_SD = 0.012
LEVEL_SD = 0.03


def narxstat_row(
    entity: str,
    region: str,
    district: str | None,
    product: str,
    week: date,
    ptype: str,
    v: float,
    line: int,
    file_id: str = "narxstat-shaped (constructed)",
) -> tuple:  # type: ignore[type-arg]
    return (
        NARXSTAT_DATASET, "aggregated_observations", "constructed-narxstat-shape", f"{ptype}:{entity}:{product}:{week}",
        week, None, "week", entity, None, None, product, f"narxstat:{product}", product, "retail", None, None, None,
        region, district, ptype, round(v, 2), round(v, 2), "UZS", "kg", "so‘m/kg", None, None, None, "accepted",
        True, file_id, line,
    )  # fmt: skip


def narxstat_shaped_rows(district_sd: float = DISTRICT_SD, level_sd: float = LEVEL_SD) -> list[tuple]:  # type: ignore[type-arg]
    rng = np.random.default_rng(20261203)
    levels = np.random.default_rng(20261204)  # each district's own level (its products and weeks share it)
    rows: list[tuple] = []  # type: ignore[type-arg]

    def row(
        entity: str, region: str, district: str | None, product: str, week: date, ptype: str, v: float
    ) -> tuple:  # type: ignore[type-arg]
        return narxstat_row(entity, region, district, product, week, ptype, v, len(rows) + 2)

    for i, region in enumerate(NARXSTAT_REGIONS):
        level = 10000.0 * (1 + 0.25 * i)
        z = levels.normal(0.0, 1.0, NARXSTAT_DISTRICTS[region])
        own = np.exp(
            level_sd * (z - z.mean()) / z.std(ddof=1)
        )  # the region's districts: realised sd exactly level_sd
        for product in NARXSTAT_PRODUCTS:
            for week in NARXSTAT_WEEKS:
                values = level * own * np.exp(rng.normal(0.0, district_sd, NARXSTAT_DISTRICTS[region]))
                for k, v in enumerate(values):
                    rows.append(
                        row(
                            f"narxstat:{region}:{k:02d}",
                            region,
                            f"{region}-{k:02d}",
                            product,
                            week,
                            "district_average",
                            float(v),
                        )
                    )
                rows.append(
                    row(
                        f"narxstat:{region}",
                        region,
                        None,
                        product,
                        week,
                        "average_market",
                        float(values.mean()),
                    )
                )
    return rows


def engine_district_rows(
    location_sd: float,
    *,
    region: str = "toshkent_shahri",
    districts: int = 12,
    per_district: int = 8,
    products: int = 6,
    seed: int = 20261203,
) -> list[tuple]:  # type: ignore[type-arg]
    """narx.stat.uz-shaped district averages made by the engine itself: `districts` virtual regions of about
    `per_district` stores, location_dispersion_sd = location_sd, the other parameters at the registry defaults; a row
    is one district's mean shelf price of one product over one week of NARXSTAT_WEEKS."""
    from xray.contracts.simulation import PopulationSpec, ScenarioSpecV1
    from xray.modules.simulation.engine import simulate_replicate
    from xray.modules.simulation.parameters import resolve
    from xray.modules.simulation.plan import compile_plan
    from xray.modules.simulation.population import build_population

    params = resolve([{"name": "location_dispersion_sd", "value": location_sd}])
    names = [f"{region}-{d:02d}" for d in range(districts)]
    spec = ScenarioSpecV1(
        name="recovery: engine-generated district averages",
        products=[f"p{k}" for k in range(products)],
        start_date=NARXSTAT_WEEKS[0],
        horizon_days=7 * len(NARXSTAT_WEEKS),
        population=PopulationSpec(owners=districts * per_district, branches_per_owner=[1], regions=names),
        seed=seed,
        replicates=1,
    )
    population = build_population(spec, params, None)
    trace = simulate_replicate(
        compile_plan(spec, params, None, population, with_baseline=False), 0, trace=True
    ).trace
    assert trace is not None
    price = trace.price[:, 0].astype(float)  # (T, N, K)
    active = trace.active[:, 0]  # (T, N)
    rows: list[tuple] = []  # type: ignore[type-arg]
    for w, week in enumerate(NARXSTAT_WEEKS):
        days = slice(7 * w, 7 * w + 7)
        for d, name in enumerate(names):
            members = (population.region_idx == d)[None, :] & active[days]
            if not members.any():
                continue
            for k in range(products):
                value = float(price[days, :, k][members].mean())
                rows.append(
                    narxstat_row(
                        f"engine:{name}",
                        region,
                        name,
                        f"p{k}",
                        week,
                        "district_average",
                        value,
                        len(rows) + 2,
                        file_id="engine-generated (recovery test)",
                    )  # fmt: skip
                )
    return rows


def with_district_rows(rows: list[tuple]) -> Callable[[duckdb.DuckDBPyConnection], None]:  # type: ignore[type-arg]
    """An `edit` for register: the constructed district block replaced by `rows`."""

    def edit(con: duckdb.DuckDBPyConnection) -> None:
        con.execute("DELETE FROM obs.price_observations WHERE dataset_id = ?", [NARXSTAT_DATASET])
        _price_rows(con, rows)

    return edit


def _price_rows(con: duckdb.DuckDBPyConnection, rows: list[tuple]) -> None:  # type: ignore[type-arg]
    """One bulk insert through a DataFrame: executemany took about 35 s for the ~11k rows on a loaded machine."""
    frame = pd.DataFrame(rows, columns=[c.strip() for c in COLUMNS.split(",")])
    con.register("reference_rows", frame)
    try:
        con.execute(f"INSERT INTO obs.price_observations ({COLUMNS}) SELECT {COLUMNS} FROM reference_rows")
    finally:
        con.unregister("reference_rows")


def load(
    con: duckdb.DuckDBPyConnection,
    *,
    poison: bool = False,
    district_sd: float = DISTRICT_SD,
    level_sd: float = LEVEL_SD,
) -> None:
    create_contract_tables(con)
    rows = []
    with (REF / "siat-3780-2026-11-16.csv").open(encoding="utf-8-sig") as fh:
        reader = csv.reader(fh)
        header = next(reader)
        months = [(i, h) for i, h in enumerate(header) if "-M" in h]
        for line, rec in enumerate(reader, start=2):
            code, name = rec[0], rec[1]
            for i, h in months:
                value = float(rec[i]) if rec[i] else 0.0
                if value <= 0:
                    continue
                d = date(int(h[:4]), int(h[6:]), 1)
                rows.append(
                    (
                        "siat_3780",
                        "observed_public",
                        "siat.stat.uz",
                        f"{code}:{h}",
                        d,
                        None,
                        "month",
                        "UZ:market",
                        None,
                        None,
                        SIAT_PRODUCTS.get(code, code),
                        f"siat:{code}",
                        name,
                        "retail",
                        None,
                        None,
                        None,
                        "UZ",
                        None,
                        "average_market",
                        value,
                        value,
                        "UZS",
                        "kg",
                        "so‘m/kg",
                        None,
                        None,
                        None,
                        "accepted",
                        True,
                        "siat-3780-2026-11-16.csv",
                        line,
                    )
                )
                if poison:  # a synthetic copy with absurd growth: must never become a target
                    rows.append(
                        (
                            "synthetic_copy",
                            "synthetic_evaluation",
                            "test",
                            f"p:{code}:{h}",
                            d,
                            None,
                            "month",
                            "UZ:market",
                            None,
                            None,
                            code,
                            f"siat:{code}",
                            name,
                            "retail",
                            None,
                            None,
                            None,
                            "UZ",
                            None,
                            "average_market",
                            value * 2 ** (d.year - 2012),
                            value * 2 ** (d.year - 2012),
                            "UZS",
                            "unspecified",
                            "so‘m",
                            None,
                            None,
                            None,
                            "accepted",
                            True,
                            "poison.csv",
                            line,
                        )
                    )
    # no uzex.uz rows: the 2024 copy is quarantined (README decision 13); the exchange target and the stress are
    # tested on constructed rows (test_calibration._range_db, test_showcase)
    # no narxtahlil rows either: tuman-kuzatuv.csv is quarantined (SOURCES.md, never in a snapshot); the district
    # dispersion target reads a constructed narx.stat.uz-shaped block instead (narxstat_shaped_rows)
    rows += narxstat_shaped_rows(district_sd, level_sd)
    _price_rows(con, rows)
    with (REF / "usd-iyul-2024.csv").open(encoding="utf-8") as fh:
        for line, rec in enumerate(csv.DictReader(fh), start=2):
            con.execute(
                "INSERT INTO obs.factor_observations VALUES ('cbu_usd', 'observed_public', 'usd_uzs', ?, 'day', ?, "
                "'UZS/USD', ?, 'usd-iyul-2024.csv', ?)",
                [date.fromisoformat(rec["sana"]), float(rec["usd_uzs"]), rec["manba"], line],
            )


def register(
    engine: Engine,
    tmp_path: Path,
    *,
    poison: bool = False,
    district_sd: float = DISTRICT_SD,
    level_sd: float = LEVEL_SD,
    edit: Callable[[duckdb.DuckDBPyConnection], None] | None = None,
) -> str:
    """Build the reference snapshot in tmp_path (then `edit` it: a rebuilt snapshot) and register it as ready."""
    path = tmp_path / "reference.duckdb"
    con = duckdb.connect(str(path))
    try:
        load(con, poison=poison, district_sd=district_sd, level_sd=level_sd)
        if edit is not None:
            edit(con)
    finally:
        con.close()
    snapshot_id = f"snp_test_reference_{secrets.token_hex(4)}"
    with engine.begin() as conn:
        conn.execute(
            ana.snapshots.insert().values(
                id=snapshot_id,
                status="ready",
                code_version="test",
                inputs={"reference": True},
                path=str(path),
            )
        )
    return snapshot_id


def make_current(engine: Engine, snapshot_id: str | None) -> Callable[[], None]:
    """Make a snapshot the current one (None: none is current); returns the function that restores the previous one."""
    t = ana.snapshots
    with engine.begin() as conn:
        previous = conn.execute(select(t.c.id).where(t.c.is_current)).scalar()
        conn.execute(update(t).where(t.c.is_current).values(is_current=False))
        if snapshot_id is not None:
            conn.execute(update(t).where(t.c.id == snapshot_id).values(is_current=True))
    invalidate_cache()

    def restore() -> None:
        with engine.begin() as conn:
            conn.execute(update(t).where(t.c.is_current).values(is_current=False))
            if previous is not None:
                conn.execute(update(t).where(t.c.id == previous).values(is_current=True))
        invalidate_cache()

    return restore


@contextmanager
def current(engine: Engine, snapshot_id: str | None) -> Iterator[None]:
    restore = make_current(engine, snapshot_id)
    try:
        yield
    finally:
        restore()
