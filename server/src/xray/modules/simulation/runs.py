"""Scenarios and runs in PostgreSQL (sim.scenarios, sim.runs, sim.parameter_sets) and the execution of a run job.

A run request creates one scenario run and, by default, its matched baseline. Both are simulated in the same engine
call (common random numbers), each gets its own immutable artefact, and both rows become `succeeded` in one
transaction together with their truth events, so a crash never leaves half a pair or orphaned truth. A failed attempt
marks the rows `failed`; a retry of the job sets them `running` again and starts from scratch (artefacts are
content-addressed, so a repeated write is harmless). Cancellation is checked after every 30 simulated days."""

from __future__ import annotations

import logging
import resource
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import UUID

from pydantic import Field
from sqlalchemy import Connection, Engine, desc, func, or_, select, update

from xray.contracts.simulation import RunOut, RunRequest, ScenarioOut, ScenarioSpecV1, ValidationReport
from xray.core.errors import Conflict, Forbidden, NotFound, UnprocessableData
from xray.core.ids import uuid7
from xray.core.timeutil import utcnow
from xray.db.schema import sim
from xray.modules.ops import jobs
from xray.modules.simulation.artifacts import (
    ArtifactWriter,
    observation_replicates,
    store_artifact,
    temp_workdir,
)
from xray.modules.simulation.calibration import admissibility
from xray.modules.simulation.calibration.admissibility import Admissibility
from xray.modules.simulation.engine import ENGINE_VERSION, simulate_replicate
from xray.modules.simulation.evaluation.truth_store import record_truth
from xray.modules.simulation.mechanisms import EvaluationMechanisms
from xray.modules.simulation.parameters import ResolvedParameters, resolve, validate_record
from xray.modules.simulation.plan import RunPlan, compile_plan
from xray.modules.simulation.population import build_population
from xray.modules.simulation.validation import validate_spec

log = logging.getLogger("xray.simulation")
JOB_KIND = "simulation.run"


class ScenarioSpecIn(ScenarioSpecV1):
    """ScenarioSpecV1 plus the evaluation mechanisms (module-local until the contract carries the field)."""

    evaluation: EvaluationMechanisms | None = None


class ScenarioWithMechanisms(ScenarioOut):
    evaluation: EvaluationMechanisms | None = None


class RunList(RunOut):
    created_at: str
    finished_at: str | None = None
    job_id: str | None = None
    error: dict[str, Any] | None = None
    summary: dict[str, Any] = Field(default_factory=dict)
    # a run on a calibrated parameter set: its calibration's verdict on the current snapshot (None: the run used
    # registry defaults or a set no calibration made). Only `admissible` may be presented as the calibrated twin.
    calibration_admissibility: Admissibility | None = None


# ------------------------------------------------------------------------------------------- scenarios


def split_spec(stored: dict[str, Any]) -> tuple[ScenarioSpecV1, EvaluationMechanisms | None]:
    data = dict(stored)
    mech = data.pop("evaluation", None)
    return ScenarioSpecV1.model_validate(data), (
        EvaluationMechanisms.model_validate(mech) if mech is not None else None
    )


def resolve_parameters(conn: Connection, spec: ScenarioSpecV1) -> ResolvedParameters:
    return parameters_for(conn, spec)[0]


def parameters_for(
    conn: Connection, spec: ScenarioSpecV1
) -> tuple[ResolvedParameters, dict[str, Any] | None]:
    """The explicit parameter set, else the newest active set when its calibration is admissible on the current
    snapshot, else the registry defaults (all assumptions). The second value records an active set left out
    (stale or inadmissible), so the run states why it did not use it."""
    t = sim.parameter_sets
    skipped: dict[str, Any] | None = None
    if spec.parameter_set_id is not None:
        try:
            set_id = UUID(spec.parameter_set_id)
        except ValueError as exc:
            raise UnprocessableData("parameter_set_id noto‘g‘ri.", code="invalid_parameter_set") from exc
        row = conn.execute(select(t).where(t.c.id == set_id)).mappings().first()
        if row is None:
            raise UnprocessableData("Parametrlar to‘plami topilmadi.", code="unknown_parameter_set")
    else:
        row = (
            conn.execute(select(t).where(t.c.status == "active").order_by(desc(t.c.created_at)).limit(1))
            .mappings()
            .first()
        )
        if row is not None and row["calibration_run_id"] is not None:
            verdict = admissibility.calibration_admissibility(conn, row["calibration_run_id"])
            if verdict.status != "admissible":
                skipped = {
                    "parameter_set_id": str(row["id"]),
                    "calibration_run_id": str(row["calibration_run_id"]),
                    "status": verdict.status,
                    "label_uz": verdict.label_uz,
                    "note_uz": admissibility.EMPTY_STATE_UZ,
                }
                row = None
    if row is None:
        return resolve(), skipped
    records = list(row["parameters"])
    problems = [p for r in records for p in validate_record(r)]
    if problems:
        raise UnprocessableData(
            "Parametrlar to‘plami yaroqsiz: " + "; ".join(problems[:5]), code="bad_parameters"
        )
    return resolve(records, str(row["id"])), skipped


def scenario_out(row: dict[str, Any]) -> ScenarioWithMechanisms:
    spec, mech = split_spec(row["spec"])
    return ScenarioWithMechanisms(
        id=str(row["id"]),
        name=row["name"],
        spec=spec,
        validation=ValidationReport.model_validate(row["validation"]) if row["validation"] else None,
        created_at=row["created_at"].isoformat(),
        evaluation=mech,
    )


def create_scenario(conn: Connection, spec_in: ScenarioSpecIn, user_id: UUID) -> ScenarioWithMechanisms:
    spec = ScenarioSpecV1.model_validate(spec_in.model_dump(exclude={"evaluation"}))
    report = validate_spec(spec, resolve_parameters(conn, spec), spec_in.evaluation)
    stored = spec.model_dump(mode="json")
    if spec_in.evaluation is not None:
        stored["evaluation"] = spec_in.evaluation.model_dump(mode="json")
    scenario_id = uuid7()
    conn.execute(
        sim.scenarios.insert().values(
            id=scenario_id,
            name=spec.name,
            spec_version=spec.spec_version,
            spec=stored,
            validation=report.model_dump(mode="json"),
            validated_at=utcnow(),
            created_by=user_id,
        )
    )
    return get_scenario(conn, scenario_id)


def get_scenario_row(conn: Connection, scenario_id: UUID) -> dict[str, Any]:
    row = conn.execute(select(sim.scenarios).where(sim.scenarios.c.id == scenario_id)).mappings().first()
    if row is None:
        raise NotFound("Ssenariy topilmadi.")
    return dict(row)


def get_scenario(conn: Connection, scenario_id: UUID) -> ScenarioWithMechanisms:
    return scenario_out(get_scenario_row(conn, scenario_id))


def list_scenarios(conn: Connection, limit: int, offset: int) -> tuple[list[ScenarioWithMechanisms], int]:
    t = sim.scenarios
    total = conn.execute(select(func.count()).select_from(t)).scalar_one()
    rows = conn.execute(select(t).order_by(desc(t.c.created_at)).limit(limit).offset(offset)).mappings()
    return [scenario_out(dict(r)) for r in rows], int(total)


def validate_scenario(conn: Connection, scenario_id: UUID) -> ValidationReport:
    row = get_scenario_row(conn, scenario_id)
    spec, mech = split_spec(row["spec"])
    report = validate_spec(spec, resolve_parameters(conn, spec), mech)
    conn.execute(
        update(sim.scenarios)
        .where(sim.scenarios.c.id == scenario_id)
        .values(validation=report.model_dump(mode="json"), validated_at=utcnow())
    )
    return report


# ------------------------------------------------------------------------------------------------ runs


def run_out(row: dict[str, Any]) -> RunList:
    return RunList(
        id=str(row["id"]),
        scenario_id=str(row["scenario_id"]),
        role=row["role"],
        paired_run_id=str(row["paired_run_id"]) if row["paired_run_id"] else None,
        status=row["status"],
        seed=row["seed"],
        replicates=int(row["summary"].get("replicates", 1)),
        horizon_days=row["horizon_days"],
        n_agents=row["n_agents"],
        n_products=row["n_products"],
        engine_version=row["engine_version"],
        artifact_sha256=row["artifact_sha256"],
        progress=row["progress"] or {},
        metrics=_flat(row["metrics"] or {}),
        created_at=row["created_at"].isoformat(),
        finished_at=row["finished_at"].isoformat() if row["finished_at"] else None,
        job_id=str(row["job_id"]) if row["job_id"] else None,
        error=row["error"],
        summary=row["summary"] or {},
    )


def _flat(metrics: dict[str, Any]) -> dict[str, float | int | str]:
    out: dict[str, float | int | str] = {}
    for key, value in metrics.items():
        if isinstance(value, dict):
            for sub, v in value.items():
                if isinstance(v, int | float | str):
                    out[f"{key}.{sub}"] = v
        elif isinstance(value, int | float | str):
            out[key] = value
    return out


def with_admissibility(conn: Connection, rows: list[dict[str, Any]]) -> list[RunList]:
    """Runs as listed: each run on a calibrated set carries its calibration's verdict (admissibility.py)."""
    verdicts = admissibility.by_parameter_set(
        conn, {r["parameter_set_id"] for r in rows if r["parameter_set_id"] is not None}
    )
    return [
        run_out(r).model_copy(update={"calibration_admissibility": verdicts.get(r["parameter_set_id"])})
        for r in rows
    ]


def get_run_row(conn: Connection, run_id: UUID) -> dict[str, Any]:
    row = conn.execute(select(sim.runs).where(sim.runs.c.id == run_id)).mappings().first()
    if row is None:
        raise NotFound("Simulyatsiya hisobi topilmadi.")
    return dict(row)


def list_runs(
    conn: Connection,
    *,
    scenario_id: UUID | None,
    job_id: UUID | None,
    limit: int,
    offset: int,
    calibrated: bool | None = None,
    product_key: str | None = None,
    status: str | None = None,
    evaluation: bool | None = None,
    showcase: str | None = None,
    include_history: bool = False,
) -> tuple[list[RunList], int]:
    """Newest first. `calibrated`: the run used a parameter set produced by a calibration run (or not);
    `product_key`: the scenario simulates that product; `evaluation`: the run was made by a detector evaluation
    (summary.evaluation_job_id) or not; `showcase`: summary.showcase equals the value (e.g. sugar_market).

    `calibrated=true` and `showcase` list only runs whose calibration is admissible on the current snapshot (decision
    13: never a stale or inadmissible calibration as the calibrated twin); `include_history` lists those too, each
    with its verdict in calibration_admissibility."""
    t = sim.runs
    conds: list[Any] = []
    if scenario_id is not None:
        conds.append(t.c.scenario_id == scenario_id)
    if job_id is not None:
        conds.append(t.c.job_id == job_id)
    if status is not None:
        conds.append(t.c.status == status)
    if calibrated is not None:
        from_calibration = select(sim.parameter_sets.c.id).where(
            sim.parameter_sets.c.calibration_run_id.is_not(None)
        )
        conds.append(
            t.c.parameter_set_id.in_(from_calibration)
            if calibrated
            else or_(t.c.parameter_set_id.is_(None), t.c.parameter_set_id.not_in(from_calibration))
        )
    if product_key is not None:
        conds.append(
            t.c.scenario_id.in_(
                select(sim.scenarios.c.id).where(sim.scenarios.c.spec["products"].contains([product_key]))
            )
        )
    if evaluation is not None:
        made_by_evaluation = t.c.summary.has_key("evaluation_job_id")
        conds.append(made_by_evaluation if evaluation else ~made_by_evaluation)
    if showcase is not None:
        conds.append(t.c.summary["showcase"].astext == showcase)
    if (calibrated is True or (showcase is not None and calibrated is None)) and not include_history:
        conds.append(t.c.parameter_set_id.in_(admissibility.admissible_parameter_set_ids(conn)))
    total = conn.execute(select(func.count()).select_from(t).where(*conds)).scalar_one()
    rows = conn.execute(
        select(t).where(*conds).order_by(desc(t.c.created_at), t.c.role).limit(limit).offset(offset)
    ).mappings()
    return with_admissibility(conn, [dict(r) for r in rows]), int(total)


def create_runs(
    conn: Connection,
    req: RunRequest,
    user_id: UUID,
    *,
    seed_override: int | None = None,
    extra_summary: dict[str, Any] | None = None,
    job_id: UUID | None = None,
) -> tuple[UUID, list[RunList]]:
    """Create the scenario run and its matched baseline. Without job_id a simulation.run job is enqueued; with one,
    the caller (the detector evaluation job) executes the runs itself."""
    try:
        scenario_id = UUID(req.scenario_id)
    except ValueError as exc:
        raise UnprocessableData("scenario_id noto‘g‘ri.", code="invalid_scenario_id") from exc
    row = get_scenario_row(conn, scenario_id)
    spec, mech = split_spec(row["spec"])
    if seed_override is not None:
        spec = spec.model_copy(update={"seed": seed_override})
    params, skipped = parameters_for(conn, spec)
    report = validate_spec(spec, params, mech)
    if not report.valid:
        raise UnprocessableData(
            "Ssenariy tekshiruvdan o‘tmagan: "
            + "; ".join(i.message_uz for i in report.issues if i.severity == "error")[:600],
            code="scenario_invalid",
            extra={"issues": [i.model_dump() for i in report.issues]},
        )
    population = build_population(spec, params, mech)
    summary = {
        "replicates": spec.replicates,
        "run_detectors": req.run_detectors,
        "parameter_set_id": params.parameter_set_id,
        "seed_override": seed_override,
        **({"active_set_skipped": skipped} if skipped else {}),
        **(extra_summary or {}),
    }
    scenario_run = uuid7()
    baseline_run = uuid7() if req.with_baseline else None
    common = {
        "scenario_id": scenario_id,
        "parameter_set_id": UUID(params.parameter_set_id) if params.parameter_set_id else None,
        "seed": str(spec.seed),
        "replicate": 0,
        "horizon_days": spec.horizon_days,
        "n_agents": population.n,
        "n_products": len(spec.products),
        "status": "queued",
        "engine_version": ENGINE_VERSION,
        "summary": summary,
        "progress": {"stage": "queued"},
        "created_by": user_id,
    }
    if baseline_run is not None:
        conn.execute(
            sim.runs.insert().values(id=baseline_run, role="baseline", paired_run_id=scenario_run, **common)
        )
    conn.execute(
        sim.runs.insert().values(id=scenario_run, role="scenario", paired_run_id=baseline_run, **common)
    )
    if job_id is None:
        job_id = jobs.enqueue(
            conn,
            JOB_KIND,
            {"scenario_run_id": str(scenario_run)},
            created_by=user_id,
            max_attempts=2,
        )
    ids = [i for i in (baseline_run, scenario_run) if i is not None]
    conn.execute(update(sim.runs).where(sim.runs.c.id.in_(ids)).values(job_id=job_id))
    return job_id, [run_out(get_run_row(conn, i)) for i in ids]


def cancel_run(conn: Connection, run_id: UUID, user_id: UUID) -> RunList:
    """Only the user who started a run may cancel it (a run is one user's compute, not a shared resource)."""
    row = get_run_row(conn, run_id)
    if row["created_by"] != user_id:
        raise Forbidden("Hisobni faqat uni boshlagan foydalanuvchi to‘xtata oladi.", code="not_run_owner")
    if row["status"] in ("succeeded", "failed", "cancelled"):
        raise Conflict("Hisob allaqachon yakunlangan.", code="run_finished")
    pair = [run_id] + ([row["paired_run_id"]] if row["paired_run_id"] else [])
    if row["job_id"] is not None:
        job = jobs.request_cancel(conn, row["job_id"])
        if job["status"] == "cancelled":
            conn.execute(
                update(sim.runs)
                .where(sim.runs.c.id.in_(pair))
                .values(status="cancelled", finished_at=utcnow(), progress={"stage": "cancelled"})
            )
    return run_out(get_run_row(conn, run_id))


def pair_rows(conn: Connection, scenario_run_id: UUID) -> tuple[dict[str, Any], dict[str, Any] | None]:
    scenario = get_run_row(conn, scenario_run_id)
    if scenario["role"] != "scenario":
        raise UnprocessableData("Ssenariy hisobi kerak.", code="not_scenario_run")
    baseline = get_run_row(conn, scenario["paired_run_id"]) if scenario["paired_run_id"] else None
    return scenario, baseline


def scenario_for_baseline(conn: Connection, baseline_id: UUID) -> dict[str, Any] | None:
    row = (
        conn.execute(
            select(sim.runs).where(sim.runs.c.paired_run_id == baseline_id, sim.runs.c.role == "scenario")
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


def build_plan(conn: Connection, scenario_row: dict[str, Any], with_baseline: bool) -> RunPlan:
    spec_row = get_scenario_row(conn, scenario_row["scenario_id"])
    spec, mech = split_spec(spec_row["spec"])
    spec = spec.model_copy(update={"seed": int(scenario_row["seed"])})
    params = run_parameters(conn, spec, scenario_row)
    population = build_population(spec, params, mech)
    return compile_plan(spec, params, mech, population, with_baseline=with_baseline)


def run_parameters(conn: Connection, spec: ScenarioSpecV1, run_row: dict[str, Any]) -> ResolvedParameters:
    """The parameter set recorded on the run at creation (a set activated later never changes an existing run)."""
    if run_row["parameter_set_id"] is None:
        return resolve()
    return resolve_parameters(
        conn, spec.model_copy(update={"parameter_set_id": str(run_row["parameter_set_id"])})
    )


Detector = Callable[[Any], dict[str, Any]]  # open artefact connection -> detection summary (obs.* only)


def execute_runs(
    engine: Engine,
    scenario_run_id: UUID,
    *,
    progress: Callable[[dict[str, Any]], None] | None = None,
    check_cancelled: Callable[[], None] | None = None,
    detectors: Detector | None = None,
) -> dict[str, Any]:
    """Simulate a scenario run and its paired baseline, write their artefacts, truth and impact summary."""
    with engine.begin() as conn:
        scenario, baseline = pair_rows(conn, scenario_run_id)
        plan = build_plan(conn, scenario, baseline is not None)
        ids = {"scenario": scenario["id"], **({"baseline": baseline["id"]} if baseline else {})}
        conn.execute(
            update(sim.runs)
            .where(sim.runs.c.id.in_(list(ids.values())))
            .values(status="running", started_at=utcnow(), error=None, progress={"stage": "running"})
        )
    run_detectors = bool(scenario["summary"].get("run_detectors", False))
    replicates = plan.spec.replicates
    obs_reps = observation_replicates(plan)
    last = [0.0]

    def report(replicate: int, day: int) -> None:
        now = time.monotonic()
        if check_cancelled is not None and day % 90 == 0:
            check_cancelled()
        if now - last[0] < 1.0 and not (replicate == replicates - 1 and day == plan.T):
            return
        last[0] = now
        fields = {
            "stage": "simulating",
            "replicate": replicate + 1,
            "replicates": replicates,
            "day": day,
            "horizon_days": plan.T,
            "fraction": round((replicate + day / plan.T) / replicates, 4),
        }
        publish(fields)

    def publish(fields: dict[str, Any]) -> None:
        with engine.begin() as conn:
            conn.execute(
                update(sim.runs).where(sim.runs.c.id.in_(list(ids.values()))).values(progress=fields)
            )
        if progress is not None:
            progress(fields)

    started = time.perf_counter()
    checks: dict[str, float] = {}
    with temp_workdir() as workdir:
        writers = {
            name: ArtifactWriter(plan, v, str(ids[name]), Path(workdir))
            for v, name in enumerate(plan.variants)
        }
        engine_seconds = 0.0
        for r in range(replicates):
            t0 = time.perf_counter()
            out = simulate_replicate(plan, r, trace=r < obs_reps, progress=report)
            engine_seconds += time.perf_counter() - t0
            for writer in writers.values():
                writer.write_replicate(out)
            for key, value in out.checks.items():
                if key.startswith("min_"):
                    checks[key] = min(checks.get(key, value), value)
                elif key.startswith("max_"):
                    checks[key] = max(checks.get(key, value), value)
                else:
                    checks[key] = checks.get(key, 0.0) + value / replicates
            if check_cancelled is not None:
                check_cancelled()
        detection: dict[str, dict[str, Any]] = {name: {} for name in writers}
        if run_detectors and detectors is not None:
            for name, writer in writers.items():
                if check_cancelled is not None:
                    check_cancelled()
                publish({"stage": "screening", "variant": name, "fraction": 1.0})
                detection[name] = detectors(writer.con)
        stored = {}
        for name, writer in writers.items():
            path = writer.finalize(
                {"paired_run_id": str(ids.get("baseline" if name == "scenario" else "scenario", ""))}
            )
            stored[name] = (store_artifact(path), writer.rows)
    total_seconds = time.perf_counter() - started
    maxrss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024 if _is_darwin() else 1024)
    metrics = {
        "wall_seconds_total": round(total_seconds, 3),
        "wall_seconds_engine": round(engine_seconds, 3),
        "process_maxrss_mb": round(maxrss_mb, 1),
        "replicates": replicates,
        "observation_replicates": obs_reps,
        "checks": checks,
    }
    with engine.begin() as conn:
        for name, run_id in ids.items():
            obj, rows = stored[name]
            conn.execute(
                update(sim.runs)
                .where(sim.runs.c.id == run_id)
                .values(
                    status="succeeded",
                    artifact_key=obj.key,
                    artifact_sha256=obj.sha256,
                    artifact_rows=rows,
                    metrics={**metrics, "detections": detection[name]},
                    summary={
                        **(scenario["summary"] or {}),
                        "observation_replicates": obs_reps,
                        "variant": name,
                        "agents": plan.population.n,
                        "regions": list(plan.population.regions),
                        "products": list(plan.spec.products),
                    },
                    progress={"stage": "succeeded", "fraction": 1.0},
                    finished_at=utcnow(),
                )
            )
            record_truth(conn, run_id, plan.truth[name])
        if "baseline" in ids:
            from xray.modules.simulation.impact import persist_summary

            persist_summary(conn, ids["baseline"], ids["scenario"], stored["scenario"][0].key)
    return {"run_ids": [str(i) for i in ids.values()], "seconds": round(total_seconds, 3)}


FAILED_REASON_UZ = "Hisob xato bilan tugadi."


def failure_error(exc: BaseException) -> dict[str, Any]:
    """What a failed run records: the reason in Uzbek, which the simulator shows, and the exception's type and message
    for diagnosis."""
    return {
        "reason": FAILED_REASON_UZ,
        "code": "exception",
        "type": type(exc).__name__,
        "message": str(exc)[:500],
    }


def mark_finished(engine: Engine, scenario_run_id: UUID, status: str, error: dict[str, Any]) -> None:
    with engine.begin() as conn:
        row = get_run_row(conn, scenario_run_id)
        pair = [scenario_run_id] + ([row["paired_run_id"]] if row["paired_run_id"] else [])
        conn.execute(
            update(sim.runs)
            .where(sim.runs.c.id.in_(pair), sim.runs.c.status.in_(("queued", "running")))
            .values(status=status, error=error, finished_at=utcnow(), progress={"stage": status})
        )


def _is_darwin() -> bool:
    import sys

    return sys.platform == "darwin"


def runs_for_compare(
    conn: Connection, baseline_id: UUID, scenario_id: UUID
) -> tuple[dict[str, Any], dict[str, Any]]:
    base = get_run_row(conn, baseline_id)
    scen = get_run_row(conn, scenario_id)
    for row in (base, scen):
        if row["status"] != "succeeded" or not row["artifact_key"]:
            raise UnprocessableData("Hisob hali tugallanmagan.", code="run_not_ready")
    specs = dict(
        conn.execute(
            select(sim.scenarios.c.id, sim.scenarios.c.spec).where(
                sim.scenarios.c.id.in_([base["scenario_id"], scen["scenario_id"]])
            )
        ).all()
    )
    base["scenario_spec"] = specs.get(base["scenario_id"]) or {}
    scen["scenario_spec"] = specs.get(scen["scenario_id"]) or {}
    return base, scen
