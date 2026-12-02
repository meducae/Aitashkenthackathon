"""Rule seeding against PostgreSQL: a stored default version is refreshed to the code's params only while no
surveillance run has recorded it; once a run used it, it stays as stored. Each test runs in one transaction that is
rolled back, so the rows it deletes and inserts never reach other tests."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import Connection, delete, select

from xray.db.schema import ana
from xray.modules.surveillance import store
from xray.modules.surveillance.rules import METHOD_ID, default_rules, load_active_rules, seed_default_rules

STALE = {"mode": "strict", "min_move_pct": 0.0, "max_gap_trading_days": 2, "max_flat_run": 2}


@pytest.fixture()
def conn(engine) -> Iterator[Connection]:  # type: ignore[no-untyped-def]
    with engine.connect() as c:
        tx = c.begin()
        try:
            # independent of earlier tests: no surveillance run (episodes and signals cascade) and a stale v1
            c.execute(delete(ana.screening_runs).where(ana.screening_runs.c.method_id == METHOD_ID))
            c.execute(delete(ana.monitoring_rules).where(ana.monitoring_rules.c.rule_id == "price_episode"))
            c.execute(
                ana.monitoring_rules.insert().values(
                    rule_id="price_episode", version="1", params=STALE, description_uz="eski", active=True
                )
            )
            yield c
        finally:
            tx.rollback()


def _stored(conn: Connection) -> dict[str, object]:
    row = conn.execute(
        select(ana.monitoring_rules.c.params).where(
            ana.monitoring_rules.c.rule_id == "price_episode", ana.monitoring_rules.c.version == "1"
        )
    ).scalar_one()
    return dict(row)


def test_unused_stale_default_is_refreshed(conn: Connection) -> None:
    seed_default_rules(conn)
    assert _stored(conn)["min_move_pct"] == 0.01
    rules = load_active_rules(conn)
    assert rules.f("price_episode", "min_move_pct") == 0.01 and rules.version("price_episode") == "1"
    assert (
        rules.rules["price_episode"].description_uz == default_rules().rules["price_episode"].description_uz
    )


def test_version_used_by_a_run_is_never_rewritten(conn: Connection) -> None:
    conn.execute(
        ana.snapshots.insert().values(
            id="snp_rules_db_test",
            status="ready",
            code_version="test",
            inputs={},
            path="/dev/null",
            is_current=False,
        )
    )
    store.create_run(
        conn,
        snapshot_id="snp_rules_db_test",
        dataset_id="any",
        rules=load_active_rules(conn),
        job_id=None,
        triggered_by=None,
    )
    seed_default_rules(conn)
    assert _stored(conn) == STALE
    assert load_active_rules(conn).f("price_episode", "min_move_pct") == 0.0
