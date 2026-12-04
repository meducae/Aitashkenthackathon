"""Baseline A of the detector benchmark (threshold_move): a fixed percentage-change threshold and nothing else. It is
benchmark-only, never a default, and every naive co-movement card (baseline B) is also one of its cards."""

from __future__ import annotations

import pandas as pd
from sim_helpers import make_plan, make_spec
from test_detector_evaluation import MOVE, START, frame, market

from xray.contracts.simulation import CoordinationTest, PopulationSpec, ShockSpec
from xray.modules.screening.signals.grouping import Thresholds
from xray.modules.simulation.artifacts import ArtifactWriter
from xray.modules.simulation.engine import simulate_replicate
from xray.modules.simulation.evaluation.detect import (
    BENCHMARK_ONLY,
    DETECTORS,
    RUNNERS,
    THRESHOLD_MIN_MOVE,
    VERSIONS,
    detect_cards,
    read_cards,
    run_detectors_on_artifact,
)
from xray.modules.simulation.evaluation.service import DetectorEvaluationRequest


def test_threshold_move_flags_one_mover_and_ranks_by_the_size_of_the_change() -> None:
    solo = frame(market({"O-1": 110.0}, n_flat=4))  # one agent +10 % on day MOVE
    trio = frame(market({"O-2": 104.0, "O-3": 104.0, "O-4": 104.0}, n_flat=4)).assign(product_key="b")
    small = frame(market({"O-5": 102.0}, n_flat=0)).assign(product_key="c")  # +2 %: below the threshold
    obs = pd.concat([solo, trio, small], ignore_index=True)
    cards = detect_cards(obs, START, 0, ("threshold_move", "naive_comovement"))
    threshold = [c for c in cards if c.detector == "threshold_move"]
    assert [(c.rank, c.product_key, c.direction, c.agents, c.start_day) for c in threshold] == [
        (1, "a", "up", ("V-0001",), MOVE),  # the larger change ranks first, alone
        (2, "b", "up", ("V-0001", "V-0002", "V-0003"), MOVE),
    ]
    assert [round(c.score, 6) for c in threshold] == [10.0, 4.0]  # the median change, a rank key only
    # baseline B needs three movers: only product b
    assert [(c.product_key, c.agents) for c in cards if c.detector == "naive_comovement"] == [
        ("b", ("V-0001", "V-0002", "V-0003"))
    ]


def test_threshold_move_is_benchmark_only_at_the_production_minimum_move() -> None:
    assert set(BENCHMARK_ONLY) == {"threshold_move"} and not set(BENCHMARK_ONLY) & set(DETECTORS)
    assert VERSIONS == {**DETECTORS, "threshold_move": "1"} and set(RUNNERS) == set(VERSIONS)
    assert THRESHOLD_MIN_MOVE == Thresholds().min_move == 3.0  # fixed in advance, not tuned
    # runs and the lab's evaluations screen only the production detectors and baseline B by default
    assert DetectorEvaluationRequest(scenario_id="any").detectors == list(DETECTORS)


def test_the_summary_times_each_detector_and_baseline_a_contains_baseline_b(tmp_path) -> None:  # type: ignore[no-untyped-def]
    spec = make_spec(
        horizon_days=90,
        population=PopulationSpec(owners=12, branches_per_owner=[1, 2], regions=["r1", "r2"]),
        shocks=[ShockSpec(target="wholesale_price", unit="percent_change", value=12, start_day=20)],
        coordination_tests=[
            CoordinationTest(owners=4, product_key="a", start_day=45, duration_days=14, move_pct=8)
        ],
    )
    plan = make_plan(spec)
    writer = ArtifactWriter(plan, 1, "baselines", tmp_path)
    writer.write_replicate(simulate_replicate(plan, 0, trace=True))
    names = ("naive_comovement", "threshold_move")
    summary = run_detectors_on_artifact(writer.con, names)
    assert set(summary["detectors"]) == set(names)
    for name, entry in summary["detectors"].items():
        assert entry["version"] == VERSIONS[name] and entry["seconds"] >= 0.0, name
    cards = read_cards(writer.con)

    def keys(detector: str) -> set[tuple[object, ...]]:
        mine = cards[cards["detector"] == detector].to_dict("records")
        return {(c["product_key"], c["start_day"], c["direction"], tuple(c["agents"])) for c in mine}

    naive, threshold = keys("naive_comovement"), keys("threshold_move")
    assert naive and naive <= threshold  # A's rule is B's without the three-mover minimum
    assert summary["detectors"]["threshold_move"]["cards"] == len(threshold) > len(naive)
