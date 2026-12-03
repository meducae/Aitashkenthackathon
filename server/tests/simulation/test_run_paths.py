"""run_paths for directive 07's counterfactual comparison: a finished run's stored price paths with its stored spec,
the spec's sha256 and the paired run, read from the artefact only; not-ready and unknown runs are refused."""

from __future__ import annotations

import uuid

import numpy as np
import pytest
from sqlalchemy import select
from test_runs_api import create, drain, runs_of, start

from xray.core.errors import NotFound, UnprocessableData
from xray.db.schema import sim
from xray.modules.simulation.artifacts import open_artifact
from xray.modules.simulation.results import ResultsQuery, run_paths, run_results, spec_sha256
from xray.modules.simulation.runs import get_run_row


def test_run_paths_carry_the_stored_spec_pairing_and_artefact_paths(client, users, engine) -> None:  # type: ignore[no-untyped-def]
    users.login(client, ["analyst"])
    analyst = client
    scenario = create(analyst, name="run_paths sinovi")
    job = start(analyst, scenario["id"])
    with engine.connect() as conn:
        queued = runs_of(analyst, job["job_id"])["scenario"]["id"]
        with pytest.raises(UnprocessableData) as not_ready:
            run_paths(conn, queued)
        assert not_ready.value.code == "run_not_ready"
    assert drain(engine, "simulation.run") == ["succeeded"]
    done = runs_of(analyst, job["job_id"])
    base, scen = done["baseline"], done["scenario"]
    with engine.connect() as conn:
        paths = run_paths(conn, scen["id"], product_keys=["a"])
        back = run_paths(conn, base["id"], freq="week")
        stored = conn.execute(
            select(sim.scenarios.c.spec).where(sim.scenarios.c.id == scenario["id"])
        ).scalar_one()
        weekly = run_results(
            get_run_row(conn, uuid.UUID(scen["id"])), ResultsQuery(product_key=["a"], freq="week")
        )
        with pytest.raises(NotFound):
            run_paths(conn, uuid.uuid4())
    # identity: the stored spec and its hash, the pairing in both directions
    assert paths.scenario_id == scenario["id"] and paths.spec_sha256 == spec_sha256(stored)
    assert paths.spec.name == "run_paths sinovi" and paths.spec.shocks[0].target == "wholesale_price"
    assert paths.paired_run_id == base["id"] and back.paired_run_id == scen["id"]
    assert paths.role == "scenario" and back.role == "baseline" and paths.data_class == "simulation_output"
    assert paths.artifact_sha256 == scen["artifact_sha256"] and paths.engine_version == scen["engine_version"]
    assert paths.replicates == 2 and paths.interval_label == "2 replikatsiya oralig‘i"
    # the paths: daily by default, filtered by product, one point per day of the horizon
    assert {p.product_key for p in paths.paths} == {"a"} and len(paths.paths) == paths.spec.horizon_days
    assert all(p.price_wavg_lo <= p.price_wavg <= p.price_wavg_hi for p in paths.paths)  # type: ignore[operator]
    # the same numbers as the results route reads (one artefact, one aggregation)
    week_a = [p for p in run_paths_week(engine, scen["id"]) if p.product_key == "a"]
    table = weekly.table("price_paths")
    wavg = [c.name for c in table.columns].index("price_wavg")
    route = [r[wavg] for r in table.rows]
    assert (
        len(week_a) == len(route) > 0
    )  # the route table rounds to 6 decimals; run_paths keeps full precision
    assert [p.price_wavg for p in week_a] == pytest.approx(route, abs=1e-6)
    assert back.freq == "week" and {p.product_key for p in back.paths} == {"a", "b"}

    # the change band: per replicate against its own base (the spec's day 0), recomputed from the artefact
    assert (
        paths.base_period == paths.spec.start_date and back.base_period == paths.spec.start_date
    )  # a Monday
    first = paths.paths[0]
    assert first.period == paths.spec.start_date
    assert (first.change_pct, first.change_pct_lo, first.change_pct_hi) == (0.0, 0.0, 0.0)
    with engine.connect() as conn:
        art = conn.execute(select(sim.runs.c.artifact_key).where(sim.runs.c.id == scen["id"])).scalar_one()
    con = open_artifact(art)
    try:
        rows = con.execute(
            "SELECT replicate, day, price_wavg FROM sim.product_day WHERE product_key = 'a' AND day IN (0, 90)"
        ).fetchall()
    finally:
        con.close()
    price = {(rep, day): value for rep, day, value in rows}
    changes = [100 * (price[(r, 90)] / price[(r, 0)] - 1) for r in (0, 1)]
    day90 = paths.paths[90]
    assert day90.change_replicates == 2
    assert day90.change_pct == pytest.approx(sum(changes) / 2)
    assert (day90.change_pct_lo, day90.change_pct_hi) == pytest.approx(
        (float(np.percentile(changes, 2.5)), float(np.percentile(changes, 97.5)))
    )


def run_paths_week(engine, run_id: str):  # type: ignore[no-untyped-def]
    with engine.connect() as conn:
        return run_paths(conn, run_id, freq="week").paths


def test_uz_number_style() -> None:
    from xray.modules.simulation.results import interval_note, uz_number

    assert uz_number(1541365364.44) == "1 541 365 364" and uz_number(492.06, 2) == "492,06"
    assert uz_number(-1797776116.74) == "−1 797 776 117" and uz_number(-0.0001, 2) == "0,00"
    assert interval_note(20, 492.06, 589.86, 2) == "20 replikatsiya oralig‘i: 492,06 … 589,86"
