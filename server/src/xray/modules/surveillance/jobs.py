"""Job `surveillance.run`: episodes and every signal of one dataset, or of every daily dataset of the current snapshot
(payload {"scope": "all_daily"}), stored with the rule versions used (ana.screening_runs, ana.price_episodes,
ana.signals)."""

from __future__ import annotations

from typing import Any

from xray.modules.ops.jobs import JobContext, handler
from xray.modules.surveillance.runner import payload_datasets, run_datasets
from xray.modules.surveillance.store import JOB_KIND

KIND = JOB_KIND


@handler(KIND)
def run_surveillance(job: JobContext) -> dict[str, Any]:
    return run_datasets(
        job.engine,
        payload_datasets(job.payload),
        job_id=job.job_id,
        triggered_by=job.created_by,
        progress=job.progress,
        check_cancelled=job.check_cancelled,
    )
