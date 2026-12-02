"""Calibration runs: observed targets -> parameter estimates -> versioned parameter sets with identifiability.

A request names a snapshot (default: the current one), a calibration window and an independent validation window
(they must not overlap). The job computes every target in both windows (targets.py), turns the calibration-window
targets into estimates (direct moment estimators where the model maps one moment to one parameter; simulated moments
for the dispersion pair, msm.py), checks each estimate against the validation window, and writes one draft parameter
set per plausible dispersion point. With `activate`, the best set becomes the active set (the previous one retires);
runs created afterwards use it, runs already created keep the set they recorded.

Parameters without a usable target keep their registry value as a scenario assumption, with the reason. The daily
seller price-change frequency stays a scenario assumption: none of these aggregates observes it."""

from __future__ import annotations

import math
from collections.abc import Callable
from datetime import date
from typing import Any, Literal
from uuid import UUID

from pydantic import Field, model_validator
from sqlalchemy import Connection, Engine, desc, func, select, update

from xray.contracts.analytics import StrictModel
from xray.core.errors import NotFound, UnprocessableData
from xray.core.ids import uuid7
from xray.core.schemas import ApiModel
from xray.core.timeutil import utcnow
from xray.db.schema import ana, sim
from xray.modules.ops import jobs
from xray.modules.simulation.calibration import msm
from xray.modules.simulation.calibration.targets import Target, Window, all_targets, price_level
from xray.modules.simulation.parameters import ResolvedParameters, resolve, validate_record, with_estimate

JOB_KIND = "simulation.calibration"
METHOD = "direct_moments+simulated_moments.v1"
NOTE_FREQUENCY = (
    "Kunlik sotuvchi darajasidagi narx o‘zgarish chastotasi kalibrlanmadi: agregat manbalar uni kuzatmaydi; "
    "ssenariy farazi bo‘lib qoladi."
)


class WindowIn(StrictModel):
    start: date
    end: date

    @model_validator(mode="after")
    def _order(self) -> WindowIn:
        if self.end < self.start:
            raise ValueError("end before start")
        return self

    def window(self) -> Window:
        return Window(self.start, self.end)


class WindowPair(StrictModel):
    calibration_window: WindowIn
    validation_window: WindowIn

    @model_validator(mode="after")
    def _independent(self) -> WindowPair:
        if self.calibration_window.window().overlaps(self.validation_window.window()):
            raise ValueError("calibration and validation windows must not overlap")
        return self


class PriceLevelIn(StrictModel):
    """Initial price level of one scenario product from an observed monthly average (e.g. SIAT), converted."""

    product_key: str = Field(min_length=1, max_length=80)  # the scenario's product key
    observed_product_key: str = Field(min_length=1, max_length=200)  # obs.price_observations product_key
    unit_divisor: float = Field(default=1.0, gt=0.0)  # e.g. 1000: so‘m/t -> so‘m/kg
    unit: str = Field(default="so‘m/birlik", max_length=40)


class CalibrationRequest(StrictModel):
    snapshot_id: str | None = None  # default: the current snapshot
    calibration_window: WindowIn
    validation_window: WindowIn
    # sources cover different periods: a target may use its own pair of independent windows
    target_windows: dict[
        Literal[
            "monthly_price_growth",
            "seasonal_amplitude",
            "exchange_daily_moves",
            "usd_uzs_path",
            "district_dispersion",
        ],
        WindowPair,
    ] = Field(default_factory=dict)
    price_levels: list[PriceLevelIn] = Field(default_factory=list, max_length=10)
    agents_per_district: int = Field(
        default=10, ge=3, le=100
    )  # scenario assumption for the dispersion moment
    seed: int = Field(default=20261202, ge=0)
    activate: bool = False

    @model_validator(mode="after")
    def _independent(self) -> CalibrationRequest:
        if self.calibration_window.window().overlaps(self.validation_window.window()):
            raise ValueError("calibration and validation windows must not overlap")
        return self


class CalibrationRef(ApiModel):
    job_id: str | None
    status: str
    kind: str
    calibration_run_id: str


class CalibrationRunOut(ApiModel):
    id: str
    method: str
    status: str
    job_id: str | None
    input_parameter_set_id: str | None
    output_parameter_set_id: str | None
    windows: dict[str, Any]
    targets: dict[str, Any]
    results: dict[str, Any]
    created_at: Any
    data_class: Literal["estimated_parameters"] = "estimated_parameters"


def _out(row: Any) -> CalibrationRunOut:
    return CalibrationRunOut(
        id=str(row["id"]),
        method=row["method"],
        status=row["status"],
        job_id=str(row["job_id"]) if row["job_id"] else None,
        input_parameter_set_id=str(row["input_parameter_set_id"]) if row["input_parameter_set_id"] else None,
        output_parameter_set_id=str(row["output_parameter_set_id"])
        if row["output_parameter_set_id"]
        else None,
        windows=dict(row["windows"]),
        targets=dict(row["targets"]),
        results=dict(row["results"]),
        created_at=row["created_at"],
    )


def _snapshot(conn: Connection, snapshot_id: str | None) -> tuple[str, str]:
    t = ana.snapshots
    query = select(t.c.id, t.c.path).where(t.c.status == "ready")
    query = query.where(t.c.id == snapshot_id) if snapshot_id else query.where(t.c.is_current)
    row = conn.execute(query).first()
    if row is None or not row.path:
        raise UnprocessableData("Tayyor tahliliy snapshot topilmadi.", code="snapshot_missing")
    return str(row.id), str(row.path)


def _active_set(conn: Connection) -> Any:
    t = sim.parameter_sets
    return (
        conn.execute(select(t).where(t.c.status == "active").order_by(desc(t.c.created_at)).limit(1))
        .mappings()
        .first()
    )


def create_calibration(
    conn: Connection, req: CalibrationRequest, user_id: UUID, *, enqueue: bool = True
) -> CalibrationRef:
    """Record a queued calibration run. With enqueue=False the caller executes it inline (no job, job_id null)."""
    snapshot_id, _ = _snapshot(conn, req.snapshot_id)
    active = _active_set(conn)
    run_id = uuid7()
    job_id = (
        jobs.enqueue(conn, JOB_KIND, {"calibration_run_id": str(run_id)}, created_by=user_id, max_attempts=1)
        if enqueue
        else None
    )
    conn.execute(
        sim.calibration_runs.insert().values(
            id=run_id,
            method=METHOD,
            targets={"snapshot_id": snapshot_id},
            input_parameter_set_id=active["id"] if active else None,
            windows={
                "calibration": req.calibration_window.model_dump(mode="json"),
                "validation": req.validation_window.model_dump(mode="json"),
                "targets": {k: v.model_dump(mode="json") for k, v in req.target_windows.items()},
            },
            results={"request": req.model_dump(mode="json") | {"snapshot_id": snapshot_id}},
            status="queued",
            job_id=job_id,
            created_by=user_id,
        )
    )
    return CalibrationRef(
        job_id=str(job_id) if job_id else None, status="queued", kind=JOB_KIND, calibration_run_id=str(run_id)
    )


def get_calibration(conn: Connection, run_id: UUID) -> CalibrationRunOut:
    row = (
        conn.execute(select(sim.calibration_runs).where(sim.calibration_runs.c.id == run_id))
        .mappings()
        .first()
    )
    if row is None:
        raise NotFound("Kalibrlash topilmadi.")
    return _out(row)


def list_calibrations(conn: Connection, limit: int, offset: int) -> tuple[list[CalibrationRunOut], int]:
    t = sim.calibration_runs
    total = int(conn.execute(select(func.count()).select_from(t)).scalar_one())
    rows = conn.execute(select(t).order_by(desc(t.c.created_at)).limit(limit).offset(offset)).mappings()
    return [_out(r) for r in rows], total


Z_LIMIT = 2.0
LOW_POWER_SHARE = 0.5  # passed_low_power when the detectable difference exceeds this share of |estimate|
VALIDATION_LABELS_UZ = {
    "passed": "tasdiqlandi",
    "passed_low_power": "tasdiqlandi (kuchsiz test)",
    "validation_insufficient": "tekshirib bo‘lmadi: tekshiruv oynasida ma’lumot yetarli emas",
    "not_tested": "tekshiruv belgilanmagan",
}
NOTE_ACTIVATION_REFUSED = (
    "Faollashtirilmadi: bu baholarni mustaqil oynada tekshirib bo‘lmadi (tekshiruv oynasida ma’lumot yetarli emas). "
    "To‘plam qoralama sifatida saqlandi va ssenariyda aniq ko‘rsatib ishlatilishi mumkin."
)


def _agree(
    cal: float | None, cal_se: float | None, val: float | None, val_se: float | None
) -> dict[str, Any]:
    if (
        cal is None
        or val is None
        or cal_se is None
        or val_se is None
        or not (math.isfinite(cal_se) and math.isfinite(val_se))
    ):
        return {"z": None, "consistent": None, "validation_value": val}
    denom = math.sqrt(cal_se**2 + val_se**2)
    z = (val - cal) / denom if denom > 0 else (0.0 if val == cal else math.inf)
    # power: the smallest difference the test detects at |z| = Z_LIMIT; when it exceeds half the estimate, a pass
    # cannot tell the estimate from a value half or twice as large (e.g. 15.5 %/yr against 1.9 %/yr passes)
    detectable = Z_LIMIT * denom
    return {
        "z": z,
        "consistent": bool(abs(z) <= Z_LIMIT),
        "validation_value": val,
        "validation_interval": [val - Z_LIMIT * val_se, val + Z_LIMIT * val_se],
        "detectable_difference": detectable,
        "low_power": bool(detectable > LOW_POWER_SHARE * abs(cal)),
    }


def estimates(
    base: ResolvedParameters, cal: dict[str, Target], val: dict[str, Target], stamp: str, snapshot_id: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Direct estimates (registry records) and a validation row per estimated parameter."""
    records: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []

    def add(
        name: str,
        value: float,
        target: Target,
        method: str,
        unc: dict[str, float],
        v: dict[str, Any],
        tested: bool = True,
    ) -> None:
        """tested: a validation test is defined for this estimate (an independent-window comparison)."""
        source = f"{snapshot_id}: {', '.join(target.dataset_ids)} ({', '.join(target.data_classes)})"
        record = with_estimate(
            name, value, source=source, method=method, calibration_date=stamp, uncertainty=unc
        )
        problems = validate_record(record)
        if problems:  # an estimate outside the registry range is reported, never stored
            checks.append(
                {"parameter": name, "target": target.name, "estimate": value, "rejected": problems, **v}
            )
            return
        if v.get("consistent") is False:  # fails the independent window: stays an assumption, never activated
            checks.append(
                {
                    "parameter": name,
                    "target": target.name,
                    "estimate": value,
                    "rejected": [f"validation_failed: |z| = {abs(v['z']):.1f} > {Z_LIMIT:g}"],
                    **v,
                }
            )
            return
        if v.get("consistent"):
            status = "passed_low_power" if v.get("low_power") else "passed"
        else:
            status = "validation_insufficient" if tested else "not_tested"
        record["validation"] = {
            "status": status,
            "label_uz": VALIDATION_LABELS_UZ[status],
            "z": v.get("z"),
            "validation_value": v.get("validation_value"),
            "validation_interval": v.get("validation_interval"),
            "detectable_difference": v.get("detectable_difference"),
            "unit": target.unit,
            "validation_window": {
                "start": val[target.name].window.start.isoformat(),
                "end": val[target.name].window.end.isoformat(),
            }
            if target.name in val
            else None,
        }
        records.append(record)
        checks.append({"parameter": name, "target": target.name, "estimate": value, **v})

    growth = cal["monthly_price_growth"]
    if growth.status == "ok" and growth.value is not None and growth.se is not None:
        pct = 100 * math.expm1(12 * growth.value)
        lo, hi = (
            100 * math.expm1(12 * (growth.value - 2 * growth.se)),
            100 * math.expm1(12 * (growth.value + 2 * growth.se)),
        )
        add(
            "inflation_annual_pct",
            pct,
            growth,
            "SIAT Tashkent market food categories: equal-weighted mean monthly log growth x 12 "
            "(a proxy for the general price level, not the CPI); SE clustered by year",
            {"lo": lo, "hi": hi},
            _agree(
                growth.value, growth.se, val["monthly_price_growth"].value, val["monthly_price_growth"].se
            ),
        )
    season = cal["seasonal_amplitude"]
    if season.status == "ok" and season.value is not None and season.se is not None:
        pass_through = base["cost_share_procurement"] * (1.0 - base["import_share"])
        amp = 100 * season.value / pass_through
        add(
            "seasonal_amplitude_pct",
            amp,
            season,
            "harmonic regression on detrended log prices; retail amplitude / (procurement share x domestic share)",
            {
                "lo": 100 * max(0.0, season.value - 2 * season.se) / pass_through,
                "hi": 100 * (season.value + 2 * season.se) / pass_through,
            },
            _agree(season.value, season.se, val["seasonal_amplitude"].value, val["seasonal_amplitude"].se),
        )
        add(
            "seasonal_peak_day_of_year",
            float(season.extra["peak_day_of_year"]),
            season,
            "circular mean of category peak months",
            {},
            {"z": None, "consistent": None},
            tested=False,
        )
    moves = cal["exchange_daily_moves"]
    if moves.status == "ok" and moves.value is not None and moves.se is not None:
        add(
            "wholesale_change_prob_daily",
            moves.value,
            moves,
            "share of consecutive trading-day pairs (dataset calendar) where either published bound moved; "
            "bounds never averaged, identical series once, SE clustered by day",
            {"lo": max(0.0, moves.value - 2 * moves.se), "hi": min(1.0, moves.value + 2 * moves.se)},
            _agree(moves.value, moves.se, val["exchange_daily_moves"].value, val["exchange_daily_moves"].se),
        )
        sd, sd_se = moves.extra.get("change_sd_pct"), moves.extra.get("change_sd_se")
        if sd is not None and sd_se is not None:
            vmoves = val["exchange_daily_moves"]
            add(
                "wholesale_change_sd_pct",
                sd,
                moves,
                "standard deviation of the log changes of the published bounds that moved",
                {"lo": max(0.0, sd - 2 * sd_se), "hi": sd + 2 * sd_se},
                _agree(sd, sd_se, vmoves.extra.get("change_sd_pct"), vmoves.extra.get("change_sd_se")),
            )
    fx = cal["usd_uzs_path"]
    if fx.status == "ok" and fx.value is not None and fx.se is not None:
        add(
            "fx_drift_annual_pct",
            100 * math.expm1(365 * fx.value),
            fx,
            "log change per elapsed day x 365",
            {
                "lo": 100 * math.expm1(365 * (fx.value - 2 * fx.se)),
                "hi": 100 * math.expm1(365 * (fx.value + 2 * fx.se)),
            },
            _agree(fx.value, fx.se, val["usd_uzs_path"].value, val["usd_uzs_path"].se),
        )
        add(
            "fx_vol_daily_pct",
            float(fx.extra["vol_daily_pct"]),
            fx,
            "standard deviation of daily log changes",
            {},
            {"z": None, "consistent": None},
            tested=False,
        )
    return records, checks


def level_estimates(
    levels: list[tuple[PriceLevelIn, Target]], stamp: str, snapshot_id: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []
    for pl, target in levels:
        if target.status != "ok" or target.value is None:
            checks.append(
                {
                    "parameter": f"price_level:{pl.product_key}",
                    "target": target.name,
                    "rejected": [target.reason],
                }
            )
            continue
        value = target.value / pl.unit_divisor
        record = with_estimate(
            "price_level",
            value,
            source=f"{snapshot_id}: {', '.join(target.dataset_ids)} ({', '.join(target.data_classes)}), "
            f"{pl.observed_product_key}, {target.extra['as_of']}",
            method=f"latest observed monthly average / {pl.unit_divisor:g} (initial condition, not validated)",
            calibration_date=stamp,
            uncertainty={
                "last_months_min": min(target.extra["last_months"].values()) / pl.unit_divisor,
                "last_months_max": max(target.extra["last_months"].values()) / pl.unit_divisor,
            },
        )
        record = {
            **record,
            "name": f"price_level:{pl.product_key}",
            "unit": pl.unit,
            "validation": {
                "status": "not_tested",
                "label_uz": VALIDATION_LABELS_UZ["not_tested"],
                "reason": "initial condition; no independent window",
            },
        }
        problems = validate_record(record)
        entry = {
            "parameter": record["name"],
            "target": target.name,
            "estimate": value,
            "observed": target.value,
            "observed_unit": target.extra["unit"],
            "as_of": target.extra["as_of"],
            "z": None,
            "consistent": None,
        }
        if problems:
            checks.append({**entry, "rejected": problems})
            continue
        records.append(record)
        checks.append(entry)
    return records, checks


def execute_calibration(
    engine: Engine,
    run_id: UUID,
    *,
    progress: Callable[[dict[str, Any]], None] | None = None,
    check_cancelled: Callable[[], None] | None = None,
) -> dict[str, Any]:
    from xray.warehouse.access import open_snapshot

    t = sim.calibration_runs
    with engine.begin() as conn:
        row = conn.execute(select(t).where(t.c.id == run_id).with_for_update()).mappings().one()
        if (
            row["status"] != "queued"
        ):  # executed once: a repeated job never writes a second set of parameter sets
            raise UnprocessableData(
                f"Kalibrlash allaqachon bajarilgan yoki bajarilmoqda ({row['status']}).",
                code="calibration_not_queued",
            )
        conn.execute(update(t).where(t.c.id == run_id).values(status="running"))
        req = CalibrationRequest.model_validate(
            {k: v for k, v in row["results"]["request"].items() if k != "snapshot_id"}
            | {"snapshot_id": row["targets"]["snapshot_id"]}
        )
        snapshot_id, path = _snapshot(conn, req.snapshot_id)
        active = _active_set(conn)
        base = resolve(list(active["parameters"]), str(active["id"])) if active else resolve()
        user_id = row["created_by"]
    con = open_snapshot(snapshot_id, path)
    try:
        cal_over: dict[str, Window] = {
            str(k): v.calibration_window.window() for k, v in req.target_windows.items()
        }
        val_over: dict[str, Window] = {
            str(k): v.validation_window.window() for k, v in req.target_windows.items()
        }
        cal = {x.name: x for x in all_targets(con, req.calibration_window.window(), cal_over)}
        val = {x.name: x for x in all_targets(con, req.validation_window.window(), val_over)}
        level_window = Window(
            min(req.calibration_window.start, req.validation_window.start),
            max(req.calibration_window.end, req.validation_window.end),
        )
        levels = [(pl, price_level(con, pl.observed_product_key, level_window)) for pl in req.price_levels]
    finally:
        con.close()
    if progress is not None:
        progress({"stage": "targets", "fraction": 0.2})
    stamp = utcnow().date().isoformat()
    records, checks = estimates(base, cal, val, stamp, snapshot_id)
    level_records, level_checks = level_estimates(levels, stamp, snapshot_id)
    records += level_records
    checks += level_checks

    dispersion = cal["district_dispersion"]
    grid: list[msm.GridPoint] = []
    chosen: list[msm.GridPoint] = []
    msm_note = None
    if dispersion.status == "ok" and dispersion.value is not None and dispersion.se:
        regions = max(3, int(dispersion.extra.get("districts", 3)))
        grid = msm.grid_search(
            base,
            dispersion.value,
            dispersion.se,
            regions=regions,
            agents_per_region=req.agents_per_district,
            seed=req.seed,
            check=check_cancelled,
        )
        chosen = msm.plausible_sets(grid)
        if not chosen:
            msm_note = "Panjarada maqsadga yaqin nuqta topilmadi: dispersiya parametrlari faraz bo‘lib qoladi"
    else:
        msm_note = dispersion.reason or "Dispersiya maqsadi yo‘q"
    if progress is not None:
        progress({"stage": "simulated_moments", "fraction": 0.8})

    estimated = {r["name"] for r in records}
    base_records = [r for r in base.records if r["name"] not in estimated]
    sets: list[dict[str, Any]] = []
    with engine.begin() as conn:
        versions = int(
            conn.execute(select(func.coalesce(func.max(sim.parameter_sets.c.version), 0))).scalar_one()
        )
        variants: list[msm.GridPoint | None] = [*chosen, None]  # None: no dispersion estimate (fallback only)
        for point in variants:
            if point is None and sets:
                break
            i = len(sets)
            extra: list[dict[str, Any]] = []
            if point is not None:
                ridge = msm.summary(grid)
                for name, value, rng in (
                    ("markup_dispersion_sd", point.markup_sd, ridge["markup_range"]),
                    ("procurement_dispersion_sd", point.procurement_sd, ridge["procurement_range"]),
                ):
                    extra.append(
                        with_estimate(
                            name,
                            value,
                            source=f"{snapshot_id}: {', '.join(dispersion.dataset_ids)}",
                            method="simulated moments (district CV); only the pair is constrained",
                            calibration_date=stamp,
                            identifiability="unidentified",
                            uncertainty={"plausible_min": rng[0], "plausible_max": rng[1]},
                        )
                    )
            bad = [problem for e in extra for problem in validate_record(e)]
            if bad:  # a grid point outside the registry range is reported, never stored
                msm_note = "; ".join(bad)
                continue
            kept = [r for r in base_records if r["name"] not in {e["name"] for e in extra}]
            set_id = uuid7()
            conn.execute(
                sim.parameter_sets.insert().values(
                    id=set_id,
                    name=f"Kalibrlash {stamp} — variant {i + 1}",
                    version=versions + 1 + i,
                    status="draft",
                    parameters=[*kept, *records, *extra],
                    calibration_run_id=run_id,
                    created_by=user_id,
                )
            )
            sets.append(
                {
                    "parameter_set_id": str(set_id),
                    "markup_dispersion_sd": point.markup_sd if point else None,
                    "procurement_dispersion_sd": point.procurement_sd if point else None,
                    "distance": point.distance if point else None,
                    "best": i == 0,
                }
            )
        best_id = UUID(sets[0]["parameter_set_id"])
        # an estimate whose independent validation could not run is usable when pinned, but never made active
        blockers = sorted(
            r["name"]
            for r in records
            if (r.get("validation") or {}).get("status") == "validation_insufficient"
        )
        activate = req.activate and not blockers
        if activate:
            conn.execute(
                update(sim.parameter_sets)
                .where(sim.parameter_sets.c.status == "active")
                .values(status="retired")
            )
            conn.execute(
                update(sim.parameter_sets).where(sim.parameter_sets.c.id == best_id).values(status="active")
            )
        results = {
            "request": row["results"]["request"],
            "estimates": checks,
            "assumptions_kept": sorted(
                r["name"] for r in base_records if r["identifiability"] == "scenario_assumption"
            ),
            "simulated_moments": {
                "target": dispersion.record(),
                "agents_per_district_assumption": req.agents_per_district,
                **(msm.summary(grid) if grid else {}),
                "note_uz": msm_note,
            },
            "parameter_sets": sets,
            "activated": bool(activate),
            "activation_refused": {"parameters": blockers, "reason_uz": NOTE_ACTIVATION_REFUSED}
            if req.activate and blockers
            else None,
            "notes_uz": [NOTE_FREQUENCY],
        }
        conn.execute(
            update(t)
            .where(t.c.id == run_id)
            .values(
                status="succeeded",
                targets={
                    "snapshot_id": snapshot_id,
                    "calibration": [x.record() for x in cal.values()],
                    "validation": [x.record() for x in val.values()],
                },
                results=results,
                output_parameter_set_id=best_id,
            )
        )
    return {"calibration_run_id": str(run_id), "parameter_sets": [s["parameter_set_id"] for s in sets]}
