"""Job handlers of the simulation module (registered with the worker through app_modules.load_job_handlers)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import update

from xray.db.schema import sim
from xray.modules.ops.jobs import JobCancelled, JobContext, handler
from xray.modules.simulation.calibration import service as calibration
from xray.modules.simulation.evaluation import service as evaluation
from xray.modules.simulation.evaluation.detect import run_detectors_on_artifact
from xray.modules.simulation.runs import JOB_KIND, execute_runs, mark_finished


@handler(JOB_KIND)
def run_simulation(ctx: JobContext) -> dict[str, Any]:
    run_id = UUID(str(ctx.payload["scenario_run_id"]))
    try:
        return execute_runs(
            ctx.engine,
            run_id,
            progress=lambda fields: ctx.progress(**fields),
            check_cancelled=ctx.check_cancelled,
            detectors=run_detectors_on_artifact,
        )
    except JobCancelled:
        mark_finished(ctx.engine, run_id, "cancelled", {"reason": "cancelled"})
        raise
    except Exception as exc:
        mark_finished(
            ctx.engine,
            run_id,
            "failed",
            {"reason": "exception", "type": type(exc).__name__, "message": str(exc)[:500]},
        )
        raise


@handler(evaluation.JOB_KIND)
def run_detector_evaluation(ctx: JobContext) -> dict[str, Any]:
    ids = [UUID(i) for i in ctx.payload["evaluation_ids"]]
    try:
        return evaluation.execute_evaluation(
            ctx.engine,
            ctx.payload,
            ctx.job_id,
            progress=lambda fields: ctx.progress(**fields),
            check_cancelled=ctx.check_cancelled,
        )
    except BaseException as exc:
        status = "cancelled" if isinstance(exc, JobCancelled) else "failed"
        with ctx.engine.begin() as conn:
            conn.execute(
                update(sim.detector_evaluations)
                .where(sim.detector_evaluations.c.id.in_(ids))
                .values(status=status, metrics={"error": type(exc).__name__, "message": str(exc)[:500]})
            )
        raise


@handler(calibration.JOB_KIND)
def run_calibration(ctx: JobContext) -> dict[str, Any]:
    run_id = UUID(str(ctx.payload["calibration_run_id"]))
    try:
        return calibration.execute_calibration(
            ctx.engine,
            run_id,
            progress=lambda fields: ctx.progress(**fields),
            check_cancelled=ctx.check_cancelled,
        )
    except BaseException as exc:
        if getattr(exc, "code", None) == "calibration_not_queued":
            raise  # a repeated job for a run already executed: the stored run stays as it is
        status = "cancelled" if isinstance(exc, JobCancelled) else "failed"
        with ctx.engine.begin() as conn:
            conn.execute(
                update(sim.calibration_runs)
                .where(sim.calibration_runs.c.id == run_id)
                .values(status=status, results={"error": type(exc).__name__, "message": str(exc)[:500]})
            )
        raise
