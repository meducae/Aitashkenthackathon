"""Detector evaluation on the virtual market: the only reader of the hidden truth table.

A request names a scenario, a split and a number of runs. The job derives one seed per run from the split
(seeds.split_seed: development and test seeds come from disjoint spawn keys, so thresholds tuned on development never
see a test seed), executes each matched baseline/scenario pair with the production detectors (detect.py, observation
tables only), then scores the stored cards against the stored truth (scoring.py). An optional sweep repeats the whole
evaluation for a few values of one mechanism or parameter (robustness to missing observations, sensitivity to
parameters); each value gets its own derived scenario so every number traces to stored runs.

Results are labelled synthetic: they measure detector behaviour on simulated data and are never real-world cartel
detection accuracy."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal
from uuid import UUID

from pydantic import Field, ValidationError
from sqlalchemy import Connection, Engine, desc, func, select, update

from xray.contracts.analytics import StrictModel
from xray.contracts.simulation import RunRequest
from xray.core.errors import NotFound, UnprocessableData
from xray.core.ids import uuid7
from xray.core.schemas import ApiModel
from xray.db.schema import sim
from xray.modules.ops import jobs
from xray.modules.simulation import runs
from xray.modules.simulation.artifacts import open_artifact
from xray.modules.simulation.evaluation.detect import DETECTORS, read_cards, run_detectors_on_artifact
from xray.modules.simulation.evaluation.scoring import JACCARD_MIN, K_PRECISION, K_RECALL, pool, score_ranked
from xray.modules.simulation.evaluation.truth_store import read_truth
from xray.modules.simulation.mechanisms import EvaluationMechanisms
from xray.modules.simulation.population import build_population
from xray.modules.simulation.seeds import split_seed
from xray.modules.simulation.validation import MAX_RUN_CELL_DAYS, max_agents

JOB_KIND = "simulation.detector_evaluation"
LABEL_UZ = (
    "Sintetik baholash: virtual bozorda detektorlar xatti-harakati. Haqiqiy kartel aniqlash aniqligi emas; "
    "ball — tartib, ehtimol emas."
)
MECHANISM_FIELDS = (
    "missing_rate",
    "contaminated_rate",
    "ownership_disclosed_share",
    "independent_jump_rate_per_year",
)


class SweepSpec(StrictModel):
    field: Literal[
        "missing_rate",
        "contaminated_rate",
        "ownership_disclosed_share",
        "independent_jump_rate_per_year",
        "parameter",
    ]
    parameter: str | None = None  # registry name when field == "parameter"
    values: list[float] = Field(min_length=1, max_length=6)


class DetectorEvaluationRequest(StrictModel):
    scenario_id: str
    split: Literal["development", "test"] = "development"
    runs: int = Field(default=3, ge=1, le=20)
    detectors: list[str] = Field(default_factory=lambda: list(DETECTORS), min_length=1)
    sweep: SweepSpec | None = None


class DetectorEvaluationOut(ApiModel):
    id: str
    detector: str
    detector_version: str
    split: str
    status: str
    job_id: str | None
    run_ids: list[str]
    params: dict[str, Any]
    metrics: dict[str, Any]
    created_at: Any
    data_class: Literal["simulation_output"] = "simulation_output"
    label_uz: str = LABEL_UZ


class EvaluationRef(ApiModel):
    job_id: str
    status: str
    kind: str
    evaluation_ids: list[str]


def _out(row: Any) -> DetectorEvaluationOut:
    return DetectorEvaluationOut(
        id=str(row["id"]),
        detector=row["detector"],
        detector_version=row["detector_version"],
        split=row["split"],
        status=row["status"],
        job_id=str(row["job_id"]) if row["job_id"] else None,
        run_ids=list(row["run_ids"]),
        params=dict(row["params"]),
        metrics=dict(row["metrics"]),
        created_at=row["created_at"],
    )


def _scenario_id(value: str) -> UUID:
    try:
        return UUID(value)
    except ValueError as exc:
        raise UnprocessableData("scenario_id noto‘g‘ri.", code="invalid_scenario_id") from exc


def create_evaluation(conn: Connection, req: DetectorEvaluationRequest, user_id: UUID) -> EvaluationRef:
    unknown = sorted(set(req.detectors) - set(DETECTORS))
    if unknown:
        raise UnprocessableData(f"Noma’lum detektor: {', '.join(unknown)}", code="unknown_detector")
    row = runs.get_scenario_row(conn, _scenario_id(req.scenario_id))
    spec, _ = runs.split_spec(row["spec"])
    if req.sweep is not None:
        _check_sweep(conn, spec, req.sweep)
    work = (
        max_agents(spec)
        * len(spec.products)
        * spec.horizon_days
        * spec.replicates
        * 2
        * req.runs
        * (len(req.sweep.values) if req.sweep else 1)
    )
    if work > MAX_EVALUATION_CELL_DAYS:
        raise UnprocessableData(
            f"Baholash hajmi {work:,} > {MAX_EVALUATION_CELL_DAYS:,} (agent × mahsulot × kun × replikatsiya × 2 × "
            "hisob × qiymat). Hisoblar yoki replikatsiyalar sonini kamaytiring.",
            code="evaluation_too_large",
        )
    params = {
        "scenario_id": req.scenario_id,
        "runs": req.runs,
        "sweep": req.sweep.model_dump() if req.sweep else None,
        "matching": {"jaccard_min": JACCARD_MIN, "precision_k": K_PRECISION, "recall_k": K_RECALL},
    }
    ids = [uuid7() for _ in req.detectors]
    job_id = jobs.enqueue(
        conn,
        JOB_KIND,
        {"evaluation_ids": [str(i) for i in ids], "request": req.model_dump(mode="json")},
        created_by=user_id,
        max_attempts=1,
    )
    for eid, detector in zip(ids, sorted(req.detectors), strict=True):
        conn.execute(
            sim.detector_evaluations.insert().values(
                id=eid,
                run_ids=[],
                detector=detector,
                detector_version=DETECTORS[detector],
                params=params | {"holdout": _holdout(conn, req, detector)},
                split=req.split,
                metrics={},
                status="queued",
                job_id=job_id,
                created_by=user_id,
            )
        )
    return EvaluationRef(
        job_id=str(job_id), status="queued", kind=JOB_KIND, evaluation_ids=[str(i) for i in ids]
    )


MAX_EVALUATION_CELL_DAYS = 4 * MAX_RUN_CELL_DAYS
HOLDOUT_NOTE_UZ = (
    "Test bo‘limi faqat tasodifiy shovqinni (urug‘larni) ajratadi: virtual bozor tuzilishi va rejalashtirilgan "
    "hodisalar dizayni ishlab chiqish bo‘limidagi bilan bir xil. Har bir test baholash qayd etiladi."
)


def _holdout(conn: Connection, req: DetectorEvaluationRequest, detector: str) -> dict[str, Any]:
    """What the split holds out, and how often this detector version was already tested on this scenario."""
    t = sim.detector_evaluations
    previous = conn.execute(
        select(func.count())
        .select_from(t)
        .where(
            t.c.split == "test",
            t.c.detector == detector,
            t.c.detector_version == DETECTORS[detector],
            t.c.params["scenario_id"].astext == req.scenario_id,
            t.c.status != "failed",
        )
    ).scalar_one()
    return {
        "held_out": "seeds",
        "same_across_splits": ["population", "planned_event_design"],
        "previous_test_evaluations": int(previous) if req.split == "test" else None,
        "note_uz": HOLDOUT_NOTE_UZ,
    }


def _check_sweep(conn: Connection, spec: Any, sweep: SweepSpec) -> None:
    if sweep.field == "parameter":
        records = {r["name"]: r for r in runs.resolve_parameters(conn, spec).records}
        if sweep.parameter not in records:
            raise UnprocessableData("Parametr ro‘yxatda yo‘q.", code="unknown_parameter")
        lo, hi = records[sweep.parameter]["valid_range"]
        bad = [v for v in sweep.values if not lo <= v <= hi]
        if bad:
            raise UnprocessableData(f"Qiymat ruxsat etilgan oraliqdan tashqarida: {bad}", code="out_of_range")
    else:
        for value in sweep.values:
            try:
                EvaluationMechanisms.model_validate({sweep.field: value})
            except ValidationError as exc:
                raise UnprocessableData(
                    f"{sweep.field}={value} ruxsat etilgan oraliqdan tashqarida.", code="out_of_range"
                ) from exc


def get_evaluation(conn: Connection, evaluation_id: UUID) -> DetectorEvaluationOut:
    row = (
        conn.execute(select(sim.detector_evaluations).where(sim.detector_evaluations.c.id == evaluation_id))
        .mappings()
        .first()
    )
    if row is None:
        raise NotFound("Baholash topilmadi.")
    return _out(row)


def list_evaluations(conn: Connection, limit: int, offset: int) -> tuple[list[DetectorEvaluationOut], int]:
    t = sim.detector_evaluations
    total = int(conn.execute(select(func.count()).select_from(t)).scalar_one())
    rows = conn.execute(select(t).order_by(desc(t.c.created_at), t.c.detector).limit(limit).offset(offset))
    return [_out(r) for r in rows.mappings()], total


def _derived_scenario(conn: Connection, base_row: Any, sweep: SweepSpec, value: float, user_id: UUID) -> UUID:
    spec, mech = runs.split_spec(base_row["spec"])
    label = sweep.parameter if sweep.field == "parameter" else sweep.field
    if sweep.field == "parameter":
        resolved = runs.resolve_parameters(conn, spec)
        records = [
            {**r, "value": value, "method": "sensitivity_sweep"} if r["name"] == sweep.parameter else r
            for r in resolved.records
        ]
        set_id = uuid7()
        conn.execute(
            sim.parameter_sets.insert().values(
                id=set_id,
                name=f"Sezgirlik: {sweep.parameter}={value}",
                version=1,
                status="draft",
                parameters=records,
                created_by=user_id,
            )
        )
        spec = spec.model_copy(update={"parameter_set_id": str(set_id)})
    else:
        mech = (mech or EvaluationMechanisms()).model_copy(update={sweep.field: value})
    spec = spec.model_copy(update={"name": f"{spec.name} [{label}={value:g}]"[:160]})
    created = runs.create_scenario(conn, runs.ScenarioSpecIn(**spec.model_dump(), evaluation=mech), user_id)
    return UUID(created.id)


def execute_evaluation(
    engine: Engine,
    payload: dict[str, Any],
    job_id: UUID,
    *,
    progress: Callable[[dict[str, Any]], None] | None = None,
    check_cancelled: Callable[[], None] | None = None,
) -> dict[str, Any]:
    req = DetectorEvaluationRequest.model_validate(payload["request"])
    eval_ids = [UUID(i) for i in payload["evaluation_ids"]]
    t = sim.detector_evaluations
    with engine.begin() as conn:
        rows = conn.execute(select(t).where(t.c.id.in_(eval_ids))).mappings().all()
        user_id = rows[0]["created_by"]
        conn.execute(update(t).where(t.c.id.in_(eval_ids)).values(status="running"))
        base_row = runs.get_scenario_row(conn, _scenario_id(req.scenario_id))
        values: list[float | None] = list(req.sweep.values) if req.sweep else [None]
        scenarios = [
            (
                value,
                base_row["id"]
                if value is None or req.sweep is None
                else _derived_scenario(conn, base_row, req.sweep, value, user_id),
            )
            for value in values
        ]
    detectors = tuple(sorted(req.detectors))
    total = len(scenarios) * req.runs
    done = 0
    pairs: list[tuple[float | None, UUID]] = []  # (sweep value, scenario run id)
    for value, scenario_id in scenarios:
        with engine.begin() as conn:
            seed = runs.split_spec(runs.get_scenario_row(conn, scenario_id)["spec"])[0].seed
        for i in range(req.runs):
            if check_cancelled is not None:
                check_cancelled()
            with engine.begin() as conn:
                _, created = runs.create_runs(
                    conn,
                    RunRequest(scenario_id=str(scenario_id), with_baseline=True, run_detectors=True),
                    user_id,
                    seed_override=split_seed(seed, req.split, i),
                    extra_summary={
                        "evaluation_job_id": str(job_id),
                        "split": req.split,
                        "sweep_value": value,
                    },
                    job_id=job_id,
                )
            scenario_run = UUID(next(r.id for r in created if r.role == "scenario"))
            try:
                runs.execute_runs(
                    engine,
                    scenario_run,
                    check_cancelled=check_cancelled,
                    detectors=lambda con: run_detectors_on_artifact(con, detectors),
                )
            except BaseException as exc:
                if type(exc).__name__ == "JobCancelled":
                    runs.mark_finished(engine, scenario_run, "cancelled", {"reason": "cancelled"})
                else:
                    runs.mark_finished(engine, scenario_run, "failed", runs.failure_error(exc))
                raise
            pairs.append((value, scenario_run))
            done += 1
            if progress is not None:
                progress(
                    {"stage": "simulating", "done": done, "total": total, "fraction": round(done / total, 4)}
                )
    if progress is not None:
        progress({"stage": "scoring", "fraction": 1.0})
    with engine.begin() as conn:
        metrics = score_runs(conn, pairs, detectors)
        run_ids = sorted(
            str(i)
            for _, sid in pairs
            for i in (sid, runs.get_run_row(conn, sid)["paired_run_id"])
            if i is not None
        )
        for row in rows:
            conn.execute(
                update(t)
                .where(t.c.id == row["id"])
                .values(status="succeeded", run_ids=run_ids, metrics=metrics[row["detector"]])
            )
    return {"evaluation_ids": [str(i) for i in eval_ids], "runs": len(pairs)}


def score_runs(
    conn: Connection, pairs: list[tuple[float | None, UUID]], detectors: tuple[str, ...]
) -> dict[str, dict[str, Any]]:
    """Pooled metrics per detector, per sweep value and per role (scenario with its mechanisms, matched baseline)."""
    parts: dict[tuple[str, float | None, str], list[dict[str, Any]]] = {}
    part_runs: dict[tuple[str, float | None, str], list[str]] = {}
    for value, scenario_run in pairs:
        scenario = runs.get_run_row(conn, scenario_run)
        baseline = runs.get_run_row(conn, scenario["paired_run_id"]) if scenario["paired_run_id"] else None
        owner_of = _owners(conn, scenario)
        for role, row in (("scenario", scenario), ("baseline", baseline)):
            if row is None:
                continue
            events = read_truth(conn, row["id"])
            con = open_artifact(row["artifact_key"])
            try:
                cards = read_cards(con)
            finally:
                con.close()
            screened = int((row["metrics"] or {}).get("detections", {}).get("replicates_screened", 0))
            for detector in detectors:
                mine = cards[cards["detector"] == detector]
                for replicate in range(
                    screened
                ):  # a replicate without any card still counts (missed targets)
                    ranked = mine[mine["replicate"] == replicate].to_dict("records")
                    parts.setdefault((detector, value, role), []).append(
                        score_ranked(ranked, events, owner_of)
                    )
                    part_runs.setdefault((detector, value, role), []).append(str(scenario_run))
    out: dict[str, dict[str, Any]] = {}
    values = sorted({v for v, _ in pairs}, key=lambda v: (v is not None, v if v is not None else 0.0))
    for detector in detectors:
        by_value = []
        for value in values:
            by_value.append(
                {
                    "value": value,
                    "scenario": pool(
                        parts.get((detector, value, "scenario"), []),
                        part_runs.get((detector, value, "scenario"), []),
                    ),
                    "baseline": pool(
                        parts.get((detector, value, "baseline"), []),
                        part_runs.get((detector, value, "baseline"), []),
                    ),
                }
            )
        out[detector] = {"label_uz": LABEL_UZ, "data_class": "simulation_output", "by_value": by_value}
    return out


def _owners(conn: Connection, scenario_row: dict[str, Any]) -> dict[str, str]:
    """True agent -> owner map, rebuilt deterministically from the stored scenario, seed and parameter set."""
    spec_row = runs.get_scenario_row(conn, scenario_row["scenario_id"])
    spec, mech = runs.split_spec(spec_row["spec"])
    spec = spec.model_copy(update={"seed": int(scenario_row["seed"])})
    population = build_population(spec, runs.run_parameters(conn, spec, scenario_row), mech)
    return dict(zip(population.agent_ids, population.owner_ids, strict=True))
