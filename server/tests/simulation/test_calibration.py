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
    # the 2024 uzex.uz rows are quarantined (README decision 13): without exchange data the target says so
    assert (
        targets["exchange_daily_moves"]["status"] == "insufficient"
        and targets["exchange_daily_moves"]["reason"]
    )
    assert targets["district_dispersion"]["status"] == "ok"
    assert (
        targets["usd_uzs_path"]["status"] == "insufficient" and "kamida" in targets["usd_uzs_path"]["reason"]
    )

    results = run["results"]
    estimated = {e["parameter"]: e for e in results["estimates"]}
    assert {"inflation_annual_pct", "seasonal_amplitude_pct"} <= set(estimated)
    assert "wholesale_change_prob_daily" in results["assumptions_kept"]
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
    assert results["activated"] is True and results["activation_refused"] is None
    by_name = {p["name"]: p for p in params["parameters"]}
    validated = {p["name"]: p["validation"]["status"] for p in params["parameters"] if "validation" in p}
    assert validated and set(validated.values()) <= {"passed", "passed_low_power", "not_tested"}
    assert validated["seasonal_peak_day_of_year"] == "not_tested"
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

    # a validation window without data: the estimates cannot be validated, so the set is never activated
    req = {**WINDOWS, "validation_window": {"start": "2030-01-01", "end": "2030-12-31"}}
    ref2 = client.post(
        f"{API}/calibration/runs", json={"snapshot_id": snapshot_id, "activate": True, **req}
    ).json()
    assert drain(engine, "simulation.calibration") == ["succeeded"]
    refused = client.get(f"{API}/calibration/runs/{ref2['calibration_run_id']}").json()["results"]
    assert refused["activated"] is False
    assert "inflation_annual_pct" in refused["activation_refused"]["parameters"]
    assert client.get(f"{API}/simulation/parameters").json()["id"] == sets[0]["parameter_set_id"]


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


def _range_db(series: dict[str, list[tuple[str, float, float]]], calendar: list[str] | None = None):  # type: ignore[no-untyped-def]
    import duckdb

    from xray.warehouse.contract import create_contract_tables

    con = duckdb.connect()
    create_contract_tables(con)
    con.execute(
        "INSERT INTO meta.datasets (dataset_id, source_id, label, provenance, observation_kind, rows, notes, "
        "calendar_id) VALUES ('ex', 'uzex', 'ex', 'observed_public', 'exchange_price_range', 0, '{}', ?)",
        ["ex:cal" if calendar else None],
    )
    for d in calendar or []:
        con.execute("INSERT INTO obs.trading_calendar VALUES ('ex:cal', ?, true, 'official_schedule')", [d])
    line = 0
    for entity, rows in series.items():
        for d, lo, hi in rows:
            for kind, value in (("range_min", lo), ("range_max", hi)):
                line += 1
                con.execute(
                    "INSERT INTO obs.price_observations (dataset_id, data_class, source_id, observation_id, "
                    "obs_date, freq, entity_id, product_id, product_key, spec_label, market_type, price_type, price, "
                    "price_value, currency, unit, price_unit_label, "
                    "reliability_state, eligible, _file_id, _line) VALUES ('ex', 'observed_public', 'uzex', ?, ?, "
                    "'day', ?, 'sugar', 'sugar', 'shakar', 'exchange', ?, ?, ?, 'UZS', 't', 'so‘m/t', 'accepted', "
                    "true, 'f', ?)",
                    [f"o{line}", d, entity, kind, value, value, line],
                )
    return con


def test_exchange_moves_per_bound_calendar_and_identical_series(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from datetime import date

    from xray.modules.simulation.calibration import targets

    monkeypatch.setattr(targets, "MIN_DAILY_MOVES", 1)
    days = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05", "2024-01-08"]
    a = [(days[0], 100, 110), (days[1], 99, 111), (days[2], 99, 111), (days[4], 99, 111), (days[5], 99, 111)]
    con = _range_db({"A": a, "B": list(a)})  # B publishes exactly A's bounds
    t = targets.exchange_daily_moves(con, Window(date(2024, 1, 1), date(2024, 1, 31)))
    # pairs of A: 01->02 (opposite bound moves, midpoint unchanged: a change), 02->03 (none), 03->05 skipped (04 is a
    # trading day without data), 05->08 (Friday -> Monday, consecutive weekdays, none). B duplicates A: dropped.
    assert t.n == 3 and t.value == pytest.approx(1 / 3)
    assert t.extra["pairs_across_gaps_skipped"] == 2 and t.extra["identical_series_pairs_dropped"] == 3
    assert t.extra["bound_changes"] == 2
    # with a stored calendar where 04 is a holiday, 03 -> 05 is a one-day pair
    cal = targets.exchange_daily_moves(
        _range_db({"A": a}, calendar=[d for d in days if d != "2024-01-04"]),
        Window(date(2024, 1, 1), date(2024, 1, 31)),
    )
    assert (
        cal.n == 4
        and cal.extra["pairs_across_gaps_skipped"] == 0
        and cal.extra["calendar"] == ["calendar:ex:cal"]
    )


def test_an_estimate_failing_validation_is_never_stored() -> None:
    from datetime import date

    from xray.modules.simulation.calibration.service import estimates
    from xray.modules.simulation.calibration.targets import Target
    from xray.modules.simulation.parameters import resolve

    w = Window(date(2020, 1, 1), date(2020, 12, 31))

    def moves(p: float, se: float) -> Target:
        return Target(
            "exchange_daily_moves",
            w,
            "ok",
            value=p,
            se=se,
            n=200,
            dataset_ids=["ex"],
            data_classes=["observed_public"],
            extra={"change_sd_pct": 1.0, "change_sd_se": 0.1},
        )

    missing = {
        n: Target(n, w, "insufficient")
        for n in ("monthly_price_growth", "seasonal_amplitude", "usd_uzs_path", "district_dispersion")
    }
    records, checks = estimates(
        resolve(),
        {**missing, "exchange_daily_moves": moves(0.4, 0.03)},
        {**missing, "exchange_daily_moves": moves(0.1, 0.03)},
        "2026-12-02",
        "snp",
    )
    by_name = {c["parameter"]: c for c in checks}
    assert by_name["wholesale_change_prob_daily"]["rejected"][0].startswith("validation_failed")
    assert "wholesale_change_prob_daily" not in {r["name"] for r in records}
    sd = next(r for r in records if r["name"] == "wholesale_change_sd_pct")
    assert (
        sd["validation"]["status"] == "passed"
        and sd["validation"]["validation_window"]["start"] == "2020-01-01"
    )


def test_a_pass_without_power_is_labelled_low_power() -> None:
    from xray.modules.simulation.calibration.service import _agree

    # the dev snapshot's inflation: 0.0120 log/month (SE 0.0035) against 0.00156 (SE 0.0042): |z| < 2, but the
    # test cannot tell the estimate from one eight times smaller
    weak = _agree(0.01204, 0.00347, 0.00156, 0.00415)
    assert weak["consistent"] and weak["low_power"]
    assert weak["validation_interval"][0] < 0.00156 < weak["validation_interval"][1]
    strong = _agree(0.0120, 0.0005, 0.0115, 0.0006)
    assert strong["consistent"] and not strong["low_power"]
    # the boundary: a detectable difference of exactly half the estimate is not low power; above it is
    assert not _agree(1.0, 0.0, 1.0, 0.25)["low_power"] and _agree(1.0, 0.0, 1.0, 0.26)["low_power"]
    assert _agree(0.0, 0.001, 0.0005, 0.001)["low_power"]  # nothing is detectable relative to a zero estimate
