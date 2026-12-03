"""The calibrated sugar-market run for the dashboard, produced reproducibly from a snapshot.

    uv run python -m xray.modules.simulation.showcase --user <username> [--snapshot ID] [--seed N] [--replicates N]
                                                     [--horizon-days N] [--activate]

Steps, all recorded in the database (sim.calibration_runs, sim.parameter_sets, sim.scenarios, sim.runs):
  1. Observed sugar series of the snapshot, found by product_id (default `sugar`): the monthly market average
     (price_type average_market) for the price level, the exchange daily range (range_min/range_max) for wholesale
     moves. Other targets (SIAT growth and seasonality over all categories, district dispersion, USD/UZS) come from
     every observed series in the snapshot. Synthetic data is never a target (targets.OBSERVED).
  2. Independent windows per source: the first CAL_SHARE of each source's coverage calibrates, the rest validates.
  3. A calibration run (inline) writes draft parameter sets; the best one is pinned in the scenario (and becomes the
     active set only with --activate).
  4. Scenario "shakar": the virtual market at the calibrated price level (so‘m/kg) in virtual districts V-1..V-n
     (virtual_districts: n is the number of districts in the calibration sample of the district cost level, 11 for
     Tashkent city; each at the cost level the engine draws from the calibrated location_dispersion_sd). They are
     never named or drawn as real districts. Baseline against an observed-size
     wholesale stress: the largest rise of one published exchange bound of one seller over exactly
     STRESS_TRADING_DAYS trading days of the dataset calendar (observed_stress), applied
     from STRESS_START_DAY. Without exchange data the scenario says so and uses
     FALLBACK_STRESS_PCT as a labelled assumption.
  5. Baseline and scenario simulated inline with common random numbers; the production detectors run on the
     scenario's observations.
The same snapshot, seed and options give the same numbers (the engine is deterministic; ids and timestamps differ).
The run is simulation_output: virtual agents, not a forecast, never mixed with observed data."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any
from uuid import UUID

import pandas as pd
from sqlalchemy import Engine, select

from xray.contracts.simulation import PopulationSpec, RunRequest, ShockSpec
from xray.core.ids import uuid7
from xray.db.schema import iam
from xray.modules.simulation import runs
from xray.modules.simulation.calibration import msm
from xray.modules.simulation.calibration import service as calibration
from xray.modules.simulation.calibration.targets import OBSERVED, trading_days
from xray.modules.simulation.evaluation.detect import run_detectors_on_artifact
from xray.modules.simulation.population import region_cost_levels

PRODUCT_KEY = "shakar"
CAL_SHARE = 0.6
STRESS_TRADING_DAYS = 20
STRESS_START_DAY = 90
FALLBACK_STRESS_PCT = 10.0
SHOWCASE = "sugar_market"
UNIT_DIVISOR = {"t": 1000.0, "kg": 1.0}


@dataclass(frozen=True)
class Coverage:
    start: date
    end: date


def _split(cov: Coverage) -> dict[str, dict[str, str]]:
    days = (cov.end - cov.start).days
    cut = cov.start + timedelta(days=max(0, int(days * CAL_SHARE)))
    if cut >= cov.end:
        cut = cov.end - timedelta(days=1)
    return {
        "calibration_window": {"start": cov.start.isoformat(), "end": cut.isoformat()},
        "validation_window": {"start": (cut + timedelta(days=1)).isoformat(), "end": cov.end.isoformat()},
    }


def _coverage(
    con: Any, where: str, params: list[Any], table: str = "obs.price_observations"
) -> Coverage | None:
    row = con.execute(
        f"SELECT min(obs_date), max(obs_date) FROM {table} WHERE data_class IN "
        f"('observed_public', 'observed_authorized', 'aggregated_observations') AND {where}",
        params,
    ).fetchone()
    if row is None or row[0] is None or row[0] >= row[1]:
        return None
    return Coverage(row[0], row[1])


def _observed_key(
    con: Any, product_id: str, price_types: tuple[str, ...], freq: str | None = None
) -> tuple[str, str] | None:
    row = con.execute(
        f"SELECT product_key, any_value(unit) FROM obs.price_observations WHERE product_id = ? "
        f"AND price_type IN ({', '.join('?' * len(price_types))}) AND data_class IN "
        "('observed_public', 'observed_authorized', 'aggregated_observations') "
        f"{'AND freq = ? ' if freq else ''}"
        "GROUP BY product_key ORDER BY count(*) DESC, product_key LIMIT 1",
        [product_id, *price_types, *([freq] if freq else [])],
    ).fetchone()
    return (str(row[0]), str(row[1])) if row else None


BOUND_UZ = {"range_min": "minimal narx", "range_max": "maksimal narx"}
DISPERSION_REGION = "toshkent_shahri"  # the showcase market: districts of Tashkent city (sources.regions id)


def virtual_districts(moments: dict[str, Any], seed: int) -> dict[str, Any] | None:
    """The showcase's virtual districts V-1..V-n. n is the number of districts in the calibration sample of the
    district cost level (the district_level target in the calibration window; at most PopulationSpec's 14 regions).
    Each carries the cost level the engine draws for it from the set's location_dispersion_sd
    (population.region_cost_levels with the run's seed), so a regional view can state it. They are virtual: no
    district of the sample is named, mapped or matched to one of them. None when the calibration has no district
    sample: the market stays one virtual region."""
    level = moments.get("district_level") or {}
    if level.get("status") != "ok" or not level.get("n"):
        return None
    observed = int(level["n"])
    ids = [f"V-{i}" for i in range(1, min(observed, msm.MAX_REGIONS) + 1)]
    sd = float(moments.get("location_dispersion_sd") or 0.0)
    estimated = bool(moments.get("location_estimated"))
    levels = region_cost_levels(seed, len(ids), sd)
    spread = (
        f"har birining xarajat darajasi kalibrlangan tarqoqlikdan (sd {sd:.3f}) tasodifiy olingan"
        if estimated
        else f"xarajat darajasi tarqoqligi bu kalibrlashda baholanmadi (sd {sd:g}, ssenariy farazi)"
    )
    return {
        "ids": ids,
        "observed_region_id": (level.get("extra") or {}).get("region_id"),
        "observed_districts": observed,
        "location_dispersion_sd": sd,
        "location_estimated": estimated,
        "cost_levels": {name: round(float(x), 6) for name, x in zip(ids, levels, strict=True)},
        "note_uz": (
            f"Virtual tumanlar: soni kalibrlash namunasidagi tumanlar sonidan ({observed} ta), {spread}. "
            "Ular haqiqiy tumanlar emas: nomlanmaydi, xaritada chizilmaydi va kuzatilgan tumanlarga mos kelmaydi."
        ),
    }


def observed_stress(con: Any, product_key: str) -> dict[str, Any] | None:
    """Largest observed rise of one published bound of one seller over exactly STRESS_TRADING_DAYS trading days.

    Observed classes only, one dataset (the one with most rows for the product), each bound on its own (the
    range_min/range_max pair is never averaged), each seller on its own (no envelope across sellers). Trading days
    come from the dataset's calendar (targets.trading_days); a rise is taken only between two observed values exactly
    STRESS_TRADING_DAYS trading days apart."""
    frame = con.execute(
        "SELECT dataset_id, entity_id, CAST(obs_date AS DATE) AS d, price_type, min(price_value) AS lo, "
        "max(price_value) AS hi FROM obs.price_observations WHERE product_key = ? "
        "AND price_type IN ('range_min', 'range_max') "
        f"AND data_class IN ({', '.join('?' * len(OBSERVED))}) GROUP BY dataset_id, entity_id, d, price_type",
        [product_key, *OBSERVED],
    ).df()
    frame["v"] = frame["lo"].where(frame["price_type"] == "range_min", frame["hi"])
    frame["d"] = pd.to_datetime(frame["d"]).dt.date  # python dates, as trading_days() returns
    if frame.empty:
        return None
    dataset = str(frame.groupby("dataset_id").size().sort_values(ascending=False).index[0])
    frame = frame[frame["dataset_id"] == dataset]
    days, basis = trading_days(con, dataset, set(frame["d"]))
    position = {d: i for i, d in enumerate(days)}
    best: dict[str, Any] | None = None
    for (entity, bound), part in frame.groupby(["entity_id", "price_type"]):
        values = {position[d]: float(v) for d, v in zip(part["d"], part["v"], strict=True) if v > 0}
        for pos in sorted(values):
            v1 = values.get(pos + STRESS_TRADING_DAYS)
            if v1 is None:
                continue
            rise = v1 / values[pos] - 1.0  # values are positive (filtered above)
            # deterministic: the largest rise, then the earliest start, then seller and bound order (sorted groups)
            if (
                best is None
                or round(rise, 12) > round(best["rise"], 12)
                or (round(rise, 12) == round(best["rise"], 12) and days[pos] < best["from"])
            ):
                best = {
                    "rise": rise,
                    "from": days[pos],
                    "to": days[pos + STRESS_TRADING_DAYS],
                    "entity_id": str(entity),
                    "bound": str(bound),
                }
    if best is None:
        return None
    return {
        "pct": round(100 * best["rise"], 2),
        "from": best["from"].isoformat(),
        "to": best["to"].isoformat(),
        "trading_days": STRESS_TRADING_DAYS,
        "bound": best["bound"],
        "entity_id": best["entity_id"],
        "product_key": product_key,
        "dataset_id": dataset,
        "calendar": basis,
    }


def _user_id(engine: Engine, username: str) -> UUID:
    with engine.connect() as conn:
        found = conn.execute(select(iam.users.c.id).where(iam.users.c.username == username.lower())).scalar()
    if found is None:
        raise SystemExit(f"user not found: {username}")
    return UUID(str(found))


def produce(
    engine: Engine,
    user_id: UUID,
    *,
    snapshot_id: str | None = None,
    seed: int = 20261202,
    replicates: int = 20,
    horizon_days: int = 365,
    owners: int = 40,
    activate: bool = False,
    product_id: str = "sugar",
    dispersion_region: str | None = DISPERSION_REGION,
    log: Any = print,
) -> dict[str, Any]:
    from xray.warehouse.access import open_snapshot

    with engine.connect() as conn:
        snap_id, path = calibration._snapshot(conn, snapshot_id)
    con = open_snapshot(snap_id, path)
    try:
        # SIAT is monthly; weekly region aggregates (narxstat) share the price type and never stand in for it
        level = _observed_key(con, product_id, ("average_market",), freq="month")
        exchange = _observed_key(con, product_id, ("range_min", "range_max"))
        siat = _coverage(con, "price_type = 'average_market' AND freq = 'month'", [])
        region = dispersion_region
        districts = (
            _coverage(con, "price_type = 'district_average' AND region_id = ?", [region]) if region else None
        )
        if districts is None:  # the stated region has no districts here: the target picks one and records it
            region = None
            districts = _coverage(con, "price_type = 'district_average'", [])
        fx = _coverage(con, "factor_id = 'usd_uzs'", [], table="obs.factor_observations")
        moves = (
            _coverage(con, "product_key = ? AND price_type = 'range_min'", [exchange[0]])
            if exchange
            else None
        )
        stress = observed_stress(con, exchange[0]) if exchange else None
    finally:
        con.close()
    if siat is None:
        raise SystemExit(
            "snapshot has no observed monthly market averages (SIAT): nothing to calibrate against"
        )
    target_windows: dict[str, Any] = {}
    if moves:
        target_windows["exchange_daily_moves"] = _split(moves)
    if districts:
        target_windows["district_dispersion"] = _split(districts)
    if fx:
        target_windows["usd_uzs_path"] = _split(fx)
    request = {
        "snapshot_id": snap_id,
        **_split(siat),
        "target_windows": target_windows,
        "price_levels": [
            {
                "product_key": PRODUCT_KEY,
                "observed_product_key": level[0],
                "unit_divisor": UNIT_DIVISOR.get(level[1], 1.0),
                "unit": "so‘m/kg"
                if level[1] in UNIT_DIVISOR
                else "so‘m/birlik",  # repeated below for the summary
            }
        ]
        if level
        else [],
        "seed": seed,
        "activate": activate,
        "dispersion_region_id": region,
    }
    unit = "so‘m/kg" if level and level[1] in UNIT_DIVISOR else "so‘m/birlik"
    req = calibration.CalibrationRequest.model_validate(request)
    with engine.begin() as conn:
        ref = calibration.create_calibration(conn, req, user_id, enqueue=False)
    log(f"calibration run {ref.calibration_run_id} on snapshot {snap_id}")
    calibration.execute_calibration(engine, UUID(ref.calibration_run_id))
    with engine.connect() as conn:
        cal = calibration.get_calibration(conn, UUID(ref.calibration_run_id))
    best = next(s for s in cal.results["parameter_sets"] if s["best"])
    log(f"parameter set {best['parameter_set_id']} (best of {len(cal.results['parameter_sets'])})")
    virtual = virtual_districts(cal.results.get("simulated_moments") or {}, seed)

    start = siat.end + timedelta(days=32)
    start = date(start.year, start.month, 1)
    start += timedelta(
        days=(7 - start.weekday()) % 7
    )  # first Monday of the month after the latest SIAT month
    stress_pct = stress["pct"] if stress and stress["pct"] > 0 else FALLBACK_STRESS_PCT
    shock_note = (
        f"Kuzatilgan birja stressi: {stress['from']}–{stress['to']}, {BOUND_UZ[stress['bound']]} "
        f"{stress['pct']:+.1f}% ({STRESS_TRADING_DAYS} savdo kuni, bitta sotuvchi)"
        if stress and stress["pct"] > 0
        else f"Birja ma’lumoti yo‘q: {FALLBACK_STRESS_PCT:g}% — ssenariy farazi"
    )
    spec = runs.ScenarioSpecIn(
        name="Shakar bozori — kalibrlangan raqamli egizak",
        products=[PRODUCT_KEY],
        start_date=start,
        horizon_days=horizon_days,
        population=PopulationSpec(
            owners=owners,
            branches_per_owner=[1, 2, 3],
            regions=virtual["ids"] if virtual else [],
            strategy_mix={"partial_adjustment": 0.8, "central_chain": 0.2},
        ),
        shocks=[
            ShockSpec(
                target="wholesale_price",
                unit="percent_change",
                value=stress_pct,
                start_day=STRESS_START_DAY,
                product_keys=[PRODUCT_KEY],
                note=shock_note[:400],
            )
        ],
        seed=seed,
        replicates=replicates,
        parameter_set_id=best["parameter_set_id"],
    )
    summary = {
        "showcase": SHOWCASE,
        "snapshot_id": snap_id,
        "calibration_run_id": ref.calibration_run_id,
        "observed_sources": {
            "price_level": level[0] if level else None,
            "exchange_range": exchange[0] if exchange else None,
        },
        "stress": stress,
        "unit": unit,
        "dispersion": {
            k: cal.results["simulated_moments"].get(k)
            for k in ("region_id", "observed_districts", "virtual_regions", "agents_per_virtual_region")
        },
        "virtual_districts": virtual,
    }
    with engine.begin() as conn:
        scenario = runs.create_scenario(conn, spec, user_id)
        _, created = runs.create_runs(
            conn,
            RunRequest(scenario_id=str(scenario.id), run_detectors=True),
            user_id,
            job_id=uuid7(),
            extra_summary=summary,
        )
    scenario_run = next(r for r in created if r.role == "scenario")
    log(f"scenario {scenario.id}: simulating {replicates} replicates x {horizon_days} days")
    runs.execute_runs(engine, UUID(scenario_run.id), detectors=run_detectors_on_artifact)
    with engine.connect() as conn:
        rows = [runs.get_run_row(conn, UUID(r.id)) for r in created]
    return {
        "snapshot_id": snap_id,
        "calibration_run_id": ref.calibration_run_id,
        "parameter_set_id": best["parameter_set_id"],
        "activated": activate,
        "scenario_id": scenario.id,
        "product_key": PRODUCT_KEY,
        "runs": {
            r["role"]: {"id": str(r["id"]), "status": r["status"], "sha256": r["artifact_sha256"]}
            for r in rows
        },
        "stress": stress,
        "estimates": [
            {k: e.get(k) for k in ("parameter", "estimate", "z", "consistent", "rejected") if k in e}
            for e in cal.results["estimates"]
        ],
        "assumptions_kept": cal.results["assumptions_kept"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m xray.modules.simulation.showcase", description=__doc__.split("\n")[0]
    )
    parser.add_argument(
        "--user", required=True, help="username recorded as the creator (needs simulation.run)"
    )
    parser.add_argument("--snapshot", default=None, help="snapshot id (default: the current snapshot)")
    parser.add_argument("--seed", type=int, default=20261202)
    parser.add_argument("--replicates", type=int, default=20)
    parser.add_argument("--horizon-days", type=int, default=365)
    parser.add_argument("--owners", type=int, default=40)
    parser.add_argument(
        "--dispersion-region",
        default=DISPERSION_REGION,
        help="region id whose districts define the dispersion target (default: %(default)s)",
    )
    parser.add_argument(
        "--activate", action="store_true", help="make the calibrated set the active parameter set"
    )
    args = parser.parse_args(argv)
    from xray.core.db import get_engine

    engine = get_engine()
    out = produce(
        engine,
        _user_id(engine, args.user),
        snapshot_id=args.snapshot,
        seed=args.seed,
        replicates=args.replicates,
        horizon_days=args.horizon_days,
        owners=args.owners,
        activate=args.activate,
        dispersion_region=args.dispersion_region,
        log=lambda m: print(m, file=sys.stderr),
    )
    print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
    return 0 if all(r["status"] == "succeeded" for r in out["runs"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
