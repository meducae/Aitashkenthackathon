"""The calibrated sugar-market run: produced from a snapshot (the committed real reference series), the price level
from the observed sugar average, an observed-size exchange stress, a pinned calibrated parameter set, deterministic
numbers for the same snapshot and seed, and findable by the dashboard's run filters."""

from __future__ import annotations

from uuid import UUID

import pytest
from reference_snapshot import register
from sqlalchemy import select
from test_runs_api import API, drain

from xray.db.schema import iam
from xray.modules.simulation import showcase


def _user(engine, users) -> UUID:  # type: ignore[no-untyped-def]
    name = users.create(["analyst"])
    with engine.connect() as conn:
        return UUID(
            str(conn.execute(select(iam.users.c.id).where(iam.users.c.username == name)).scalar_one())
        )


def _paths(client, run_id: str) -> list[list]:  # type: ignore[no-untyped-def]
    body = client.get(f"{API}/simulation/runs/{run_id}/results", params={"freq": "week"}).json()
    return next(t for t in body["tables"] if t["name"] == "price_paths")["rows"]


def test_showcase_is_calibrated_reproducible_and_findable(client, users, engine, tmp_path) -> None:  # type: ignore[no-untyped-def]
    snapshot_id = register(engine, tmp_path)
    user_id = _user(engine, users)
    kwargs = {
        "snapshot_id": snapshot_id,
        "replicates": 2,
        "horizon_days": 120,
        "owners": 10,
        "log": lambda m: None,
    }
    first = showcase.produce(engine, user_id, **kwargs)
    assert {r["status"] for r in first["runs"].values()} == {"succeeded"}
    assert first["product_key"] == "shakar" and not first["activated"]

    # the exchange stress is measured on the committed uzex.uz sugar series, never assumed when data exists
    stress = first["stress"]
    assert (
        stress["product_key"] == "uzex:shakar:ts2" and stress["trading_days"] == showcase.STRESS_TRADING_DAYS
    )
    estimates = {e["parameter"]: e for e in first["estimates"]}
    level = estimates["price_level:shakar"]
    assert "rejected" not in level and 5_000 < level["estimate"] < 30_000  # so‘m/kg, the SIAT sugar average

    users.login(client, ["analyst"])
    scenario_run = first["runs"]["scenario"]["id"]
    run = client.get(f"{API}/simulation/runs/{scenario_run}").json()
    assert run["summary"]["showcase"] == "sugar_market"
    assert run["summary"]["parameter_set_id"] == first["parameter_set_id"]
    assert run["summary"]["calibration_run_id"] == first["calibration_run_id"]
    found = client.get(
        f"{API}/simulation/runs",
        params={"calibrated": True, "product_key": "shakar", "status": "succeeded", "limit": 2},
    ).json()["items"]
    assert {r["id"] for r in found} == {first["runs"]["scenario"]["id"], first["runs"]["baseline"]["id"]}
    # a detector evaluation on the showcase scenario adds calibrated runs: the dashboard excludes them
    evaluation = client.post(
        f"{API}/detector-evaluations",
        json={"scenario_id": run["scenario_id"], "runs": 1, "detectors": ["naive_comovement"]},
    )
    assert evaluation.status_code == 202, evaluation.text
    assert drain(engine, "simulation.detector_evaluation") == ["succeeded"]
    newest = client.get(f"{API}/simulation/runs", params={"calibrated": True, "limit": 2}).json()["items"]
    assert all("evaluation_job_id" in r["summary"] for r in newest)
    pinned = client.get(
        f"{API}/simulation/runs",
        params={"showcase": "sugar_market", "evaluation": False, "status": "succeeded", "limit": 2},
    ).json()["items"]
    assert {r["id"] for r in pinned} == {first["runs"]["scenario"]["id"], first["runs"]["baseline"]["id"]}
    made = client.get(f"{API}/simulation/runs", params={"evaluation": True, "limit": 200}).json()["items"]
    assert made and all("evaluation_job_id" in r["summary"] for r in made)

    paths = _paths(client, scenario_run)
    assert paths[0][2] == pytest.approx(level["estimate"], rel=0.15)  # the run starts at the calibrated level
    calib = client.get(f"{API}/calibration/runs/{first['calibration_run_id']}").json()
    assert calib["targets"]["snapshot_id"] == snapshot_id
    assert all(
        set(t["data_classes"]) <= {"observed_public", "aggregated_observations"}
        for t in calib["targets"]["calibration"]
    )

    second = showcase.produce(engine, user_id, **kwargs)
    assert second["parameter_set_id"] != first["parameter_set_id"]  # a new, versioned set ...
    assert second["estimates"] == first["estimates"] and second["stress"] == first["stress"]
    assert _paths(client, second["runs"]["scenario"]["id"]) == paths  # ... with the same numbers
