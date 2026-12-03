"""The virtual population: owners with branches (V-0001...), their regions, strategies and heterogeneity.

Identities are virtual and never real merchants: agents are `V-0001`, owners `O-001`, branches `O-001/B1`. Same-owner
branches share the owner id; branches of a `central_chain` owner also share its pricing parameters (the head office
decides). Entrant slots (competitor_entry) are allocated up front so that a baseline and its scenario have the same
arrays: the baseline never activates them.

Each scenario region has a cost level, exp(location_dispersion_sd * z) with z standard normal and centred across the
scenario's regions (their geometric mean is 1, so location moves prices between regions, never the price level), drawn
from its own random stream: at sd 0 every level is exactly 1 and every other draw is unchanged."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from xray.contracts.simulation import ScenarioSpecV1
from xray.modules.simulation.mechanisms import STRATEGIES, EvaluationMechanisms
from xray.modules.simulation.parameters import ResolvedParameters
from xray.modules.simulation.seeds import run_stream
from xray.modules.simulation.validation import scenario_regions

STRATEGY_CODE = {name: i for i, name in enumerate(STRATEGIES)}


@dataclass(frozen=True)
class Population:
    agent_ids: tuple[str, ...]
    owner_ids: tuple[str, ...]  # per agent
    branch_ids: tuple[str, ...]  # per agent
    owner_idx: np.ndarray  # (N,) int
    region_idx: np.ndarray  # (N,) int into regions
    regions: tuple[str, ...]
    strategy: np.ndarray  # (N,) int code (STRATEGY_CODE), owner-level
    entrant: np.ndarray  # (N,) bool: slot for competitor_entry, inactive at start
    disclosed: np.ndarray  # (N,) bool: owner disclosed to detectors (obs.entities.owner_verified)
    markup_mult: np.ndarray  # (N, K) multiplier of the base markup
    lam_mult: np.ndarray  # (N,) multiplier of the adjustment speed
    lag: np.ndarray  # (N,) int response lag in days
    proc_mult: np.ndarray  # (N, K) procurement terms
    demand_weight: np.ndarray  # (N, K) share of base demand
    location_mult: np.ndarray  # (N,) cost level of the agent's region (location_dispersion_sd)

    @property
    def n(self) -> int:
        return len(self.agent_ids)

    @property
    def n_owners(self) -> int:
        return int(self.owner_idx.max()) + 1 if self.n else 0

    def branches_of(self, owner: int) -> np.ndarray:
        return np.flatnonzero(self.owner_idx == owner)

    def chains(self) -> list[np.ndarray]:
        """Agent indices of each central_chain owner with at least two branches."""
        out = []
        for owner in range(self.n_owners):
            members = self.branches_of(owner)
            if len(members) >= 2 and self.strategy[members[0]] == STRATEGY_CODE["central_chain"]:
                out.append(members)
        return out


def region_cost_levels(seed: int, regions: int, sd: float) -> np.ndarray:
    """The cost level of each scenario region, in scenario_regions order: exp(sd * (z - mean z)) with z standard
    normal from the run's own `location` stream, so the levels' geometric mean is 1, and exactly 1 at sd 0. Every
    replicate, the baseline and the scenario share them (a run-level stream)."""
    z = run_stream(seed, "location").standard_normal(regions)
    return np.exp(sd * (z - z.mean()))


def build_population(
    spec: ScenarioSpecV1, params: ResolvedParameters, mechanisms: EvaluationMechanisms | None
) -> Population:
    rng = run_stream(spec.seed, "population")
    own_rng = run_stream(spec.seed, "ownership")
    regions = tuple(scenario_regions(spec))
    pop_regions = [r for r in (spec.population.regions or regions) if r in regions] or list(regions)
    k = len(spec.products)

    mix = spec.population.strategy_mix
    names = [s for s in STRATEGIES if mix.get(s, 0.0) > 0]
    probs = np.array([mix[s] for s in names], dtype=float)
    probs /= probs.sum()
    branch_choices = np.array(spec.population.branches_per_owner, dtype=int)

    owner_idx: list[int] = []
    region_idx: list[int] = []
    strategy: list[int] = []
    entrant: list[bool] = []
    for owner in range(spec.population.owners):
        n_branches = int(rng.choice(branch_choices))
        code = STRATEGY_CODE[names[int(rng.choice(len(names), p=probs))]]
        for _ in range(n_branches):
            owner_idx.append(owner)
            region_idx.append(regions.index(pop_regions[int(rng.integers(len(pop_regions)))]))
            strategy.append(code)
            entrant.append(False)
    # Entrant slots: one single-branch independent owner each, in the shock's regions (round robin).
    next_owner = spec.population.owners
    for shock in spec.shocks:
        if shock.target != "competitor_entry":
            continue
        targets = shock.regions or [pop_regions[int(rng.integers(len(pop_regions)))]]
        for j in range(int(shock.value or 0)):
            owner_idx.append(next_owner)
            region_idx.append(regions.index(targets[j % len(targets)]))
            strategy.append(STRATEGY_CODE["partial_adjustment"])
            entrant.append(True)
            next_owner += 1

    n = len(owner_idx)
    owners = np.array(owner_idx, dtype=int)
    strat = np.array(strategy, dtype=int)
    markup_mult = np.exp(rng.normal(0.0, params["markup_dispersion_sd"], size=(n, k)))
    spread = params["adjustment_speed_dispersion"]
    lam_mult = rng.uniform(1.0 - spread, 1.0 + spread, size=n)
    lag = rng.integers(0, int(params["response_lag_max_days"]) + 1, size=n)
    proc_mult = np.exp(rng.normal(0.0, params["procurement_dispersion_sd"], size=(n, k)))
    demand_weight = np.exp(rng.normal(0.0, params["demand_dispersion_sd"], size=(n, k)))
    # A central chain's branches share the head office's pricing parameters and procurement terms.
    chain_code = STRATEGY_CODE["central_chain"]
    for owner in np.unique(owners):
        members = np.flatnonzero(owners == owner)
        if len(members) >= 2 and strat[members[0]] == chain_code:
            head = members[0]
            markup_mult[members] = markup_mult[head]
            lam_mult[members] = lam_mult[head]
            lag[members] = lag[head]
            proc_mult[members] = proc_mult[head]

    levels = region_cost_levels(spec.seed, len(regions), params["location_dispersion_sd"])
    location_mult = levels[np.array(region_idx, dtype=int)]

    share = mechanisms.ownership_disclosed_share if mechanisms is not None else 1.0
    disclosed = np.ones(n, dtype=bool)
    for owner in np.unique(owners):
        members = np.flatnonzero(owners == owner)
        if len(members) >= 2:
            disclosed[members] = bool(own_rng.random() < share)

    width = max(4, len(str(n)))
    owner_width = max(3, len(str(int(owners.max()) + 1 if n else 1)))
    agent_ids = tuple(f"V-{i + 1:0{width}d}" for i in range(n))
    owner_ids = tuple(f"O-{o + 1:0{owner_width}d}" for o in owners)
    branch_ids = []
    seen: dict[int, int] = {}
    for o in owners:
        seen[o] = seen.get(o, 0) + 1
        branch_ids.append(f"O-{o + 1:0{owner_width}d}/B{seen[o]}")
    return Population(
        agent_ids=agent_ids,
        owner_ids=owner_ids,
        branch_ids=tuple(branch_ids),
        owner_idx=owners,
        region_idx=np.array(region_idx, dtype=int),
        regions=regions,
        strategy=strat,
        entrant=np.array(entrant, dtype=bool),
        disclosed=disclosed,
        markup_mult=markup_mult,
        lam_mult=lam_mult,
        lag=lag.astype(int),
        proc_mult=proc_mult,
        demand_weight=demand_weight,
        location_mult=location_mult,
    )
