"""Detector evaluation as a job: split seeds, stored runs, truth read only by the service, a missing-data sweep."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from test_runs_api import API, drain

from xray.db.schema import sim
from xray.modules.simulation.seeds import split_seed

SCENARIO: dict[str, Any] = {
    "name": "Baholash ssenariysi",
    "products": ["a"],
    "start_date": "2025-01-06",
    "horizon_days": 100,
    "population": {"owners": 12, "branches_per_owner": [1], "regions": ["r1"]},
    "coordination_tests": [
        {"owners": 4, "product_key": "a", "start_day": 60, "duration_days": 7, "move_pct": 8}
    ],
    "seed": 5,
    "replicates": 1,
}


def test_evaluation_job_scores_stored_runs_with_split_seeds(client, users, engine) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    scenario = client.post(f"{API}/simulation/scenarios", json=SCENARIO).json()
    resp = client.post(
        f"{API}/detector-evaluations",
        json={
            "scenario_id": scenario["id"],
            "split": "test",
            "runs": 2,
            "detectors": ["retail_daily_sync", "naive_comovement"],
            "sweep": {"field": "missing_rate", "values": [0.0, 0.3]},
        },
    )
    assert resp.status_code == 202, resp.text
    ref = resp.json()
    assert ref["kind"] == "simulation.detector_evaluation" and len(ref["evaluation_ids"]) == 2
    assert drain(engine, "simulation.detector_evaluation") == ["succeeded"]

    got = {}
    for eid in ref["evaluation_ids"]:
        body = client.get(f"{API}/detector-evaluations/{eid}").json()
        got[body["detector"]] = body
    retail = got["retail_daily_sync"]
    assert retail["status"] == "succeeded" and retail["split"] == "test"
    assert retail["data_class"] == "simulation_output" and "Sintetik" in retail["label_uz"]
    assert len(retail["run_ids"]) == 8  # 2 values x 2 seeds x (scenario + baseline)
    holdout = retail["params"]["holdout"]
    assert holdout["held_out"] == "seeds" and holdout["previous_test_evaluations"] == 0
    assert "planned_event_design" in holdout["same_across_splits"]
    values = [v["value"] for v in retail["metrics"]["by_value"]]
    assert values == [0.0, 0.3]
    clean = retail["metrics"]["by_value"][0]["scenario"]
    assert clean["independent_runs"] == 2 and clean["samples"] >= 2
    assert clean["recall_at_20"]["denominator"] == 2 and clean["recall_at_20"]["numerator"] == 2
    assert clean["precision_at_5"]["denominator"] == 10
    baseline = retail["metrics"]["by_value"][0]["baseline"]
    assert baseline["targets"] == 0  # the matched baseline has no coordination

    with engine.connect() as conn:
        seeds = {
            int(s)
            for s in conn.execute(
                select(sim.runs.c.seed).where(sim.runs.c.id.in_(retail["run_ids"]))
            ).scalars()
        }
    assert seeds == {split_seed(5, "test", 0), split_seed(5, "test", 1)}
    assert not seeds & {split_seed(5, "development", i) for i in range(2)}

    listed = client.get(f"{API}/detector-evaluations").json()
    assert {i["id"] for i in listed["items"]} >= set(ref["evaluation_ids"])


def test_unknown_detectors_and_out_of_range_sweeps_are_rejected(client, users) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    scenario = client.post(f"{API}/simulation/scenarios", json=SCENARIO).json()
    bad = client.post(
        f"{API}/detector-evaluations", json={"scenario_id": scenario["id"], "detectors": ["oracle"]}
    )
    assert bad.status_code == 422
    sweep = {"field": "parameter", "parameter": "markup_dispersion_sd", "values": [99.0]}
    bad = client.post(f"{API}/detector-evaluations", json={"scenario_id": scenario["id"], "sweep": sweep})
    assert bad.status_code == 422
    bad = client.post(
        f"{API}/detector-evaluations",
        json={"scenario_id": scenario["id"], "sweep": {"field": "missing_rate", "values": [0.9]}},
    )
    assert bad.status_code == 422
