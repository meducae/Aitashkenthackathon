"""Job `surveillance.run`: episodes and every signal of one dataset from the current snapshot, stored with the rule
versions used (ana.screening_runs, ana.price_episodes, ana.signals)."""

from __future__ import annotations

from typing import Any

from xray.modules.ops.jobs import JobContext, handler
from xray.modules.surveillance.runner import run_dataset

KIND = "surveillance.run"


@handler(KIND)
def run_surveillance(job: JobContext) -> dict[str, Any]:
    dataset_id = str(job.payload["dataset_id"])
    return run_dataset(
        job.engine,
        dataset_id,
        job_id=job.job_id,
        triggered_by=job.created_by,
        progress=lambda done: job.progress(stage="series", done=done),
    )
