"""Job handler of the signals sub-package: screening.run computes every cartel screen over a dataset of the snapshot
and writes one ranked list of ana.signals rows (store.py)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from xray.modules.ops.jobs import JobCancelled, JobContext, handler
from xray.modules.screening.signals import screening_run, store
from xray.warehouse.access import context_for


@handler(store.JOB_KIND)
def run_screening(ctx: JobContext) -> dict[str, Any]:
    run_id = UUID(str(ctx.payload["run_id"]))
    with ctx.engine.begin() as conn:
        row = store.run_row(conn, run_id)
        store.mark(conn, run_id, "running")
    analytics = context_for(None, row["snapshot_id"])
    screens = list(row["params"].get("screens") or screening_run.SCREENS)
    done: list[str] = []

    def progress(name: str) -> None:
        ctx.check_cancelled()
        done.append(name)
        ctx.progress(stage=name, fraction=round(len(done) / (len(screening_run.SCREENS) + 1), 3))

    try:
        info, signals, stats = screening_run.compute(analytics, row["dataset_id"], screens, progress)
        ctx.check_cancelled()
        with ctx.engine.begin() as conn:
            store.save_signals(conn, run_id, info.dataset_id, info.provenance.value, signals)
            store.mark(conn, run_id, "succeeded", stats=stats)
    except BaseException as exc:
        status = "cancelled" if isinstance(exc, JobCancelled) else "failed"
        with ctx.engine.begin() as conn:
            store.mark(
                conn,
                run_id,
                status,
                error={
                    "type": type(exc).__name__,
                    "message": str(exc)[:500],
                    "code": getattr(exc, "code", None),
                },
            )
        raise
    finally:
        analytics.close()
    return {"run_id": str(run_id), **stats}
