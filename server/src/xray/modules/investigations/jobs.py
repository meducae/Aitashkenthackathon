"""Job `investigations.report`: the HTML report of one case at the current snapshot."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from xray.modules.investigations.reports import JOB_KIND, generate
from xray.modules.ops.jobs import JobContext, handler


@handler(JOB_KIND)
def run_report(job: JobContext) -> dict[str, Any]:
    return generate(job.engine, UUID(job.payload["case_id"]), UUID(job.payload["user_id"]), job.job_id)
