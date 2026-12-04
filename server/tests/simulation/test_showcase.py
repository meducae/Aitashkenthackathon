"""The calibrated sugar-market run: produced from a snapshot (the committed real reference series, without the
quarantined 2024 uzex.uz rows), the price level from the observed sugar average, an exchange stress measured when
observed exchange data exists and a labelled assumption otherwise, a pinned calibrated parameter set, virtual
districts sized by Tashkent city's calibration sample at the engine's calibrated cost levels, deterministic numbers
for the same snapshot and seed, and findable by the dashboard's run filters."""

from __future__ import annotations

from uuid import UUID

import numpy as np
import pandas as pd
import pytest
from reference_snapshot import make_current, register
from sqlalchemy import select
from test_runs_api import API, drain

from xray.contracts.simulation import ScenarioSpecV1
from xray.db.schema import iam, sim
from xray.modules.simulation import showcase
from xray.modules.simulation.parameters import resolve
from xray.modules.simulation.population import build_population


def _user(engine, users) -> UUID:  # type: ignore[no-untyped-def]
    name = users.create(["analyst"])
    with engine.connect() as conn:
        return UUID(
            str(conn.execute(select(iam.users.c.id).where(iam.users.c.username == name)).scalar_one())
        )


def _paths(client, run_id: str) -> list[list]:  # type: ignore[no-untyped-def]
    body = client.get(f"{API}/simulation/runs/{run_id}/results", params={"freq": "week"}).json()
    return next(t for t in body["tables"] if t["name"] == "price_paths")["rows"]


def test_showcase_is_calibrated_reproducible_and_findable(client, users, engine, tmp_path, request) -> None:  # type: ignore[no-untyped-def]
    snapshot_id = register(engine, tmp_path)
    # the showcase lookup lists only runs whose calibration is admissible on the current snapshot
    request.addfinalizer(make_current(engine, snapshot_id))
    user_id = _user(engine, users)
    kwargs = {
        "snapshot_id": snapshot_id,
        "replicates": 2,
        "horizon_days": 120,
        "owners": 40,  # the CLI default: about 80 stores, so each of the 11 virtual districts has some
        "log": lambda m: None,
    }
    first = showcase.produce(engine, user_id, **kwargs)
    assert {r["status"] for r in first["runs"].values()} == {"succeeded"}
    assert first["product_key"] == "shakar" and not first["activated"]

    # no observed exchange series (decision 13 quarantines the 2024 rows): the stress is a labelled assumption
    assert first["stress"] is None
    estimates = {e["parameter"]: e for e in first["estimates"]}
    level = estimates["price_level:shakar"]
    assert "rejected" not in level and 5_000 < level["estimate"] < 30_000  # so‘m/kg, the SIAT sugar average

    users.login(client, ["analyst"])
    # the dispersion target: Tashkent city's 11 districts of the narx.stat.uz-shaped block, recorded in the summary
    scen = client.get(f"{API}/simulation/runs/{first['runs']['scenario']['id']}").json()
    assert scen["summary"]["dispersion"] == {
        "region_id": "toshkent_shahri",
        "observed_districts": 11,
        "virtual_regions": 11,
        "agents_per_virtual_region": 10,
    }
    scenario_run = first["runs"]["scenario"]["id"]
    run = client.get(f"{API}/simulation/runs/{scenario_run}").json()
    assert run["summary"]["showcase"] == "sugar_market"
    assert run["calibration_admissibility"]["status"] == "admissible"
    assert run["summary"]["parameter_set_id"] == first["parameter_set_id"]
    assert run["summary"]["calibration_run_id"] == first["calibration_run_id"]
    spec = client.get(f"{API}/simulation/scenarios/{run['scenario_id']}").json()["spec"]
    # virtual districts V-1..V-11: as many as Tashkent city's calibration sample, at the calibrated cost level
    virtual = scen["summary"]["virtual_districts"]
    ids = [f"V-{i}" for i in range(1, 12)]
    assert virtual["ids"] == ids and spec["population"]["regions"] == ids
    assert (virtual["observed_region_id"], virtual["observed_districts"]) == ("toshkent_shahri", 11)
    assert virtual["location_estimated"] is True and virtual["location_dispersion_sd"] > 0
    assert "haqiqiy tumanlar emas" in virtual["note_uz"]
    logs = np.log(list(virtual["cost_levels"].values()))
    assert abs(logs.mean()) < 1e-5 and logs.std() > 0  # centred, and they differ
    # the levels stated are the engine's: rebuild the run's population from its spec and parameter set
    with engine.connect() as conn:
        records = conn.execute(
            select(sim.parameter_sets.c.parameters).where(
                sim.parameter_sets.c.id == UUID(first["parameter_set_id"])
            )
        ).scalar_one()
    pop = build_population(ScenarioSpecV1.model_validate(spec), resolve(records), None)
    assert pop.regions == tuple(ids)
    for i, name in enumerate(pop.regions):
        stores = pop.region_idx == i
        assert stores.any(), name  # every virtual district has stores
        assert pop.location_mult[stores] == pytest.approx(virtual["cost_levels"][name], abs=1e-6)
    shock = spec["shocks"][0]
    assert shock["value"] == showcase.FALLBACK_STRESS_PCT and "farazi" in shock["note"]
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

    # one unit per run: the showcase records so‘m/kg in its summary; an evaluation run records none and takes it from
    # the price level its parameter set gives sugar. Quantities follow (kg); the numbers are unchanged.
    def price_units(run_id: str) -> tuple[set[str], str]:
        tables = {
            t["name"]: t for t in client.get(f"{API}/simulation/runs/{run_id}/results").json()["tables"]
        }
        units = {c["name"]: c.get("unit") for c in tables["price_paths"]["columns"]}
        return {units["price_wavg"], units["price_wavg_lo"], units["price_p90"]}, units["sales"]

    assert "unit" not in made[0]["summary"]
    for run_id in (scenario_run, made[0]["id"]):
        assert price_units(run_id) == ({"so‘m/kg"}, "kg")
    impact = client.get(
        f"{API}/simulation/runs/{scenario_run}/consumer-impact", params={"group_by": "total"}
    ).json()
    assert {f["name"]: f["unit"] for f in impact["facts"]}["per_unit_diff"] == "so‘m/kg"
    assert impact["quality"]["coverage"]["intervals"]["per_unit_diff"]["unit"] == "so‘m/kg"
    differences = client.post(
        f"{API}/simulation/compare",
        json={
            "baseline_run_id": first["runs"]["baseline"]["id"],
            "scenario_run_id": scenario_run,
            "freq": "week",
        },
    ).json()
    units = {c["name"]: c.get("unit") for t in differences["tables"] for c in t["columns"]}
    assert units["price_baseline"] == units["diff"] == "so‘m/kg"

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


def test_observed_stress_is_per_bound_per_seller_observed_only_and_calendar_exact() -> None:
    from test_calibration import _range_db

    days = [d.date().isoformat() for d in pd.bdate_range("2024-01-01", periods=26)]
    a = [
        (d, 100.0, 110.0 * (1.1 if i >= 20 else 1.0)) for i, d in enumerate(days)
    ]  # max bound +10 % on day 20
    b = [(d, 100.0 * (1.05 if i >= 20 else 1.0), 120.0) for i, d in enumerate(days) if i != 21]
    con = _range_db({"A": a, "B": b})
    # a synthetic row of the same product never counts
    con.execute(
        "INSERT INTO obs.price_observations (dataset_id, data_class, source_id, observation_id, obs_date, freq, "
        "entity_id, product_id, product_key, spec_label, market_type, price_type, price, price_value, currency, "
        "unit, price_unit_label, reliability_state, eligible, _file_id, _line) VALUES ('syn', "
        "'synthetic_evaluation', 'x', 's1', ?, 'day', 'A', 'sugar', 'sugar', 'shakar', 'exchange', 'range_max', "
        "999, 999, 'UZS', 't', 'so‘m/t', 'accepted', true, 'f', 1)",
        [days[25]],
    )
    stress = showcase.observed_stress(con, "sugar")
    assert stress is not None
    # the midpoint of A would rise 5.2 %: the bound itself rose 10 %, and the synthetic 999 is ignored
    assert (
        stress["pct"] == pytest.approx(10.0) and stress["bound"] == "range_max" and stress["entity_id"] == "A"
    )
    assert stress["from"] == days[0] and stress["to"] == days[20] and stress["dataset_id"] == "ex"
    assert stress["calendar"].startswith("weekday_rule")
    # with fewer than STRESS_TRADING_DAYS trading days between observations there is no stress
    assert showcase.observed_stress(_range_db({"A": a[:20]}), "sugar") is None
