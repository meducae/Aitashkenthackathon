from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import Connection, func, or_, select

from xray import __version__
from xray.core.db import DB, ping
from xray.core.errors import NotFound
from xray.core.schemas import ApiModel, Page
from xray.db.schema import ana
from xray.db.schema.ops import jobs as jobs_table
from xray.modules.iam.deps import require, require_any
from xray.modules.iam.service import Principal
from xray.modules.ops import jobs

router = APIRouter(tags=["ops"])
health_router = APIRouter(tags=["health"])


class JobOut(ApiModel):
    id: str
    kind: str
    status: str
    attempts: int
    max_attempts: int
    progress: dict[str, Any]
    result: dict[str, Any] | None
    error: dict[str, Any] | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    cancel_requested: bool


OPERATOR_PERMISSIONS = ("sources.manage", "snapshots.build", "screening.run")


def can_see_job(conn: Connection, principal: Principal, row: dict[str, Any]) -> bool:
    """A job is readable by its creator and by holders of admin.system; a job no user created (system and command-line
    jobs) also by operators. An investigations job additionally needs read access to its case, for everyone (admins do
    not read cases). Everyone else gets the same 404 as for an unknown job."""
    if principal.can("admin.system"):
        allowed = True
    elif row.get("created_by") is not None:
        allowed = str(row["created_by"]) == str(principal.user_id)
    else:
        allowed = any(principal.can(p) for p in OPERATOR_PERMISSIONS)
    if not allowed:
        return False
    if str(row.get("kind", "")).startswith("investigations."):
        from xray.modules.investigations.api import actor_for, job_visible

        return job_visible(conn, actor_for(principal), row)
    return True


def job_out(row: dict[str, Any]) -> JobOut:
    return JobOut(
        id=str(row["id"]),
        kind=row["kind"],
        status=row["status"],
        attempts=row["attempts"],
        max_attempts=row["max_attempts"],
        progress=row["progress"] or {},
        result=row["result"],
        error=row["error"],
        created_at=row["created_at"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        cancel_requested=row["cancel_requested"],
    )


@health_router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@health_router.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    """Prometheus metrics for the internal network (the bundled web proxy does not forward /metrics)."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@health_router.get("/readyz")
def readyz() -> dict[str, Any]:
    from fastapi.responses import JSONResponse

    checks: dict[str, Any] = {}
    try:
        checks["database"] = ping()
    except Exception:
        checks["database"] = False
    try:
        from xray.warehouse.access import current_snapshot_id

        checks["snapshot"] = current_snapshot_id()
    except Exception:
        checks["snapshot"] = None
    ok = bool(checks["database"])
    body = {"status": "ready" if ok else "not_ready", "checks": checks, "version": __version__}
    return body if ok else JSONResponse(body, status_code=503)  # type: ignore[return-value]


@router.get("/ops/jobs", response_model=Page[JobOut])
def list_jobs(
    kind: str | None = Query(default=None, max_length=64),
    status: str | None = Query(default=None, pattern="^(queued|running|succeeded|failed|cancelled)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(require_any("admin.system", *OPERATOR_PERMISSIONS)),
    conn: Connection = DB,
) -> Page[JobOut]:
    conds = []
    if not principal.can("admin.system"):
        conds.append(or_(jobs_table.c.created_by == principal.user_id, jobs_table.c.created_by.is_(None)))
    if kind:
        conds.append(jobs_table.c.kind == kind)
    if status:
        conds.append(jobs_table.c.status == status)
    total = conn.execute(select(func.count()).select_from(jobs_table).where(*conds)).scalar_one()
    rows = [
        dict(r)
        for r in conn.execute(
            select(jobs_table)
            .where(*conds)
            .order_by(jobs_table.c.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).mappings()
    ]
    visible = [r for r in rows if can_see_job(conn, principal, r)]
    # Investigations jobs the caller may not see are left out of the page; the total is then unknown.
    return Page(
        items=[job_out(r) for r in visible],
        total=total if len(visible) == len(rows) else None,
        limit=limit,
        offset=offset,
    )


@router.get("/ops/jobs/{job_id}", response_model=JobOut)
def get_job(
    job_id: UUID,
    principal: Principal = Depends(require_any("admin.system", *OPERATOR_PERMISSIONS, "market.read")),
    conn: Connection = DB,
) -> JobOut:
    row = jobs.get(conn, job_id)
    if not can_see_job(conn, principal, row):
        raise NotFound("Vazifa topilmadi.")
    return job_out(row)


@router.post("/ops/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_job(
    job_id: UUID,
    principal: Principal = Depends(require_any("admin.system", *OPERATOR_PERMISSIONS)),
    conn: Connection = DB,
) -> JobOut:
    if not can_see_job(conn, principal, jobs.get(conn, job_id)):
        raise NotFound("Vazifa topilmadi.")
    return job_out(jobs.request_cancel(conn, job_id))


class SystemStatus(ApiModel):
    version: str
    database: bool
    current_snapshot: str | None
    snapshots_ready: int
    jobs_by_status: dict[str, int]
    job_kinds: list[str]


@router.get("/admin/system", response_model=SystemStatus)
def system_status(_: Principal = Depends(require("admin.system")), conn: Connection = DB) -> SystemStatus:
    counts: dict[str, int] = dict(
        conn.execute(select(jobs_table.c.status, func.count()).group_by(jobs_table.c.status)).all()
    )
    current = conn.execute(select(ana.snapshots.c.id).where(ana.snapshots.c.is_current)).scalar_one_or_none()
    ready = conn.execute(
        select(func.count()).select_from(ana.snapshots).where(ana.snapshots.c.status == "ready")
    ).scalar_one()
    return SystemStatus(
        version=__version__,
        database=True,
        current_snapshot=current,
        snapshots_ready=ready,
        jobs_by_status={k: int(v) for k, v in counts.items()},
        job_kinds=jobs.registered_kinds(),
    )
