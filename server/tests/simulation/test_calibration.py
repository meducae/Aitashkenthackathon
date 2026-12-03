"""Calibration against the committed real reference series: observed classes only, independent windows, direct
estimates with validation, simulated moments with several plausible sets, assumptions kept where data is thin."""

from __future__ import annotations

from typing import Any

import pytest
from reference_snapshot import make_current, register
from test_runs_api import API, drain

from xray.modules.ops import jobs
from xray.modules.simulation.calibration.service import clean_base, kept_records
from xray.modules.simulation.calibration.targets import Window, all_targets
from xray.modules.simulation.parameters import ASSUMPTION_SOURCE, DEFAULTS_BY_NAME, with_estimate

OLD_SNAPSHOT = "snp_20261202T091450_8f95ab"  # a build that still admitted the 2024 uzex.uz rows

WINDOWS: dict[str, Any] = {
    "calibration_window": {"start": "2016-01-01", "end": "2021-12-31"},
    "validation_window": {"start": "2022-01-01", "end": "2026-12-31"},
    "target_windows": {
        "exchange_daily_moves": {
            "calibration_window": {"start": "2024-01-01", "end": "2024-06-30"},
            "validation_window": {"start": "2024-07-01", "end": "2024-12-31"},
        },
        "district_dispersion": {  # the constructed narx.stat.uz-shaped weeks (reference_snapshot)
            "calibration_window": {"start": "2026-09-28", "end": "2026-10-25"},
            "validation_window": {"start": "2026-10-26", "end": "2026-11-30"},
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


def _stale(name: str, value: float) -> dict[str, Any]:
    return with_estimate(
        name,
        value,
        source=f"{OLD_SNAPSHOT}: uzex_monitoring (observed_public)",
        method="previous calibration",
        calibration_date="2026-12-02",
    )


def _activate_stale_set(engine) -> None:  # type: ignore[no-untyped-def]
    """An active set from an older build: its exchange estimates rest on rows decision 13 no longer admits."""
    from sqlalchemy import select, update

    from xray.core.ids import uuid7
    from xray.db.schema import iam, sim

    level = {
        **_stale("price_level", 12000.0),
        "name": "price_level:shakar_old",
        "identifiability": "directly_observed",
    }
    with engine.begin() as conn:
        user = conn.execute(select(iam.users.c.id).limit(1)).scalar_one()
        conn.execute(
            update(sim.parameter_sets).where(sim.parameter_sets.c.status == "active").values(status="retired")
        )
        conn.execute(
            sim.parameter_sets.insert().values(
                id=uuid7(),
                name="Eski kalibrlash (2024 birja qatorlari)",
                version=1,
                status="active",
                parameters=[
                    _stale("wholesale_change_prob_daily", 0.4478),
                    _stale("wholesale_change_sd_pct", 1.2788),
                    level,
                ],
                created_by=user,
            )
        )


def test_calibration_run_end_to_end(client, users, engine, tmp_path, request) -> None:  # type: ignore[no-untyped-def]
    snapshot_id = register(engine, tmp_path, poison=True)
    # the active set is used only while its calibration is admissible on the current snapshot
    request.addfinalizer(make_current(engine, snapshot_id))
    users.login(client, ["analyst"])
    _activate_stale_set(engine)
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
        # observed classes only (narx.stat.uz is aggregated_observations): the poisoned synthetic copy never enters
        assert set(t["data_classes"]) <= {"observed_public", "aggregated_observations"}
    # every cited target is pinned to the files and rows it read; on its own snapshot the run is admissible
    cited = [t for t in run["targets"]["calibration"] + run["targets"]["validation"] if t["status"] == "ok"]
    assert cited and run["targets"]["levels"] == []
    for t in cited:
        assert {p["dataset_id"] for p in t["pins"]} == set(t["dataset_ids"])
    assert all("pins" not in t for t in run["targets"]["calibration"] if t["status"] != "ok")
    verdict = run["admissibility"]
    assert verdict["status"] == "admissible" and verdict["targets_checked"] == len(cited)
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

    # decision 13: the previous active set's exchange estimates (another build) are not inherited
    origins = {o["parameter"]: o for o in results["parameter_origins"]}
    for name in ("wholesale_change_prob_daily", "wholesale_change_sd_pct", "price_level:shakar_old"):
        assert origins[name]["status"] == "default" and "13-qaror" in origins[name]["reason_uz"]
        assert OLD_SNAPSHOT in origins[name]["not_inherited_source"]
    assert origins["inflation_annual_pct"]["status"] == "re_estimated"
    assert snapshot_id in origins["inflation_annual_pct"]["source"]
    assert origins["markup_dispersion_sd"]["status"] == "re_estimated"
    assert origins["fx_vol_daily_pct"] == {
        "parameter": "fx_vol_daily_pct",
        "status": "default",
        "label_uz": "ro‘yxatning boshlang‘ich qiymati",
        "source": ASSUMPTION_SOURCE,
    }

    sets = results["parameter_sets"]
    assert sets and sets[0]["best"]
    msm = results["simulated_moments"]
    # no stated region: the region with the most districts (15, ties by id), one virtual region per district up to
    # PopulationSpec's 14; the target never pools the 206 districts nationwide
    assert targets["district_dispersion"]["extra"]["region_id"] == "r01"
    assert (msm["region_id"], msm["observed_districts"], msm["virtual_regions"]) == ("r01", 15, 14)
    assert msm["plausible_count"] >= 1 and len(sets) >= 1
    # the grid's reach is recorded and covers this target
    assert msm["target_position"] == "within"
    assert msm["attainable_cv"][0] <= targets["district_dispersion"]["value"] <= msm["attainable_cv"][1]

    params = client.get(f"{API}/simulation/parameters").json()
    assert params["id"] == sets[0]["parameter_set_id"] and params["status"] == "active"
    assert params["calibration_admissibility"]["status"] == "admissible"
    assert results["activated"] is True and results["activation_refused"] is None
    by_name = {p["name"]: p for p in params["parameters"]}
    validated = {p["name"]: p["validation"]["status"] for p in params["parameters"] if "validation" in p}
    assert validated and set(validated.values()) <= {"passed", "passed_low_power", "not_tested"}
    assert validated["seasonal_peak_day_of_year"] == "not_tested"
    assert by_name["inflation_annual_pct"]["identifiability"] == "estimated_from_data"
    assert snapshot_id in by_name["inflation_annual_pct"]["source"]
    assert by_name["markup_dispersion_sd"]["identifiability"] == "unidentified"
    for name in ("wholesale_change_prob_daily", "wholesale_change_sd_pct"):
        default = DEFAULTS_BY_NAME[name]
        assert by_name[name]["value"] == default.value and by_name[name]["source"] == ASSUMPTION_SOURCE
        assert by_name[name]["identifiability"] == "scenario_assumption"
        assert by_name[name]["origin"]["status"] == "default"
    assert "price_level:shakar_old" not in by_name  # the general price level applies
    assert by_name["inflation_annual_pct"]["origin"]["status"] == "re_estimated"
    assert len(params["parameters"]) > 20 and all("origin" in p for p in params["parameters"])
    assert "umumiy price_level" in origins["price_level:shakar_old"]["reason_uz"]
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


def test_only_estimates_of_this_snapshot_are_inherited_and_each_record_states_its_origin() -> None:
    now = "snp_now"
    same = with_estimate(
        "fx_vol_daily_pct",
        0.9,
        source=f"{now}: cbu_usd (observed_public)",
        method="m",
        calibration_date="2026-12-02",
    )
    assumption = {
        **DEFAULTS_BY_NAME["cost_share_procurement"].record(),
        "value": 0.5,
        "source": "Tahlilchi farazi",
    }
    level = {
        **_stale("price_level", 12000.0),
        "name": "price_level:shakar_old",
        "identifiability": "directly_observed",
    }
    stale = _stale("wholesale_change_prob_daily", 0.4478)
    base, origins = clean_base([stale, same, assumption, level], "set-1", now)
    # another snapshot's estimate: the registry default, with the reason and the source it did not take
    assert base["wholesale_change_prob_daily"] == DEFAULTS_BY_NAME["wholesale_change_prob_daily"].value
    o = origins["wholesale_change_prob_daily"]
    assert o["status"] == "default" and o["source"] == ASSUMPTION_SOURCE and "13-qaror" in o["reason_uz"]
    assert o["not_inherited_source"] == stale["source"]
    assert base.product_levels == {} and origins["price_level:shakar_old"]["status"] == "default"
    # this snapshot's estimate and a stated assumption carry over with their sources
    assert base["fx_vol_daily_pct"] == 0.9 and origins["fx_vol_daily_pct"]["status"] == "inherited"
    assert origins["fx_vol_daily_pct"]["source"] == same["source"]
    assert (
        base["cost_share_procurement"] == 0.5 and origins["cost_share_procurement"]["status"] == "inherited"
    )
    assert origins["markup_dispersion_sd"]["status"] == "default"
    # no active set: every record is the registry default
    fresh, fresh_origins = clean_base(None, None, now)
    assert {o["status"] for o in fresh_origins.values()} == {"default"} and fresh["fx_vol_daily_pct"] == 0.25

    # this run re-estimated inflation and rejected its own fx estimate: the inherited fx estimate is dropped too
    kept, kept_origins = kept_records(
        base, origins, {"inflation_annual_pct"}, {"fx_vol_daily_pct": ["validation_failed: |z| = 3.1 > 2"]}
    )
    by = {r["name"]: r for r in kept}
    assert "inflation_annual_pct" not in by and "inflation_annual_pct" not in kept_origins
    assert by["fx_vol_daily_pct"]["value"] == DEFAULTS_BY_NAME["fx_vol_daily_pct"].value
    fx = by["fx_vol_daily_pct"]["origin"]
    assert fx["status"] == "default" and "validation_failed" in fx["reason_uz"]
    assert fx["not_inherited_source"] == same["source"]
    assert by["cost_share_procurement"]["origin"]["status"] == "inherited"
    assert (
        "price_level:shakar_old" not in by and kept_origins["price_level:shakar_old"]["status"] == "default"
    )
    assert all(r["origin"]["status"] in ("default", "inherited") for r in kept)


def test_district_dispersion_is_within_one_region_of_a_narxstat_shaped_snapshot() -> None:
    """14 regions, 206 districts, two price types: the CV is taken across one region's districts, never nationwide;
    the population for the simulated moment stays inside PopulationSpec's limits by construction."""
    from datetime import date

    import duckdb
    import numpy as np
    from reference_snapshot import NARXSTAT_DISTRICTS, load

    from xray.contracts.simulation import PopulationSpec
    from xray.modules.simulation.calibration import msm
    from xray.modules.simulation.calibration.targets import district_dispersion

    con = duckdb.connect()
    load(con)
    window = Window(date(2026, 9, 28), date(2026, 11, 30))
    assert len(NARXSTAT_DISTRICTS) == 14 and sum(NARXSTAT_DISTRICTS.values()) == 206
    stated = district_dispersion(con, window, "toshkent_shahri")
    assert stated.status == "ok" and stated.extra["region_id"] == "toshkent_shahri"
    assert stated.extra["region_stated"] is True and stated.extra["districts"] == 11
    assert stated.extra["regions_available"] == 14 and stated.extra["districts_total"] == 206
    # recomputed by hand: median over product-weeks of the CV across Tashkent city's districts
    frame = con.execute(
        "SELECT product_key, obs_date, region_id, price_value FROM obs.price_observations "
        "WHERE price_type = 'district_average'"
    ).df()
    city = frame[frame["region_id"] == "toshkent_shahri"]
    cvs = [
        np.std(g, ddof=1) / np.mean(g) for _, g in city.groupby(["product_key", "obs_date"])["price_value"]
    ]
    assert stated.value == pytest.approx(float(np.median(cvs))) and stated.value < 0.03
    pooled = [
        np.std(g, ddof=1) / np.mean(g) for _, g in frame.groupby(["product_key", "obs_date"])["price_value"]
    ]
    assert float(np.median(pooled)) > 0.3  # what pooling the 206 districts would have measured
    # no stated region: the most districts, ties by id; an unknown region is insufficient with the reason
    chosen = district_dispersion(con, window)
    assert (chosen.extra["region_id"], chosen.extra["districts"], chosen.extra["region_stated"]) == (
        "r01",
        15,
        False,
    )
    missing = district_dispersion(con, window, "nowhere")
    assert missing.status == "insufficient" and "nowhere" in (missing.reason or "")
    # the population of the simulated moment: one virtual region per district up to the contract's limits
    assert (msm.MAX_REGIONS, msm.MAX_OWNERS) == (14, 2000)
    for districts, agents, expected in (
        (206, 10, (14, 10)),
        (11, 10, (11, 10)),
        (15, 100, (14, 100)),
        (2, 10, (3, 10)),
    ):
        regions, per_region = msm.population_size(districts, agents)
        assert (regions, per_region) == expected
        PopulationSpec(owners=regions * per_region, regions=[f"d{i}" for i in range(regions)])


def test_the_grid_stops_at_plausible_limits_and_says_when_a_target_is_beyond_its_reach() -> None:
    from xray.modules.simulation.calibration import msm
    from xray.modules.simulation.parameters import resolve

    assert (max(msm.MARKUP_GRID), max(msm.PROCUREMENT_GRID)) == (
        0.5,
        0.15,
    )  # the stated limits (CALIBRATION.md)
    # Tashkent city's 12 districts, 10 stores per district average: the narx.stat.uz target on the shared snapshot
    # snp_20261202T203829_f5ad28 (all categories, 2026-09-28 .. 2026-11-23) was a median CV of 0.0773 +- 0.0045
    grid = msm.grid_search(resolve(), 0.0773, 0.0045, regions=12, agents_per_region=10, seed=20261202)
    position = msm.target_position(grid, 0.0773, 0.0045, agents_per_region=10)
    lo, hi = position["attainable_cv"]
    assert position["position"] == "above" and msm.plausible_sets(grid) == []
    assert (lo, hi) == (min(p.moment for p in grid), max(p.moment for p in grid))
    assert hi < 0.0773 - 1.96 * 0.0045  # beyond the reach by more than the target's own error
    note = position["note_uz"]
    assert "oraliqdan yuqori" in note and f"{hi:.4f}" in note and "10 ta savdo nuqtasi" in note
    assert "ssenariy farazi" in note and "joylashuv" in note
    # a target inside the reach is within it, with plausible points and no note
    inside = msm.grid_search(
        resolve(),
        0.03,
        0.003,
        regions=12,
        agents_per_region=10,
        seed=20261202,
        markup_grid=(0.2,),
        procurement_grid=(0.0, 0.1, 0.15),
    )
    assert msm.target_position(inside, 0.03, 0.003, agents_per_region=10)["position"] == "within"
    assert msm.target_position(inside, 0.03, 0.003, agents_per_region=10)["note_uz"] is None
    assert msm.plausible_sets(inside)


def test_a_calibration_whose_target_is_beyond_the_reach_says_so_and_keeps_the_assumptions(  # type: ignore[no-untyped-def]
    client, users, engine, tmp_path
) -> None:
    snapshot_id = register(
        engine, tmp_path, district_sd=0.25
    )  # districts far more dispersed than the model reaches
    users.login(client, ["analyst"])
    resp = client.post(f"{API}/calibration/runs", json={"snapshot_id": snapshot_id, **WINDOWS})
    assert resp.status_code == 202, resp.text
    assert drain(engine, "simulation.calibration") == ["succeeded"]
    run = client.get(f"{API}/calibration/runs/{resp.json()['calibration_run_id']}").json()
    moments = run["results"]["simulated_moments"]
    assert moments["target_position"] == "above" and moments["plausible_count"] == 0
    assert moments["attainable_cv"][1] < moments["target"]["value"]
    assert "oraliqdan yuqori" in moments["note_uz"] and "baholanmadi" in moments["note_uz"]
    (only,) = run["results"]["parameter_sets"]  # no grid point stored as an estimate, never an edge value
    assert only["markup_dispersion_sd"] is None and only["procurement_dispersion_sd"] is None
    origins = {o["parameter"]: o for o in run["results"]["parameter_origins"]}
    assert origins["markup_dispersion_sd"]["status"] != "re_estimated"
    assert origins["procurement_dispersion_sd"]["status"] != "re_estimated"
