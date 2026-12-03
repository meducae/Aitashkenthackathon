"""Investigation test fixtures: the synthetic fixture snapshot registered as current, with one stored surveillance run
(real signals of the fixture's daily dataset), and a helper that stores a signal of a chosen class (test data)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import date
from typing import Any

import pytest
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from xray.core.ids import uuid7
from xray.db.schema import ana, inv
from xray.modules.investigations.service import CLOSED_STATUSES
from xray.modules.surveillance import service as surveillance_service
from xray.modules.surveillance.runner import run_datasets
from xray.warehouse.access import invalidate_cache
from xray.warehouse.testing import TRUTH, build_fixture_snapshot

SNAPSHOT_ID = "snp_investigations"
DS = TRUTH.daily_dataset
BASE = "/api/v1"


@pytest.fixture(scope="module")
def inv_snapshot(engine, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:  # type: ignore[no-untyped-def]
    path = tmp_path_factory.mktemp("investigations") / "fixture.duckdb"
    build_fixture_snapshot(path)
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        stmt = insert(ana.snapshots).values(
            id=SNAPSHOT_ID,
            status="ready",
            code_version="test",
            inputs={"fixture": True},
            path=str(path),
            is_current=True,
        )
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=[ana.snapshots.c.id],
                set_={"status": "ready", "path": str(path), "is_current": True},
            )
        )
    invalidate_cache()
    surveillance_service.clear_cache()
    result = run_datasets(engine, [DS])
    assert result["runs"][0]["status"] == "succeeded"
    yield SNAPSHOT_ID
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.id == SNAPSHOT_ID).values(is_current=False))
    invalidate_cache()


@pytest.fixture()
def fixture_signals(engine, inv_snapshot: str) -> list[dict[str, Any]]:  # type: ignore[no-untyped-def]
    """The stored signals of the module's surveillance run, highest priority first, without those another test has
    already put in an open case (a signal is in at most one open case, and test modules share the run)."""
    with engine.connect() as conn:
        run_id = conn.execute(
            select(ana.screening_runs.c.id)
            .where(ana.screening_runs.c.snapshot_id == inv_snapshot, ana.screening_runs.c.dataset_id == DS)
            .order_by(ana.screening_runs.c.created_at.desc())
            .limit(1)
        ).scalar_one()
        taken = select(inv.case_signals.c.signal_key).join(
            inv.cases, inv.cases.c.id == inv.case_signals.c.case_id
        )
        taken = taken.where(inv.cases.c.status.notin_(CLOSED_STATUSES))
        rows = conn.execute(
            select(ana.signals)
            .where(ana.signals.c.run_id == run_id, ana.signals.c.signal_key.notin_(taken))
            .order_by(ana.signals.c.priority_rank)
        ).mappings()
        return [dict(r) for r in rows]


@pytest.fixture()
def make_signal(engine, inv_snapshot: str) -> Callable[..., str]:  # type: ignore[no-untyped-def]
    """Store one signal (test data) and return its id."""

    def make(
        provenance: str = "observed_public",
        kind: str = "sudden_price_increase",
        tier: str = "medium",
        start: date = date(2025, 1, 6),
        end: date = date(2025, 1, 10),
        observed: dict[str, Any] | None = None,
        reliability: dict[str, Any] | None = None,
        dataset_id: str = "test_dataset",
    ) -> str:
        with engine.begin() as conn:
            run_id = uuid7()
            conn.execute(
                ana.screening_runs.insert().values(
                    id=run_id,
                    snapshot_id=inv_snapshot,
                    method_id="test_engine",
                    method_version="1",
                    dataset_id=dataset_id,
                    params={},
                    status="succeeded",
                )
            )
            signal_id = uuid7()
            conn.execute(
                ana.signals.insert().values(
                    id=signal_id,
                    run_id=run_id,
                    signal_key=f"test|{signal_id}",
                    kind=kind,
                    dataset_id=dataset_id,
                    provenance=provenance,
                    product_key="sugar~test",
                    region_id=None,
                    period_start=start,
                    period_end=end,
                    title=f"Sinov signali ({kind})",
                    metrics={"observed": observed or {}, "threshold": {}},
                    entities=[],
                    priority_tier=tier,
                    priority_components={},
                    reliability=reliability or {},
                    alternatives=[],
                    evidence_refs={"observation_ids": []},
                )
            )
        return str(signal_id)

    return make
