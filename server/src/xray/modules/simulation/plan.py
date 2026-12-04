"""Compiles a validated scenario into what the engine needs: per-variant shock arrays and the mechanism plan, plus
the truth events of every planned mechanism.

Variants: index 0 is the baseline (the same spec with no shocks and no coordination tests; the same population,
parameters, evaluation mechanisms and random streams), index 1 the scenario. A run without a baseline has only the
scenario variant.

Shock semantics (the units table in units.py fixes what each value means):
  * percent_change: multiplies the target's baseline path by (1 + v/100) on [start_day, end_day]; after end_day the
    path returns to its baseline;
  * percentage_points (inflation): changes the annual rate on the active days; the accumulated level difference
    persists after end_day (prices do not fall back when inflation slows);
  * percentage_points (tax_tariff): adds to the tariff rate on the active days;
  * absolute (usd_uzs): the rate level replaces the baseline path on the active days;
  * trajectory: linear interpolation between the given (day, value) points from start_day; the last value holds
    until end_day; zero before the first point.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from xray.contracts.simulation import ScenarioSpecV1, ShockSpec
from xray.modules.simulation.mechanisms import EXPECTED, EvaluationMechanisms, PromotionSpec
from xray.modules.simulation.parameters import ResolvedParameters
from xray.modules.simulation.population import STRATEGY_CODE, Population
from xray.modules.simulation.seeds import run_stream

COMMON_SHOCK_WINDOW = 42  # days after a cost or demand shock in which market-wide adjustment is expected
COST_TARGETS = {"usd_uzs", "wholesale_price", "import_cost", "fuel_transport", "tax_tariff"}


@dataclass
class VariantPaths:
    fx_mult: np.ndarray  # (S, T)
    fx_abs: np.ndarray  # (S, T), NaN where not set
    infl_cost: np.ndarray  # (S, T) cumulative log level added to the operating-cost price level
    infl_demand: np.ndarray  # (S, T) cumulative log level added to the demand reference price level
    wholesale_mult: np.ndarray  # (S, K, T)
    supply_mult: np.ndarray  # (S, K, T)
    import_mult: np.ndarray  # (S, K, T)
    fuel_mult: np.ndarray  # (S, T)
    tariff_add: np.ndarray  # (S, K, T) percentage points
    demand_mult: np.ndarray  # (S, K, T)
    local_mult: np.ndarray  # (S, K, Rg, T)
    lam_abs: np.ndarray  # (S, T), NaN where not set
    markup_add: np.ndarray  # (S, T) fraction
    active_from: np.ndarray  # (S, N) first active day
    active_to: np.ndarray  # (S, N) first inactive day


@dataclass(frozen=True)
class Episode:
    variant: int
    agents: np.ndarray  # agent indices
    product: int
    start: int
    end: int  # inclusive
    move_pct: float


@dataclass
class MechanismPlan:
    episodes: list[Episode] = field(default_factory=list)
    jumps: list[tuple[int, int, int, float]] = field(default_factory=list)  # (day, agent, product, pct)
    promo_on: np.ndarray | None = None  # (T, N) bool
    promo_discount: float = 0.0
    leader: int | None = None  # agent index of the price leader
    followers: np.ndarray | None = None  # agent indices
    follower_lag: int = 0
    missing_blocks: list[tuple[int, int, int, int]] = field(
        default_factory=list
    )  # (agent, product, start, end)
    missing_rate: float = 0.0
    mismatch_agents: np.ndarray | None = None
    mismatch_product: int = 0
    mismatch_day: int = 0
    mismatch_ratio: float = 1.0
    contaminated_rate: float = 0.0


@dataclass
class RunPlan:
    spec: ScenarioSpecV1
    params: ResolvedParameters
    mechanisms: EvaluationMechanisms | None
    population: Population
    variants: tuple[str, ...]  # ("baseline", "scenario") or ("scenario",)
    paths: VariantPaths
    plan: MechanismPlan
    truth: dict[str, list[dict[str, Any]]]  # variant name -> truth events

    @property
    def T(self) -> int:  # noqa: N802
        return self.spec.horizon_days

    @property
    def K(self) -> int:  # noqa: N802
        return len(self.spec.products)


def _shock_profile(shock: ShockSpec, horizon: int) -> np.ndarray:
    """(T,) values in the shock's unit on its active days, zero elsewhere."""
    out = np.zeros(horizon)
    end = horizon - 1 if shock.end_day is None else min(shock.end_day, horizon - 1)
    if shock.start_day > end:
        return out
    days = np.arange(shock.start_day, end + 1)
    if shock.unit == "trajectory":
        xs = np.array([p.day for p in shock.trajectory], dtype=float)
        ys = np.array([p.value for p in shock.trajectory], dtype=float)
        vals = np.interp(days, xs, ys, left=0.0, right=float(ys[-1]))
        vals[days < xs[0]] = 0.0
        out[days] = vals
    else:
        out[days] = float(shock.value or 0.0)
    return out


def _active_mask(shock: ShockSpec, horizon: int) -> np.ndarray:
    mask = np.zeros(horizon, dtype=bool)
    end = horizon - 1 if shock.end_day is None else min(shock.end_day, horizon - 1)
    if shock.start_day <= end:
        mask[shock.start_day : end + 1] = True
    return mask


def compile_plan(
    spec: ScenarioSpecV1,
    params: ResolvedParameters,
    mechanisms: EvaluationMechanisms | None,
    population: Population,
    *,
    with_baseline: bool = True,
) -> RunPlan:
    variants = ("baseline", "scenario") if with_baseline else ("scenario",)
    s_count, t_count, k_count = len(variants), spec.horizon_days, len(spec.products)
    rg = len(population.regions)
    n = population.n
    paths = VariantPaths(
        fx_mult=np.ones((s_count, t_count)),
        fx_abs=np.full((s_count, t_count), np.nan),
        infl_cost=np.zeros((s_count, t_count)),
        infl_demand=np.zeros((s_count, t_count)),
        wholesale_mult=np.ones((s_count, k_count, t_count)),
        supply_mult=np.ones((s_count, k_count, t_count)),
        import_mult=np.ones((s_count, k_count, t_count)),
        fuel_mult=np.ones((s_count, t_count)),
        tariff_add=np.zeros((s_count, k_count, t_count)),
        demand_mult=np.ones((s_count, k_count, t_count)),
        local_mult=np.ones((s_count, k_count, rg, t_count)),
        lam_abs=np.full((s_count, t_count), np.nan),
        markup_add=np.zeros((s_count, t_count)),
        active_from=np.where(population.entrant, t_count, 0)[None, :].repeat(s_count, axis=0),
        active_to=np.full((s_count, n), t_count),
    )
    sc = s_count - 1  # scenario variant index
    prod_index = {p: i for i, p in enumerate(spec.products)}
    region_index = {r: i for i, r in enumerate(population.regions)}
    base_rate = params["inflation_annual_pct"]
    truth: dict[str, list[dict[str, Any]]] = {v: [] for v in variants}
    all_agents = list(population.agent_ids)
    all_owners = sorted(set(population.owner_ids))

    entrant_slots = list(np.flatnonzero(population.entrant))
    structure_rng = run_stream(spec.seed, "structure")
    for shock in spec.shocks:
        prof = _shock_profile(shock, t_count)
        mask = _active_mask(shock, t_count)
        ks = [prod_index[p] for p in shock.product_keys] if shock.product_keys else list(range(k_count))
        unit = shock.unit
        target = shock.target
        if target == "usd_uzs":
            if unit == "absolute":
                paths.fx_abs[sc, mask] = prof[mask]
            else:
                paths.fx_mult[sc] *= 1.0 + prof / 100.0
        elif target == "inflation":
            daily = (np.log1p((base_rate + prof) / 100.0) - math.log1p(base_rate / 100.0)) / 365.0
            daily[~mask] = 0.0
            level = np.cumsum(daily)
            if shock.channel == "demand":
                paths.infl_demand[sc] += level
            else:
                paths.infl_cost[sc] += level
        elif target == "wholesale_price":
            paths.wholesale_mult[sc, ks] *= 1.0 + prof / 100.0
        elif target == "offered_supply":
            paths.supply_mult[sc, ks] *= 1.0 + prof / 100.0
        elif target == "import_cost":
            paths.import_mult[sc, ks] *= 1.0 + prof / 100.0
        elif target == "fuel_transport":
            paths.fuel_mult[sc] *= 1.0 + prof / 100.0
        elif target == "tax_tariff":
            paths.tariff_add[sc, ks] += prof
        elif target == "seasonal_demand":
            paths.demand_mult[sc, ks] *= 1.0 + prof / 100.0
        elif target == "local_demand":
            rs = [region_index[r] for r in shock.regions] if shock.regions else list(range(rg))
            for r in rs:
                paths.local_mult[sc, ks, r] *= 1.0 + prof / 100.0
        elif target == "pricing_behavior":
            if unit == "absolute":
                paths.lam_abs[sc, mask] = prof[mask]
            else:
                paths.markup_add[sc] += prof / 100.0
        elif target == "competitor_entry":
            for _ in range(int(shock.value or 0)):
                slot = entrant_slots.pop(0)
                paths.active_from[sc, slot] = shock.start_day
        elif target == "competitor_exit":
            allowed = {region_index[r] for r in shock.regions} if shock.regions else set(range(rg))
            eligible = [
                i
                for i in range(n)
                if not population.entrant[i]
                and population.region_idx[i] in allowed
                and paths.active_to[sc, i] == t_count
            ]
            count = min(int(shock.value or 0), max(0, len(eligible) - 1))
            chosen: list[int] = (
                [int(c) for c in structure_rng.choice(eligible, size=count, replace=False)] if count else []
            )
            for i in chosen:
                paths.active_to[sc, int(i)] = shock.start_day
        truth[variants[sc]].extend(_shock_truth(shock, spec, ks, all_agents, all_owners, population))

    plan = MechanismPlan()
    if spec.coordination_tests:
        _plan_coordination(spec, population, plan, sc, variants, truth)
    if mechanisms is not None:
        _plan_mechanisms(spec, mechanisms, population, plan, variants, truth)
    elif "promotional" in spec.population.strategy_mix:
        _plan_promotions(spec, PromotionSpec(), population, plan, variants, truth)
    _plan_structural_truth(spec, population, plan, variants, truth)
    return RunPlan(
        spec=spec,
        params=params,
        mechanisms=mechanisms,
        population=population,
        variants=variants,
        paths=paths,
        plan=plan,
        truth=truth,
    )


def _event(
    mechanism: str,
    agents: list[str],
    owners: list[str],
    product: str,
    regions: list[str],
    start: int,
    end: int,
    direction: str | None = None,
) -> dict[str, Any]:
    expected = EXPECTED.get(mechanism, mechanism).format(direction=direction or "up")
    return {
        "mechanism": mechanism,
        "agents": agents,
        "owners": owners,
        "product_key": product,
        "geo_scope": {"regions": regions},
        "start_day": int(start),
        "end_day": int(end),
        "expected_classification": expected,
    }


def _shock_truth(
    shock: ShockSpec,
    spec: ScenarioSpecV1,
    ks: list[int],
    agents: list[str],
    owners: list[str],
    population: Population,
) -> list[dict[str, Any]]:
    target = shock.target
    if target in COST_TARGETS or (target == "inflation" and shock.channel == "costs"):
        mechanism = "common_cost_shock"
    elif target == "seasonal_demand":
        mechanism = "seasonal_demand"
    elif target == "local_demand":
        mechanism = "local_demand"
    elif target == "offered_supply":
        mechanism = "supply_disruption"
    else:
        return []
    horizon = spec.horizon_days
    regions = list(shock.regions) if shock.regions else list(population.regions)
    windows = [(shock.start_day, min(horizon - 1, shock.start_day + COMMON_SHOCK_WINDOW - 1))]
    if shock.end_day is not None and shock.end_day + 1 < horizon:
        windows.append((shock.end_day + 1, min(horizon - 1, shock.end_day + COMMON_SHOCK_WINDOW)))
    return [
        _event(mechanism, agents, owners, spec.products[k], regions, a, b) for k in ks for a, b in windows
    ]


def _plan_coordination(
    spec: ScenarioSpecV1,
    population: Population,
    plan: MechanismPlan,
    sc: int,
    variants: tuple[str, ...],
    truth: dict[str, list[dict[str, Any]]],
) -> None:
    rng = run_stream(spec.seed, "coordination")
    incumbents = sorted(
        {int(o) for o, e in zip(population.owner_idx, population.entrant, strict=True) if not e}
    )
    horizon = spec.horizon_days
    for test in spec.coordination_tests:
        chosen = sorted(int(o) for o in rng.choice(incumbents, size=test.owners, replace=False))
        agents_idx = np.flatnonzero(np.isin(population.owner_idx, chosen))
        k = spec.products.index(test.product_key)
        starts = [test.start_day]
        if test.repeat_every_days:
            while starts[-1] + test.repeat_every_days < horizon:
                starts.append(starts[-1] + test.repeat_every_days)
        agent_ids = [population.agent_ids[i] for i in agents_idx]
        owner_ids = sorted({population.owner_ids[i] for i in agents_idx})
        regions = sorted({population.regions[population.region_idx[i]] for i in agents_idx})
        for j, start in enumerate(starts):
            end = min(horizon - 1, start + test.duration_days - 1)
            plan.episodes.append(Episode(sc, agents_idx, k, start, end, test.move_pct))
            mechanism = "coordinated_parallel" if j == 0 else "repeated_coordinated_parallel"
            truth[variants[sc]].append(
                _event(mechanism, agent_ids, owner_ids, test.product_key, regions, start, end, "up")
            )
            if end + 1 < horizon:
                truth[variants[sc]].append(
                    _event(
                        "coordination_unwind",
                        agent_ids,
                        owner_ids,
                        test.product_key,
                        regions,
                        end + 1,
                        min(horizon - 1, end + 28),
                        "down",
                    )
                )


CONTAMINATION_WINDOW_DAYS = 7  # a wrong record enters the day-on-day changes of its day and the next, and the
# week-on-week changes of its week and the next: day + 7 always falls in the next week


def contamination_factor(seed: int, shape: tuple[int, int, int], rate: float) -> np.ndarray | None:
    """Recorded price / true price of the unit-error records, per (day, agent, product): x1000 or /1000 where a record
    is contaminated, 1 elsewhere; None at rate 0. One run-level stream (identical for every replicate and both
    variants), read by the artefact's observations (artifacts.observation_model) and by the truth (_plan_mechanisms),
    so the two always name the same records."""
    if rate <= 0:
        return None
    rng = run_stream(seed, "contamination")
    hit = rng.random(shape) < rate
    up = rng.random(shape) < 0.5
    return np.where(hit, np.where(up, 1000.0, 0.001), 1.0)


def _plan_mechanisms(
    spec: ScenarioSpecV1,
    mech: EvaluationMechanisms,
    population: Population,
    plan: MechanismPlan,
    variants: tuple[str, ...],
    truth: dict[str, list[dict[str, Any]]],
) -> None:
    horizon, k_count, n = spec.horizon_days, len(spec.products), population.n
    incumbents = np.flatnonzero(~population.entrant)
    all_variants = list(variants)

    if mech.independent_jump_rate_per_year > 0:
        rng = run_stream(spec.seed, "jumps")
        lam = mech.independent_jump_rate_per_year * horizon / 365.0
        counts = rng.poisson(lam, size=(n, k_count))
        for i, k in zip(*np.nonzero(counts), strict=True):
            for day in sorted(rng.integers(1, horizon, size=int(counts[i, k]))):
                plan.jumps.append((int(day), int(i), int(k), mech.independent_jump_pct))
        plan.jumps.sort()
        for day, i, k, _ in plan.jumps:
            event = _event(
                "independent_increase",
                [population.agent_ids[i]],
                [population.owner_ids[i]],
                spec.products[k],
                [population.regions[population.region_idx[i]]],
                day,
                min(horizon - 1, day + 13),
                "up",
            )
            for v in all_variants:
                truth[v].append(event)

    if "promotional" in spec.population.strategy_mix:
        _plan_promotions(spec, mech.promotion or PromotionSpec(), population, plan, variants, truth)

    if mech.price_leadership is not None or "follower" in spec.population.strategy_mix:
        leaders = np.flatnonzero(population.strategy == STRATEGY_CODE["price_leader"])
        followers = np.flatnonzero(population.strategy == STRATEGY_CODE["follower"])
        if len(leaders) and len(followers):
            plan.leader = int(leaders[0])
            plan.followers = followers
            lead_spec = mech.price_leadership
            plan.follower_lag = lead_spec.follower_lag_days if lead_spec is not None else 2
            members = [plan.leader, *followers.tolist()]
            agent_ids = [population.agent_ids[i] for i in members]
            owner_ids = sorted({population.owner_ids[i] for i in members})
            regions = sorted({population.regions[population.region_idx[i]] for i in members})
            for product in spec.products:
                event = _event("price_leadership", agent_ids, owner_ids, product, regions, 0, horizon - 1)
                for v in all_variants:
                    truth[v].append(event)

    plan.missing_rate = mech.missing_rate
    if mech.missing_blocks:
        rng = run_stream(spec.seed, "missing")
        for _ in range(mech.missing_blocks):
            i = int(rng.choice(incumbents))
            k = int(rng.integers(k_count))
            length = int(rng.integers(14, 43))
            start = int(rng.integers(0, max(1, horizon - length)))
            end = min(horizon - 1, start + length - 1)
            plan.missing_blocks.append((i, k, start, end))
            event = _event(
                "missing_observations",
                [population.agent_ids[i]],
                [population.owner_ids[i]],
                spec.products[k],
                [population.regions[population.region_idx[i]]],
                start,
                end,
            )
            for v in all_variants:
                truth[v].append(event)

    if mech.product_mismatch is not None:
        mm = mech.product_mismatch
        rng = run_stream(spec.seed, "mismatch")
        count = min(mm.agents, len(incumbents))
        chosen = np.sort(rng.choice(incumbents, size=count, replace=False))
        plan.mismatch_agents = chosen
        plan.mismatch_product = spec.products.index(mm.product_key) if mm.product_key else 0
        plan.mismatch_day = mm.day
        plan.mismatch_ratio = mm.size_ratio
        event = _event(
            "product_mismatch",
            [population.agent_ids[i] for i in chosen],
            sorted({population.owner_ids[i] for i in chosen}),
            spec.products[plan.mismatch_product],
            sorted({population.regions[population.region_idx[i]] for i in chosen}),
            mm.day,
            horizon - 1,
            "down" if mm.size_ratio < 1 else "up",
        )
        for v in all_variants:
            truth[v].append(event)

    plan.contaminated_rate = mech.contaminated_rate
    contaminated = contamination_factor(spec.seed, (horizon, n, k_count), mech.contaminated_rate)
    if contaminated is not None:
        # one event per day and product with every agent whose record carries the unit error (a record that is also
        # missing yields no observation, so its event explains no card)
        hit = contaminated != 1.0
        for day, k in zip(*np.nonzero(hit.any(axis=1)), strict=True):
            wrong = np.flatnonzero(hit[day, :, k])
            event = _event(
                "contaminated_records",
                [population.agent_ids[i] for i in wrong],
                sorted({population.owner_ids[i] for i in wrong}),
                spec.products[k],
                sorted({population.regions[population.region_idx[i]] for i in wrong}),
                int(day),
                min(horizon - 1, int(day) + CONTAMINATION_WINDOW_DAYS),
            )
            for v in all_variants:
                truth[v].append(event)


def _plan_promotions(
    spec: ScenarioSpecV1,
    promo: PromotionSpec,
    population: Population,
    plan: MechanismPlan,
    variants: tuple[str, ...],
    truth: dict[str, list[dict[str, Any]]],
) -> None:
    horizon = spec.horizon_days
    agents = np.flatnonzero(population.strategy == STRATEGY_CODE["promotional"])
    if not len(agents):
        return
    rng = run_stream(spec.seed, "promotion")
    on = np.zeros((horizon, population.n), dtype=bool)
    owners = sorted({int(population.owner_idx[i]) for i in agents})
    offsets = {o: 0 if promo.synchronized_end else int(rng.integers(0, promo.every_days)) for o in owners}
    starts: dict[int, list[int]] = {}
    ends: dict[int, list[int]] = {}
    for owner in owners:
        members = np.flatnonzero(population.owner_idx == owner)
        start = promo.first_start_day + offsets[owner]
        while start < horizon:
            end = min(horizon - 1, start + promo.duration_days - 1)
            on[start : end + 1, members] = True
            starts.setdefault(start, []).extend(int(m) for m in members)
            if end + 1 < horizon:
                ends.setdefault(end + 1, []).extend(int(m) for m in members)
            start += promo.every_days
    plan.promo_on = on
    plan.promo_discount = promo.discount_pct / 100.0
    # the discount starts (a cut) and ends (a rise) for every member at once: both are promotion effects, written to
    # the truth so that a card at either is attributed to the promotion and not left unexplained
    for mechanism, direction, days in (("promotion_start", "down", starts), ("promotion_end", "up", ends)):
        for day, together in sorted(days.items()):
            event = _event(
                mechanism,
                [population.agent_ids[i] for i in together],
                sorted({population.owner_ids[i] for i in together}),
                "*",
                sorted({population.regions[population.region_idx[i]] for i in together}),
                day,
                min(horizon - 1, day + 6),
                direction,
            )
            for product in spec.products:
                for v in variants:
                    truth[v].append({**event, "product_key": product})


def _plan_structural_truth(
    spec: ScenarioSpecV1,
    population: Population,
    plan: MechanismPlan,
    variants: tuple[str, ...],
    truth: dict[str, list[dict[str, Any]]],
) -> None:
    del plan
    for members in population.chains():
        event_agents = [population.agent_ids[i] for i in members]
        regions = sorted({population.regions[population.region_idx[i]] for i in members})
        for product in spec.products:
            event = _event(
                "chain_central_pricing",
                event_agents,
                [population.owner_ids[members[0]]],
                product,
                regions,
                0,
                spec.horizon_days - 1,
            )
            for v in variants:
                truth[v].append(event)
