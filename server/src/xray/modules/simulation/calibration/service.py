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
from datetime import date, datetime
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
from xray.modules.simulation.calibration.admissibility import (
    Admissibility,
    calibration_admissibility,
    data_derived,
    with_pins,
)
from xray.modules.simulation.calibration.targets import Target, Window, all_targets, price_level
from xray.modules.simulation.parameters import (
    DEFAULTS_BY_NAME,
    ResolvedParameters,
    resolve,
    validate_record,
    with_estimate,
)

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
    # the region whose districts define the dispersion target (e.g. toshkent_shahri); None: the region with the most
    # districts in the window. Districts of different regions are never pooled.
    dispersion_region_id: str | None = Field(default=None, min_length=1, max_length=64)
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
    created_at: datetime
    # a succeeded calibration: are the sources it cites unchanged in the current snapshot (admissibility.py)
    admissibility: Admissibility | None = None
    data_class: Literal["estimated_parameters"] = "estimated_parameters"


def _out(row: Any, verdict: Admissibility | None = None) -> CalibrationRunOut:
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
        admissibility=verdict,
    )


def _snapshot(conn: Connection, snapshot_id: str | None) -> tuple[str, str]:
    t = ana.snapshots
    query = select(t.c.id, t.c.path).where(t.c.status == "ready")
    query = query.where(t.c.id == snapshot_id) if snapshot_id else query.where(t.c.is_current)
    row = conn.execute(query).first()
    if row is None or not row.path:
        raise UnprocessableData("Tayyor tahliliy snapshot topilmadi.", code="snapshot_missing")
    return str(row.id), str(row.path)


# what each record of a new set is (directive 04: provenance of every value)
ORIGIN_LABELS_UZ = {
    "re_estimated": "shu kalibrlashda qayta baholandi",
    "inherited": "oldingi faol to‘plamdan olindi",
    "default": "ro‘yxatning boshlang‘ich qiymati",
}
REASON_OTHER_SNAPSHOT_UZ = (
    "Oldingi baho olinmadi: manbasi ({source}) joriy snapshotda ({snapshot}) qayta tasdiqlanmadi — manba endi "
    "ruxsat etilmaydi yoki tekshirib bo‘lmaydi (13-qaror)"
)
REASON_REJECTED_NOW_UZ = "Oldingi baho olinmadi: shu kalibrlashdagi yangi baho rad etildi ({reasons})"
NOTE_GENERAL_LEVEL_UZ = "; mahsulot narx darajasi to‘plamda saqlanmaydi, umumiy price_level qo‘llanadi"


def _source_snapshot(record: dict[str, Any]) -> str:
    """Calibration sources read '<snapshot_id>: <datasets> (<classes>)'."""
    return str(record.get("source") or "").split(": ", 1)[0]


def _origin(status: str, source: str | None, reason: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"status": status, "label_uz": ORIGIN_LABELS_UZ[status], "source": source}
    if reason:
        out["reason_uz"] = reason
    return out


def clean_base(
    active_records: list[dict[str, Any]] | None, active_id: str | None, snapshot_id: str
) -> tuple[ResolvedParameters, dict[str, dict[str, Any]]]:
    """The values a new calibration starts from, and where each came from.

    A data-derived record of the previous active set is inherited only when it was estimated on this run's
    snapshot: rows that today's build admits (window rule, quarantine). An estimate from another snapshot cannot be
    checked against today's admission rules and may rest on rows that are no longer admitted (decision 13), so the
    registry default takes its place with the reason; a product price level falls back to the general level.
    Assumptions and research values carry over as they are. Nothing is ever taken from a dataset this run cannot
    see."""
    if active_records is None:
        base = resolve()
        return base, {r["name"]: _origin("default", r["source"]) for r in base.records}
    carried: list[dict[str, Any]] = []
    origins: dict[str, dict[str, Any]] = {}
    for record in active_records:
        if data_derived(record) and _source_snapshot(record) != snapshot_id:
            default = DEFAULTS_BY_NAME.get(str(record["name"]))
            reason = REASON_OTHER_SNAPSHOT_UZ.format(source=record.get("source"), snapshot=snapshot_id)
            origins[str(record["name"])] = _origin(
                "default",
                default.source if default else None,
                reason if default else reason + NOTE_GENERAL_LEVEL_UZ,
            ) | {"not_inherited_source": record.get("source")}
            continue
        carried.append(record)
    base = resolve(carried, active_id)
    for r in base.records:
        if r["name"] in origins:
            continue
        default = DEFAULTS_BY_NAME.get(r["name"])
        bare = {k: v for k, v in r.items() if k not in ("origin", "validation")}
        is_default = default is not None and bare == default.record()
        origins[r["name"]] = _origin("default" if is_default else "inherited", r["source"])
    return base, origins


def kept_records(
    base: ResolvedParameters,
    origins: dict[str, dict[str, Any]],
    estimated: set[str],
    rejected: dict[str, list[str]],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Records of the base this run did not re-estimate, each with its origin. When this run's own estimate of a
    parameter was rejected (range or failed validation), an inherited estimate is not kept either: the parameter
    stays the registry default."""
    kept: list[dict[str, Any]] = []
    in_base = {r["name"] for r in base.records}
    # names clean_base did not carry (another snapshot's product price levels) keep their stated origin
    kept_origins = {n: o for n, o in origins.items() if n not in in_base and n not in estimated}
    for r in base.records:
        name = r["name"]
        if name in estimated:
            continue
        origin = origins[name]
        default = DEFAULTS_BY_NAME.get(name)
        source = r
        if name in rejected and data_derived(r):
            reason = REASON_REJECTED_NOW_UZ.format(reasons="; ".join(map(str, rejected[name])))
            if default is None:  # a product price level without its estimate: the general level applies
                kept_origins[name] = _origin("default", None, reason + NOTE_GENERAL_LEVEL_UZ) | {
                    "not_inherited_source": r["source"]
                }
                continue
            source = default.record()
            origin = _origin("default", default.source, reason) | {"not_inherited_source": origin["source"]}
        record = {k: v for k, v in source.items() if k != "origin"} | {"origin": origin}
        kept.append(record)
        kept_origins[name] = origin
    return kept, kept_origins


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
    return _out(row, _verdict(conn, row))


def list_calibrations(conn: Connection, limit: int, offset: int) -> tuple[list[CalibrationRunOut], int]:
    t = sim.calibration_runs
    total = int(conn.execute(select(func.count()).select_from(t)).scalar_one())
    rows = conn.execute(select(t).order_by(desc(t.c.created_at)).limit(limit).offset(offset)).mappings()
    return [_out(r, _verdict(conn, r)) for r in rows], total


def _verdict(conn: Connection, row: Any) -> Admissibility | None:
    return calibration_admissibility(conn, row["id"]) if row["status"] == "succeeded" else None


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
        base, origins = clean_base(
            list(active["parameters"]) if active else None, str(active["id"]) if active else None, snapshot_id
        )
        user_id = row["created_by"]
    con = open_snapshot(snapshot_id, path)
    try:
        cal_over: dict[str, Window] = {
            str(k): v.calibration_window.window() for k, v in req.target_windows.items()
        }
        val_over: dict[str, Window] = {
            str(k): v.validation_window.window() for k, v in req.target_windows.items()
        }
        cal = {
            x.name: x
            for x in all_targets(
                con, req.calibration_window.window(), cal_over, dispersion_region_id=req.dispersion_region_id
            )
        }
        # the validation window uses the region the calibration window chose, never another one
        region = cal["district_dispersion"].extra.get("region_id") or req.dispersion_region_id
        val = {
            x.name: x
            for x in all_targets(con, req.validation_window.window(), val_over, dispersion_region_id=region)
        }
        level_window = Window(
            min(req.calibration_window.start, req.validation_window.start),
            max(req.calibration_window.end, req.validation_window.end),
        )
        levels = [(pl, price_level(con, pl.observed_product_key, level_window)) for pl in req.price_levels]
        # every cited target pinned to the files and rows it read (admissibility on later snapshots)
        stored = {
            "calibration": with_pins(con, [x.record() for x in cal.values()]),
            "validation": with_pins(con, [x.record() for x in val.values()]),
            "levels": with_pins(con, [t.record() for _, t in levels]),
        }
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
    regions, agents_per_region = 0, 0
    position: dict[str, Any] = {}
    if dispersion.status == "ok" and dispersion.value is not None and dispersion.se:
        regions, agents_per_region = msm.population_size(
            int(dispersion.extra.get("districts", msm.MIN_REGIONS)), req.agents_per_district
        )
        grid = msm.grid_search(
            base,
            dispersion.value,
            dispersion.se,
            regions=regions,
            agents_per_region=agents_per_region,
            seed=req.seed,
            check=check_cancelled,
        )
        chosen = msm.plausible_sets(grid)
        position = msm.target_position(
            grid, dispersion.value, dispersion.se, agents_per_region=agents_per_region
        )
        if not chosen:
            msm_note = position["note_uz"] or (
                "Panjarada maqsadga yaqin nuqta topilmadi: dispersiya parametrlari bu kalibrlashda baholanmadi "
                "(qiymat va manbasi — parameter_origins da)"
            )
    else:
        msm_note = dispersion.reason or "Dispersiya maqsadi yo‘q"
    if progress is not None:
        progress({"stage": "simulated_moments", "fraction": 0.8})

    for r in records:
        r["origin"] = _origin("re_estimated", r["source"])
    estimated = {r["name"] for r in records}
    rejected = {str(c["parameter"]): list(c["rejected"]) for c in checks if c.get("rejected")}
    base_records, base_origins = kept_records(base, origins, estimated, rejected)
    sets: list[dict[str, Any]] = []
    best_origins: dict[str, dict[str, Any]] = {}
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
            for e in extra:
                e["origin"] = _origin("re_estimated", e["source"])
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
            if not sets:
                best_origins = base_origins | {r["name"]: r["origin"] for r in [*records, *extra]}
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
            # the best set's (sets[0]); the variants differ only in the two simulated-moments parameters
            "parameter_origins": [
                {"parameter": name, **origin} for name, origin in sorted(best_origins.items())
            ],
            "simulated_moments": {
                "target": dispersion.record(),
                "agents_per_district_assumption": req.agents_per_district,
                "region_id": dispersion.extra.get("region_id"),
                "observed_districts": dispersion.extra.get("districts"),
                "virtual_regions": regions if grid else None,
                "agents_per_virtual_region": agents_per_region if grid else None,
                # the range of moments the grid attains, and where the target lies against it
                "attainable_cv": position.get("attainable_cv"),
                "target_position": position.get("position"),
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
                targets={"snapshot_id": snapshot_id, **stored},
                results=results,
                output_parameter_set_id=best_id,
            )
        )
    return {"calibration_run_id": str(run_id), "parameter_sets": [s["parameter_set_id"] for s in sets]}
