"""Counterfactual comparison (scenario 12): a prefilled spec from the evaluation, runs through /simulation/*, and the
comparison of their stored paths with the observed event path. Simulation output is compared, never added."""

from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

import pytest
from test_hypotheses_api import BASE, _case, _evaluate, _event, hyp_snapshot  # noqa: F401  (its module fixture)

import xray.modules.simulation.jobs  # noqa: F401  (registers simulation.run)
from xray.contracts.hypotheses import CounterfactualCompareRequest, SimulatedPath
from xray.contracts.simulation import ScenarioSpecV1, ShockSpec
from xray.core.errors import Forbidden
from xray.modules.hypotheses import counterfactual
from xray.modules.hypotheses.counterfactual import (
    compare,
    mechanism_of,
    observed_path,
    spec_mismatch,
)
from xray.modules.investigations.api import Actor
from xray.modules.ops import jobs


def _path(mechanism: str, points: list[tuple[int, float]]) -> SimulatedPath:
    return SimulatedPath(
        mechanism=mechanism,
        run_id=f"r-{mechanism}",
        scenario_id="s",
        role="baseline" if mechanism == "baseline" else "scenario",
        spec_sha256="0" * 64,
        artifact_sha256=None,
        points=points,
    )


def test_paths_the_observation_cannot_tell_apart_are_grouped() -> None:
    observed = observed_path(date(2025, 1, 1), [(date(2025, 1, 1), 100.0), (date(2025, 1, 8), 105.0)])
    assert observed.points == ((0, 0.0), (7, pytest.approx(5.0)))
    paths = [
        _path("usd_uzs", [(0, 0.0), (3, 2.0), (7, 5.2)]),
        _path("wholesale_price", [(0, 0.0), (7, 4.9)]),
        _path("baseline", [(0, 0.0), (7, 0.1)]),
    ]
    fits, groups, limited = compare(observed, paths, tolerance_pp=1.0)
    by = {f.mechanism: f for f in fits}
    assert by["usd_uzs"].within_tolerance and by["wholesale_price"].within_tolerance
    assert not by["baseline"].within_tolerance and by["baseline"].end_change_diff_pp == pytest.approx(-4.9)
    assert groups == [["usd_uzs", "wholesale_price"]] and limited
    _, alone, single = compare(observed, paths[1:], tolerance_pp=1.0)
    assert (
        alone == [] and not single
    )  # one mechanism within tolerance: sufficient, and identified among these
    _, _, by_baseline = compare(observed, [_path("baseline", [(0, 0.0), (7, 5.0)])], tolerance_pp=1.0)
    assert by_baseline  # no shock already reproduces the movement
    assert mechanism_of([]) == "baseline" and mechanism_of(["usd_uzs", "inflation"]) == "inflation+usd_uzs"


def test_two_runs_of_one_mechanism_are_judged_separately() -> None:
    observed = observed_path(date(2025, 1, 1), [(date(2025, 1, 1), 100.0), (date(2025, 1, 8), 105.0)])
    assert [d for d, _ in observed.points] == [0, 7] and [v for _, v in observed.points] == pytest.approx(
        [0.0, 5.0]
    )
    fitting = _path("wholesale_price", [(0, 0.0), (7, 5.1)])
    too_far = _path("wholesale_price", [(0, 0.0), (7, 20.0)]).model_copy(update={"run_id": "r-wholesale-20"})
    fx = _path("usd_uzs", [(0, 0.0), (7, 4.8)])
    fits, groups, limited = compare(observed, [fitting, too_far, fx], tolerance_pp=1.0)
    assert [f.within_tolerance for f in fits] == [True, False, True]
    assert (
        groups == [["usd_uzs", "wholesale_price"]] and limited
    )  # the fitting run, not the last one of its name
    _, same, alone = compare(
        observed, [fitting, fitting.model_copy(update={"run_id": "r2"})], tolerance_pp=1.0
    )
    assert same == [] and not alone  # two runs of one mechanism are not an equivalence of mechanisms


def test_a_run_matches_an_issued_spec_except_for_shock_values() -> None:
    issued = ScenarioSpecV1(
        name="kontrfaktual",
        products=["p"],
        start_date=date(2025, 1, 1),
        horizon_days=30,
        population={"owners": 4},  # type: ignore[arg-type]
        shocks=[
            ShockSpec(target="wholesale_price", unit="percent_change", value=0.0, start_day=7, end_day=14)
        ],
    )
    edited = issued.model_copy(
        update={"name": "edited", "shocks": [issued.shocks[0].model_copy(update={"value": 3.0})]}
    )
    assert spec_mismatch(issued, edited, {"wholesale_price"}) is None
    assert (
        spec_mismatch(issued, issued.model_copy(update={"shocks": []}), {"wholesale_price"}) is None
    )  # baseline
    longer = edited.model_copy(update={"horizon_days": 60})
    assert "horizon_days" in str(spec_mismatch(issued, longer, {"wholesale_price"}))
    moved = edited.model_copy(update={"shocks": [edited.shocks[0].model_copy(update={"start_day": 1})]})
    assert "shakli" in str(spec_mismatch(issued, moved, {"wholesale_price"}))
    other = edited.model_copy(
        update={
            "shocks": [ShockSpec(target="usd_uzs", unit="percent_change", value=1.0, start_day=7, end_day=14)]
        }
    )
    assert "berilmagan" in str(spec_mismatch(issued, other, {"wholesale_price"}))


def _simulate(client: Any, engine: Any, spec: dict[str, Any]) -> dict[str, str]:
    scenario = client.post(f"{BASE}/simulation/scenarios", json=spec)
    assert scenario.status_code == 201, scenario.text
    started = client.post(f"{BASE}/simulation/runs", json={"scenario_id": scenario.json()["id"]})
    assert started.status_code == 202, started.text
    while (row := jobs.claim(engine, ["simulation.run"])) is not None:
        assert jobs.run_one(engine, row) == "succeeded"
    listed = client.get(f"{BASE}/simulation/runs", params={"job_id": started.json()["job_id"]}).json()[
        "items"
    ]
    return {r["role"]: r["id"] for r in listed}


def test_counterfactual_spec_simulation_and_comparison(
    client: Any, users: Any, engine: Any, request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    request.getfixturevalue("hyp_snapshot")  # the scenario world as the current snapshot
    me = users.login(client, ["analyst"])["user"]
    case_id = _case(client)
    event = _event(client, case_id)
    run = _evaluate(client, case_id, event["event_id"], hypothesis_ids=["H01", "H06"]).json()
    by = {e["hypothesis_id"]: e for e in run["evaluations"]}

    none = client.post(f"{BASE}/hypothesis-evaluations/{by['H06']['evaluation_id']}/counterfactual")
    assert none.status_code == 422 and none.json()["code"] == "counterfactual_not_available"
    nothing_issued = client.post(
        f"{BASE}/hypothesis-evaluations/{by['H01']['evaluation_id']}/counterfactual/compare",
        json={"run_ids": ["01a23898-872c-7ba3-89e8-9f112b7cf2c3"]},
    )
    assert (
        nothing_issued.status_code == 404 and nothing_issued.json()["code"] == "counterfactual_spec_not_found"
    )

    issued = client.post(f"{BASE}/hypothesis-evaluations/{by['H01']['evaluation_id']}/counterfactual")
    assert issued.status_code == 201, issued.text
    spec = issued.json()
    assert spec["mechanism"] == "wholesale_price" and spec["data_class"] == "simulation_output"
    assert spec["identification_note_uz"] and len(spec["spec_sha256"]) == 64
    shock = spec["spec"]["shocks"][0]
    value = next(a for a in spec["assumptions"] if a["path"] == "shocks[0].value")
    assert value["source"] == "observed" and value["value"] == shock["value"] is not None
    assert spec["spec"]["start_date"] == event["baseline_period"]["start"]
    assert spec["spec"]["products"] == [event["product_key"]] and spec["spec"]["replicates"] == 40

    runs = _simulate(client, engine, spec["spec"])
    url = f"{BASE}/hypothesis-evaluations/{by['H01']['evaluation_id']}/counterfactual/compare"
    compared = client.post(url, json={"run_ids": [runs["scenario"], runs["baseline"]]})
    assert compared.status_code == 201, compared.text
    body = compared.json()
    assert body["data_class"] == "simulation_output" and body["spec_ids"] == [spec["spec_id"]]
    assert {p["mechanism"] for p in body["paths"]} == {"wholesale_price", "baseline"}
    assert {f["mechanism"] for f in body["fits"]} == {"wholesale_price", "baseline"}
    scenario_path = next(p for p in body["paths"] if p["mechanism"] == "wholesale_price")
    assert scenario_path["points"][0] == [0, 0.0] and scenario_path["interval_label"]
    assert all(
        lo <= v <= hi
        for (_, v), lo, hi in zip(
            scenario_path["points"], scenario_path["low"], scenario_path["high"], strict=True
        )
    )
    # The observed rise is not reproduced by the observed wholesale move or by no shock (the idiosyncratic scenario).
    assert not any(f["within_tolerance"] for f in body["fits"]) and not body["identification_limited"]
    assert "sabab" in body["note_uz"]
    # One time axis: day d is base_date + d on both sides (a run is accepted only with the issued start_date).
    base = date.fromisoformat(body["base_date"])
    assert body["base_date"] == event["baseline_period"]["start"] == spec["spec"]["start_date"]
    days = [d for d, _ in body["observed"]]
    assert body["observed"][0] == [0, 0.0] and days == sorted(set(days))
    assert days[-1] <= (date.fromisoformat(event["observation_end"]) - base).days
    stored = client.get(
        f"{BASE}/simulation/runs/{runs['scenario']}/paths", params={"product_key": event["product_key"]}
    )
    assert stored.status_code == 200, stored.text
    by_day = {
        (date.fromisoformat(p["period"]) - base).days: p["change_pct"]
        for p in stored.json()["paths"]
        if p["product_key"] == event["product_key"] and p["change_pct"] is not None
    }
    assert dict(map(tuple, scenario_path["points"])) == pytest.approx(by_day)

    wrong_product = client.post(url, json={"run_ids": [runs["scenario"]], "product_key": "boshqa"})
    assert wrong_product.status_code == 422 and wrong_product.json()["code"] == "unknown_product_key"
    hidden = _simulate(client, engine, {**spec["spec"], "evaluation": {"missing_rate": 0.02}})
    refused_hidden = client.post(url, json={"run_ids": [hidden["scenario"]]})
    assert (
        refused_hidden.status_code == 422 and refused_hidden.json()["code"] == "counterfactual_spec_mismatch"
    )
    assert (
        refused_hidden.json()["run_id"] == hidden["scenario"]
        and "baholash" in refused_hidden.json()["detail"]
    )
    other = _simulate(client, engine, {**spec["spec"], "horizon_days": spec["spec"]["horizon_days"] + 7})
    refused = client.post(url, json={"run_ids": [other["scenario"]]})
    assert refused.status_code == 422 and refused.json()["code"] == "counterfactual_spec_mismatch"
    missing = client.post(url, json={"run_ids": ["not-a-run"]})
    assert missing.status_code == 404 and missing.json()["code"] == "simulation_run_not_found"

    # The paths are the simulation's: an editor without its read permission is refused.
    blind = Actor(
        user_id=UUID(me["id"]), username=me["username"], permissions=frozenset({"cases.read", "cases.edit"})
    )
    request_runs = CounterfactualCompareRequest(run_ids=[runs["scenario"]])
    with engine.connect() as conn, pytest.raises(Forbidden) as denied:
        counterfactual.compare_runs(conn, blind, by["H01"]["evaluation_id"], request_runs)
    assert denied.value.code == "permission_denied"

    # A driver outside the simulator's range, or one without its model evidence, is not prefilled as observed.
    def prefill(evidence_id: str | None, driver: float) -> dict[str, Any]:
        monkeypatch.setattr(
            counterfactual,
            "_model_evidence",
            lambda *_: (evidence_id, {"wholesale_price": {"driver_event_change_pct": driver}}),
        )
        response = client.post(f"{BASE}/hypothesis-evaluations/{by['H01']['evaluation_id']}/counterfactual")
        assert response.status_code == 201, response.text
        out = response.json()
        stated = next(a for a in out["assumptions"] if a["path"] == "shocks[0].value")
        assert out["spec"]["shocks"][0]["value"] == 0.0 and stated["source"] == "assumption"
        assert stated["evidence_id"] is None
        return dict(stated)

    assert "tashqarida" in prefill(value["evidence_id"], 900.0)["note_uz"]
    assert "Dalil" in prefill(None, 3.0)["note_uz"]
