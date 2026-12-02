"""One surveillance run over the current snapshot (used by the job and the CLI)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID

from sqlalchemy import Engine

from xray.modules.surveillance import data, store
from xray.modules.surveillance.rules import (
    apply_requirements,
    load_active_rules,
    load_base_rates,
    seed_default_rules,
)
from xray.modules.surveillance.service import compute_dataset
from xray.warehouse.access import context_for


def run_dataset(
    engine: Engine,
    dataset_id: str,
    *,
    job_id: UUID | None = None,
    triggered_by: UUID | None = None,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    ctx = context_for(None)
    run_id: UUID | None = None
    try:
        con = ctx.duck()
        meta = data.require_dataset(con, dataset_id)
        with engine.begin() as conn:
            seed_default_rules(conn)
            rules = apply_requirements(conn, load_active_rules(conn))
            rates = load_base_rates(conn)
            run_id = store.create_run(
                conn,
                snapshot_id=ctx.snapshot_id,
                dataset_id=dataset_id,
                rules=rules,
                job_id=job_id,
                triggered_by=triggered_by,
            )
        comp = compute_dataset(con, meta, rules, rates, progress=progress)
        with engine.begin() as conn:
            counts = store.save_computation(conn, run_id, comp)
            store.finish_run(conn, run_id, "succeeded", stats=counts)
        return {"run_id": str(run_id), "snapshot_id": ctx.snapshot_id, "counts": counts}
    except Exception as exc:
        if run_id is not None:
            with engine.begin() as conn:
                store.finish_run(
                    conn, run_id, "failed", error={"type": type(exc).__name__, "message": str(exc)[:500]}
                )
        raise
    finally:
        ctx.close()
