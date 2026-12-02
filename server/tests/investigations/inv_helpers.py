"""Helpers for the investigation tests: run queued report jobs and read a job's outcome."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select

from xray.db.schema.ops import jobs as jobs_table
from xray.modules.ops.jobs import claim, run_one


def drain(engine, kind: str = "investigations.report") -> list[str]:  # type: ignore[no-untyped-def]
    import xray.modules.investigations.jobs  # noqa: F401  (registers the handler)

    outcomes = []
    while (row := claim(engine, [kind])) is not None:
        outcomes.append(run_one(engine, row))
    return outcomes


def job_result(engine, job_id: str) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    with engine.connect() as conn:
        row = conn.execute(
            select(jobs_table.c.status, jobs_table.c.result, jobs_table.c.error).where(
                jobs_table.c.id == UUID(job_id)
            )
        ).one()
    return {"status": row.status, "result": row.result, "error": row.error}
