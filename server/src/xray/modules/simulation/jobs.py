"""Job handlers of the simulation module (registered with the worker through app_modules.load_job_handlers)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from xray.modules.ops.jobs import JobCancelled, JobContext, handler
from xray.modules.simulation.runs import JOB_KIND, execute_runs, mark_finished


@handler(JOB_KIND)
def run_simulation(ctx: JobContext) -> dict[str, Any]:
    run_id = UUID(str(ctx.payload["scenario_run_id"]))
    from xray.modules.simulation.evaluation.pipeline import run_detectors_on_artifact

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
