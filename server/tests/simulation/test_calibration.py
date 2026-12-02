"""Calibration against the committed real reference series: observed classes only, independent windows, direct
estimates with validation, simulated moments with several plausible sets, assumptions kept where data is thin."""

from __future__ import annotations

from typing import Any

import pytest
from reference_snapshot import register
from test_runs_api import API, drain

from xray.modules.ops import jobs
from xray.modules.simulation.calibration.targets import Window, all_targets

WINDOWS: dict[str, Any] = {
    "calibration_window": {"start": "2016-01-01", "end": "2021-12-31"},
    "validation_window": {"start": "2022-01-01", "end": "2026-12-31"},
    "target_windows": {
        "exchange_daily_moves": {
            "calibration_window": {"start": "2024-01-01", "end": "2024-06-30"},
            "validation_window": {"start": "2024-07-01", "end": "2024-12-31"},
        },
        "district_dispersion": {
            "calibration_window": {"start": "2026-11-01", "end": "2026-11-20"},
            "validation_window": {"start": "2026-11-21", "end": "2026-12-31"},
        },
        "usd_uzs_path": {
            "calibration_window": {"start": "2024-07-08", "end": "2024-07-09"},
            "validation_window": {"start": "2024-07-10", "end": "2024-07-31"},
        },
    },
}


def test_targets_ignore_synthetic_series(tmp_path) -> None:  # type: ignore[no-untyped-def]
    import duckdb
    from reference_snapshot import load

    clean, poisoned = duckdb.connect(), duckdb.connect()
    load(clean)
    load(poisoned, poison=True)
    w = Window(__import__("datetime").date(2016, 1, 1), __import__("datetime").date(2021, 12, 31))
    a = {t.name: t for t in all_targets(clean, w)}
    b = {t.name: t for t in all_targets(poisoned, w)}
    assert a["monthly_price_growth"].value == b["monthly_price_growth"].value
    assert b["monthly_price_growth"].data_classes == ["observed_public"]
    assert b["monthly_price_growth"].dataset_ids == ["siat_3780"]


def test_calibration_run_end_to_end(client, users, engine, tmp_path) -> None:  # type: ignore[no-untyped-def]
    snapshot_id = register(engine, tmp_path, poison=True)
    users.login(client, ["analyst"])
    resp = client.post(
        f"{API}/calibration/runs", json={"snapshot_id": snapshot_id, "activate": True, **WINDOWS}
    )
    assert resp.status_code == 202, resp.text
    ref = resp.json()
    assert drain(engine, "simulation.calibration") == ["succeeded"]
    run = client.get(f"{API}/calibration/runs/{ref['calibration_run_id']}").json()
    # a repeated job for the same run never executes it twice (no second set of parameter sets)
    with engine.begin() as conn:
        jobs.enqueue(
            conn, "simulation.calibration", {"calibration_run_id": ref["calibration_run_id"]}, max_attempts=1
        )
    assert drain(engine, "simulation.calibration") == ["failed"]
    again = client.get(f"{API}/calibration/runs/{ref['calibration_run_id']}").json()
    assert again["status"] == "succeeded" and again["results"] == run["results"]
    assert run["status"] == "succeeded" and run["data_class"] == "estimated_parameters"

    targets = {t["name"]: t for t in run["targets"]["calibration"]}
    for t in run["targets"]["calibration"] + run["targets"]["validation"]:
        assert set(t["data_classes"]) <= {"observed_public"}  # the poisoned synthetic copy never enters
    assert targets["monthly_price_growth"]["status"] == "ok"
    assert targets["seasonal_amplitude"]["status"] == "ok"
    assert targets["exchange_daily_moves"]["status"] == "ok"
    assert targets["district_dispersion"]["status"] == "ok"
    assert (
        targets["usd_uzs_path"]["status"] == "insufficient" and "kamida" in targets["usd_uzs_path"]["reason"]
    )

    results = run["results"]
    estimated = {e["parameter"]: e for e in results["estimates"]}
    assert {"inflation_annual_pct", "seasonal_amplitude_pct", "wholesale_change_prob_daily"} <= set(estimated)
    assert all("consistent" in e for e in estimated.values())
    assert "fx_vol_daily_pct" in results["assumptions_kept"]  # no usable CBU history: stays an assumption
    assert any(
        "chastotasi" in n for n in results["notes_uz"]
    )  # daily price-change frequency is not calibrated

    sets = results["parameter_sets"]
    assert sets and sets[0]["best"]
    msm = results["simulated_moments"]
    assert msm["plausible_count"] >= 1 and len(sets) >= 1

    params = client.get(f"{API}/simulation/parameters").json()
    assert params["id"] == sets[0]["parameter_set_id"] and params["status"] == "active"
    by_name = {p["name"]: p for p in params["parameters"]}
    assert by_name["inflation_annual_pct"]["identifiability"] == "estimated_from_data"
    assert snapshot_id in by_name["inflation_annual_pct"]["source"]
    assert by_name["markup_dispersion_sd"]["identifiability"] == "unidentified"
    assert (
        by_name[
            "daily_price_change_frequency"
            if "daily_price_change_frequency" in by_name
            else "adjustment_speed_dispersion"
        ]["identifiability"]
        == "scenario_assumption"
    )

    # a run created now records the active set; the set's values reach the engine
    scenario = client.post(
        f"{API}/simulation/scenarios",
        json={
            "name": "Kalibrlangan",
            "products": ["a"],
            "start_date": "2025-01-06",
            "horizon_days": 30,
            "population": {"owners": 6},
            "replicates": 1,
        },
    ).json()
    job = client.post(
        f"{API}/simulation/runs", json={"scenario_id": scenario["id"], "run_detectors": False}
    ).json()
    runs = client.get(f"{API}/simulation/runs", params={"job_id": job["job_id"]}).json()["items"]
    assert {r["summary"]["parameter_set_id"] for r in runs} == {sets[0]["parameter_set_id"]}
    assert drain(engine, "simulation.run") == ["succeeded"]


@pytest.mark.parametrize(
    "windows",
    [
        {
            "calibration_window": {"start": "2020-01-01", "end": "2022-12-31"},
            "validation_window": {"start": "2022-06-01", "end": "2023-12-31"},
        },
        {
            "calibration_window": {"start": "2020-01-01", "end": "2020-12-31"},
            "validation_window": {"start": "2021-01-01", "end": "2021-12-31"},
            "target_windows": {
                "district_dispersion": {
                    "calibration_window": {"start": "2026-11-01", "end": "2026-11-20"},
                    "validation_window": {"start": "2026-11-15", "end": "2026-12-31"},
                }
            },
        },
    ],
)
def test_overlapping_windows_are_rejected(client, users, engine, tmp_path, windows) -> None:  # type: ignore[no-untyped-def]
    snapshot_id = register(engine, tmp_path)
    users.login(client, ["analyst"])
    resp = client.post(f"{API}/calibration/runs", json={"snapshot_id": snapshot_id, **windows})
    assert resp.status_code == 422
