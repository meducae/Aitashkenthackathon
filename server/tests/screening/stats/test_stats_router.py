"""REST endpoints of the statistical services: permission, validation and the AnalyticResult body.

The fixture snapshot is registered as the current snapshot in the session's PostgreSQL database. A separate file is
used (not the one the service tests open) because DuckDB refuses a second in-process connection to the same file with
a different configuration. Any snapshot that was current before is restored afterwards."""

from __future__ import annotations

import secrets
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import delete, insert, select, update

from xray.db.schema import ana
from xray.warehouse import access
from xray.warehouse.testing import CEMENT, TRUTH, build_fixture_snapshot

ANOMALIES = "/api/v1/analysis/anomalies"
STRUCTURAL = "/api/v1/analysis/structural-changes"


@pytest.fixture(scope="module")
def current_snapshot(engine, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:  # type: ignore[no-untyped-def]
    path: Path = tmp_path_factory.mktemp("stats_router") / "fixture.duckdb"
    build_fixture_snapshot(path)
    snapshot_id = f"snp_stats_{secrets.token_hex(4)}"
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
            conn.execute(delete(ana.snapshots).where(ana.snapshots.c.id == snapshot_id))
            if previous is not None:
                conn.execute(
                    update(ana.snapshots).where(ana.snapshots.c.id == previous).values(is_current=True)
                )
        access.invalidate_cache()


def _params(**extra: object) -> dict[str, object]:
    return {"dataset_id": TRUTH.dataset_id, "product_key": CEMENT, **extra}


@pytest.mark.parametrize("path", [ANOMALIES, STRUCTURAL])
def test_analyst_gets_an_analytic_result(client, users, current_snapshot: str, path: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.get(path, params=_params())
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["context"]["snapshot_id"] == current_snapshot
    assert body["context"]["dataset_id"] == TRUTH.dataset_id
    assert body["eligibility"]["eligible"] is True
    assert body["tables"] and body["method"]["method_id"]


def test_seller_list_repeats_the_query_key(client, users, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["auditor"])
    sellers = [TRUTH.single_jump_seller, "900000001"]
    resp = client.get(ANOMALIES, params=_params(seller_inn=sellers))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    flags = next(t for t in body["tables"] if t["name"] == "flags")
    assert any(
        row[0] == TRUTH.single_jump_week.isoformat() and row[1] == TRUTH.single_jump_seller
        for row in flags["rows"]
    )
    assert body["params"]["seller_inn"] == sellers


@pytest.mark.parametrize("path", [ANOMALIES, STRUCTURAL])
def test_user_without_market_read_is_refused(client, users, current_snapshot: str, path: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, [])
    resp = client.get(path, params=_params())
    assert resp.status_code == 403
    assert resp.json()["code"] == "permission_denied"


def test_anonymous_request_is_unauthenticated(client, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    assert client.get(ANOMALIES, params=_params()).status_code == 401


@pytest.mark.parametrize(
    ("path", "params"),
    [
        (ANOMALIES, _params(threshold=1.0)),  # below the contract minimum
        (ANOMALIES, _params(method="zscore")),  # not a contract method
        (ANOMALIES, _params(unexpected="x")),  # unknown query parameters are rejected
        (ANOMALIES, {"dataset_id": TRUTH.dataset_id}),  # no product_key
        (ANOMALIES, _params(product_key=[CEMENT, "flour~fx000002"])),  # two product keys are never pooled
        (STRUCTURAL, _params(min_segment=2)),
        (STRUCTURAL, _params(method="binseg")),
    ],
)
def test_invalid_input_is_422(client, users, current_snapshot: str, path: str, params: dict) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.get(path, params=params)
    assert resp.status_code == 422, resp.text
    assert resp.headers["content-type"].startswith("application/problem+json")


def test_unknown_dataset_is_422(client, users, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.get(ANOMALIES, params={"dataset_id": "missing", "product_key": CEMENT})
    assert resp.status_code == 422
    assert resp.json()["code"] == "unknown_dataset"


NEW_SERVICES = [
    ("/api/v1/analysis/benchmarks", {"product_key": "flour~fx000002"}),
    ("/api/v1/analysis/economic-context", {"product_key": CEMENT, "freq": "week"}),
    ("/api/v1/analysis/shock-indicators", {"product_key": CEMENT}),
    ("/api/v1/analysis/forecast", {"product_key": CEMENT, "freq": "week"}),
    ("/api/v1/analysis/contamination", {"product_key": "flour~fx000002"}),
    ("/api/v1/analysis/limitations", {"topic": "fiscal_receipts"}),
]


@pytest.mark.parametrize(("path", "extra"), NEW_SERVICES)
def test_context_services_answer_with_an_analytic_result(
    client, users, current_snapshot: str, path: str, extra: dict
) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.get(path, params={"dataset_id": TRUTH.dataset_id, **extra})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["context"]["snapshot_id"] == current_snapshot
    assert body["context"]["provenance"] == "synthetic_evaluation"
    assert body["eligibility"]["eligible"] is True
    assert body["tables"] and body["method"]["method_id"]


@pytest.mark.parametrize(("path", "extra"), NEW_SERVICES)
def test_context_services_refuse_unknown_datasets_and_missing_permission(
    client, users, current_snapshot: str, path: str, extra: dict
) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    resp = client.get(path, params={"dataset_id": "missing", **extra})
    assert resp.status_code == 422 and resp.json()["code"] == "unknown_dataset"
    users.login(client, [])
    assert client.get(path, params={"dataset_id": TRUTH.dataset_id, **extra}).status_code == 403


def test_rolling_indicators_route(client, users, current_snapshot: str) -> None:  # type: ignore[no-untyped-def]
    """The chart's rolling indicators on an observed series (the fixture's daily posted minimum), market.read only."""
    path = "/api/v1/analysis/rolling-indicators"
    params = {
        "dataset_id": "fixture_uzex_daily",
        "product_key": "sugar~fx000003",
        "price_type": "range_min",
        "window": 5,
    }
    users.login(client, ["analyst"])
    resp = client.get(path, params=params)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (
        body["context"]["snapshot_id"] == current_snapshot
        and body["method"]["method_id"] == "rolling_indicators"
    )
    names = [c["name"] for c in body["tables"][0]["columns"]]
    assert names == ["period", "value", "observations", "moving_average", "rolling_median", "volatility_pct"]
    assert client.get(path, params={**params, "window": 1}).status_code == 422  # the contract's bounds
    assert client.get(path, params={**params, "dataset_id": "missing"}).json()["code"] == "unknown_dataset"
    users.login(client, [])
    assert client.get(path, params=params).status_code == 403


def test_method_registry_endpoint(client, users) -> None:  # type: ignore[no-untyped-def]
    """A plain typed list (metadata, not data): no DataContext, no data class, no snapshot needed."""
    users.login(client, ["analyst"])
    resp = client.get("/api/v1/analysis/methods", params={"method_id": "shock_breadth"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert isinstance(body, list) and [m["method_id"] for m in body] == ["shock_breadth"]
    assert "context" not in body[0] and body[0]["thresholds"]["market_wide_share"] == 0.6
    everything = client.get("/api/v1/analysis/methods").json()
    assert len(everything) >= 15 and all(m["version"] for m in everything)
    refused = client.get("/api/v1/analysis/methods", params={"method_id": "nope"})
    assert refused.status_code == 422 and refused.json()["code"] == "unknown_method"
    users.login(client, [])
    assert client.get("/api/v1/analysis/methods").status_code == 403


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/api/v1/analysis/forecast", _params(horizon=0)),
        ("/api/v1/analysis/forecast", _params(min_history=6)),
        ("/api/v1/analysis/shock-indicators", _params(product_key=[CEMENT, "flour~fx000002"])),
        ("/api/v1/analysis/limitations", {"topic": "everything"}),
    ],
)
def test_context_services_validate_input(
    client, users, current_snapshot: str, path: str, params: dict
) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    assert client.get(path, params=params).status_code == 422
