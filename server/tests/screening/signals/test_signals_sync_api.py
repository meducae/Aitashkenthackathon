"""GET /analysis/synchronization against PostgreSQL: current-snapshot resolution, permissions and validation."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert

from xray.db.schema import ana
from xray.warehouse.access import invalidate_cache
from xray.warehouse.testing import CEMENT, DATASET, TRUTH, build_fixture_snapshot

SNAPSHOT_ID = "snp_signals_fixture"
URL = "/api/v1/analysis/synchronization"


@pytest.fixture(scope="module")
def current_fixture_snapshot(engine, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:  # type: ignore[no-untyped-def]
    """Registers a fixture snapshot as the current ready snapshot (ana.snapshots) for this module.

    It is its own file: the API opens snapshots with the server's DuckDB configuration, and DuckDB refuses a second
    connection to the same file with another configuration in one process."""
    signals_snapshot = tmp_path_factory.mktemp("signals_api") / "fixture.duckdb"
    build_fixture_snapshot(signals_snapshot)
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        stmt = insert(ana.snapshots).values(
            id=SNAPSHOT_ID,
            status="ready",
            code_version="test",
            inputs={"fixture": True},
            path=str(signals_snapshot),
            is_current=True,
        )
        conn.execute(
            stmt.on_conflict_do_update(
                index_elements=[ana.snapshots.c.id],
                set_={"status": "ready", "path": str(signals_snapshot), "is_current": True},
            )
        )
    invalidate_cache()
    yield SNAPSHOT_ID
    with engine.begin() as conn:
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.id == SNAPSHOT_ID).values(is_current=False))
    invalidate_cache()


def test_analyst_gets_the_sync_events(client, users, current_fixture_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.get(URL, params={"dataset_id": DATASET, "product_key": [CEMENT]})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["context"]["snapshot_id"] == current_fixture_snapshot
    assert body["context"]["dataset_label"] == "Sun’iy sinov ma’lumoti"
    table = body["tables"][0]
    names = [c["name"] for c in table["columns"]]
    events = [dict(zip(names, r, strict=True)) for r in table["rows"]]
    week40 = [e for e in events if e["week"] == TRUTH.group_weeks[0].isoformat()]
    assert len(week40) == 1 and week40[0]["classification"] == "group_specific"
    assert week40[0]["group_members"] == ",".join(TRUTH.group_sellers)
    facts = {f["name"]: f["value"] for f in body["facts"]}
    assert facts["independence_status"] == "not_verified"  # ref.ownership_links is empty
    assert body["quality"]["warnings"] == []


def test_without_signals_read_is_forbidden(client, users, current_fixture_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["admin"])  # market.read but not signals.read
    resp = client.get(URL, params={"dataset_id": DATASET})
    assert resp.status_code == 403 and resp.json()["code"] == "permission_denied"


def test_invalid_and_unknown_input_is_422(client, users, current_fixture_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    assert client.get(URL, params={"dataset_id": DATASET, "min_group": 1}).status_code == 422
    assert client.get(URL, params={"dataset_id": DATASET, "unexpected": "x"}).status_code == 422
    unknown = client.get(URL, params={"dataset_id": "no_such_dataset"})
    assert unknown.status_code == 422 and unknown.json()["code"] == "unknown_dataset"


@pytest.mark.parametrize(
    ("path", "params", "table_name"),
    [
        ("/api/v1/analysis/residual-correlation", {"permutations": 99}, "pairs"),
        ("/api/v1/analysis/parallel-movements", {"repeat_window_weeks": 8}, "episodes"),
    ],
)
def test_residual_and_parallel_routes(
    client, users, current_fixture_snapshot: str, path, params, table_name
) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.get(path, params={"dataset_id": DATASET, "product_key": [CEMENT], **params})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["context"]["snapshot_id"] == current_fixture_snapshot
    assert body["context"]["provenance"] == "synthetic_evaluation"
    assert body["tables"][0]["name"] == table_name and body["tables"][0]["rows"]
    assert not any(c["name"].startswith("_") for t in body["tables"] for c in t["columns"])
    assert client.get(path, params={"dataset_id": DATASET, "unexpected": "x"}).status_code == 422
    users.login(client, ["admin"])  # market.read but not signals.read
    assert client.get(path, params={"dataset_id": DATASET}).status_code == 403
