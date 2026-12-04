"""The detector benchmark driver (directive 14 §14 and §17): every scenario is a valid spec built from implemented
mechanisms, truth events keep the evaluation service's order, and one configuration and seed reproduce exactly."""

from __future__ import annotations

import copy
import json
from typing import Any

import numpy as np
import pytest

from xray.contracts.simulation import ScenarioSpecV1
from xray.modules.simulation.engine import simulate_replicate
from xray.modules.simulation.evaluation import comparison
from xray.modules.simulation.evaluation.detect import THRESHOLD_MIN_MOVE, VERSIONS
from xray.modules.simulation.plan import compile_plan
from xray.modules.simulation.population import STRATEGY_CODE, build_population
from xray.modules.simulation.seeds import split_seed


def small_base() -> dict[str, Any]:
    """The committed base with fewer owners, so a run takes seconds; the scenarios' days are unchanged."""
    base = copy.deepcopy(comparison.load_base())
    base["spec"]["population"]["owners"] = 12
    return base


def test_the_base_is_synthetic_configuration_with_provenance() -> None:
    base = comparison.load_base()
    assert set(base) == {"provenance", "spec", "evaluation", "parameters"}
    provenance = base["provenance"]
    assert provenance["parameter_set_id"] == base["spec"]["parameter_set_id"]
    assert provenance["parameter_set_counts"] == {"scenario_assumption": 23, "estimated_from_data": 7}
    assert "no organizer registry rows" in provenance["content"]
    assert len(base["parameters"]) == 30
    text = json.dumps(base, ensure_ascii=False)
    assert "price_observations" not in text and "registry_" not in text  # configuration, never observations


def test_every_scenario_builds_a_valid_spec_from_implemented_mechanisms() -> None:
    spec, mech, params = comparison.base_inputs(comparison.load_base())
    numbers = sorted(s.directive for s in comparison.SCENARIOS.values() if s.directive is not None)
    assert numbers == list(range(1, 9))  # the directive's eight scenarios, each once
    for name, scenario in comparison.SCENARIOS.items():
        built, built_mech = comparison.build_scenario(
            name, spec, mech, params
        )  # raises on a validation error
        assert scenario.positives == bool(built.coordination_tests), name
        assert built.parameter_set_id == spec.parameter_set_id and built.seed == spec.seed, name
    ordinary, none = comparison.build_scenario("ordinary", spec, mech, params)
    assert (
        none is None
        and not ordinary.shocks
        and ordinary.population.strategy_mix == {"partial_adjustment": 1.0}
    )
    stored, stored_mech = comparison.build_scenario("mixed_stored", spec, mech, params)
    assert stored == spec and stored_mech == mech  # the stored evaluation's design, unchanged


def test_the_same_owner_scenario_moves_whole_chains_by_the_minimum_move() -> None:
    """Regression (scenario 6): a centrally priced chain's branches share one price, but the calibrated chains adjust
    gradually. Without a cost change, and with a +10 % wholesale shock, no multi-branch chain moved by production's
    3 % minimum in a day, so no method was exposed to the scenario. With +15 % whole chains cross it together."""
    spec, mech, params = comparison.base_inputs(comparison.load_base())
    built, built_mech = comparison.build_scenario("same_owner", spec, mech, params)
    assert [(s.target, s.value, s.start_day) for s in built.shocks] == [("wholesale_price", 15.0, 30)]
    assert built.population.strategy_mix == {"partial_adjustment": 0.5, "central_chain": 0.5}
    assert (
        built_mech is not None
        and built_mech.ownership_disclosed_share == 0.5
        and not built.coordination_tests
    )

    def whole_chain_days(run_spec: ScenarioSpecV1) -> int:
        """Days on which every branch of a multi-branch central chain moved by at least the minimum move."""
        population = build_population(run_spec, params, built_mech)
        plan = compile_plan(run_spec, params, built_mech, population, with_baseline=True)
        price = simulate_replicate(plan, 0, trace=True).trace.price[:, plan.variants.index("scenario"), :, 0]
        moved = np.abs(100.0 * (price[1:] / price[:-1] - 1.0)) >= THRESHOLD_MIN_MOVE
        chains = np.unique(population.owner_idx[population.strategy == STRATEGY_CODE["central_chain"]])
        days = 0
        for owner in chains:
            members = np.flatnonzero(population.owner_idx == owner)
            if len(members) > 1:
                days += int(moved[:, members].all(axis=1).sum())
        return days

    seed = split_seed(spec.seed, "development", 0)  # the driver's first development run
    at_ten = comparison._spec(built, seed=seed, shocks=[comparison._shock("wholesale_price", 10.0)])
    assert whole_chain_days(at_ten) == 0
    assert whole_chain_days(built.model_copy(update={"seed": seed})) >= 1


def test_scored_events_keep_the_read_truth_order() -> None:
    events = [
        {"mechanism": "b", "product_key": "x", "start_day": 5},
        {"mechanism": "a", "product_key": "x", "start_day": 5},
        {"mechanism": "a", "product_key": "x", "start_day": 1},
    ]
    ordered = comparison.scored_events(events)
    assert [(e["start_day"], e["mechanism"], e["id"]) for e in ordered] == [
        (1, "a", "000002"),
        (5, "a", "000001"),
        (5, "b", "000000"),
    ]


def test_one_configuration_and_seed_reproduce_exactly_and_splits_differ() -> None:
    detectors = ("threshold_move", "naive_comovement", "retail_daily_sync")
    args = {"names": ("coordination",), "detectors": detectors, "base": small_base()}
    first = comparison.evaluate("development", 1, **args)
    second = comparison.evaluate("development", 1, **args)
    assert comparison.comparable(first) == comparison.comparable(second)  # §17: tolerance 0 outside runtimes
    scenario = first["scenarios"]["coordination"]
    assert first["meta"]["seeds"] == [str(split_seed(20261202, "development", 0))]
    assert scenario["n"]["screened_replicates_per_variant"] == 3
    for d in detectors:
        method = scenario["methods"][d]
        assert method["version"] == VERSIONS[d] and method["runtime_seconds"] >= 0.0
        assert method["scenario"]["targets"] == 2 * 3  # two planted episodes per screened replicate
        assert method["baseline"]["targets"] == 0  # the matched baseline plants none
    assert scenario["methods"]["retail_daily_sync"]["scenario"]["recall_at_20"]["numerator"] >= 1
    test = comparison.evaluate("test", 1, **args)
    assert test["meta"]["seeds"] != first["meta"]["seeds"]
    assert comparison.comparable(test)["scenarios"] != comparison.comparable(first)["scenarios"]


def test_comparable_drops_only_what_differs_legitimately() -> None:
    result = {
        "meta": {"split": "test", "started": "t0", "finished": "t1", "code_version": "x", "machine": {}},
        "scenarios": {
            "s": {"runtime_seconds": {"wall": 1.0}, "methods": {"d": {"runtime_seconds": 2.0, "k": 1}}}
        },
    }
    assert comparison.comparable(result) == {
        "meta": {"split": "test"},
        "scenarios": {"s": {"methods": {"d": {"k": 1}}}},
    }


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--split", "test", "--runs", "0"], "runs must be at least 1"),
        (["--split", "test", "--scenarios", "nope"], "unknown detectors or scenarios: nope"),
        (["--split", "test", "--detectors", "nope"], "unknown detectors or scenarios: nope"),
    ],
)
def test_the_cli_rejects_bad_arguments(argv: list[str], message: str, capsys) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(SystemExit):
        comparison.main(argv)
    assert message in capsys.readouterr().err
