"""Surveillance runs over the current snapshot, used by the `surveillance.run` job, the router and the CLI.

One call pins one snapshot and one rule set and stores one run per dataset (ana.screening_runs) with the rule versions
and params it used, its episodes and its signals. Without dataset ids it covers every daily dataset of the snapshot."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Engine, select

from xray.core.errors import UnprocessableData
from xray.modules.ops import jobs
from xray.modules.surveillance import data, store
from xray.modules.surveillance.engine import RateTable
from xray.modules.surveillance.rules import (
    RuleSet,
    apply_requirements,
    load_active_rules,
    load_base_rates,
    seed_default_rules,
)
from xray.modules.surveillance.service import compute_dataset
from xray.modules.surveillance.store import ALL_DAILY, JOB_KIND
from xray.warehouse.access import context_for

log = logging.getLogger(__name__)

Progress = Callable[..., None]


class SurveillanceRunFailed(RuntimeError):
    """At least one dataset's run failed. The other runs are stored; the message names every failure."""


def job_payload(dataset_id: str | None) -> dict[str, Any]:
    return {"scope": ALL_DAILY} if dataset_id is None else {"dataset_id": dataset_id}


def payload_datasets(payload: dict[str, Any]) -> list[str] | None:
    """The dataset ids of a job payload; None is every daily dataset of the current snapshot."""
    if payload.get("scope") == ALL_DAILY:
        return None
    dataset_id = payload.get("dataset_id")
    if not dataset_id:
        raise ValueError("surveillance.run payload needs dataset_id or scope=all_daily")
    return [str(dataset_id)]


def check_dataset(con: Any, dataset_id: str) -> data.DatasetMeta:
    """422 unless the dataset exists in the snapshot and has eligible daily price rows."""
    meta = data.require_dataset(con, dataset_id)
    if not data.daily_price_types(con, dataset_id):
        raise UnprocessableData(
            "Bu ma’lumotlar to‘plamida kunlik narx qatorlari yo‘q.", code="no_daily_series"
        )
    return meta


def enqueue_run(
    conn: Connection, dataset_id: str | None, *, created_by: UUID | None
) -> tuple[UUID, str, bool]:
    """The queued or running job that already covers this request, or a new one: (job_id, status, created).

    Deduplicated by the ops idempotency key (one per scope, unique in ops.jobs): a finished job releases it here, and
    two concurrent requests cannot both insert, so the loser returns the winner's job. max_attempts=1: the computation
    is deterministic, and a retry would store the datasets that succeeded again."""
    from sqlalchemy import update
    from sqlalchemy.exc import IntegrityError

    from xray.db.schema.ops import jobs as jobs_table

    active = store.active_run_job(conn, dataset_id)
    if active is not None:
        return active.id, str(active.status), False
    key = f"{JOB_KIND}|{dataset_id or ALL_DAILY}"
    conn.execute(
        update(jobs_table)
        .where(
            jobs_table.c.idempotency_key == key, jobs_table.c.status.in_(("succeeded", "failed", "cancelled"))
        )
        .values(idempotency_key=None)
    )
    try:
        with conn.begin_nested():
            job_id = jobs.enqueue(
                conn,
                JOB_KIND,
                job_payload(dataset_id),
                created_by=created_by,
                idempotency_key=key,
                max_attempts=1,
            )
    except IntegrityError:  # a concurrent request inserted the same key first
        row = conn.execute(
            select(jobs_table.c.id, jobs_table.c.status).where(jobs_table.c.idempotency_key == key)
        ).one()
        return row.id, str(row.status), False
    status = conn.execute(select(jobs_table.c.status).where(jobs_table.c.id == job_id)).scalar_one()
    return job_id, str(status), status == "queued"


def run_datasets(
    engine: Engine,
    dataset_ids: Sequence[str] | None = None,
    *,
    job_id: UUID | None = None,
    triggered_by: UUID | None = None,
    progress: Progress | None = None,
    check_cancelled: Callable[[], None] | None = None,
) -> dict[str, Any]:
    """Run surveillance for the given datasets, or for every daily dataset of the current snapshot when None.

    Named datasets are checked first (422 before anything is stored). In the all-daily scope a dataset without
    eligible daily rows is skipped and listed. A failing dataset is recorded as a failed run and the others continue;
    SurveillanceRunFailed is raised at the end if any failed."""
    ctx = context_for(None)
    try:
        con = ctx.duck()
        skipped: list[str] = []
        if dataset_ids is None:
            metas = []
            for d in data.daily_datasets(con):
                if data.daily_price_types(con, d):
                    metas.append(data.require_dataset(con, d))
                else:
                    skipped.append(d)
        else:
            metas = [check_dataset(con, d) for d in dataset_ids]
        with engine.begin() as conn:
            if job_id is not None:
                store.fail_leftover_runs(conn, job_id)
            seed_default_rules(conn)
            rules = apply_requirements(conn, load_active_rules(conn))
            rates = load_base_rates(conn)
        runs = []
        for n, meta in enumerate(metas, 1):
            if check_cancelled:
                check_cancelled()
            if progress:
                progress(stage="dataset", dataset_id=meta.dataset_id, dataset=n, datasets=len(metas))
            runs.append(
                _run_one(
                    engine,
                    ctx.snapshot_id,
                    con,
                    meta,
                    rules,
                    rates,
                    job_id=job_id,
                    triggered_by=triggered_by,
                    progress=progress,
                )
            )
        result: dict[str, Any] = {
            "snapshot_id": ctx.snapshot_id,
            "scope": ALL_DAILY if dataset_ids is None else "datasets",
            "rule_versions": rules.versions(),
            "runs": runs,
            "skipped_datasets": skipped,
        }
        failed = [r for r in runs if r["status"] == "failed"]
        if failed:
            raise SurveillanceRunFailed(
                "; ".join(f"{r['dataset_id']}: {r['error']['type']}: {r['error']['message']}" for r in failed)
            )
        return result
    finally:
        ctx.close()


def _run_one(
    engine: Engine,
    snapshot_id: str,
    con: Any,
    meta: data.DatasetMeta,
    rules: RuleSet,
    rates: RateTable,
    *,
    job_id: UUID | None,
    triggered_by: UUID | None,
    progress: Progress | None,
) -> dict[str, Any]:
    started = time.perf_counter()
    dataset_id = meta.dataset_id
    with engine.begin() as conn:
        run_id = store.create_run(
            conn,
            snapshot_id=snapshot_id,
            dataset_id=dataset_id,
            rules=rules,
            job_id=job_id,
            triggered_by=triggered_by,
        )

    def series_progress(done: str) -> None:
        if progress:
            progress(stage="series", dataset_id=dataset_id, done=done)

    try:
        comp = compute_dataset(con, meta, rules, rates, progress=series_progress)
        with engine.begin() as conn:
            counts = store.save_computation(conn, run_id, comp)
            store.finish_run(conn, run_id, "succeeded", stats=counts)
    except Exception as exc:
        log.exception("surveillance run failed: %s", dataset_id)
        error = {"type": type(exc).__name__, "message": str(exc)[:500]}
        with engine.begin() as conn:
            store.finish_run(conn, run_id, "failed", error=error)
        return {"dataset_id": dataset_id, "run_id": str(run_id), "status": "failed", "error": error}
    return {
        "dataset_id": dataset_id,
        "run_id": str(run_id),
        "status": "succeeded",
        "counts": counts,
        "seconds": round(time.perf_counter() - started, 3),
    }
