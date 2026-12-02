"""Case reports: requested through the API (a job), generated at the current snapshot, stored once in the
content-addressed object store and listed in inv.reports with their hash, size, snapshot and data classes."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Engine, select

from xray.contracts.investigations import ReportOut
from xray.core.errors import NotFound
from xray.core.ids import uuid7
from xray.core.objectstore import LocalObjectStore
from xray.core.timeutil import utcnow
from xray.db.schema import iam
from xray.db.schema.inv import reports
from xray.modules.iam.permissions import permissions_for
from xray.modules.investigations import report, service
from xray.modules.investigations.service import Actor
from xray.modules.ops import jobs
from xray.settings import get_settings
from xray.warehouse.access import current_snapshot_id

JOB_KIND = "investigations.report"


def request(conn: Connection, actor: Actor, case_id: UUID) -> UUID:
    service._accessible(conn, case_id, actor, "export")
    job_id = jobs.enqueue(
        conn,
        JOB_KIND,
        {"case_id": str(case_id), "user_id": str(actor.user_id)},
        created_by=actor.user_id,
        max_attempts=2,
    )
    service.record_event(conn, case_id, actor, "report_requested", {"job_id": job_id})
    return job_id


def actor_for(conn: Connection, user_id: UUID) -> Actor:
    """The requester as they are now: a report is generated only while they may still export the case."""
    user = conn.execute(
        select(iam.users.c.username, iam.users.c.is_active).where(iam.users.c.id == user_id)
    ).first()
    if user is None or not user.is_active:
        raise NotFound("Hisobot so‘ragan foydalanuvchi faol emas.", code="unknown_user")
    roles = conn.execute(
        select(iam.user_roles.c.role_code).where(iam.user_roles.c.user_id == user_id)
    ).scalars()
    return Actor(user_id=user_id, username=user.username, permissions=permissions_for(set(roles)))


def generate(engine: Engine, case_id: UUID, user_id: UUID, job_id: UUID | None) -> dict[str, Any]:
    with engine.begin() as conn:
        actor = actor_for(conn, user_id)
        service._accessible(conn, case_id, actor, "export", lock=True)
        snapshot_id = current_snapshot_id()
        html, classes = report.render(conn, case_id, actor, snapshot_id, utcnow())
        stored = LocalObjectStore(get_settings().objects_dir).put_bytes(html.encode())
        report_id = uuid7()
        conn.execute(
            reports.insert().values(
                id=report_id,
                case_id=case_id,
                format="html",
                storage_key=stored.key,
                sha256=stored.sha256,
                bytes=stored.size,
                snapshot_id=snapshot_id,
                data_classes=classes,
                job_id=job_id,
                generated_by=user_id,
            )
        )
        service.record_event(
            conn,
            case_id,
            actor,
            "report_generated",
            {
                "report_id": report_id,
                "sha256": stored.sha256,
                "snapshot_id": snapshot_id,
                "data_classes": classes,
            },
        )
    return {
        "report_id": str(report_id),
        "sha256": stored.sha256,
        "bytes": stored.size,
        "data_classes": classes,
    }


def _out(row: Any, users: dict[UUID, Any]) -> ReportOut:
    return ReportOut(
        id=str(row.id),
        format=row.format,
        data_classes=list(row.data_classes or []),
        sha256=row.sha256,
        bytes=row.bytes,
        snapshot_id=row.snapshot_id,
        generated_by=users.get(row.generated_by) or service._unknown_user(row.generated_by),
        generated_at=row.generated_at,
    )


def list_reports(conn: Connection, actor: Actor, case_id: UUID) -> list[ReportOut]:
    service._accessible(conn, case_id, actor)
    rows = conn.execute(
        select(reports)
        .where(reports.c.case_id == case_id)
        .order_by(reports.c.generated_at.desc(), reports.c.id)
    ).all()
    users = service._users(conn, [r.generated_by for r in rows])
    return [_out(r, users) for r in rows]


def report_row(conn: Connection, actor: Actor, report_id: UUID) -> Any:
    row = conn.execute(select(reports).where(reports.c.id == report_id)).first()
    if row is None:
        raise NotFound("Hisobot topilmadi.", code="unknown_report")
    try:
        service._accessible(conn, row.case_id, actor, "export")
    except NotFound as exc:
        raise NotFound("Hisobot topilmadi.", code="unknown_report") from exc
    return row
