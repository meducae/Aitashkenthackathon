"""PostgreSQL job queue.

  enqueue()      idempotent on idempotency_key: the same key returns the existing job instead of a duplicate
  claim()        SELECT ... FOR UPDATE SKIP LOCKED, so several workers never take the same job
  heartbeat()    a running job proves it is alive; recover_stale() requeues jobs whose worker died
  complete()/fail() record the outcome; failures retry with exponential backoff up to max_attempts
  cancel         a queued job is cancelled at once; a running job sees cancel_requested at its next checkpoint

Handlers are registered by kind with @handler("kind"). A handler receives a JobContext with the payload, a progress
reporter and a cancellation check; it returns a JSON-serialisable result."""

from __future__ import annotations

import logging
import os
import socket
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Engine, select, text, update

from xray.core.errors import ApiError, Conflict, NotFound
from xray.core.ids import uuid7
from xray.core.logging import job_id_var, log_event, request_id_var
from xray.core.timeutil import utcnow
from xray.db.schema.ops import jobs

log = logging.getLogger("xray.jobs")


def public_error_message(exc: BaseException) -> str:
    """What the jobs API may show about a failure. An ApiError's detail is written for users; any other exception's
    text can carry server paths or data, so only a fixed note is stored (log.exception keeps the full error)."""
    if isinstance(exc, ApiError):
        return str(exc.detail)[:500]
    return "Ichki xato: tafsilotlar server jurnalida (vazifa identifikatori bo‘yicha)."


WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"
STALE_AFTER = timedelta(minutes=5)


class JobCancelled(Exception):
    pass


@dataclass
class JobContext:
    job_id: UUID
    kind: str
    payload: dict[str, Any]
    created_by: UUID | None
    engine: Engine

    def progress(self, **fields: Any) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                update(jobs).where(jobs.c.id == self.job_id).values(progress=fields, heartbeat_at=utcnow())
            )

    def check_cancelled(self) -> None:
        with self.engine.connect() as conn:
            flag = conn.execute(select(jobs.c.cancel_requested).where(jobs.c.id == self.job_id)).scalar_one()
        if flag:
            raise JobCancelled()


Handler = Callable[[JobContext], dict[str, Any] | None]
_HANDLERS: dict[str, Handler] = {}


def handler(kind: str) -> Callable[[Handler], Handler]:
    def register(fn: Handler) -> Handler:
        if kind in _HANDLERS and _HANDLERS[kind] is not fn:
            raise RuntimeError(f"duplicate job handler {kind}")
        _HANDLERS[kind] = fn
        return fn

    return register


def registered_kinds() -> list[str]:
    return sorted(_HANDLERS)


def enqueue(
    conn: Connection,
    kind: str,
    payload: dict[str, Any] | None = None,
    *,
    created_by: UUID | None = None,
    idempotency_key: str | None = None,
    priority: int = 100,
    max_attempts: int = 3,
) -> UUID:
    if idempotency_key:
        existing = conn.execute(
            select(jobs.c.id, jobs.c.status).where(jobs.c.idempotency_key == idempotency_key)
        ).first()
        if existing is not None:
            return existing.id
    job_id = uuid7()
    conn.execute(
        jobs.insert().values(
            id=job_id,
            kind=kind,
            payload=payload or {},
            idempotency_key=idempotency_key,
            priority=priority,
            max_attempts=max_attempts,
            created_by=created_by,
            request_id=request_id_var.get(),
        )
    )
    conn.execute(text("SELECT pg_notify('xray_jobs', :kind)"), {"kind": kind})
    return job_id


def get(conn: Connection, job_id: UUID) -> dict[str, Any]:
    row = conn.execute(select(jobs).where(jobs.c.id == job_id)).mappings().first()
    if row is None:
        raise NotFound("Vazifa topilmadi.")
    return dict(row)


def request_cancel(conn: Connection, job_id: UUID) -> dict[str, Any]:
    row = get(conn, job_id)
    if row["status"] in ("succeeded", "failed", "cancelled"):
        raise Conflict("Vazifa allaqachon yakunlangan.", code="job_finished")
    if row["status"] == "queued":
        conn.execute(
            update(jobs)
            .where(jobs.c.id == job_id)
            .values(
                status="cancelled", cancel_requested=True, finished_at=utcnow(), error={"reason": "cancelled"}
            )
        )
    else:
        conn.execute(update(jobs).where(jobs.c.id == job_id).values(cancel_requested=True))
    return get(conn, job_id)


def claim(engine: Engine, kinds: list[str] | None = None) -> dict[str, Any] | None:
    kinds = kinds or registered_kinds()
    if not kinds:
        return None
    with engine.begin() as conn:
        row = (
            conn.execute(
                select(jobs)
                .where(jobs.c.status == "queued", jobs.c.run_after <= utcnow(), jobs.c.kind.in_(kinds))
                .order_by(jobs.c.priority, jobs.c.created_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            .mappings()
            .first()
        )
        if row is None:
            return None
        now = utcnow()
        conn.execute(
            update(jobs)
            .where(jobs.c.id == row["id"])
            .values(
                status="running",
                locked_by=WORKER_ID,
                locked_at=now,
                heartbeat_at=now,
                started_at=now,
                attempts=row["attempts"] + 1,
            )
        )
        claimed = dict(row)
        claimed["attempts"] = row["attempts"] + 1
        return claimed


def recover_stale(engine: Engine) -> int:
    """Requeue running jobs whose worker stopped heartbeating (crash, kill, lost connection)."""
    with engine.begin() as conn:
        result = conn.execute(
            update(jobs)
            .where(jobs.c.status == "running", jobs.c.heartbeat_at < utcnow() - STALE_AFTER)
            .values(
                status="queued",
                locked_by=None,
                locked_at=None,
                error={"reason": "worker_lost", "recovered_at": utcnow().isoformat()},
            )
        )
        return result.rowcount or 0


def run_one(engine: Engine, row: dict[str, Any]) -> str:
    job_id = row["id"]
    token = job_id_var.set(str(job_id))
    try:
        fn = _HANDLERS.get(row["kind"])
        ctx = JobContext(
            job_id=job_id,
            kind=row["kind"],
            payload=row["payload"],
            created_by=row["created_by"],
            engine=engine,
        )
        if fn is None:
            _finish(engine, job_id, "failed", error={"reason": "no_handler", "kind": row["kind"]})
            return "failed"
        log_event(log, logging.INFO, "job.started", kind=row["kind"], attempt=row["attempts"])
        try:
            result = fn(ctx) or {}
        except JobCancelled:
            _finish(engine, job_id, "cancelled", error={"reason": "cancelled"})
            log_event(log, logging.INFO, "job.cancelled", kind=row["kind"])
            return "cancelled"
        except Exception as exc:
            log.exception("job failed")
            if row["attempts"] < row["max_attempts"]:
                backoff = timedelta(seconds=min(600, 15 * 2 ** (row["attempts"] - 1)))
                with engine.begin() as conn:
                    conn.execute(
                        update(jobs)
                        .where(jobs.c.id == job_id)
                        .values(
                            status="queued",
                            locked_by=None,
                            run_after=utcnow() + backoff,
                            error={
                                "reason": "exception",
                                "type": type(exc).__name__,
                                "message": public_error_message(exc),
                                "attempt": row["attempts"],
                            },
                        )
                    )
                return "retry"
            _finish(
                engine,
                job_id,
                "failed",
                error={
                    "reason": "exception",
                    "type": type(exc).__name__,
                    "message": public_error_message(exc),
                },
            )
            return "failed"
        _finish(engine, job_id, "succeeded", result=result)
        log_event(log, logging.INFO, "job.succeeded", kind=row["kind"])
        return "succeeded"
    finally:
        job_id_var.reset(token)


def _finish(
    engine: Engine,
    job_id: UUID,
    status: str,
    *,
    result: dict[str, Any] | None = None,
    error: dict[str, Any] | None = None,
) -> None:
    with engine.begin() as conn:
        conn.execute(
            update(jobs)
            .where(jobs.c.id == job_id)
            .values(status=status, result=result, error=error, finished_at=utcnow(), heartbeat_at=utcnow())
        )
