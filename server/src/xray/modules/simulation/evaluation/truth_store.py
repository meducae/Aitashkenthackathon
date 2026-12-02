"""The hidden scenario truth table (sim.truth_events). This module is the only code that names the table.

Writes happen once, in the same transaction that marks a run succeeded (append-only; a database trigger forbids
updates and deletes). Reads are allowed only to the evaluation service (`evaluation/service.py`):
tests/simulation/test_truth_boundary.py fails if any other module imports `read_truth` or names the table, and if a
detector module imports this module at all."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, insert, select

from xray.core.ids import uuid7
from xray.db.schema import sim


def record_truth(conn: Connection, run_id: UUID, events: Sequence[dict[str, Any]]) -> int:
    rows = [
        {
            "id": uuid7(),
            "run_id": run_id,
            "mechanism": e["mechanism"],
            "agents": e["agents"],
            "owners": e["owners"],
            "product_key": e["product_key"],
            "geo_scope": e["geo_scope"],
            "start_day": e["start_day"],
            "end_day": e["end_day"],
            "expected_classification": e["expected_classification"],
        }
        for e in events
    ]
    for i in range(0, len(rows), 1000):
        conn.execute(insert(sim.truth_events), rows[i : i + 1000])
    return len(rows)


def read_truth(conn: Connection, run_id: UUID) -> list[dict[str, Any]]:
    """Truth events of one run, in a stable order. Evaluation service only."""
    t = sim.truth_events
    rows = conn.execute(
        select(t).where(t.c.run_id == run_id).order_by(t.c.start_day, t.c.mechanism, t.c.product_key, t.c.id)
    ).mappings()
    return [{**dict(r), "id": str(r["id"]), "run_id": str(r["run_id"])} for r in rows]


def count_truth(conn: Connection, run_id: UUID) -> int:
    from sqlalchemy import func

    t = sim.truth_events
    return int(conn.execute(select(func.count()).select_from(t).where(t.c.run_id == run_id)).scalar_one())
