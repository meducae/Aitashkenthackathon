"""Benchmark of the simulation lab at a stated size (default 300 agents x 30 products x 730 days), stage by stage.

    uv run python -m xray.modules.simulation.benchmark [--agents 300] [--products 30] [--days 730] [--replicates 3]
                                                      [--detectors] [--out FILE.json]

The stages are the code the simulation.run job calls, in the job's order, without the PostgreSQL bookkeeping:
  plan                build_population + compile_plan (baseline and scenario variants, common random numbers)
  artefact_setup      ArtifactWriter for both variants (DuckDB files with the agent, date and product tables)
  per replicate       simulate_replicate (engine), then write_replicate to both variants (persistence), then the
                      output is released; replicates below observation_replicates() also trace every agent's daily
                      state (the observation layer), the rest keep aggregates only, as in the job
  detectors           run_detectors_on_artifact on each variant (only with --detectors; the job runs them when the
                      run asks for detectors)
  store               finalize each DuckDB file and put it into a LocalObjectStore (sha256 + copy), as store_artifact
Timings: time.perf_counter, no tracing. Memory: the process's maximum resident set size (ru_maxrss) after each stage;
it is monotone over the process and includes NumPy, pandas and DuckDB. The numbers are one run on one machine, not a
throughput guarantee."""

from __future__ import annotations

import argparse
import json
import os
import platform
import resource
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import date
from functools import partial
from pathlib import Path
from typing import Any

import duckdb
import numpy as np

from xray.contracts.simulation import PopulationSpec, ScenarioSpecV1, ShockSpec
from xray.core.objectstore import LocalObjectStore
from xray.modules.simulation.artifacts import ArtifactWriter, observation_replicates
from xray.modules.simulation.engine import ENGINE_VERSION, simulate_replicate
from xray.modules.simulation.parameters import resolve
from xray.modules.simulation.plan import compile_plan
from xray.modules.simulation.population import build_population


def _maxrss_mb() -> float:
    scale = 1024 * 1024 if sys.platform == "darwin" else 1024
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / scale


def _stage[T](stage: str, fn: Callable[[], T], stages: dict[str, dict[str, Any]]) -> T:
    t0 = time.perf_counter()
    result = fn()
    stages[stage] = {"seconds": round(time.perf_counter() - t0, 3), "maxrss_mb_after": round(_maxrss_mb(), 1)}
    return result


def benchmark_spec(
    agents: int, products: int, days: int, replicates: int, seed: int = 20261202
) -> ScenarioSpecV1:
    """agents = owners x 3 branches when divisible (chains), otherwise single-branch owners."""
    branches = 3 if agents % 3 == 0 else 1
    return ScenarioSpecV1(
        name=f"Benchmark {agents}x{products}x{days}",
        products=[f"p{i:02d}" for i in range(1, products + 1)],
        start_date=date(2025, 1, 6),
        horizon_days=days,
        population=PopulationSpec(
            owners=agents // branches,
            branches_per_owner=[branches],
            strategy_mix={"partial_adjustment": 0.8, "central_chain": 0.2},
        ),
        shocks=[ShockSpec(target="wholesale_price", unit="percent_change", value=10.0, start_day=days // 3)],
        seed=seed,
        replicates=replicates,
    )


def run(agents: int, products: int, days: int, replicates: int, detectors: bool) -> dict[str, Any]:
    spec = benchmark_spec(agents, products, days, replicates)
    params = resolve()
    stages: dict[str, dict[str, Any]] = {"start": {"seconds": 0.0, "maxrss_mb_after": round(_maxrss_mb(), 1)}}
    population = _stage("plan_population", lambda: build_population(spec, params, None), stages)
    plan = _stage(
        "plan_compile", lambda: compile_plan(spec, params, None, population, with_baseline=True), stages
    )
    if plan.population.n != agents:
        raise SystemExit(f"population has {plan.population.n} agents, expected {agents}")
    obs_reps = observation_replicates(plan)
    per_replicate: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as tmp:
        writers = _stage(
            "artefact_setup",
            lambda: {
                name: ArtifactWriter(plan, v, f"bench-{name}", Path(tmp))
                for v, name in enumerate(plan.variants)
            },
            stages,
        )
        loop_start = time.perf_counter()
        for r in range(replicates):
            t0 = time.perf_counter()
            out = simulate_replicate(plan, r, trace=r < obs_reps)
            t1 = time.perf_counter()
            for w in writers.values():
                w.write_replicate(out)
            t2 = time.perf_counter()
            del out
            per_replicate.append(
                {
                    "replicate": r,
                    "traced": r < obs_reps,
                    "engine_seconds": round(t1 - t0, 3),
                    "persist_seconds": round(t2 - t1, 3),
                    "maxrss_mb_after": round(_maxrss_mb(), 1),
                }
            )
        stages["replicates"] = {
            "seconds": round(time.perf_counter() - loop_start, 3),
            "engine_seconds": round(sum(p["engine_seconds"] for p in per_replicate), 3),
            "persist_seconds": round(sum(p["persist_seconds"] for p in per_replicate), 3),
            "maxrss_mb_after": round(_maxrss_mb(), 1),
            "per_replicate": per_replicate,
        }
        detections: dict[str, Any] = {}
        if detectors:
            from xray.modules.simulation.evaluation.detect import run_detectors_on_artifact

            for name, w in writers.items():
                detections[name] = _stage(
                    f"detectors_{name}", partial(run_detectors_on_artifact, w.con), stages
                )
        store = LocalObjectStore(Path(tmp) / "store")

        def finalize_and_store() -> dict[str, Any]:
            files = {}
            for name, w in writers.items():
                path = w.finalize({"benchmark": True})
                obj = store.put_file(path)
                files[name] = {"bytes": obj.size, "sha256": obj.sha256, "rows": w.rows}
            return files

        files = _stage("store", finalize_and_store, stages)
    return {
        "size": {
            "agents": agents,
            "products": products,
            "days": days,
            "agent_product_days": agents * products * days,
        },
        "replicates": replicates,
        "observation_replicates": obs_reps,
        "variants": list(plan.variants),
        "engine_version": ENGINE_VERSION,
        "total_seconds": round(sum(v["seconds"] for v in stages.values()), 3),
        "stages": stages,
        "artefacts": files,
        "detections": {
            name: {k: v for k, v in d.items() if isinstance(v, int | float | str)}
            for name, d in detections.items()
        }
        or None,
        "machine": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "cpu_count": os.cpu_count(),
            "python": platform.python_version(),
            "numpy": np.__version__,
            "duckdb": duckdb.__version__,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m xray.modules.simulation.benchmark", description=__doc__.split("\n")[0]
    )
    parser.add_argument("--agents", type=int, default=300)
    parser.add_argument("--products", type=int, default=30)
    parser.add_argument("--days", type=int, default=730)
    parser.add_argument("--replicates", type=int, default=3)
    parser.add_argument(
        "--detectors", action="store_true", help="also run the production detectors on the scenario"
    )
    parser.add_argument("--out", type=Path, default=None, help="write the JSON result to this file as well")
    args = parser.parse_args(argv)
    result = run(args.agents, args.products, args.days, args.replicates, args.detectors)
    text = json.dumps(result, indent=2, ensure_ascii=False)
    if args.out is not None:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
