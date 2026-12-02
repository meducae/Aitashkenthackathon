"""Market simulation laboratory (directive 04, market_digital_twin, calibration, detector validation, consumer impact).

Engine: vectorised NumPy over (agents x products) per day; `numpy.random.SeedSequence` streams per component so a
baseline and its scenario share common random numbers; agents decide simultaneously from the previous day's state
(no dependence on iteration order). Daily schedule, fixed and documented: 1 external factors, 2 producer/wholesale,
3 procurement and distribution costs, 4 inventory, 5 local demand, 6 pricing policy, 7 price adjustment,
8 demand allocation, 9 inventory and finances, 10 persist observations, 11 run the production surveillance and
screening engines, 12 record truth and detected events.

Endpoints (/api/v1), permission `simulation.run` for writes and `market.read` for reads (lead adds the permission):
  POST /simulation/scenarios                    ScenarioSpecV1 -> ScenarioOut
  GET  /simulation/scenarios                    Page[ScenarioOut]
  POST /simulation/scenarios/{id}/validate      -> ValidationReport (units, dependencies, double counting, ranges)
  POST /simulation/runs                         RunRequest -> JobRef (baseline + scenario, matched seeds)
  GET  /simulation/runs/{id}                    RunOut (progress, timings, artefact sha256)
  GET  /simulation/runs/{id}/results            AnalyticResult tables (daily price paths with intervals)
  GET  /simulation/runs/{id}/observations       paged simulated observations (obs.price_observations shape)
  POST /simulation/runs/{id}/cancel             -> RunOut
  POST /simulation/compare                      {baseline_run_id, scenario_run_id} -> AnalyticResult differences
  GET  /simulation/runs/{id}/consumer-impact    -> AnalyticResult (fixed basket, simulated expenditure, intervals)
  POST /calibration/runs, GET /calibration/runs/{id}
  POST /detector-evaluations, GET /detector-evaluations/{id}   (truth is read only by the evaluation service)
  GET  /simulation/parameters                   the versioned parameter registry with identifiability
Every output carries data class simulation_output (results) or estimated_parameters (calibration); simulated agents
are virtual (V-0001...) and never carry real merchant identities."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import Field, model_validator

from xray.contracts.analytics import StrictModel
from xray.core.schemas import ApiModel

SCENARIO_SPEC_VERSION = "scenario.v1"

ShockTarget = Literal[
    "usd_uzs",
    "inflation",
    "wholesale_price",
    "offered_supply",
    "import_cost",
    "fuel_transport",
    "tax_tariff",
    "seasonal_demand",
    "local_demand",
    "competitor_entry",
    "competitor_exit",
    "pricing_behavior",
]
# Every input states its unit; ambiguous shocks are rejected by validation.
ShockUnit = Literal["percent_change", "percentage_points", "absolute", "count", "trajectory"]


class TrajectoryPoint(StrictModel):
    day: int = Field(ge=0)
    value: float


class ShockSpec(StrictModel):
    target: ShockTarget
    unit: ShockUnit
    value: float | None = None
    trajectory: list[TrajectoryPoint] = Field(default_factory=list, max_length=1000)
    start_day: int = Field(ge=0)
    end_day: int | None = Field(default=None, ge=0)  # None: persists to the horizon
    product_keys: list[str] = Field(default_factory=list, max_length=30)
    regions: list[str] = Field(default_factory=list, max_length=14)
    # How the shock enters the model, from the causal graph (e.g. inflation -> operating costs). Required for
    # inflation so it is applied once, through a named channel.
    channel: (
        Literal["costs", "demand", "wholesale", "fx_pass_through", "supply", "structure", "behavior"] | None
    ) = None
    note: str | None = Field(default=None, max_length=400)

    @model_validator(mode="after")
    def _units(self) -> ShockSpec:
        if self.unit == "trajectory" and not self.trajectory:
            raise ValueError("trajectory shocks need trajectory points")
        if self.unit != "trajectory" and self.value is None:
            raise ValueError("value is required unless unit is trajectory")
        return self


class CoordinationTest(StrictModel):
    """Synthetic coordinated pricing for detector validation only (recorded in the hidden truth table)."""

    owners: int = Field(ge=2, le=20)
    product_key: str
    start_day: int = Field(ge=0)
    duration_days: int = Field(ge=1, le=365)
    move_pct: float = Field(ge=0.1, le=50.0)
    repeat_every_days: int | None = Field(default=None, ge=2)


class PopulationSpec(StrictModel):
    owners: int = Field(ge=1, le=2000)
    branches_per_owner: list[int] = Field(
        default_factory=lambda: [1], min_length=1, max_length=20
    )  # distribution
    regions: list[str] = Field(default_factory=list, max_length=14)
    strategy_mix: dict[str, float] = Field(default_factory=lambda: {"partial_adjustment": 1.0})


class DemandSpec(StrictModel):
    model: Literal["constant_elasticity", "logit"] = "constant_elasticity"
    elasticity: float = Field(default=-0.3, le=0.0, ge=-5.0)  # assumption unless a parameter ref is given
    elasticity_ref: str | None = None  # dna/calibration parameter id when estimated


class PricingSpec(StrictModel):
    rule: Literal["partial_adjustment"] = "partial_adjustment"
    adjustment_speed: float = Field(default=0.3, gt=0.0, le=1.0)  # lambda
    menu_cost_threshold_pct: float = Field(default=1.0, ge=0.0, le=20.0)
    asymmetry: float = Field(default=1.0, ge=0.2, le=5.0)  # >1: increases pass through faster than decreases
    markup: float = Field(default=0.12, ge=0.0, le=2.0)


class ScenarioSpecV1(StrictModel):
    spec_version: Literal["scenario.v1"] = "scenario.v1"
    name: str = Field(min_length=3, max_length=160)
    products: list[str] = Field(min_length=1, max_length=30)
    regions: list[str] = Field(default_factory=list, max_length=14)
    start_date: date
    horizon_days: int = Field(ge=7, le=1095)
    parameter_set_id: str | None = None  # None: the active calibrated set
    population: PopulationSpec
    demand: DemandSpec = Field(default_factory=DemandSpec)
    pricing: PricingSpec = Field(default_factory=PricingSpec)
    shocks: list[ShockSpec] = Field(default_factory=list, max_length=50)
    coordination_tests: list[CoordinationTest] = Field(default_factory=list, max_length=10)
    seed: int = Field(default=20261202, ge=0)
    replicates: int = Field(default=20, ge=1, le=500)  # Monte Carlo runs for intervals


class ValidationIssue(ApiModel):
    path: str
    code: str
    message_uz: str
    severity: Literal["error", "warning"]


class ValidationReport(ApiModel):
    valid: bool
    issues: list[ValidationIssue]
    causal_graph: dict[str, list[str]]  # factor -> channels it enters (each exactly once)
    assumptions: list[dict[str, str | float | None]]  # every parameter that is an assumption, with its value


class ScenarioOut(ApiModel):
    id: str
    name: str
    spec: ScenarioSpecV1
    validation: ValidationReport | None
    created_at: str


class RunRequest(StrictModel):
    scenario_id: str
    with_baseline: bool = True
    run_detectors: bool = True


class RunOut(ApiModel):
    id: str
    scenario_id: str
    role: Literal["baseline", "scenario"]
    paired_run_id: str | None
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    seed: str
    replicates: int
    horizon_days: int
    n_agents: int
    n_products: int
    engine_version: str
    artifact_sha256: str | None
    progress: dict[str, float | int | str]
    metrics: dict[str, float | int | str]
    data_class: Literal["simulation_output"] = "simulation_output"
