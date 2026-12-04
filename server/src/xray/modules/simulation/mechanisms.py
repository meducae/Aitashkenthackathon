"""Evaluation mechanisms that ScenarioSpecV1 does not carry yet (accepted by the lead as an additive, optional
`ScenarioSpecV1.evaluation` field; module-local until it lands in contracts/simulation.py).

Two kinds:
  * behaviour of the virtual market: independent cost jumps, promotions with (optionally) synchronized endings,
    price leadership;
  * the observation model: missing observations (sparse and in blocks), product mismatch (a different pack recorded
    under the same product key), contaminated records (unit errors), and how much ownership is disclosed to the
    detectors.

Every mechanism that a detector could mistake for coordination is written to the hidden truth table with the
classification a correct analysis should reach. Strategy names usable in PopulationSpec.strategy_mix are listed in
STRATEGIES."""

from __future__ import annotations

from pydantic import Field

from xray.contracts.analytics import StrictModel

STRATEGIES = ("partial_adjustment", "central_chain", "price_leader", "follower", "promotional")


class PromotionSpec(StrictModel):
    discount_pct: float = Field(default=10.0, gt=0.0, le=60.0)
    duration_days: int = Field(default=7, ge=1, le=60)
    every_days: int = Field(default=28, ge=2, le=365)
    synchronized_end: bool = True  # every promotional owner ends on the same day (a promotion calendar)
    first_start_day: int = Field(default=10, ge=0)


class PriceLeadershipSpec(StrictModel):
    follower_lag_days: int = Field(default=2, ge=1, le=30)


class ProductMismatchSpec(StrictModel):
    agents: int = Field(default=4, ge=1, le=200)
    day: int = Field(default=200, ge=1)
    size_ratio: float = Field(default=0.9, gt=0.1, lt=2.0)  # recorded pack / true pack, e.g. 900 ml vs 1 l
    product_key: str | None = None  # default: the first product


class EvaluationMechanisms(StrictModel):
    independent_jump_rate_per_year: float = Field(default=0.0, ge=0.0, le=52.0)  # per agent and product
    independent_jump_pct: float = Field(default=8.0, gt=0.0, le=100.0)
    promotion: PromotionSpec | None = None  # used by owners with the `promotional` strategy
    price_leadership: PriceLeadershipSpec | None = None  # used by `price_leader` / `follower` owners
    missing_rate: float = Field(default=0.0, ge=0.0, le=0.5)  # sparse, independent missing agent-days
    missing_blocks: int = Field(default=0, ge=0, le=200)  # contiguous 14-42 day gaps of one agent and product
    product_mismatch: ProductMismatchSpec | None = None
    contaminated_rate: float = Field(default=0.0, ge=0.0, le=0.05)  # records with a x1000 or /1000 unit error
    ownership_disclosed_share: float = Field(default=1.0, ge=0.0, le=1.0)  # of multi-branch owners


# Mechanism names written to sim.truth_events.mechanism, and what a correct analysis concludes.
EXPECTED = {
    "coordinated_parallel": "group_specific_{direction}",  # synthetic coordination: should be flagged
    "repeated_coordinated_parallel": "group_specific_{direction}",
    "coordination_unwind": "coordination_unwind",  # the end of a synthetic episode (gradual, not required)
    "common_cost_shock": "common_shock",
    "seasonal_demand": "common_shock",
    "supply_disruption": "common_shock",
    "local_demand": "common_shock",
    "chain_central_pricing": "same_owner",
    "promotion_start": "promotion_effect",  # with one calendar, promotions also start together (a joint cut)
    "promotion_end": "promotion_effect",
    "price_leadership": "leader_follower",
    "independent_increase": "independent_move",
    "missing_observations": "data_quality",
    "product_mismatch": "data_quality",
    "contaminated_records": "data_quality",
}
POSITIVE_PREFIX = "group_specific_"  # expected classifications a group detector should report
NEUTRAL = frozenset(
    {"leader_follower", "coordination_unwind"}
)  # neither required nor counted against a detector
