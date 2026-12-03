"""Rule seeding against PostgreSQL.

* A stored default version whose params differ from the code is refreshed only while no surveillance run has recorded
  it; once a run used it, it stays as stored.
* The code's default version becomes active when nothing is active or only an older seeded default is; a version an
  analyst created (created_by set) stays active.

Each test runs in one transaction that is rolled back, so the rows it deletes and inserts never reach other tests."""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from sqlalchemy import Connection, delete, select

from xray.db.schema import ana
from xray.modules.surveillance import store
from xray.modules.surveillance.rules import (
    DEFAULTS_BY_ID,
    METHOD_ID,
    default_rules,
    load_active_rules,
    seed_default_rules,
)

CURRENT = DEFAULTS_BY_ID["price_episode"].version
STALE = {"mode": "strict", "min_move_pct": 0.0, "max_gap_trading_days": 2, "max_flat_run": 2}


@pytest.fixture()
def conn(engine) -> Iterator[Connection]:  # type: ignore[no-untyped-def]
    with engine.connect() as c:
        tx = c.begin()
        try:
            c.execute(delete(ana.screening_runs).where(ana.screening_runs.c.method_id == METHOD_ID))
            c.execute(delete(ana.monitoring_rules).where(ana.monitoring_rules.c.rule_id == "price_episode"))
            yield c
        finally:
            tx.rollback()


def _put(
    conn: Connection, version: str, params: dict[str, object], *, active: bool, by: uuid.UUID | None = None
) -> None:
    conn.execute(
        ana.monitoring_rules.insert().values(
            rule_id="price_episode",
            version=version,
            params=params,
            description_uz="eski",
            active=active,
            created_by=by,
        )
    )


def _rows(conn: Connection) -> dict[str, tuple[dict[str, object], bool]]:
    rows = conn.execute(
        select(
            ana.monitoring_rules.c.version, ana.monitoring_rules.c.params, ana.monitoring_rules.c.active
        ).where(ana.monitoring_rules.c.rule_id == "price_episode")
    ).all()
    return {r.version: (dict(r.params), r.active) for r in rows}


def test_unused_stale_default_is_refreshed(conn: Connection) -> None:
    _put(conn, CURRENT, STALE, active=True)
    seed_default_rules(conn)
    assert _rows(conn)[CURRENT][0]["min_move_pct"] == 0.01
    rules = load_active_rules(conn)
    assert rules.f("price_episode", "min_move_pct") == 0.01 and rules.version("price_episode") == CURRENT
    assert (
        rules.rules["price_episode"].description_uz == default_rules().rules["price_episode"].description_uz
    )


def test_version_used_by_a_run_is_never_rewritten(conn: Connection) -> None:
    _put(conn, CURRENT, STALE, active=True)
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
    assert _rows(conn)[CURRENT] == (STALE, True)
    assert load_active_rules(conn).f("price_episode", "min_move_pct") == 0.0


def test_an_older_seeded_default_hands_over_to_the_new_version(conn: Connection) -> None:
    _put(conn, "1", STALE, active=True)
    seed_default_rules(conn)
    rows = _rows(conn)
    assert rows["1"] == (STALE, False)  # kept, as runs may cite it, but no longer active
    assert rows[CURRENT][1] is True and load_active_rules(conn).version("price_episode") == CURRENT


def test_a_version_an_analyst_created_stays_active(conn: Connection) -> None:
    _put(conn, "custom-1", {**STALE, "min_move_pct": 0.5}, active=True, by=uuid.uuid4())
    seed_default_rules(conn)
    rows = _rows(conn)
    assert rows["custom-1"][1] is True and rows[CURRENT][1] is False
    assert load_active_rules(conn).f("price_episode", "min_move_pct") == 0.5


def test_seeding_counts_only_what_it_inserted(conn: Connection) -> None:
    """The count is the rows actually inserted, then none (never a negative count from rowcount -1)."""
    from sqlalchemy import func

    before = conn.execute(select(func.count()).select_from(ana.monitoring_rules)).scalar_one()
    inserted = seed_default_rules(conn)
    after = conn.execute(select(func.count()).select_from(ana.monitoring_rules)).scalar_one()
    assert inserted == after - before >= 1  # at least price_episode, which the fixture removed
    assert seed_default_rules(conn) == 0
