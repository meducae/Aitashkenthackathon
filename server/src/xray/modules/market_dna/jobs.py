"""Job handler: estimate Market DNA profiles on the snapshot pinned at enqueue time and store them."""

from __future__ import annotations

from typing import Any

from xray.contracts.dna import DnaEstimateRequest
from xray.modules.market_dna.service import estimate_profiles, store_profiles
from xray.modules.ops.jobs import JobContext, handler
from xray.warehouse.access import context_for

KIND = "market_dna.estimate"


@handler(KIND)
def estimate_job(job: JobContext) -> dict[str, Any]:
    req = DnaEstimateRequest(**job.payload["request"])
    snapshot_id = str(job.payload["snapshot_id"])
    ctx = context_for(None, snapshot_id=snapshot_id)

    def progress(done: int, total: int) -> None:
        job.check_cancelled()
        job.progress(done=done, total=total)

    try:
        drafts, summary = estimate_profiles(ctx, req, progress)
    finally:
        ctx.close()
    with job.engine.begin() as conn:
        ids = store_profiles(conn, drafts, snapshot_id, job.job_id, job.created_by)
    return {**summary, "profile_ids": [str(i) for i in ids[:200]]}
