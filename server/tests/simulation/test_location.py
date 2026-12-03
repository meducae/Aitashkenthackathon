"""The district cost level (location_dispersion_sd): its own random stream and exact identity at 0, one-for-one
pass-through into shelf prices (independent stores and central chains), the method-of-moments estimator on
constructed variance components, recovery by a full calibration from an engine-generated narx.stat.uz-shaped
snapshot, an estimate beyond the plausible limit stated and never stored, and the cross-district CV check."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

import duckdb
import numpy as np
import pandas as pd
import pytest
from reference_snapshot import (
    NARXSTAT_WEEKS,
    engine_district_rows,
    load,
    make_current,
    register,
    with_district_rows,
)
from sqlalchemy import select
from test_calibration import WINDOWS
from test_runs_api import API, drain

from xray.contracts.simulation import DemandSpec, PopulationSpec, ScenarioSpecV1, ShockSpec
from xray.db.schema import sim
from xray.modules.simulation.calibration import msm
from xray.modules.simulation.calibration.targets import Window, district_level, level_components
from xray.modules.simulation.engine import simulate_replicate
from xray.modules.simulation.parameters import ResolvedParameters, resolve
from xray.modules.simulation.plan import compile_plan
from xray.modules.simulation.population import build_population

FIRST_DAY = NARXSTAT_WEEKS[0]
ALL_WEEKS = Window(FIRST_DAY, NARXSTAT_WEEKS[-1] + timedelta(days=6))


def _params(sd: float) -> ResolvedParameters:
    return resolve([{"name": "location_dispersion_sd", "value": sd}])


def _spec(demand: str = "constant_elasticity", **population: Any) -> ScenarioSpecV1:
    return ScenarioSpecV1(
        name="location",
        products=["x", "y"],
        start_date=FIRST_DAY,
        horizon_days=42,
        population=PopulationSpec(regions=["a", "b", "c", "d", "e"], **population),
        demand=DemandSpec(model=demand),  # type: ignore[arg-type]
        shocks=[ShockSpec(target="wholesale_price", unit="percent_change", value=8, start_day=10)],
        seed=31,
        replicates=1,
    )


def test_region_cost_levels_are_one_at_zero_and_draw_from_their_own_stream() -> None:
    spec = _spec(owners=40, branches_per_owner=[1])
    flat, spread = build_population(spec, _params(0.0), None), build_population(spec, _params(0.2), None)
    assert np.all(flat.location_mult == 1.0)  # exactly: runs made before the parameter existed are unchanged
    for name in (
        "region_idx",
        "owner_idx",
        "strategy",
        "markup_mult",
        "lam_mult",
        "lag",
        "proc_mult",
        "demand_weight",
    ):
        assert np.array_equal(getattr(flat, name), getattr(spread, name)), name  # other draws untouched
    regions = np.unique(spread.region_idx)
    assert len(regions) == 5  # every region has stores
    levels = np.array([spread.location_mult[spread.region_idx == r][0] for r in regions])
    for r, level in zip(regions, levels, strict=True):
        assert np.all(spread.location_mult[spread.region_idx == r] == level)  # one level per region
    assert float(np.mean(np.log(levels))) == pytest.approx(0.0, abs=1e-12)  # centred: geometric mean 1
    assert float(np.std(np.log(levels))) > 0.05


@pytest.mark.parametrize(
    ("chains", "demand"), [(False, "constant_elasticity"), (True, "constant_elasticity"), (False, "logit")]
)
def test_a_region_cost_level_passes_one_for_one_into_prices(chains: bool, demand: str) -> None:
    """Every cost component of a store scales with its region's level, so its regular price does on every day of the
    baseline and the scenario, and its demand does not move: constant-elasticity demand reads the price against the
    store's own reference price, which scales too, and logit shares are regional, where every independent store
    scales alike. A central chain prices uniformly: its branches carry the geometric mean of their regions' levels
    (their day-0 price is the chain's price). Under logit such a branch does gain or lose share against its region's
    independents, by design, so that case is not asserted here."""
    population: dict[str, Any] = (
        {"owners": 12, "branches_per_owner": [2, 3], "strategy_mix": {"central_chain": 1.0}}
        if chains
        else {"owners": 30, "branches_per_owner": [1]}
    )
    spec = _spec(demand, **population)
    runs = {}
    for sd in (0.0, 0.15):
        params = _params(sd)
        pop = build_population(spec, params, None)
        plan = compile_plan(spec, params, None, pop, with_baseline=True)
        runs[sd] = (pop, simulate_replicate(plan, 0, trace=True, full_state=True).trace)
    _, flat = runs[0.0]
    pop, spread = runs[0.15]
    assert flat is not None and spread is not None
    assert flat.regular is not None and spread.regular is not None
    level = pop.location_mult.copy()
    if chains:
        assert pop.chains() and any(
            np.ptp(pop.location_mult[m]) > 0 for m in pop.chains()
        )  # chains span regions
        for members in pop.chains():
            level[members] = np.exp(np.log(level[members]).mean())
    ratio = spread.regular / flat.regular  # (T, S, N, K)
    np.testing.assert_allclose(ratio, np.broadcast_to(level[None, None, :, None], ratio.shape), rtol=1e-9)
    np.testing.assert_allclose(spread.demand, flat.demand, rtol=1e-9)


def _panel(
    rng: np.random.Generator,
    *,
    sigma_l: float,
    sigma_v: float = 0.06,
    sigma_u: float = 0.03,
    districts: int = 11,
    categories: int = 12,
    weeks: int = 8,
) -> pd.DataFrame:
    """Log district averages with known components: district level L, category-specific v, weekly noise u."""
    level = rng.normal(0.0, sigma_l, districts)
    v = rng.normal(0.0, sigma_v, (categories, districts))
    a = 8.0 + 0.3 * np.arange(categories)[:, None, None] + rng.normal(0.0, 0.02, (categories, weeks, 1))
    y = a + level[None, None, :] + v[:, None, :] + rng.normal(0.0, sigma_u, (categories, weeks, districts))
    c, w, d = np.meshgrid(np.arange(categories), np.arange(weeks), np.arange(districts), indexing="ij")
    return pd.DataFrame(
        {
            "product_key": [f"c{i}" for i in c.ravel()],
            "obs_date": w.ravel(),
            "entity_id": [f"d{i}" for i in d.ravel()],
            "price_value": np.exp(y).ravel(),
        }
    )


def test_level_components_recover_known_variance_components() -> None:
    rng = np.random.default_rng(5)
    runs = [level_components(_panel(rng, sigma_l=0.04)) for _ in range(200)]
    covered = sum(p["interval"][0] <= 0.04 <= p["interval"][1] for p in runs) / len(runs)
    assert 0.90 <= covered <= 0.99  # the 95 % interval (1,000 runs: 0.948; CALIBRATION.md)
    assert float(np.mean([p["sigma"] for p in runs])) == pytest.approx(0.04, rel=0.1)
    assert float(np.mean([p["category_district_sd"] for p in runs])) == pytest.approx(0.06, rel=0.05)
    assert float(np.mean([p["week_sd"] for p in runs])) == pytest.approx(0.03, rel=0.05)
    # no common level: the interval reaches 0 nearly always, however large the category-specific part
    zero = [level_components(_panel(rng, sigma_l=0.0, sigma_v=0.09)) for _ in range(100)]
    assert sum(p["interval"][0] == 0.0 for p in zero) >= 90
    # a district seen in under half the categories is left out; too few districts: no estimate
    frame = _panel(rng, sigma_l=0.04)
    sparse = frame[(frame["entity_id"] != "d0") | frame["product_key"].isin(["c0", "c1", "c2"])]
    parts = level_components(sparse)
    assert (parts["districts_left_out"], parts["districts"]) == (1, 10) and "sigma" in parts
    few = level_components(frame[frame["entity_id"].isin(["d0", "d1", "d2"])])
    assert "sigma" not in few and few["districts"] == 3


def test_no_district_level_in_engine_made_averages_is_recovered_as_none() -> None:
    con = duckdb.connect()
    load(con)
    with_district_rows(engine_district_rows(0.0))(con)
    level = district_level(con, ALL_WEEKS)
    assert level.status == "ok" and level.extra["region_id"] == "toshkent_shahri"
    assert level.extra["interval"][0] == 0.0 and (level.value or 0.0) < 0.01
    # the store-level dispersion averaged over a district's stores is what the CV keeps
    assert level.extra["category_district_sd"] > 0.0


def test_calibration_recovers_the_district_level_an_engine_made_snapshot_was_generated_with(  # type: ignore[no-untyped-def]
    client, users, engine, tmp_path, request
) -> None:
    sigma = 0.06
    snapshot_id = register(engine, tmp_path, edit=with_district_rows(engine_district_rows(sigma)))
    request.addfinalizer(make_current(engine, snapshot_id))
    users.login(client, ["analyst"])
    resp = client.post(
        f"{API}/calibration/runs",
        json={"snapshot_id": snapshot_id, **WINDOWS, "dispersion_region_id": "toshkent_shahri"},
    )
    assert resp.status_code == 202, resp.text
    assert drain(engine, "simulation.calibration") == ["succeeded"]
    run = client.get(f"{API}/calibration/runs/{resp.json()['calibration_run_id']}").json()
    estimate = next(e for e in run["results"]["estimates"] if e["parameter"] == "location_dispersion_sd")
    assert "rejected" not in estimate and estimate["consistent"] is True
    with engine.connect() as conn:
        parameters = conn.execute(
            select(sim.parameter_sets.c.parameters).where(
                sim.parameter_sets.c.id == UUID(run["output_parameter_set_id"])
            )
        ).scalar_one()
    record = next(p for p in parameters if p["name"] == "location_dispersion_sd")
    assert record["identifiability"] == "estimated_from_data" and snapshot_id in record["source"]
    assert record["uncertainty"]["lo"] <= sigma <= record["uncertainty"]["hi"]
    assert abs(record["value"] - sigma) < 0.02
    assert record["validation"]["status"] in ("passed", "passed_low_power")
    moments = run["results"]["simulated_moments"]
    assert moments["region_id"] == "toshkent_shahri" and moments["district_level"]["status"] == "ok"
    assert moments["location_estimated"] is True and moments["location_dispersion_sd"] == record["value"]
    assert moments["stated_assumptions"] == {"markup_dispersion_sd": 0.05, "procurement_dispersion_sd": 0.03}
    assert moments["model_cv"]["replicates"] == msm.CHECK_REPLICATES
    # the engine made these averages, so the calibrated model reproduces their CV
    assert moments["target_position"] == "within" and moments["note_uz"] is None
    origins = {o["parameter"]: o for o in run["results"]["parameter_origins"]}
    assert origins["location_dispersion_sd"]["status"] == "re_estimated"
    assert origins["markup_dispersion_sd"]["status"] == "default"


def test_a_district_level_beyond_the_plausible_limit_is_stated_and_not_stored(  # type: ignore[no-untyped-def]
    client, users, engine, tmp_path
) -> None:
    snapshot_id = register(engine, tmp_path, level_sd=0.25)
    users.login(client, ["analyst"])
    resp = client.post(f"{API}/calibration/runs", json={"snapshot_id": snapshot_id, **WINDOWS})
    assert resp.status_code == 202, resp.text
    assert drain(engine, "simulation.calibration") == ["succeeded"]
    results = client.get(f"{API}/calibration/runs/{resp.json()['calibration_run_id']}").json()["results"]
    estimate = next(e for e in results["estimates"] if e["parameter"] == "location_dispersion_sd")
    assert estimate["estimate"] > msm.LOCATION_LIMIT
    assert estimate["rejected"] == [f"beyond_plausible_limit: {estimate['estimate']:.3f} > 0.15"]
    assert "ishonchli chegaradan" in estimate["note_uz"] and "ssenariy farazi" in estimate["note_uz"]
    moments = results["simulated_moments"]
    assert moments["location_estimated"] is False and moments["location_dispersion_sd"] == 0.0
    assert moments["location_note_uz"] == estimate["note_uz"]
    origins = {o["parameter"]: o for o in results["parameter_origins"]}
    assert origins["location_dispersion_sd"]["status"] == "default"


def test_the_cv_check_places_the_observed_cv_against_the_calibrated_model() -> None:
    # Tashkent city on snp_20261202T203829_f5ad28 (2026-09-28 .. 2026-11-23): median CV 0.0773 +- 0.0045 over 12
    # districts; the district level estimated from the same rows is 0.032 and their category-specific district
    # deviation 0.093. With the stated store-level assumptions and 10 stores per district the model stays far below.
    calibrated = _params(0.032)
    kwargs: dict[str, Any] = {"regions": 12, "agents_per_region": 10, "seed": 20261202, "replicates": 3}
    check = msm.cv_check(calibrated, 0.0773, 0.0045, category_district_sd=0.093, level_sd=0.032, **kwargs)
    model = check["model_cv"]
    assert check["position"] == "above" and model["replicates"] == 3
    assert model["hi"] < 0.0773 - 1.96 * 0.0045
    note = check["note_uz"]
    assert "— yuqori" in note and f"{model['hi']:.4f}" in note and "sd 0.093" in note
    assert "tuman xarajat darajasi sd 0.032" in note and "ssenariy farazi" in note
    # the reason is stated only where the decomposition shows it: a common district level the model lacks (its
    # estimate beyond the limit, so the set keeps 0) is named as such, and without a decomposition no reason is given
    flat = _params(0.0)
    common = msm.cv_check(flat, 0.0773, 0.0045, category_district_sd=0.01, level_sd=0.2, **kwargs)
    assert common["position"] == "above" and "toifaga xos" not in common["note_uz"]
    assert "umumiy narx darajasi farqi (sd 0.200)" in common["note_uz"]
    unexplained = msm.cv_check(flat, 0.0773, 0.0045, **kwargs)["note_uz"]
    assert unexplained.endswith("— yuqori.")
    inside = msm.cv_check(calibrated, model["mean"], 0.003, **kwargs)  # the same seeds: the same model range
    assert (inside["position"], inside["note_uz"]) == ("within", None)
    below = msm.cv_check(calibrated, 0.001, 0.0001, **kwargs)
    assert below["position"] == "below" and "— past" in below["note_uz"]
