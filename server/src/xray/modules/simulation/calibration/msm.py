"""Simulated moments for the parameters that only the model links to an observed aggregate.

District dispersion: narx.stat.uz publishes district averages, not store prices. In the model the cross-district
coefficient of variation of district mean prices depends on the agent-level dispersion of markups and procurement
costs and on how many stores a district average covers (a scenario assumption). One observed moment cannot separate
the two dispersion parameters: the method scans a grid, keeps every point whose distance to the target is within the
chi-square(1) 95 % bound, and returns several plausible parameter sets along that ridge instead of a single winner.
The same seed is used at every grid point (common random numbers), so the objective is smooth in the parameters.

The grid stops at the economically plausible limits (MARKUP_GRID, PROCUREMENT_GRID), never at the target. Its reach,
the range of moments it attains, is recorded with every run; a target beyond the reach is stated as such, with the
reach and the assumptions, and the two parameters stay scenario assumptions (target_position)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np

from xray.contracts.simulation import PopulationSpec, ScenarioSpecV1
from xray.modules.simulation.engine import simulate_replicate
from xray.modules.simulation.parameters import ResolvedParameters, resolve
from xray.modules.simulation.plan import compile_plan
from xray.modules.simulation.population import build_population

CHI2_1_95 = 3.841
# Plausible limits for one city's retail staples, stated assumptions (no store-level prices in the snapshot to estimate
# them): markup multiplier sd 0.5 puts the 5-95 % range of markups at 5.3-27.3 % around the scenario's 12 %; procurement
# sd 0.15 puts purchase costs at 0.78-1.28 times the city mean. Wider values would put the 5th and 95th percentile shops
# of one city more than 1.64 times apart in what they pay for the same sugar, or their markup above about a third
# (markup sd 0.6: 32 %). docs/simulation/CALIBRATION.md has the reach these limits give.
MARKUP_GRID = (0.0, 0.05, 0.10, 0.15, 0.20, 0.30, 0.40, 0.50)
PROCUREMENT_GRID = (0.0, 0.02, 0.04, 0.06, 0.08, 0.10, 0.12, 0.15)
HORIZON_DAYS = 84
QUIET_EXTERNAL = {"fx_vol_daily_pct": 0.0, "fuel_vol_daily_pct": 0.0, "import_price_vol_daily_pct": 0.0}


@dataclass(frozen=True)
class GridPoint:
    markup_sd: float
    procurement_sd: float
    moment: float
    distance: float  # ((moment - target) / se)^2
    plausible: bool


def simulated_dispersion(
    base: ResolvedParameters,
    markup_sd: float,
    procurement_sd: float,
    *,
    regions: int,
    agents_per_region: int,
    seed: int,
) -> float:
    """Median over weeks of the cross-region coefficient of variation of region mean shelf prices."""
    records = [dict(r) for r in base.records]
    values = {
        "markup_dispersion_sd": markup_sd,
        "procurement_dispersion_sd": procurement_sd,
        **QUIET_EXTERNAL,
    }
    for r in records:
        if r["name"] in values:
            r["value"] = values[r["name"]]
    params = resolve(records)
    spec = ScenarioSpecV1(
        name="calibration: district dispersion",
        products=["x"],
        start_date=date(2025, 1, 6),
        horizon_days=HORIZON_DAYS,
        population=PopulationSpec(
            owners=regions * agents_per_region,
            branches_per_owner=[1],
            regions=[f"d{i}" for i in range(regions)],
        ),
        seed=seed,
        replicates=1,
    )
    population = build_population(spec, params, None)
    plan = compile_plan(spec, params, None, population, with_baseline=False)
    trace = simulate_replicate(plan, 0, trace=True).trace
    assert trace is not None
    price = trace.price[:, 0, :, 0].astype(float)  # (T, N)
    active = trace.active[:, 0, :]
    region = population.region_idx
    weekly = []
    for w in range(HORIZON_DAYS // 7):
        days = slice(7 * w, 7 * w + 7)
        means = []
        for g in range(regions):
            members = (region == g)[None, :] & active[days]
            if members.any():
                means.append(float(price[days][members].mean()))
        if len(means) >= 3:
            weekly.append(float(np.std(means, ddof=1) / np.mean(means)))
    return float(np.median(weekly)) if weekly else float("nan")


def _limit(field: str, kind: str) -> int:
    for m in PopulationSpec.model_fields[field].metadata:
        if hasattr(m, kind):
            return int(getattr(m, kind))
    raise RuntimeError(f"PopulationSpec.{field} has no {kind}")


MAX_REGIONS = _limit("regions", "max_length")  # the contract's limits, read rather than copied
MAX_OWNERS = _limit("owners", "le")
MIN_REGIONS = 3


def population_size(districts: int, agents_per_district: int) -> tuple[int, int]:
    """Virtual regions and agents per region for the dispersion moment, inside PopulationSpec's limits by
    construction: one virtual region per observed district up to MAX_REGIONS, and at most MAX_OWNERS agents."""
    regions = min(max(MIN_REGIONS, districts), MAX_REGIONS)
    return regions, max(1, min(agents_per_district, MAX_OWNERS // regions))


def grid_search(
    base: ResolvedParameters,
    target: float,
    se: float,
    *,
    regions: int,
    agents_per_region: int,
    seed: int,
    markup_grid: Sequence[float] = MARKUP_GRID,
    procurement_grid: Sequence[float] = PROCUREMENT_GRID,
    check: Callable[[], None] | None = None,
) -> list[GridPoint]:
    points = []
    for m in markup_grid:
        for p in procurement_grid:
            if check is not None:
                check()
            moment = simulated_dispersion(
                base, m, p, regions=regions, agents_per_region=agents_per_region, seed=seed
            )
            distance = ((moment - target) / se) ** 2 if np.isfinite(moment) else float("inf")
            points.append(GridPoint(m, p, moment, float(distance), bool(distance <= CHI2_1_95)))
    return points


def target_position(
    points: Sequence[GridPoint], target: float, se: float, *, agents_per_region: int
) -> dict[str, Any]:
    """Where the target lies against the grid's reach: `within`, or `above` / `below` when even the nearest attained
    moment is outside the chi-square(1) 95 % bound. Outside the reach the note says so plainly, with the reach and the
    assumptions behind it, instead of reporting an edge point."""
    moments = [p.moment for p in points if np.isfinite(p.moment)]
    if not moments:
        return {"attainable_cv": None, "position": "unknown", "note_uz": "Panjarada hisoblangan moment yo‘q"}
    lo, hi = min(moments), max(moments)
    bound = float(np.sqrt(CHI2_1_95)) * se
    position = "above" if target - hi > bound else "below" if lo - target > bound else "within"
    note = None
    if position != "within":
        side = "yuqori" if position == "above" else "past"
        m_max = max(p.markup_sd for p in points)
        p_max = max(p.procurement_sd for p in points)
        note = (
            f"Maqsad (tumanlar bo‘yicha CV {target:.4f} ± {se:.4f}) model ishonchli chegaralarda erisha oladigan "
            f"oraliqdan {side} ({lo:.4f}–{hi:.4f}: ustama tarqoqligi sd ≤ {m_max:g}, xarid tarqoqligi sd ≤ {p_max:g}, "
            f"tuman o‘rtachasiga {agents_per_region} ta savdo nuqtasi farazi). Dispersiya parametrlari baholanmadi va "
            "ssenariy farazi bo‘lib qoladi."
        )
        if position == "above":
            note += " Modelda tuman darajasidagi narx farqi (joylashuv, savdo formati) yo‘q."
    return {"attainable_cv": [lo, hi], "position": position, "note_uz": note}


def plausible_sets(points: Sequence[GridPoint], limit: int = 3) -> list[GridPoint]:
    """The best point and the two ends of the plausible ridge (by markup dispersion), without duplicates."""
    ok = [p for p in points if p.plausible]
    if not ok:
        return []
    best = min(ok, key=lambda p: (p.distance, p.markup_sd, p.procurement_sd))
    low = min(ok, key=lambda p: (p.markup_sd, p.distance))
    high = max(ok, key=lambda p: (p.markup_sd, -p.distance))
    chosen: list[GridPoint] = []
    for p in (best, low, high):
        if p not in chosen:
            chosen.append(p)
    return chosen[:limit]


def summary(points: Sequence[GridPoint]) -> dict[str, Any]:
    ok = [p for p in points if p.plausible]
    best = min(ok, key=lambda p: (p.distance, p.markup_sd, p.procurement_sd)) if ok else None
    edges_m = (min(p.markup_sd for p in points), max(p.markup_sd for p in points)) if points else (0.0, 0.0)
    edges_p = (
        (min(p.procurement_sd for p in points), max(p.procurement_sd for p in points))
        if points
        else (0.0, 0.0)
    )
    on_boundary = best is not None and (best.markup_sd in edges_m or best.procurement_sd in edges_p)
    return {
        "grid": [p.__dict__ for p in points],
        "grid_points": len(points),
        "plausible_count": len(ok),
        "best_on_grid_boundary": on_boundary,
        "identification_uz": (
            "Kuchsiz: panjaraning katta qismi maqsadga mos keladi"
            if points and len(ok) > len(points) / 2
            else "Faqat juftlik cheklangan (bitta momentda ikki parametr)"
        ),
        "markup_range": [min(p.markup_sd for p in ok), max(p.markup_sd for p in ok)] if ok else None,
        "procurement_range": [min(p.procurement_sd for p in ok), max(p.procurement_sd for p in ok)]
        if ok
        else None,
    }
