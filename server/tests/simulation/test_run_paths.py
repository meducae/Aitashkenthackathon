"""run_paths for directive 07's counterfactual comparison: a finished run's stored price paths with its stored spec,
the spec's sha256 and the paired run, read from the artefact only; not-ready and unknown runs are refused."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select
from test_runs_api import create, drain, runs_of, start

from xray.core.errors import NotFound, UnprocessableData
from xray.db.schema import sim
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


def run_paths_week(engine, run_id: str):  # type: ignore[no-untyped-def]
    with engine.connect() as conn:
        return run_paths(conn, run_id, freq="week").paths


def test_uz_number_style() -> None:
    from xray.modules.simulation.results import interval_note, uz_number

    assert uz_number(1541365364.44) == "1 541 365 364" and uz_number(492.06, 2) == "492,06"
    assert uz_number(-1797776116.74) == "−1 797 776 117" and uz_number(-0.0001, 2) == "0,00"
    assert interval_note(20, 492.06, 589.86, 2) == "20 replikatsiya oralig‘i: 492,06 … 589,86"
