"""GET /simulation/runs/{id}/paths: RunPaths as a typed payload for the simulator lab, the analyst's simulation
comparison block and the counterfactual comparison; read from the stored artefact, permissions and errors."""

from __future__ import annotations

import uuid

from test_runs_api import API, create, drain, runs_of, start

from xray.app import create_app


def test_paths_route_returns_the_typed_payload(client, users, engine) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    scenario = create(client, name="paths yo‘li sinovi")
    job = start(client, scenario["id"])
    queued = runs_of(client, job["job_id"])["scenario"]["id"]
    not_ready = client.get(f"{API}/simulation/runs/{queued}/paths")
    assert not_ready.status_code == 422 and not_ready.json()["code"] == "run_not_ready"
    assert drain(engine, "simulation.run") == ["succeeded"]
    base = runs_of(client, job["job_id"])["baseline"]
    resp = client.get(f"{API}/simulation/runs/{queued}/paths", params={"freq": "week", "product_key": ["a"]})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["data_class"] == "simulation_output" and body["role"] == "scenario"
    assert body["paired_run_id"] == base["id"] and len(body["spec_sha256"]) == 64
    assert body["spec"]["name"] == "paths yo‘li sinovi" and body["freq"] == "week"
    assert body["base_period"] == body["spec"]["start_date"] == "2025-01-06"  # a Monday: its week is the base
    points = body["paths"]
    assert points and {p["product_key"] for p in points} == {"a"}
    assert points[0]["change_pct"] == 0.0 and points[0]["change_replicates"] == 2
    for p in points:
        assert p["price_wavg_lo"] <= p["price_wavg"] <= p["price_wavg_hi"]
        assert p["change_pct_lo"] <= p["change_pct"] <= p["change_pct_hi"]
    daily = client.get(f"{API}/simulation/runs/{base['id']}/paths").json()
    assert daily["freq"] == "day" and daily["paired_run_id"] == queued
    assert {p["product_key"] for p in daily["paths"]} == {"a", "b"}
    assert client.get(f"{API}/simulation/runs/{uuid.uuid4()}/paths").status_code == 404
    assert client.get(f"{API}/simulation/runs/{queued}/paths", params={"freq": "month"}).status_code == 422
    client.cookies.clear()
    assert client.get(f"{API}/simulation/runs/{queued}/paths").status_code == 401


def test_calibration_created_at_is_typed_as_a_date_time() -> None:
    schema = create_app().openapi()["components"]["schemas"]
    created = schema["CalibrationRunOut"]["properties"]["created_at"]
    assert created == {"type": "string", "format": "date-time", "title": "Created At"}
    paths = schema["RunPaths"]["properties"]
    assert {"spec", "spec_sha256", "paired_run_id", "paths", "base_period", "interval_label"} <= set(paths)
