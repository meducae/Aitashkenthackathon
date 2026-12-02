"""Builders for simulation tests (no database)."""

from __future__ import annotations

import hashlib
from datetime import date
from typing import Any

import numpy as np

from xray.contracts.simulation import PopulationSpec, PricingSpec, ScenarioSpecV1
from xray.modules.simulation.engine import ReplicateOutput, simulate_replicate
from xray.modules.simulation.mechanisms import EvaluationMechanisms
from xray.modules.simulation.parameters import resolve
from xray.modules.simulation.plan import RunPlan, compile_plan
from xray.modules.simulation.population import build_population

QUIET = {  # no positional randomness inside the daily loop
    "idiosyncratic_price_sd_pct": 0.0,
    "demand_noise_sd": 0.0,
}
FLAT = {  # no external randomness either
    **QUIET,
    "fx_vol_daily_pct": 0.0,
    "fx_drift_annual_pct": 0.0,
    "fuel_vol_daily_pct": 0.0,
    "import_price_vol_daily_pct": 0.0,
    "wholesale_change_prob_daily": 0.0,
    "seasonal_amplitude_pct": 0.0,
    "inflation_annual_pct": 0.0,
}


def make_spec(**overrides: Any) -> ScenarioSpecV1:
    base: dict[str, Any] = {
        "name": "test scenario",
        "products": ["a", "b"],
        "start_date": date(2025, 1, 6),
        "horizon_days": 120,
        "population": PopulationSpec(owners=12, branches_per_owner=[1], regions=["r1", "r2"]),
        "pricing": PricingSpec(),
        "seed": 7,
        "replicates": 1,
    }
    base.update(overrides)
    return ScenarioSpecV1(**base)


def make_plan(
    spec: ScenarioSpecV1,
    *,
    params: dict[str, float] | None = None,
    mechanisms: EvaluationMechanisms | None = None,
    with_baseline: bool = True,
) -> RunPlan:
    resolved = resolve([{"name": k, "value": v} for k, v in (params or {}).items()])
    population = build_population(spec, resolved, mechanisms)
    return compile_plan(spec, resolved, mechanisms, population, with_baseline=with_baseline)


def run(plan: RunPlan, replicate: int = 0, full_state: bool = True) -> ReplicateOutput:
    return simulate_replicate(plan, replicate, trace=True, full_state=full_state)


def digest(*arrays: np.ndarray) -> str:
    h = hashlib.sha256()
    for a in arrays:
        h.update(np.ascontiguousarray(a).tobytes())
    return h.hexdigest()
