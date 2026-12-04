"""Detector benchmark (directive 14, §14): baseline A, baseline B and the production detectors on the same simulated
observations, scored by the same rules, on the development or the test split.

    uv run python -m xray.modules.simulation.evaluation.comparison --split development|test [--runs N]
        [--scenarios NAME,NAME] [--detectors NAME,NAME] [--out FILE.json]

Methods (detect.py): threshold_move (baseline A: a fixed 3 % change threshold, grouped by product, day and
direction), naive_comovement (baseline B: three or more movers, no economic controls), retail_daily_sync (the
production detector compared first), exchange_weekly_sync and daily_surveillance (the other production detectors).

Market: the calibrated sugar market of the demo server's stored detector evaluation (comparison_base.json: its
scenario spec, evaluation mechanisms and the parameter set it names; synthetic configuration with provenance, no
observations). SCENARIOS derive from it with mechanisms the engine implements (mechanisms.py, plan.py); none is added
here. `mixed_stored` is the stored evaluation's own design, unchanged.

Protocol: no threshold is tuned; every detector runs at its production or predefined setting. Run i of a split uses
seed split_seed(base seed, split, i), so the two splits never share a seed. A run is the simulation.run job's code
without the PostgreSQL bookkeeping, as in simulation/benchmark.py: build_population, compile_plan (baseline and
scenario variants on common random numbers), simulate_replicate, ArtifactWriter, run_detectors_on_artifact. Its cards
are then scored by score_ranked against the run's truth events (plan.truth, in read_truth's order) and pooled, as
evaluation.service.score_runs does.

Output, per scenario and method: the pooled metrics of the scenario variant and of its matched baseline (scoring.pool),
false-signal measures, n, and runtime (engine and per-detector seconds; machine-dependent, excluded from `comparable`).
Results describe detector behaviour on a synthetic market, never real-world detection accuracy."""

from __future__ import annotations

import argparse
import json
import platform
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd

from xray.contracts.simulation import CoordinationTest, ScenarioSpecV1, ShockSpec
from xray.modules.simulation.artifacts import ArtifactWriter, observation_replicates
from xray.modules.simulation.engine import ENGINE_VERSION, simulate_replicate
from xray.modules.simulation.evaluation.detect import VERSIONS, read_cards, run_detectors_on_artifact
from xray.modules.simulation.evaluation.scoring import JACCARD_MIN, K_PRECISION, K_RECALL, pool, score_ranked
from xray.modules.simulation.mechanisms import EvaluationMechanisms, PromotionSpec
from xray.modules.simulation.parameters import ResolvedParameters, resolve, validate_record
from xray.modules.simulation.plan import compile_plan
from xray.modules.simulation.population import build_population
from xray.modules.simulation.seeds import SPLITS, split_seed
from xray.modules.simulation.validation import validate_spec

BASE_PATH = Path(__file__).with_name("comparison_base.json")
METHODS = (
    "threshold_move",
    "naive_comovement",
    "retail_daily_sync",
    "exchange_weekly_sync",
    "daily_surveillance",
)
ROLES = {
    "threshold_move": "baseline_a",
    "naive_comovement": "baseline_b",
    "retail_daily_sync": "production",
    "exchange_weekly_sync": "production",
    "daily_surveillance": "production",
}
EPISODE_OWNERS, EPISODE_DAYS, EPISODE_MOVE_PCT = 4, 14, 8.0  # the stored evaluation's hidden episode
EPISODE_STARTS = (100, 140)  # two episodes per run in the coordination scenarios: the P@5 ceiling is 2/5
SHOCK_DAY = 30
# Scenario 6's wholesale shock. A central chain's branches share one price, but the calibrated chains adjust gradually.
# With no cost change no agent moved by production's 3 % minimum in a day (baseline A, which flags single movers, made
# no card in three development runs); with +10 % no multi-branch chain did either (0, 0 and 0 chain agent-days in the
# same three runs), so no method was exposed. +15 % is the smallest tested size at which they cross it in every run
# (14, 20 and 12; +20 %: 17, 31 and 23). Sized from engine output only, before the test split ran; no threshold changed.
SAME_OWNER_SHOCK_PCT = 15.0
Builder = Callable[
    [ScenarioSpecV1, EvaluationMechanisms | None], tuple[ScenarioSpecV1, EvaluationMechanisms | None]
]


@dataclass(frozen=True)
class Scenario:
    directive: int | None  # the directive's scenario number (None: the stored evaluation's own design)
    title: str
    positives: bool  # whether it plants target events (expected classification group_specific_*)
    build: Builder


def _spec(base: ScenarioSpecV1, **update: Any) -> ScenarioSpecV1:
    return ScenarioSpecV1.model_validate({**base.model_dump(mode="json"), **update})


def _mix(base: ScenarioSpecV1, mix: dict[str, float]) -> dict[str, Any]:
    return {**base.population.model_dump(mode="json"), "strategy_mix": mix}


def _ordinary(base: ScenarioSpecV1, _: EvaluationMechanisms | None) -> tuple[ScenarioSpecV1, None]:
    """The stored market without shocks, tests or mechanisms; every owner adjusts independently."""
    spec = _spec(
        base,
        shocks=[],
        coordination_tests=[],
        population=_mix(base, {"partial_adjustment": 1.0}),
        name="Benchmark: oddiy raqobatli bozor",
    )
    return spec, None


def _with(base: ScenarioSpecV1, name: str, **update: Any) -> ScenarioSpecV1:
    return _spec(_ordinary(base, None)[0], name=name, **update)


def _episodes(spec: ScenarioSpecV1) -> list[dict[str, Any]]:
    return [
        CoordinationTest(
            owners=EPISODE_OWNERS,
            product_key=spec.products[0],
            start_day=day,
            duration_days=EPISODE_DAYS,
            move_pct=EPISODE_MOVE_PCT,
        ).model_dump(mode="json")
        for day in EPISODE_STARTS
    ]


def _shock(target: str, value: float) -> dict[str, Any]:
    shock = {"target": target, "unit": "percent_change", "value": value, "start_day": SHOCK_DAY}
    return ShockSpec.model_validate(shock).model_dump(mode="json")


def _wholesale(base: ScenarioSpecV1, _: EvaluationMechanisms | None) -> tuple[ScenarioSpecV1, None]:
    return _with(base, "Benchmark: ulgurji narx zarbasi", shocks=[_shock("wholesale_price", 10.0)]), None


def _fx(base: ScenarioSpecV1, _: EvaluationMechanisms | None) -> tuple[ScenarioSpecV1, None]:
    return _with(base, "Benchmark: valyuta kursi zarbasi", shocks=[_shock("usd_uzs", 20.0)]), None


def _coordination(base: ScenarioSpecV1, _: EvaluationMechanisms | None) -> tuple[ScenarioSpecV1, None]:
    spec = _ordinary(base, None)[0]
    return _spec(spec, name="Benchmark: sintetik kelishuv", coordination_tests=_episodes(spec)), None


def _anomaly(
    base: ScenarioSpecV1, _: EvaluationMechanisms | None
) -> tuple[ScenarioSpecV1, EvaluationMechanisms]:
    mech = EvaluationMechanisms(independent_jump_rate_per_year=2.0, independent_jump_pct=8.0)
    return _with(base, "Benchmark: alohida korxona anomaliyasi"), mech


def _same_owner(
    base: ScenarioSpecV1, _: EvaluationMechanisms | None
) -> tuple[ScenarioSpecV1, EvaluationMechanisms]:
    """Half of the owners price centrally, and half of the multi-branch owners are disclosed. The common wholesale
    shock (SAME_OWNER_SHOCK_PCT) is what moves a chain's branches together by at least the minimum move."""
    spec = _with(
        base,
        "Benchmark: bir egalikdagi markaziy narx (ulgurji narx zarbasidan keyin)",
        population=_mix(base, {"partial_adjustment": 0.5, "central_chain": 0.5}),
        shocks=[_shock("wholesale_price", SAME_OWNER_SHOCK_PCT)],
    )
    return spec, EvaluationMechanisms(ownership_disclosed_share=0.5)


def _promotions(
    base: ScenarioSpecV1, _: EvaluationMechanisms | None
) -> tuple[ScenarioSpecV1, EvaluationMechanisms]:
    spec = _with(
        base,
        "Benchmark: aksiyalar (sinxron tugash)",
        population=_mix(base, {"partial_adjustment": 0.7, "promotional": 0.3}),
    )
    return spec, EvaluationMechanisms(promotion=PromotionSpec())


def _sparse(
    base: ScenarioSpecV1, _: EvaluationMechanisms | None
) -> tuple[ScenarioSpecV1, EvaluationMechanisms]:
    spec = _spec(_coordination(base, None)[0], name="Benchmark: siyrak va to‘liq bo‘lmagan kuzatuvlar")
    return spec, EvaluationMechanisms(missing_rate=0.10, missing_blocks=10, contaminated_rate=0.005)


def _stored(
    base: ScenarioSpecV1, mech: EvaluationMechanisms | None
) -> tuple[ScenarioSpecV1, EvaluationMechanisms | None]:
    return base, mech


SCENARIOS: dict[str, Scenario] = {
    "ordinary": Scenario(1, "Ordinary competitive market behaviour", False, _ordinary),
    "wholesale_shock": Scenario(
        2, "Market-wide wholesale price shock (+10 % from day 30)", False, _wholesale
    ),
    "fx_shock": Scenario(3, "Exchange-rate shock (USD/UZS +20 % from day 30)", False, _fx),
    "coordination": Scenario(
        4, "Synthetic coordination among independent owners (2 episodes)", True, _coordination
    ),
    "individual_anomaly": Scenario(
        5, "Individual enterprise anomalies (independent 8 % jumps)", False, _anomaly
    ),
    "same_owner": Scenario(
        6,
        "Centralised same-owner pricing after a wholesale shock (+15 % from day 30; half of ownership disclosed)",
        False,
        _same_owner,
    ),
    "promotions": Scenario(7, "Promotions with synchronised ends", False, _promotions),
    "sparse": Scenario(8, "Coordination with sparse and contaminated observations", True, _sparse),
    "mixed_stored": Scenario(
        None, "The stored evaluation's design: episode, common shock, jumps, gaps", True, _stored
    ),
}


def load_base(path: Path = BASE_PATH) -> dict[str, Any]:
    base: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return base


def base_inputs(
    base: dict[str, Any],
) -> tuple[ScenarioSpecV1, EvaluationMechanisms | None, ResolvedParameters]:
    """The stored spec, its mechanisms, and its parameter set resolved as runs.parameters_for resolves a stored set."""
    records = list(base["parameters"])
    problems = [p for r in records for p in validate_record(r)]
    if problems:
        raise ValueError("bad parameter records: " + "; ".join(problems[:5]))
    spec = ScenarioSpecV1.model_validate(base["spec"])
    mech = EvaluationMechanisms.model_validate(base["evaluation"]) if base.get("evaluation") else None
    return spec, mech, resolve(records, str(base["provenance"]["parameter_set_id"]))


def build_scenario(
    name: str, spec: ScenarioSpecV1, mech: EvaluationMechanisms | None, params: ResolvedParameters
) -> tuple[ScenarioSpecV1, EvaluationMechanisms | None]:
    """The scenario's spec and mechanisms; it must pass the scenario validation the API applies."""
    built, built_mech = SCENARIOS[name].build(spec, mech)
    errors = [i for i in validate_spec(built, params, built_mech).issues if i.severity == "error"]
    if errors:
        raise ValueError(f"{name}: " + "; ".join(f"{i.path}: {i.message_uz}" for i in errors))
    return built, built_mech


def scored_events(events: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """The plan's truth events with ids in plan order, sorted as truth_store.read_truth sorts them."""
    rows = [{**e, "id": f"{i:06d}"} for i, e in enumerate(events)]
    return sorted(rows, key=lambda e: (e["start_day"], e["mechanism"], e["product_key"], e["id"]))


def run_pair(
    spec: ScenarioSpecV1,
    mech: EvaluationMechanisms | None,
    params: ResolvedParameters,
    detectors: tuple[str, ...],
    workdir: Path,
) -> dict[str, Any]:
    """One run (baseline and scenario variants): per role and detector, the score of every screened replicate."""
    population = build_population(spec, params, mech)
    plan = compile_plan(spec, params, mech, population, with_baseline=True)
    owner_of = dict(zip(population.agent_ids, population.owner_ids, strict=True))
    obs_reps = observation_replicates(plan)
    writers = {name: ArtifactWriter(plan, v, name, workdir) for v, name in enumerate(plan.variants)}
    engine_seconds = 0.0
    for r in range(spec.replicates):
        t0 = time.perf_counter()
        out = simulate_replicate(plan, r, trace=r < obs_reps)
        engine_seconds += time.perf_counter() - t0
        for writer in writers.values():
            writer.write_replicate(out)
    roles: dict[str, Any] = {}
    for name, writer in writers.items():
        summary = run_detectors_on_artifact(writer.con, detectors)
        cards = read_cards(writer.con)
        writer.con.close()
        events = scored_events(plan.truth[name])
        roles[name] = {
            "parts": {
                d: [
                    score_ranked(
                        cards[(cards["detector"] == d) & (cards["replicate"] == r)].to_dict("records"),
                        events,
                        owner_of,
                    )
                    for r in range(int(summary["replicates_screened"]))
                ]
                for d in detectors
            },
            "seconds": {d: float(summary["detectors"][d]["seconds"]) for d in detectors},
            "skipped": summary["skipped"],
            "agents": len(population.agent_ids),
        }
    return {"engine_seconds": engine_seconds, "roles": roles, "observation_replicates": obs_reps}


def false_signals(parts: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """What an analyst's queue holds that is not a target: per screened replicate (one ranked queue)."""
    n = len(parts)
    false = [int(p["false_cards"]["numerator"]) for p in parts]
    return {
        "queues": n,
        "false_cards_per_queue": round(sum(false) / n, 4) if n else None,
        "queues_with_a_false_card": {"numerator": sum(1 for f in false if f), "denominator": n},
        "false_cards_max_in_one_queue": max(false) if false else None,
    }


def evaluate(
    split: str,
    runs: int,
    names: Sequence[str] = tuple(SCENARIOS),
    detectors: tuple[str, ...] = METHODS,
    base: dict[str, Any] | None = None,
    log: Callable[[str], None] = lambda m: None,
    code_version: str | None = None,
) -> dict[str, Any]:
    if split not in SPLITS:
        raise ValueError(f"split must be one of {sorted(SPLITS)}")
    if runs < 1:
        raise ValueError("runs must be at least 1")
    unknown = sorted(set(detectors) - set(VERSIONS)) + sorted(set(names) - set(SCENARIOS))
    if unknown:
        raise ValueError(f"unknown detectors or scenarios: {', '.join(unknown)}")
    base = base if base is not None else load_base()
    spec0, mech0, params = base_inputs(base)
    started = datetime.now(UTC).isoformat(timespec="seconds")
    seeds = [split_seed(spec0.seed, split, i) for i in range(runs)]
    scenarios: dict[str, Any] = {}
    for name in names:
        spec, mech = build_scenario(name, spec0, mech0, params)
        parts: dict[tuple[str, str], list[dict[str, Any]]] = {}
        part_runs: dict[tuple[str, str], list[str]] = {}
        seconds = dict.fromkeys(detectors, 0.0)
        engine_seconds = 0.0
        skipped: dict[str, str] = {}
        t0 = time.perf_counter()
        for i, seed in enumerate(seeds):
            log(f"{name}: run {i + 1}/{runs} (seed {seed})")
            with tempfile.TemporaryDirectory(prefix="xray-comparison-") as tmp:
                pair = run_pair(spec.model_copy(update={"seed": seed}), mech, params, detectors, Path(tmp))
            engine_seconds += pair["engine_seconds"]
            for role_name, role in pair["roles"].items():
                skipped.update(role["skipped"])
                for d in detectors:
                    seconds[d] += role["seconds"][d]
                    parts.setdefault((d, role_name), []).extend(role["parts"][d])
                    part_runs.setdefault((d, role_name), []).extend([str(seed)] * len(role["parts"][d]))
        wall = time.perf_counter() - t0
        samples = len(parts.get((detectors[0], "scenario"), []))
        scenarios[name] = {
            "directive_scenario": SCENARIOS[name].directive,
            "title": SCENARIOS[name].title,
            "positives": SCENARIOS[name].positives,
            "spec": spec.model_dump(mode="json"),
            "evaluation": mech.model_dump(mode="json") if mech is not None else None,
            "n": {
                "runs": runs,
                "screened_replicates_per_variant": samples,
                "agents": int(pair["roles"]["scenario"]["agents"]),
                "horizon_days": spec.horizon_days,
            },
            "skipped": skipped,
            "methods": {
                d: {
                    "role": ROLES.get(d, "production"),
                    "version": VERSIONS[d],
                    "scenario": pool(parts.get((d, "scenario"), []), part_runs.get((d, "scenario"), [])),
                    "baseline": pool(parts.get((d, "baseline"), []), part_runs.get((d, "baseline"), [])),
                    "false_signals": {
                        "scenario": false_signals(parts.get((d, "scenario"), [])),
                        "baseline": false_signals(parts.get((d, "baseline"), [])),
                    },
                    "runtime_seconds": round(seconds[d], 3),
                }
                for d in detectors
            },
            "runtime_seconds": {"wall": round(wall, 3), "engine": round(engine_seconds, 3)},
        }
    return {
        "meta": {
            "split": split,
            "runs": runs,
            "base_seed": spec0.seed,
            "seeds": [str(s) for s in seeds],
            "engine_version": ENGINE_VERSION,
            "detectors": {d: VERSIONS[d] for d in detectors},
            "matching": {"jaccard_min": JACCARD_MIN, "k_precision": K_PRECISION, "k_recall": K_RECALL},
            "base": base["provenance"],
            "data_class": "simulation_output",
            "note": "Synthetic-market measurements of detector behaviour, never real-world detection accuracy.",
            "started": started,
            "finished": datetime.now(UTC).isoformat(timespec="seconds"),
            "code_version": code_version,
            "machine": _machine(),
        },
        "scenarios": scenarios,
    }


VOLATILE_META = ("started", "finished", "code_version", "machine")


def comparable(result: dict[str, Any]) -> dict[str, Any]:
    """The result without what legitimately differs between two runs of one configuration and seed: timings,
    timestamps, the machine and the code checkout. §17: everything left must be identical."""
    out = json.loads(json.dumps(result))
    for key in VOLATILE_META:
        out["meta"].pop(key, None)
    for scenario in out["scenarios"].values():
        scenario.pop("runtime_seconds", None)
        for method in scenario["methods"].values():
            method.pop("runtime_seconds", None)
    return out


def _machine() -> dict[str, str]:
    return {
        "platform": platform.platform(),
        "processor": platform.machine(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "duckdb": duckdb.__version__,
    }


def _ratio(entry: dict[str, Any]) -> str:
    return f"{entry['numerator']}/{entry['denominator']}" if entry["denominator"] else "n/a"


def summary_lines(result: dict[str, Any]) -> list[str]:
    lines = [f"split {result['meta']['split']}, {result['meta']['runs']} runs per scenario"]
    for name, scenario in result["scenarios"].items():
        lines.append(f"{name} (positives: {'yes' if scenario['positives'] else 'no'})")
        for d, m in scenario["methods"].items():
            s = m["scenario"]
            lines.append(
                f"  {d:<22} P@5 {_ratio(s['precision_at_5'])} R@20 {_ratio(s['recall_at_20'])} "
                f"event P {_ratio(s['event_precision'])} R {_ratio(s['event_recall'])} cards {s['cards']} "
                f"false/queue {m['false_signals']['scenario']['false_cards_per_queue']} "
                f"common-shock {_ratio(s['false_during_common_shock'])} baseline cards {m['baseline']['cards']} "
                f"{m['runtime_seconds']} s"
            )
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--split", choices=sorted(SPLITS), required=True)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--scenarios", default="all")
    parser.add_argument("--detectors", default="all")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--code-version", help="the checkout's commit, recorded in the result's meta")
    args = parser.parse_args(argv)
    names = tuple(SCENARIOS) if args.scenarios == "all" else tuple(args.scenarios.split(","))
    detectors = METHODS if args.detectors == "all" else tuple(args.detectors.split(","))
    try:
        result = evaluate(
            args.split,
            args.runs,
            names,
            detectors,
            log=lambda m: print(m, file=sys.stderr, flush=True),
            code_version=args.code_version,
        )
    except ValueError as exc:
        parser.error(str(exc))
    if args.out is not None:
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("\n".join(summary_lines(result)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
