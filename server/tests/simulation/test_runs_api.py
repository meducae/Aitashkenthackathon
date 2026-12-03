"""Run lifecycle through the API: scenario, validation, matched runs as a job, stored artefacts with provenance,
results, comparison, observations, consumer impact, detector cards, cancellation and failure recovery."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select, update

from xray.db.schema import ops, sim
from xray.modules.ops import jobs
from xray.modules.simulation.artifacts import object_store, open_artifact
from xray.modules.simulation.evaluation.truth_store import count_truth

API = "/api/v1"
SCENARIO: dict[str, Any] = {
    "name": "API sinov ssenariysi",
    "products": ["a", "b"],
    "start_date": "2025-01-06",
    "horizon_days": 120,
    "population": {"owners": 12, "branches_per_owner": [1, 2], "regions": ["r1", "r2"]},
    "shocks": [{"target": "wholesale_price", "unit": "percent_change", "value": 10, "start_day": 30}],
    "coordination_tests": [
        {"owners": 4, "product_key": "a", "start_day": 60, "duration_days": 10, "move_pct": 8}
    ],
    "seed": 11,
    "replicates": 2,
    "evaluation": {"missing_rate": 0.02},
}


def drain(engine, kind: str) -> list[str]:  # type: ignore[no-untyped-def]
    outcomes = []
    while (row := jobs.claim(engine, [kind])) is not None:
        outcomes.append(jobs.run_one(engine, row))
    return outcomes


@pytest.fixture()
def analyst(client, users):  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    return client


def create(client, **overrides: Any) -> dict:  # type: ignore[no-untyped-def]
    resp = client.post(f"{API}/simulation/scenarios", json={**SCENARIO, **overrides})
    assert resp.status_code == 201, resp.text
    return resp.json()


def start(client, scenario_id: str, **kw: Any) -> dict:  # type: ignore[no-untyped-def]
    resp = client.post(f"{API}/simulation/runs", json={"scenario_id": scenario_id, **kw})
    assert resp.status_code == 202, resp.text
    return resp.json()


def runs_of(client, job_id: str) -> dict[str, dict]:  # type: ignore[no-untyped-def]
    resp = client.get(f"{API}/simulation/runs", params={"job_id": job_id})
    assert resp.status_code == 200, resp.text
    return {r["role"]: r for r in resp.json()["items"]}


def test_full_run_lifecycle(analyst, engine) -> None:  # type: ignore[no-untyped-def]
    client = analyst
    scenario = create(client)
    assert scenario["evaluation"]["missing_rate"] == 0.02
    report = client.post(f"{API}/simulation/scenarios/{scenario['id']}/validate").json()
    assert report["valid"] is True
    assert any(a["name"] == "daily_price_change_frequency" for a in report["assumptions"])
    job = start(client, scenario["id"])
    assert job["kind"] == "simulation.run"
    queued = runs_of(client, job["job_id"])
    assert {r["status"] for r in queued.values()} == {"queued"}
    assert drain(engine, "simulation.run") == ["succeeded"]
    done = runs_of(client, job["job_id"])
    base, scen = done["baseline"], done["scenario"]
    assert base["status"] == scen["status"] == "succeeded"
    assert scen["paired_run_id"] == base["id"] and base["seed"] == scen["seed"]

    # provenance: the stored artefact's bytes hash to the recorded sha256 and the file is read-only
    for run in (base, scen):
        path = Path(object_store().root) / run["artifact_sha256"][:2] / run["artifact_sha256"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == run["artifact_sha256"]
        assert path.stat().st_mode & 0o222 == 0

    # the truth is in PostgreSQL, never in the artefact
    with engine.connect() as conn:
        assert count_truth(conn, scen["id"]) > 0
        art = conn.execute(select(sim.runs.c.artifact_key).where(sim.runs.c.id == scen["id"])).scalar_one()
    con = open_artifact(art)
    try:
        columns = {r[0] for r in con.execute("SELECT column_name FROM information_schema.columns").fetchall()}
        tables = {r[0] for r in con.execute("SELECT table_name FROM information_schema.tables").fetchall()}
        entities = con.execute("SELECT DISTINCT real_identity FROM obs.entities").fetchall()
        kinds = con.execute("SELECT DISTINCT data_class, price_type FROM obs.price_observations").fetchall()
    finally:
        con.close()
    assert not {"mechanism", "expected_classification"} & columns
    assert not any("truth" in t for t in tables)
    assert entities == [(False,)]
    assert kinds == [("simulation_output", "simulated")]

    results = client.get(f"{API}/simulation/runs/{scen['id']}/results").json()
    assert results["context"]["provenance"] == "simulation_output"
    assert results["context"]["dataset_id"] == f"sim:{scen['id']}"
    paths = next(t for t in results["tables"] if t["name"] == "price_paths")
    assert paths["rows"] and all(r[3] <= r[2] <= r[4] for r in paths["rows"])  # lo <= mean <= hi
    regions = next(t for t in results["tables"] if t["name"] == "region_paths")
    assert regions["rows"] and all(r[4] <= r[3] <= r[5] for r in regions["rows"])
    assert {r[1] for r in regions["rows"]} == {"r1", "r2"}
    facts = {f["name"]: f for f in results["facts"]}
    assert facts["min_price"]["value"] > 0 and facts["price_change_frequency"]["note"]

    compare = client.post(
        f"{API}/simulation/compare",
        json={"baseline_run_id": base["id"], "scenario_run_id": scen["id"], "freq": "week"},
    )
    assert compare.status_code == 200, compare.text
    diff = compare.json()["tables"][0]
    first_week = [r for r in diff["rows"] if r[0] == "a"][0]
    assert first_week[4] == pytest.approx(0.0, abs=1e-9)  # identical before the shock (common random numbers)

    page = client.get(
        f"{API}/simulation/runs/{scen['id']}/observations", params={"limit": 5, "product_key": "a"}
    )
    assert page.status_code == 200, page.text
    body = page.json()
    assert body["total"] > 0 and len(body["items"]) == 5
    assert all(
        i["entity_id"].startswith("V-") and i["data_class"] == "simulation_output" for i in body["items"]
    )

    impact = client.get(f"{API}/simulation/runs/{scen['id']}/consumer-impact", params={"group_by": "product"})
    assert impact.status_code == 200, impact.text
    assert impact.json()["context"]["provenance"] == "simulation_output"
    # intervals as data, and notes in Uzbek number style (space thousands, decimal comma, no decimals on so‘m)
    body = impact.json()
    facts = {f["name"]: f for f in body["facts"]}
    intervals = body["quality"]["coverage"]["intervals"]
    basket = intervals["fixed_basket_diff"]
    assert basket["unit"] == "so‘m" and basket["replicates"] == 2 and basket["lo"] <= basket["hi"]
    assert basket["label_uz"] == "2 replikatsiya oralig‘i"
    note = facts["fixed_basket_diff"]["note"]
    assert note.startswith("2 replikatsiya oralig‘i: ") and "." not in note.split(": ", 1)[1]
    assert "," not in note.split(": ", 1)[1]  # so‘m totals: no decimal part
    assert (
        facts["per_unit_diff"]["note"].count(",") == 2 and intervals["per_unit_diff"]["unit"] == "so‘m/birlik"
    )

    cards = client.get(f"{API}/simulation/runs/{scen['id']}/cards").json()
    detectors = {r[0] for r in cards["tables"][0]["rows"]}
    assert detectors <= {
        "exchange_weekly_sync",
        "retail_daily_sync",
        "naive_comovement",
        "daily_surveillance",
    }
    assert scen["metrics"]["detections.replicates_screened"] >= 1
    assert scen["metrics"]["wall_seconds_total"] > 0 and scen["metrics"]["process_maxrss_mb"] > 0

    params = client.get(f"{API}/simulation/parameters").json()
    assert params["data_class"] == "estimated_parameters" and params["parameters"]


def test_reads_need_market_read_and_writes_need_simulation_run(client, users) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["auditor"])
    assert client.get(f"{API}/simulation/scenarios").status_code == 200
    assert client.post(f"{API}/simulation/scenarios", json=SCENARIO).status_code == 403
    assert client.post(f"{API}/detector-evaluations", json={"scenario_id": "x"}).status_code == 403


def test_invalid_scenarios_cannot_run(analyst) -> None:  # type: ignore[no-untyped-def]
    client = analyst
    scenario = create(
        client,
        shocks=[
            {"target": "inflation", "unit": "percent_change", "value": 5, "start_day": 0, "channel": "costs"}
        ],
    )
    resp = client.post(f"{API}/simulation/runs", json={"scenario_id": scenario["id"]})
    assert resp.status_code == 422
    assert "ambiguous_unit" in resp.text


def test_cancelled_job_marks_both_runs_cancelled(analyst, engine) -> None:  # type: ignore[no-untyped-def]
    job = start(analyst, create(analyst)["id"])
    with engine.begin() as conn:
        conn.execute(update(ops.jobs).where(ops.jobs.c.id == job["job_id"]).values(cancel_requested=True))
    assert drain(engine, "simulation.run") == ["cancelled"]
    assert {r["status"] for r in runs_of(analyst, job["job_id"]).values()} == {"cancelled"}


def test_cancel_route_on_a_queued_run(analyst, engine) -> None:  # type: ignore[no-untyped-def]
    job = start(analyst, create(analyst)["id"])
    scen = runs_of(analyst, job["job_id"])["scenario"]
    resp = analyst.post(f"{API}/simulation/runs/{scen['id']}/cancel")
    assert resp.status_code == 200, resp.text
    drain(engine, "simulation.run")
    assert {r["status"] for r in runs_of(analyst, job["job_id"]).values()} == {"cancelled"}


def test_a_failed_attempt_is_recorded_and_the_retry_succeeds(analyst, engine, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from xray.modules.simulation import runs as runs_module

    real = runs_module.simulate_replicate
    calls = {"n": 0}

    def flaky(*args: Any, **kw: Any):  # type: ignore[no-untyped-def]
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("disk full")
        return real(*args, **kw)

    monkeypatch.setattr(runs_module, "simulate_replicate", flaky)
    job = start(analyst, create(analyst, replicates=1)["id"], run_detectors=False)
    assert drain(engine, "simulation.run") == ["retry"]
    failed = runs_of(analyst, job["job_id"])["scenario"]
    assert failed["status"] == "failed" and failed["error"]["type"] == "RuntimeError"
    # the simulator shows error.reason («Xato: …»): an Uzbek sentence; the type and message stay for diagnosis
    assert failed["error"]["reason"] == "Hisob xato bilan tugadi." and failed["error"]["code"] == "exception"
    assert failed["error"]["message"] == "disk full"
    with engine.begin() as conn:
        conn.execute(
            update(ops.jobs).where(ops.jobs.c.id == job["job_id"]).values(run_after=ops.jobs.c.created_at)
        )
    assert drain(engine, "simulation.run") == ["succeeded"]
    assert {r["status"] for r in runs_of(analyst, job["job_id"]).values()} == {"succeeded"}


def test_identical_seeds_store_identical_outputs(analyst, engine) -> None:  # type: ignore[no-untyped-def]
    scenario = create(analyst, replicates=1)
    first = start(analyst, scenario["id"], run_detectors=False)
    second = start(analyst, scenario["id"], run_detectors=False)
    drain(engine, "simulation.run")
    digests = []
    for job in (first, second):
        scen = runs_of(analyst, job["job_id"])["scenario"]
        with engine.connect() as conn:
            key = conn.execute(
                select(sim.runs.c.artifact_key).where(sim.runs.c.id == scen["id"])
            ).scalar_one()
        con = open_artifact(key)
        try:
            rows = con.execute(
                "SELECT * FROM sim.product_day ORDER BY replicate, product_key, day"
            ).fetchall()
            obs = con.execute(
                "SELECT entity_id, product_key, obs_date, price_value FROM obs.price_observations ORDER BY _line"
            ).fetchall()
        finally:
            con.close()
        digests.append(hashlib.sha256(repr((rows, obs)).encode()).hexdigest())
    assert digests[0] == digests[1]


def test_chain_paths_agents_and_run_filters(analyst, engine) -> None:  # type: ignore[no-untyped-def]
    spec = {
        **SCENARIO,
        "name": "Zanjir va agentlar",
        "products": ["shakar"],
        "replicates": 1,
        "horizon_days": 60,
        "coordination_tests": [],
        "population": {
            "owners": 8,
            "branches_per_owner": [2],
            "regions": ["r1", "r2"],
            "strategy_mix": {"central_chain": 1.0},
        },
        "evaluation": {"ownership_disclosed_share": 0.5},
    }
    scen = create(analyst, **spec)
    job = analyst.post(
        f"{API}/simulation/runs", json={"scenario_id": scen["id"], "run_detectors": False}
    ).json()
    assert drain(engine, "simulation.run") == ["succeeded"]
    pair = analyst.get(f"{API}/simulation/runs", params={"job_id": job["job_id"]}).json()["items"]
    run = next(r for r in pair if r["role"] == "scenario")
    base = next(r for r in pair if r["role"] == "baseline")

    results = analyst.get(f"{API}/simulation/runs/{run['id']}/results").json()
    chain = next(t for t in results["tables"] if t["name"] == "chain_paths")
    names = [c["name"] for c in chain["columns"]]
    rows = [dict(zip(names, r, strict=True)) for r in chain["rows"]]
    assert rows[0]["wholesale_index"] == pytest.approx(1.0, abs=0.05)
    for r in rows:
        parts = r["cost_procurement"] + r["cost_distribution"] + r["cost_operating"]
        assert parts == pytest.approx(r["cost_mean"], rel=1e-6)
        assert r["wholesale_index_lo"] <= r["wholesale_index"] <= r["wholesale_index_hi"]
    shock_day = next(r for r in rows if r["period"] >= "2025-02-10")  # wholesale +10 % from day 30
    assert shock_day["wholesale_index"] > rows[0]["wholesale_index"] * 1.05

    page = analyst.get(f"{API}/simulation/runs/{run['id']}/agents", params={"limit": 100}).json()
    assert page["total"] == 16 and page["data_class"] == "simulation_output"
    shown = [a for a in page["items"] if a["owner_disclosed"]]
    hidden = [a for a in page["items"] if not a["owner_disclosed"]]
    assert shown and hidden and len(page["notes_uz"]) == 2
    assert all(a["strategy"] == "central_chain" and a["markup"]["shakar"] > 0 for a in shown)
    assert all(
        a["owner_id"] is None
        and a["markup"] is None
        and a["adjustment_speed"] is None
        and a["strategy"] is None
        for a in hidden
    )
    assert all(a["entity_id"].startswith("V-") and a["active_from"] == "2025-01-06" for a in page["items"])
    by_owner: dict[str, set[float]] = {}
    for a in shown:
        by_owner.setdefault(a["owner_id"], set()).add(a["markup"]["shakar"])
    assert all(len(v) == 1 for v in by_owner.values())  # a disclosed chain's branches share the head's markup
    assert {s["field"] for s in page["sources"]} >= {"markup", "adjustment_speed", "response_lag_days"}
    region = analyst.get(f"{API}/simulation/runs/{base['id']}/agents", params={"region_id": "r1"}).json()
    assert region["role"] == "baseline" and region["total"] == sum(
        1 for a in page["items"] if a["region_id"] == "r1"
    )

    mine = analyst.get(
        f"{API}/simulation/runs", params={"product_key": "shakar", "status": "succeeded"}
    ).json()
    # other tests (the showcase) may also simulate "shakar": this pair is included, other products are not
    assert {run["id"], base["id"]} <= {r["id"] for r in mine["items"]}
    none = analyst.get(f"{API}/simulation/runs", params={"product_key": "no-such-product"}).json()
    assert none["total"] == 0 and none["items"] == []
    # the filter partitions the runs by whether their recorded parameter set came from a calibration run (another
    # test may have activated a calibrated set in this database, so the expected side is read from the run itself)
    ids = {}
    for flag in (True, False):
        found = analyst.get(
            f"{API}/simulation/runs",
            params={"calibrated": flag, "product_key": "shakar", "scenario_id": run["scenario_id"]},
        ).json()
        ids[flag] = {r["id"] for r in found["items"]}
    assert ids[True] | ids[False] == {run["id"], base["id"]} and not ids[True] & ids[False]
    if run["summary"].get("parameter_set_id") is None:
        assert ids[False] == {run["id"], base["id"]}


def test_only_the_run_owner_may_cancel(analyst, users, engine, app) -> None:  # type: ignore[no-untyped-def]
    from fastapi.testclient import TestClient

    job = start(analyst, create(analyst)["id"])
    scen = runs_of(analyst, job["job_id"])["scenario"]
    with TestClient(app) as other:
        users.login(other, ["analyst"])
        resp = other.post(f"{API}/simulation/runs/{scen['id']}/cancel")
        assert resp.status_code == 403 and "not_run_owner" in resp.text
    drain(engine, "simulation.run")
    assert {r["status"] for r in runs_of(analyst, job["job_id"]).values()} == {"succeeded"}


def test_unpaired_runs_must_share_everything_but_the_treatment() -> None:
    from xray.modules.simulation.results import comparability_differences

    spec = {"products": ["a"], "start_date": "2025-01-06", "population": {"owners": 5}, "shocks": [1]}
    run = {
        "seed": "7",
        "horizon_days": 60,
        "n_agents": 5,
        "n_products": 1,
        "parameter_set_id": None,
        "engine_version": "sim-engine.3",
        "scenario_spec": spec,
    }
    other = run | {"scenario_spec": spec | {"shocks": [2]}}
    assert comparability_differences(run, other) == []  # only the shocks differ
    changed = other | {"parameter_set_id": "x", "scenario_spec": spec | {"population": {"owners": 6}}}
    assert comparability_differences(run, changed) == ["parameter_set_id", "spec.population"]
