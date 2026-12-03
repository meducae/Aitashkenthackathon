"""Market DNA endpoints end to end: the estimate job on a registered snapshot, storage, versioned reads, permissions.

The DNA world is registered as the current snapshot (its own file: DuckDB refuses a second in-process connection to
a file with a different configuration). Any snapshot that was current before is restored afterwards."""

from __future__ import annotations

import secrets
import uuid
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import delete, insert, select, update

from xray.db.schema import ana
from xray.db.schema.ops import jobs as jobs_table
from xray.modules.market_dna.estimate import MIN_SAMPLE, NO_MINIMUM
from xray.modules.market_dna.jobs import KIND
from xray.modules.market_dna.labels import PARAMETER_LABELS
from xray.modules.market_dna.testing import TRUTH, build_dna_world
from xray.modules.ops import jobs
from xray.warehouse import access

BASE = "/api/v1/market-dna"


@pytest.fixture(scope="module")
def world_snapshot(engine, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:  # type: ignore[no-untyped-def]
    path: Path = tmp_path_factory.mktemp("dna_router") / "world.duckdb"
    build_dna_world(path)
    snapshot_id = f"snp_dna_{secrets.token_hex(4)}"
    with engine.begin() as conn:
        previous = conn.execute(
            select(ana.snapshots.c.id).where(ana.snapshots.c.is_current)
        ).scalar_one_or_none()
        conn.execute(update(ana.snapshots).where(ana.snapshots.c.is_current).values(is_current=False))
        conn.execute(
            insert(ana.snapshots).values(
                id=snapshot_id,
                status="ready",
                code_version="test",
                inputs={},
                path=str(path),
                is_current=True,
            )
        )
    access.invalidate_cache()
    try:
        yield snapshot_id
    finally:
        with engine.begin() as conn:
            # Stored profiles stay: ana.dna_parameters is append-only and the test database is thrown away.
            conn.execute(delete(ana.snapshots).where(ana.snapshots.c.id == snapshot_id))
            if previous is not None:
                conn.execute(
                    update(ana.snapshots).where(ana.snapshots.c.id == previous).values(is_current=True)
                )
        access.invalidate_cache()


def _run_queued(engine, job_id: str) -> dict:  # type: ignore[no-untyped-def]
    row = jobs.claim(engine, [KIND])
    assert row is not None and str(row["id"]) == job_id
    assert jobs.run_one(engine, row) == "succeeded"
    with engine.connect() as conn:
        return dict(
            conn.execute(select(jobs_table.c.result).where(jobs_table.c.id == row["id"])).scalar_one()
        )


def _estimate(client, engine, entity_ids: list[str]) -> dict:  # type: ignore[no-untyped-def]
    resp = client.post(f"{BASE}/estimate", json={"dataset_id": TRUTH.dataset_id, "entity_id": entity_ids})
    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert body["kind"] == KIND and body["status"] == "queued"
    return _run_queued(engine, body["job_id"])


def test_estimate_store_and_read_versions(client, users, engine, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["data_operator"])
    result = _estimate(client, engine, ["R1", TRUTH.district_aggregate])
    assert result["profiles"] == 2 and result["snapshot_id"] == world_snapshot

    resp = client.get(f"{BASE}/profiles", params={"dataset_id": TRUTH.dataset_id, "entity_id": "R1"})
    assert resp.status_code == 200, resp.text
    page = resp.json()
    assert page["total"] == 1
    profile = page["items"][0]
    assert profile["context"]["snapshot_id"] == world_snapshot
    assert profile["context"]["provenance"] == "synthetic_evaluation"
    assert profile["profile_type"] == "retail" and profile["price_type"] == "retail_shelf"
    assert profile["owner_id"] == "OWN-A" and profile["geography"]["district"] == "Mirobod"
    assert profile["entity_label"] == "Do‘kon R1"
    long_run = next(p for p in profile["parameters"] if p["parameter_id"] == "wholesale_long_run")
    assert (
        long_run["status"] == "estimated"
        and long_run["uncertainty"]["ci_low"] < 0.9 < long_run["uncertainty"]["ci_high"]
    )
    assert profile["missing_components"] == [
        "sensitivity"
    ]  # the world's USD/UZS has no effect: not identified

    one = client.get(f"{BASE}/profiles/{profile['id']}")
    assert one.status_code == 200 and one.json()["parameters"] == profile["parameters"]

    aggregate = client.get(
        f"{BASE}/{TRUTH.district_aggregate}", params={"dataset_id": TRUTH.dataset_id}
    ).json()
    assert [p["profile_type"] for p in aggregate] == ["aggregate"]
    assert {"rigidity", "competition", "chain", "local"} <= set(aggregate[0]["missing_components"])

    # A second estimate is a new version; the first is kept (parameters are append-only).
    _estimate(client, engine, ["R1"])
    latest = client.get(f"{BASE}/profiles", params={"dataset_id": TRUTH.dataset_id, "entity_id": "R1"}).json()
    history = client.get(
        f"{BASE}/profiles", params={"dataset_id": TRUTH.dataset_id, "entity_id": "R1", "latest": "false"}
    ).json()
    assert latest["total"] == 1 and history["total"] == 2
    assert latest["items"][0]["id"] != profile["id"]
    assert {p["id"] for p in history["items"]} == {profile["id"], latest["items"][0]["id"]}


def test_every_parameter_has_its_required_sample_registered() -> None:
    assert set(MIN_SAMPLE) | NO_MINIMUM == set(PARAMETER_LABELS)  # stated for each, or exempt as a count
    assert not set(MIN_SAMPLE) & NO_MINIMUM
    assert all(n > 0 and basis for n, basis in MIN_SAMPLE.values())


def test_stored_parameters_state_their_required_sample(client, users, engine, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["data_operator"])
    _estimate(client, engine, ["R1"])
    page = client.get(f"{BASE}/profiles", params={"dataset_id": TRUTH.dataset_id, "entity_id": "R1"}).json()
    params = {p["parameter_id"]: p for p in page["items"][0]["parameters"]}
    frequency = params["price_change_frequency"]
    assert (frequency["min_n"], frequency["min_n_basis"]) == (10, "yaroqli ketma-ket interval")
    assert params["wholesale_long_run"]["min_n"] == 24  # the driver model's minimum rows
    assert params["fx_long_run"]["min_n"] == 24  # stated also where the parameter was not identified
    assert (
        params["observation_coverage"]["min_n"] is None
        and params["observation_coverage"]["min_n_basis"] is None
    )


def test_profiles_are_filtered_on_their_dataset_column(client, users, engine, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    """New profiles store dataset_id (migration 0005); a profile stored before it (NULL) is still found by the
    dataset of its first input."""
    users.login(client, ["data_operator"])
    _estimate(client, engine, ["R2"])
    params = {"dataset_id": TRUTH.dataset_id, "entity_id": "R2"}
    stored = client.get(f"{BASE}/profiles", params=params).json()["items"][0]
    with engine.begin() as conn:
        row = conn.execute(
            select(ana.dna_profiles).where(ana.dna_profiles.c.id == uuid.UUID(stored["id"]))
        ).one()
        assert row.dataset_id == TRUTH.dataset_id
        conn.execute(update(ana.dna_profiles).where(ana.dna_profiles.c.id == row.id).values(dataset_id=None))
    legacy = client.get(f"{BASE}/profiles", params=params).json()
    assert [p["id"] for p in legacy["items"]] == [stored["id"]]
    assert client.get(f"{BASE}/profiles", params={**params, "dataset_id": "other"}).json()["total"] == 0


def test_parameters_serve_the_stored_set_as_of_a_date(client, users, engine, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    """Decision 42: the newest stored set by id, with its parameter states; as of a date only a set whose window's
    last period was known by then (no stated lag in the world: a week is known on the next Monday)."""
    from xray.warehouse.asof import available_from

    users.login(client, ["data_operator"])
    _estimate(client, engine, ["R1"])
    _estimate(client, engine, ["R1"])  # a second version: the newest is served
    params = {"dataset_id": TRUTH.dataset_id, "entity_id": "R1", "product_key": TRUTH.retail_key}
    resp = client.get(f"{BASE}/parameters", params=params)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    newest = client.get(f"{BASE}/profiles", params={"dataset_id": TRUTH.dataset_id, "entity_id": "R1"}).json()
    assert body["id"] == newest["items"][0]["id"]
    assert body["parameters"] and {p["status"] for p in body["parameters"]} <= {
        "observed", "estimated", "assumed_for_simulation", "not_identifiable"
    }  # fmt: skip
    assert client.get(f"{BASE}/profiles/{body['id']}").json() == body  # reused by id

    end = date.fromisoformat(body["window_end"])
    known = available_from(end, body["observation_freq"], None).available_from
    on_time = client.get(f"{BASE}/parameters", params={**params, "as_of": known.isoformat()})
    assert on_time.status_code == 200 and on_time.json()["id"] == body["id"]
    early = client.get(
        f"{BASE}/parameters", params={**params, "as_of": (known - timedelta(days=1)).isoformat()}
    )
    assert early.status_code == 404 and early.json()["code"] == "dna_parameters_not_found"

    missing = client.get(f"{BASE}/parameters", params={**params, "entity_id": "R9"})
    assert missing.status_code == 404
    assert client.get(f"{BASE}/parameters", params={"dataset_id": TRUTH.dataset_id}).status_code == 422
    users.login(client, [])
    assert client.get(f"{BASE}/parameters", params=params).status_code == 403


def test_a_plain_parameters_read_needs_no_snapshot(client, users, engine, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    """Stored sets live in PostgreSQL: without as_of they are served even when no snapshot is current; as_of needs the
    snapshot's publication lags and says so (503 no_snapshot)."""
    users.login(client, ["data_operator"])
    _estimate(client, engine, ["R2"])
    params = {"dataset_id": TRUTH.dataset_id, "entity_id": "R2", "product_key": TRUTH.retail_key}
    with engine.begin() as conn:
        conn.execute(
            update(ana.snapshots).where(ana.snapshots.c.id == world_snapshot).values(is_current=False)
        )
    access.invalidate_cache()
    try:
        assert client.get(f"{BASE}/parameters", params=params).status_code == 200
        dated = client.get(f"{BASE}/parameters", params={**params, "as_of": "2030-01-01"})
        assert dated.status_code == 503 and dated.json()["code"] == "no_snapshot"
    finally:
        with engine.begin() as conn:
            conn.execute(
                update(ana.snapshots).where(ana.snapshots.c.id == world_snapshot).values(is_current=True)
            )
        access.invalidate_cache()


def test_estimate_needs_screening_run(client, users, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.post(f"{BASE}/estimate", json={"dataset_id": TRUTH.dataset_id})
    assert resp.status_code == 403
    assert resp.json()["code"] == "permission_denied"


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"dataset_id": "missing"}, "unknown_dataset"),
        (
            {"dataset_id": TRUTH.dataset_id, "window_start": "2025-01-01", "window_end": "2024-01-01"},
            "invalid_window",
        ),
    ],
)
def test_bad_estimate_requests_are_422_and_not_queued(
    client, users, engine, world_snapshot: str, body: dict, code: str
) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["data_operator"])
    resp = client.post(f"{BASE}/estimate", json=body)
    assert resp.status_code == 422, resp.text
    assert resp.json()["code"] == code
    assert jobs.claim(engine, [KIND]) is None


def test_reads_need_market_read(client, users, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, [])
    assert client.get(f"{BASE}/profiles").status_code == 403
    assert client.get(f"{BASE}/R1").status_code == 403


def test_unknown_profile_is_404(client, users, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.get(f"{BASE}/profiles/{uuid.uuid4()}")
    assert resp.status_code == 404
    assert resp.json()["code"] == "dna_profile_not_found"


def test_unknown_query_parameter_is_422(client, users, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    assert client.get(f"{BASE}/profiles", params={"owner": "x"}).status_code == 422


def test_decision_history_route(client, users, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    """Declared before /market-dna/{entity_id}: the path is never read as an entity id."""
    users.login(client, ["analyst"])
    url = f"{BASE}/decision-history"
    params = {"dataset_id": TRUTH.dataset_id, "entity_id": "R1", "product_key": TRUTH.retail_key}
    resp = client.get(url, params=params)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["context"]["snapshot_id"] == world_snapshot and body["series_kind"] == "posted"
    assert body["origin"] == "synthetic_test" and body["decisions"] and body["decisions"][0]["rows"]
    assert body["requested_as_of"] is None and body["retrospective"] is False
    cut = client.get(
        url, params={**params, "as_of": "2025-03-01"}
    ).json()  # the query parameter reaches the history
    assert cut["requested_as_of"] == "2025-03-01" and cut["retrospective"] is True
    assert all(d["obs_date"] < "2025-03-01" for d in cut["decisions"])
    aggregate = client.get(url, params={**params, "entity_id": TRUTH.district_aggregate})
    assert aggregate.status_code == 422 and aggregate.json()["code"] == "aggregate_not_a_store"
    assert (
        client.get(url, params={"dataset_id": TRUTH.dataset_id}).status_code == 422
    )  # entity and product required
    users.login(client, [])
    assert client.get(url, params=params).status_code == 403


def test_units_route(client, users, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.get(
        f"{BASE}/units", params={"dataset_id": TRUTH.dataset_id, "product_key": TRUTH.retail_key}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["kind"] == "market_dna.units" and len(resp.json()["tables"][0]["rows"]) == 5
    assert client.get(f"{BASE}/units").status_code == 422  # dataset_id required
