"""Job `hypotheses.evaluate`: one evaluation run on the snapshot pinned at enqueue, for the requester as they are now
(an inactive user or one who lost edit rights on the case gets no run)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import Connection, select

from xray.core.errors import NotFound
from xray.db.schema import iam
from xray.modules.hypotheses.service import JOB_KIND, run_job
from xray.modules.iam.permissions import permissions_for
from xray.modules.investigations.api import Actor
from xray.modules.ops.jobs import JobContext, handler


def _requester(conn: Connection, user_id: UUID) -> Actor:
    user = conn.execute(
        select(iam.users.c.username, iam.users.c.is_active).where(iam.users.c.id == user_id)
    ).first()
    if user is None or not user.is_active:
        raise NotFound("Baholashni so‘ragan foydalanuvchi faol emas.", code="unknown_user")
    roles = conn.execute(
        select(iam.user_roles.c.role_code).where(iam.user_roles.c.user_id == user_id)
    ).scalars()
    return Actor(user_id=user_id, username=user.username, permissions=permissions_for(set(roles)))


@handler(JOB_KIND)
def run_evaluation(job: JobContext) -> dict[str, Any]:
    with job.engine.begin() as conn:
        run = run_job(conn, _requester(conn, UUID(job.payload["user_id"])), job.payload, job.job_id)
    # No case id in the result: a job's result is readable through /ops/jobs (security review).
    return {"run_id": run.run_id, "status": run.status}
