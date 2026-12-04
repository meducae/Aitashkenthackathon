"""Price explanation and geographic market endpoints on a registered snapshot: storage, reads and permissions."""

from __future__ import annotations

import secrets
import uuid
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import delete, insert, select, update

from xray.db.schema import ana
from xray.modules.explanation.local_markets import market_id
from xray.modules.market_dna.testing import TRUTH, build_dna_world
from xray.warehouse import access

EXPLAIN = "/api/v1/price-explanations"
MARKETS = "/api/v1/geographic-markets"


@pytest.fixture(scope="module")
def world_snapshot(engine, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:  # type: ignore[no-untyped-def]
    path: Path = tmp_path_factory.mktemp("explanation_router") / "world.duckdb"
    build_dna_world(path)
    snapshot_id = f"snp_expl_{secrets.token_hex(4)}"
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
            # Stored runs stay: explanation factors are append-only and the test database is thrown away.
            conn.execute(delete(ana.snapshots).where(ana.snapshots.c.id == snapshot_id))
            if previous is not None:
                conn.execute(
                    update(ana.snapshots).where(ana.snapshots.c.id == previous).values(is_current=True)
                )
        access.invalidate_cache()


def _body(**extra: object) -> dict[str, object]:
    week = TRUTH.idiosyncratic_week
    return {
        "dataset_id": TRUTH.dataset_id,
        "product_key": TRUTH.retail_key,
        "entity_id": TRUTH.idiosyncratic_entity,
        "event_start": week.isoformat(),
        "event_end": (week + timedelta(days=6)).isoformat(),
        **extra,
    }


def test_explanation_is_stored_and_read_back(client, users, engine, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.post(EXPLAIN, json=_body())
    assert resp.status_code == 200, resp.text
    created = resp.json()
    assert created["context"]["snapshot_id"] == world_snapshot
    assert created["context"]["provenance"] == "synthetic_evaluation"
    assert created["decomposition_valid"] is True
    assert created["entity_label"] == "Do‘kon R5"
    assert created["path"] and created["base_price"] > 0  # the per-step path is stored with the run
    again = client.get(f"{EXPLAIN}/{created['id']}")
    assert again.status_code == 200
    assert again.json() == created
    with engine.connect() as conn:
        run = conn.execute(
            select(ana.explanation_runs).where(ana.explanation_runs.c.id == uuid.UUID(created["id"]))
        ).one()
        factors = conn.execute(
            select(ana.explanation_factors).where(ana.explanation_factors.c.run_id == run.id)
        ).all()
    assert run.status == "completed" and run.data_class == "synthetic_evaluation"
    assert run.model_spec["training_end"] < created["event_start"]
    assert {m["unit"] for m in run.benchmark["members"]} == {"entity:R4", "owner:OWN-A", "owner:OWN-B"}
    assert len(factors) == len(created["factors"])
    # The decomposition order is stored per factor (migration 0005), not in model_spec.
    by_position = sorted(factors, key=lambda f: f.position)
    assert [f.position for f in by_position] == list(range(len(factors)))
    assert [f.factor for f in by_position] == [f["factor"] for f in created["factors"]]
    assert "factor_order" not in run.model_spec


def _estimate_dna(client, engine, **window: str) -> str:  # type: ignore[no-untyped-def]
    """Estimate the event unit's DNA through the API (a job) and return the newest stored set's id."""
    from xray.modules.market_dna.jobs import KIND
    from xray.modules.ops import jobs

    entity = TRUTH.idiosyncratic_entity
    body = {
        "dataset_id": TRUTH.dataset_id,
        "entity_id": [entity],
        "product_key": [TRUTH.retail_key],
        **window,
    }
    assert client.post("/api/v1/market-dna/estimate", json=body).status_code == 202
    row = jobs.claim(engine, [KIND])
    assert row is not None and jobs.run_one(engine, row) == "succeeded"
    page = client.get(
        "/api/v1/market-dna/profiles", params={"dataset_id": TRUTH.dataset_id, "entity_id": entity}
    )
    return str(page.json()["items"][0]["id"])


def test_a_run_records_the_units_dna_set_known_before_the_event(
    client, users, engine, world_snapshot: str
) -> None:  # type: ignore[no-untyped-def]
    """Decision 42: the unit's stored parameter set whose window ended in a period known by the event start is recorded;
    a newer set estimated over the whole series (through the event) is not."""
    users.login(client, ["data_operator"])
    early = _estimate_dna(
        client, engine, window_end=(TRUTH.idiosyncratic_week - timedelta(weeks=8)).isoformat()
    )
    whole = _estimate_dna(client, engine)
    assert whole != early
    created = client.post(EXPLAIN, json=_body()).json()
    assert created["dna_parameter_set_id"] == early
    assert (
        client.get(f"{EXPLAIN}/{created['id']}").json()["dna_parameter_set_id"] == early
    )  # stored with the run
    market = client.post(EXPLAIN, json=_body(entity_id=None, price_type="retail_shelf"))
    assert market.status_code == 200, market.text
    assert market.json()["dna_parameter_set_id"] is None  # the market median has no unit


def test_runs_stored_before_factor_positions_keep_their_order(
    client, users, engine, world_snapshot: str
) -> None:  # type: ignore[no-untyped-def]
    """A run stored before migration 0005 has no factor positions; its order comes from model_spec.factor_order."""
    users.login(client, ["analyst"])
    created = client.post(EXPLAIN, json=_body()).json()
    names = [f["factor"] for f in created["factors"]]
    legacy_id = uuid.uuid4()
    with engine.begin() as conn:
        run = conn.execute(
            select(ana.explanation_runs).where(ana.explanation_runs.c.id == uuid.UUID(created["id"]))
        ).one()
        factors = conn.execute(
            select(ana.explanation_factors).where(ana.explanation_factors.c.run_id == run.id)
        ).all()
        conn.execute(
            insert(ana.explanation_runs).values(
                {
                    **run._asdict(),
                    "id": legacy_id,
                    "model_spec": {**run.model_spec, "factor_order": names[::-1]},
                }
            )
        )
        conn.execute(
            insert(ana.explanation_factors),
            [{**f._asdict(), "id": uuid.uuid4(), "run_id": legacy_id, "position": None} for f in factors],
        )
    legacy = client.get(f"{EXPLAIN}/{legacy_id}")
    assert legacy.status_code == 200, legacy.text
    assert [f["factor"] for f in legacy.json()["factors"]] == names[::-1]


def test_stored_runs_are_listed_newest_first(client, users, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    first = client.post(EXPLAIN, json=_body()).json()
    second = client.post(EXPLAIN, json=_body(entity_id=None, price_type="retail_shelf")).json()
    page = client.get(EXPLAIN, params={"dataset_id": TRUTH.dataset_id, "limit": 100})
    assert page.status_code == 200, page.text
    body = page.json()
    ids = [row["id"] for row in body["items"]]
    assert ids.index(second["id"]) < ids.index(first["id"])  # newest first
    assert body["total"] >= 2 and body["limit"] == 100
    row = body["items"][ids.index(first["id"])]
    assert (row["product_key"], row["entity_id"], row["entity_label"]) == (
        first["product_key"],
        TRUTH.idiosyncratic_entity,
        first["entity_label"],
    )
    assert (row["event_start"], row["event_end"]) == (first["event_start"], first["event_end"])
    assert row["observed_change_pct"] == first["observed_change_pct"]
    assert row["data_class"] == "synthetic_evaluation" and row["dataset_id"] == TRUTH.dataset_id
    assert body["items"][ids.index(second["id"])]["entity_id"] is None  # the market series
    assert client.get(EXPLAIN, params={"dataset_id": "nope"}).json()["total"] == 0
    assert client.get(EXPLAIN, params={"limit": 0}).status_code == 422


def test_explanation_needs_market_read(client, users, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, [])
    assert client.post(EXPLAIN, json=_body()).status_code == 403
    assert client.get(f"{EXPLAIN}/{uuid.uuid4()}").status_code == 403
    assert client.get(EXPLAIN).status_code == 403  # the stored-runs list too


@pytest.mark.parametrize(
    ("body", "code"),
    [
        (_body(dataset_id="missing"), "unknown_dataset"),
        (_body(event_start="2025-12-07", event_end="2025-12-01"), "invalid_event_window"),
        (
            _body(entity_id=None),
            "price_type_required",
        ),  # market series: retail_shelf and district_average exist
        (_body(drivers=["usd_uzs", "weather"]), None),  # not a contract driver
        (_body(unexpected=1), None),
    ],
)
def test_bad_explanation_requests_are_422(
    client, users, world_snapshot: str, body: dict, code: str | None
) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.post(EXPLAIN, json=body)
    assert resp.status_code == 422, resp.text
    if code:
        assert resp.json()["code"] == code


def test_unknown_explanation_is_404(client, users, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.get(f"{EXPLAIN}/{uuid.uuid4()}")
    assert resp.status_code == 404
    assert resp.json()["code"] == "price_explanation_not_found"


def test_geographic_markets(client, users, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    listing = client.get(MARKETS)
    assert listing.status_code == 200, listing.text
    body = listing.json()
    assert body["context"]["snapshot_id"] == world_snapshot
    assert body["eligibility"]["eligible"] is True
    mirobod = market_id("toshkent_shahri", "Mirobod")
    resp = client.get(
        f"{MARKETS}/{mirobod}/competitors",
        params={"product_key": TRUTH.retail_key, "price_type": "retail_shelf"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["tables"][0]["name"] == "periods"
    assert client.get(f"{MARKETS}/toshkent-shahri.atlantis/competitors").status_code == 404
    assert client.get(MARKETS, params={"radius_km": 3}).status_code == 422  # no spatial parameters exist


def test_district_observations_route(client, users, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    url = f"{MARKETS}/observations"
    resp = client.get(url, params={"product_key": TRUTH.retail_key, "price_type": "district_average"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (
        body["kind"] == "local_markets.district_observations" and body["tables"][0]["name"] == "observations"
    )
    assert body["context"]["snapshot_id"] == world_snapshot
    assert body["tables"][0]["rows"] and all(
        isinstance(r[6], str) for r in body["tables"][0]["rows"]
    )  # exact
    shelf = client.get(url, params={"product_key": TRUTH.retail_key, "price_type": "retail_shelf"})
    assert shelf.status_code == 422 and shelf.json()["code"] == "several_units_per_district"
    assert client.get(url).status_code == 422  # product_key is required
    users.login(client, [])
    assert client.get(url, params={"product_key": TRUTH.retail_key}).status_code == 403


def test_geographic_markets_need_market_read(client, users, world_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, [])
    assert client.get(MARKETS).status_code == 403
