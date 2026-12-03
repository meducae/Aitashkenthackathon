"""Admissibility of a calibration on the current snapshot (decision 13 on stored runs and parameter sets).

A cited source without rows in its target's window makes the calibration inadmissible; the same sources with other
files or rows make it stale ("eskirgan kalibrlash"); the same pins keep it admissible. Calibrated listings, the
showcase lookup, the active parameter set and new runs follow the verdict."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID

import duckdb
import pytest
from reference_snapshot import NARXSTAT_DATASET, current, register
from sqlalchemy import func, select, update
from test_runs_api import API, SCENARIO

from xray.core.ids import uuid7
from xray.db.schema import iam, sim
from xray.modules.simulation.calibration import admissibility
from xray.modules.simulation.calibration.targets import (
    DISTRICT_TARGETS,
    TARGETS,
    Window,
    all_targets,
    price_level,
)
from xray.modules.simulation.parameters import DEFAULTS, with_estimate

SIAT_FILE = "siat-3780-2026-11-16.csv"
SHA = "a" * 64
CAL = Window(date(2016, 1, 1), date(2021, 12, 31))
DISTRICTS = Window(date(2026, 9, 28), date(2026, 10, 25))
LEVEL = "siat:001"
SIAT_CITED = {"monthly_price_growth", "seasonal_amplitude", f"price_level:{LEVEL}"}

Edit = Callable[[duckdb.DuckDBPyConnection], None]


def _files(sha: str) -> Edit:
    def edit(con: duckdb.DuckDBPyConnection) -> None:
        con.execute(
            "INSERT INTO meta.source_files VALUES (?, 'siat_3780', ?, ?, 1, 1, '[]', 'utf-8', NULL)",
            [SIAT_FILE, SIAT_FILE, sha],
        )

    return edit


def _both(*edits: Edit) -> Edit:
    def edit(con: duckdb.DuckDBPyConnection) -> None:
        for e in edits:
            e(con)

    return edit


def _drop_one_siat_month(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        "DELETE FROM obs.price_observations WHERE dataset_id = 'siat_3780' AND product_key = ? AND obs_date = ?",
        [LEVEL, date(2018, 5, 1)],
    )


def _quarantine_districts(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("DELETE FROM obs.price_observations WHERE dataset_id = ?", [NARXSTAT_DATASET])


def _snapshot(engine, tmp_path: Path, name: str, edit: Edit) -> tuple[str, Path]:  # type: ignore[no-untyped-def]
    folder = tmp_path / name
    folder.mkdir()
    return register(engine, folder, edit=edit), folder / "reference.duckdb"


def _cited_records(path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The calibration-window targets and one price level of a snapshot, pinned as execute_calibration stores them."""
    con = duckdb.connect(str(path), read_only=True)
    try:
        targets = [t.record() for t in all_targets(con, CAL, {"district_dispersion": DISTRICTS})]
        level = [price_level(con, LEVEL, CAL).record()]
        return admissibility.with_pins(con, targets), admissibility.with_pins(con, level)
    finally:
        con.close()


def _calibration(  # type: ignore[no-untyped-def]
    engine,
    snapshot_id: str,
    records: list[dict[str, Any]],
    levels: list[dict[str, Any]],
    *,
    input_set: UUID | None = None,
    parameters: list[dict[str, Any]] | None = None,
) -> tuple[str, UUID]:
    """A succeeded calibration run with its stored target records and one parameter set."""
    with engine.begin() as conn:
        user = conn.execute(select(iam.users.c.id).limit(1)).scalar_one()
        version = int(
            conn.execute(select(func.coalesce(func.max(sim.parameter_sets.c.version), 0))).scalar_one()
        )
        run_id, set_id = uuid7(), uuid7()
        conn.execute(
            sim.calibration_runs.insert().values(
                id=run_id,
                method="test",
                targets={
                    "snapshot_id": snapshot_id,
                    "calibration": records,
                    "validation": [],
                    "levels": levels,
                },
                input_parameter_set_id=input_set,
                windows={},
                results={},
                status="running",
                created_by=user,
            )
        )
        conn.execute(
            sim.parameter_sets.insert().values(
                id=set_id,
                name=f"Sinov kalibrlash {version + 1}",
                version=version + 1,
                status="draft",
                parameters=parameters if parameters is not None else [p.record() for p in DEFAULTS],
                calibration_run_id=run_id,
                created_by=user,
            )
        )
        conn.execute(
            update(sim.calibration_runs)
            .where(sim.calibration_runs.c.id == run_id)
            .values(status="succeeded", output_parameter_set_id=set_id)
        )
    return str(run_id), set_id


def _verdict(engine, snapshot_id: str | None, run_id: str) -> admissibility.Admissibility:  # type: ignore[no-untyped-def]
    with current(engine, snapshot_id), engine.connect() as conn:
        return admissibility.calibration_admissibility(conn, run_id)


@pytest.fixture(scope="module")
def pinned(engine, users, tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    """Snapshot A (the calibration's own), a calibration on it, and rebuilt snapshots: identical, the SIAT file
    re-issued with another sha256, one SIAT month dropped, the district dataset quarantined. Shared by the module's
    tests, which only read them (snapshots are immutable; each test makes its own further calibrations)."""
    users.create(["analyst"])
    tmp_path = tmp_path_factory.mktemp("admissibility")
    a_id, a_path = _snapshot(engine, tmp_path, "a", _files(SHA))
    records, levels = _cited_records(a_path)
    run_id, set_id = _calibration(engine, a_id, records, levels)
    return {
        "a": a_id,
        "run_id": run_id,
        "set_id": set_id,
        "records": records,
        "levels": levels,
        "same": _snapshot(engine, tmp_path, "same", _files(SHA))[0],
        "resha": _snapshot(engine, tmp_path, "resha", _files("b" * 64))[0],
        "fewer": _snapshot(engine, tmp_path, "fewer", _both(_files(SHA), _drop_one_siat_month))[0],
        "gone": _snapshot(engine, tmp_path, "gone", _both(_files(SHA), _quarantine_districts))[0],
    }


def test_every_cited_target_is_pinned_on_exactly_the_rows_it_read(pinned: dict[str, Any]) -> None:
    ok = [r for r in [*pinned["records"], *pinned["levels"]] if r["status"] == "ok"]
    assert {r["name"] for r in ok} == SIAT_CITED | set(DISTRICT_TARGETS)
    for r in ok:
        assert {p["dataset_id"] for p in r["pins"]} == set(r["dataset_ids"])
        assert all(p["rows"] > 0 for p in r["pins"])
    pins = {r["name"]: r["pins"] for r in ok}
    assert (
        pins["monthly_price_growth"][0]["sha256"] == SHA
        and pins["monthly_price_growth"][0]["file_id"] == SIAT_FILE
    )
    # the district target read one region's districts (r01: 15 districts x 3 products x 4 weeks), never all 206
    assert pins["district_dispersion"] == [
        {
            "dataset_id": NARXSTAT_DATASET,
            "file_id": "narxstat-shaped (constructed)",
            "sha256": None,
            "rows": 180,
        }
    ]
    assert pins["district_level"] == pins["district_dispersion"]  # the same region's rows, both read in full
    insufficient = [r for r in pinned["records"] if r["status"] != "ok"]
    assert insufficient and all("pins" not in r for r in insufficient)  # no number from them: nothing cited


def test_every_target_has_a_selection() -> None:
    for name in [*TARGETS, f"price_level:{LEVEL}"]:
        record = {"name": name, "window": {"start": "2020-01-01", "end": "2020-12-31"}, "extra": {}}
        assert admissibility.selection(record, "any") is not None, name


def test_same_pins_on_a_rebuilt_snapshot_are_admissible(engine, pinned: dict[str, Any]) -> None:  # type: ignore[no-untyped-def]
    verdict = _verdict(engine, pinned["same"], pinned["run_id"])
    assert verdict.status == "admissible" and verdict.sources_admissible and verdict.problems == []
    assert verdict.targets_checked == 5
    assert (verdict.calibration_snapshot_id, verdict.current_snapshot_id) == (pinned["a"], pinned["same"])
    own = _verdict(engine, pinned["a"], pinned["run_id"])  # on its own snapshot: nothing to compare
    assert own.status == "admissible" and own.problems == []


def test_changed_files_or_rows_make_it_stale(engine, pinned: dict[str, Any]) -> None:  # type: ignore[no-untyped-def]
    resha = _verdict(engine, pinned["resha"], pinned["run_id"])
    assert resha.status == "stale" and not resha.sources_admissible
    assert resha.label_uz.startswith("Eskirgan kalibrlash")
    assert {p.target for p in resha.problems} == SIAT_CITED  # the district source is unchanged
    assert {p.status for p in resha.problems} == {"changed"}
    assert all(p.rows_now == p.rows_then for p in resha.problems)  # same rows, another file version

    fewer = _verdict(engine, pinned["fewer"], pinned["run_id"])
    assert fewer.status == "stale"
    growth = next(p for p in fewer.problems if p.target == "monthly_price_growth")
    assert growth.rows_then is not None and growth.rows_now == growth.rows_then - 1
    assert "o‘zgargan" in growth.reason_uz


def test_a_cited_source_without_rows_in_its_window_is_inadmissible(engine, pinned: dict[str, Any]) -> None:  # type: ignore[no-untyped-def]
    gone = _verdict(engine, pinned["gone"], pinned["run_id"])
    assert gone.status == "inadmissible" and not gone.sources_admissible
    assert sorted(p.target for p in gone.problems) == sorted(DISTRICT_TARGETS)  # both read the district rows
    for problem in gone.problems:
        assert (problem.dataset_id, problem.status) == (NARXSTAT_DATASET, "missing")
        assert (problem.window_start, problem.window_end) == ("2026-09-28", "2026-10-25")
        assert problem.rows_now == 0 and problem.rows_then == 180 and "qator yo‘q" in problem.reason_uz

    nothing = _verdict(engine, None, pinned["run_id"])
    assert nothing.status == "inadmissible" and nothing.note_uz == admissibility.NO_SNAPSHOT_UZ


def test_a_calibration_without_pins_is_stale_unless_a_source_is_gone(engine, pinned: dict[str, Any]) -> None:  # type: ignore[no-untyped-def]
    bare = [{k: v for k, v in r.items() if k != "pins"} for r in pinned["records"]]
    run_id, _ = _calibration(engine, pinned["a"], bare, [])
    same = _verdict(engine, pinned["same"], run_id)
    assert same.status == "stale" and {p.status for p in same.problems} == {"unpinned"}
    assert _verdict(engine, pinned["gone"], run_id).status == "inadmissible"
    assert _verdict(engine, pinned["a"], run_id).status == "admissible"  # its own snapshot


def test_inherited_estimates_carry_their_calibration_s_verdict(engine, pinned: dict[str, Any]) -> None:  # type: ignore[no-untyped-def]
    siat_only = [r for r in pinned["records"] if r["name"] not in DISTRICT_TARGETS]
    estimate = with_estimate(
        "inflation_annual_pct",
        9.0,
        source=f"{pinned['a']}: siat_3780",
        method="test",
        calibration_date="2026-12-03",
    )
    kept = [p.record() for p in DEFAULTS if p.name != "inflation_annual_pct"]
    inherited, _ = _calibration(
        engine,
        pinned["a"],
        siat_only,
        [],
        input_set=pinned["set_id"],
        parameters=[*kept, estimate | {"origin": {"status": "inherited", "source": estimate["source"]}}],
    )
    verdict = _verdict(engine, pinned["gone"], inherited)
    assert verdict.status == "inadmissible"
    assert sorted((p.calibration_run_id, p.target) for p in verdict.problems) == [
        (pinned["run_id"], name) for name in sorted(DISTRICT_TARGETS)
    ]
    own, _ = _calibration(
        engine,
        pinned["a"],
        siat_only,
        [],
        input_set=pinned["set_id"],
        parameters=[*kept, estimate | {"origin": {"status": "re_estimated", "source": estimate["source"]}}],
    )
    assert _verdict(engine, pinned["gone"], own).status == "admissible"


def test_listings_parameters_and_new_runs_follow_the_verdict(
    client, users, engine, pinned: dict[str, Any]
) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    set_id = str(pinned["set_id"])
    with engine.begin() as conn:
        conn.execute(
            update(sim.parameter_sets).where(sim.parameter_sets.c.status == "active").values(status="retired")
        )
        conn.execute(
            update(sim.parameter_sets)
            .where(sim.parameter_sets.c.id == pinned["set_id"])
            .values(status="active")
        )
    scenario = client.post(
        f"{API}/simulation/scenarios", json={**SCENARIO, "parameter_set_id": set_id}
    ).json()
    start = client.post(f"{API}/simulation/runs", json={"scenario_id": scenario["id"]})
    assert start.status_code == 202, start.text
    jobs = [start.json()["job_id"]]
    with engine.begin() as conn:  # mark them as a showcase's runs
        rows = conn.execute(
            select(sim.runs.c.id, sim.runs.c.summary).where(sim.runs.c.scenario_id == UUID(scenario["id"]))
        ).all()
        for run_id, summary in rows:
            conn.execute(
                update(sim.runs)
                .where(sim.runs.c.id == run_id)
                .values(summary={**summary, "showcase": "test_show"})
            )

    def listed(**params: Any) -> list[dict[str, Any]]:
        resp = client.get(f"{API}/simulation/runs", params={"scenario_id": scenario["id"], **params})
        assert resp.status_code == 200, resp.text
        return resp.json()["items"]

    with current(engine, pinned["same"]):
        runs = listed(calibrated=True)
        assert len(runs) == 2 and {r["calibration_admissibility"]["status"] for r in runs} == {"admissible"}
        assert len(listed(showcase="test_show")) == 2
        params = client.get(f"{API}/simulation/parameters").json()
        assert params["id"] == set_id and params["status"] == "active"
        assert params["calibration_admissibility"]["status"] == "admissible"

    for snapshot, status in ((pinned["resha"], "stale"), (pinned["gone"], "inadmissible")):
        with current(engine, snapshot):
            assert listed(calibrated=True) == [] and listed(showcase="test_show") == []
            history = listed(calibrated=True, include_history=True)
            assert len(history) == 2
            assert {r["calibration_admissibility"]["status"] for r in history} == {status}
            one = client.get(f"{API}/simulation/runs/{history[0]['id']}").json()
            assert one["calibration_admissibility"]["status"] == status
            assert one["calibration_admissibility"]["problems"]
            assert len(listed()) == 2  # without the calibrated filter every run is listed, labelled
            params = client.get(f"{API}/simulation/parameters").json()
            assert params["status"] == "defaults" and params["id"] is None
            assert params["note_uz"].startswith(admissibility.EMPTY_STATE_UZ)
            assert params["skipped_parameter_set_id"] == set_id
            assert params["calibration_admissibility"]["status"] == status
            # a new run does not use the active set and says so
            fresh = client.post(f"{API}/simulation/scenarios", json=SCENARIO).json()
            job = client.post(f"{API}/simulation/runs", json={"scenario_id": fresh["id"]}).json()
            jobs.append(job["job_id"])
            made = client.get(f"{API}/simulation/runs", params={"job_id": job["job_id"]}).json()["items"]
            assert made and all(r["calibration_admissibility"] is None for r in made)
            skipped = made[0]["summary"]["active_set_skipped"]
            assert skipped["parameter_set_id"] == set_id and skipped["status"] == status
            assert made[0]["summary"]["parameter_set_id"] is None
            # a showcase on registry defaults: listed with calibrated=false, never as a calibrated showcase
            with engine.begin() as conn:
                for r in made:
                    conn.execute(
                        update(sim.runs)
                        .where(sim.runs.c.id == UUID(r["id"]))
                        .values(summary={**r["summary"], "showcase": f"defaults_{status}"})
                    )
            mine = {"scenario_id": fresh["id"], "showcase": f"defaults_{status}"}
            uncalibrated = client.get(f"{API}/simulation/runs", params={**mine, "calibrated": False}).json()
            assert uncalibrated["total"] == 2
            assert client.get(f"{API}/simulation/runs", params=mine).json()["total"] == 0
    for job_id in jobs:  # leave no queued simulation job for other tests' drains
        for run in client.get(f"{API}/simulation/runs", params={"job_id": job_id}).json()["items"]:
            if run["role"] == "scenario":
                assert client.post(f"{API}/simulation/runs/{run['id']}/cancel").status_code == 200


def test_an_unreadable_current_snapshot_is_inadmissible_and_not_cached(  # type: ignore[no-untyped-def]
    engine, pinned: dict[str, Any], tmp_path: Path
) -> None:
    from xray.db.schema import ana

    ghost = f"snp_test_missing_{uuid7().hex[:8]}"
    with engine.begin() as conn:
        conn.execute(
            ana.snapshots.insert().values(
                id=ghost, status="ready", code_version="test", inputs={}, path=str(tmp_path / "gone.duckdb")
            )
        )
    first = _verdict(engine, ghost, pinned["run_id"])
    assert first.status == "inadmissible" and first.note_uz == admissibility.UNREADABLE_SNAPSHOT_UZ
    assert (pinned["run_id"], ghost) not in admissibility._cache  # a restored file is read on the next call


def test_exchange_and_factor_selections_read_the_rows_their_targets_read(tmp_path: Path) -> None:
    from test_calibration import _range_db

    days = [date(2024, 1, d) for d in (2, 3, 4, 5)]
    con = _range_db({"A": [(d.isoformat(), 100.0, 110.0) for d in days]})
    record = {
        "name": "exchange_daily_moves",
        "window": {"start": "2024-01-03", "end": "2024-01-05"},
        "dataset_ids": ["ex"],
        "extra": {},
    }
    (pin,) = admissibility.source_pins(con, record)
    assert (pin["dataset_id"], pin["rows"]) == ("ex", 6)  # both bounds of three days in the window
    folder = tmp_path / "fx"
    folder.mkdir()
    from reference_snapshot import load

    ref = duckdb.connect(str(folder / "r.duckdb"))
    load(ref)
    fx = {
        "name": "usd_uzs_path",
        "window": {"start": "2024-07-08", "end": "2024-07-31"},
        "dataset_ids": ["cbu_usd"],
        "extra": {},
    }
    (rate,) = admissibility.source_pins(ref, fx)
    expected = ref.execute(
        "SELECT count(*) FROM obs.factor_observations WHERE factor_id = 'usd_uzs' "
        "AND obs_date BETWEEN DATE '2024-07-08' AND DATE '2024-07-31'"
    ).fetchone()
    assert expected is not None and rate["rows"] == expected[0] > 0 and rate["file_id"] == "usd-iyul-2024.csv"
    ref.close()
