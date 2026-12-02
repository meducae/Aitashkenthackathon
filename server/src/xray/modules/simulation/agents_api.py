"""Agent inspector: the virtual agents of a run with their assumed behaviour, rebuilt deterministically from the run's
stored scenario, seed and parameter set (the same build_plan the job used).

Boundary: nothing from the hidden truth (coordination-test membership, mechanism events) is read or derived here.
Owner and branch ids are shown only where the owner is disclosed (as in obs.entities). For an undisclosed owner the
pricing behaviour (strategy, markup, adjustment speed, lag, procurement terms) is withheld: a central chain's
branches share those values, so showing them would reveal the hidden ownership the detectors are tested without."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Literal

from pydantic import Field
from sqlalchemy import Connection

from xray.contracts.analytics import StrictModel
from xray.core.errors import UnprocessableData
from xray.core.schemas import ApiModel
from xray.modules.simulation import runs
from xray.modules.simulation.mechanisms import STRATEGIES

NOTE_WITHHELD_UZ = (
    "Egasi oshkor qilinmagan: narx xulqi ko‘rsatilmaydi (bir tarmoq filiallari bir xil qiymatlarga ega, ular egani "
    "oshkor qilib qo‘yadi; detektorlar egasiz sinaladi)."
)
NOTE_VIRTUAL_UZ = "Virtual agentlar: haqiqiy korxonalar emas (real_identity = false)."


class AgentsQuery(StrictModel):
    region_id: str | None = Field(default=None, max_length=80)
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


class AgentOut(ApiModel):
    entity_id: str
    region_id: str
    owner_id: str | None  # only where disclosed
    branch_id: str | None
    owner_disclosed: bool
    entrant: bool  # a slot for competitor entry (inactive until the entry day, if any)
    active_from: date | None  # None: never active in this run
    active_until: date | None  # last active day
    behaviour_withheld: bool
    strategy: str | None
    adjustment_speed: float | None  # lambda, share of the gap closed per day
    response_lag_days: int | None
    markup: dict[str, float] | None  # per product: target markup over cost
    procurement_multiplier: dict[str, float] | None  # per product
    demand_weight: dict[str, float]  # per product: share of base demand (agent-level, not shared in a chain)


class BehaviourSource(ApiModel):
    field: str
    label_uz: str
    base: float | None
    base_source: str
    dispersion_parameter: str | None
    dispersion_value: float | None
    identifiability: str | None
    source: str | None


class AgentPage(ApiModel):
    run_id: str
    role: str
    items: list[AgentOut]
    total: int
    limit: int
    offset: int
    sources: list[BehaviourSource]
    notes_uz: list[str]
    data_class: Literal["simulation_output"] = "simulation_output"


def _record(params: Any, name: str) -> dict[str, Any]:
    return next((r for r in params.records if r["name"] == name), {})


def run_agents(conn: Connection, run_row: dict[str, Any], q: AgentsQuery) -> AgentPage:
    if run_row["role"] == "baseline":
        partner = runs.scenario_for_baseline(conn, run_row["id"])
        if partner is None:
            raise UnprocessableData("Bazaviy hisobning ssenariysi topilmadi.", code="run_not_paired")
        scenario_row, with_baseline = partner, True
    else:
        scenario_row, with_baseline = run_row, run_row["paired_run_id"] is not None
    plan = runs.build_plan(conn, scenario_row, with_baseline)
    variant = list(plan.variants).index(run_row["role"])
    pop, spec, params = plan.population, plan.spec, plan.params
    products = list(spec.products)
    start, horizon = spec.start_date, plan.T
    lam = [min(max(spec.pricing.adjustment_speed * float(v), 1e-6), 1.0) for v in pop.lam_mult]
    picked = [i for i in range(pop.n) if q.region_id is None or pop.regions[pop.region_idx[i]] == q.region_id]
    items = []
    for i in picked[q.offset : q.offset + q.limit]:
        af, at = int(plan.paths.active_from[variant, i]), int(plan.paths.active_to[variant, i])
        shown = bool(pop.disclosed[i])
        items.append(
            AgentOut(
                entity_id=pop.agent_ids[i],
                region_id=pop.regions[pop.region_idx[i]],
                owner_id=pop.owner_ids[i] if shown else None,
                branch_id=pop.branch_ids[i] if shown else None,
                owner_disclosed=shown,
                entrant=bool(pop.entrant[i]),
                active_from=start + timedelta(days=af) if af < min(at, horizon) else None,
                active_until=start + timedelta(days=min(at, horizon) - 1) if af < min(at, horizon) else None,
                behaviour_withheld=not shown,
                strategy=STRATEGIES[int(pop.strategy[i])] if shown else None,
                adjustment_speed=lam[i] if shown else None,
                response_lag_days=int(pop.lag[i]) if shown else None,
                markup={k: spec.pricing.markup * float(pop.markup_mult[i, j]) for j, k in enumerate(products)}
                if shown
                else None,
                procurement_multiplier={k: float(pop.proc_mult[i, j]) for j, k in enumerate(products)}
                if shown
                else None,
                demand_weight={k: float(pop.demand_weight[i, j]) for j, k in enumerate(products)},
            )
        )
    sources = []
    for field, label, base, base_source, dispersion in (
        ("markup", "Ustama", spec.pricing.markup, "ssenariy: pricing.markup", "markup_dispersion_sd"),
        (
            "adjustment_speed",
            "Moslashish tezligi λ",
            spec.pricing.adjustment_speed,
            "ssenariy: pricing.adjustment_speed",
            "adjustment_speed_dispersion",
        ),
        (
            "response_lag_days",
            "Javob kechikishi",
            None,
            "registr: 0..response_lag_max_days",
            "response_lag_max_days",
        ),
        ("procurement_multiplier", "Xarid shartlari", 1.0, "registr", "procurement_dispersion_sd"),
        ("demand_weight", "Talab ulushi", 1.0, "registr", "demand_dispersion_sd"),
        ("strategy", "Strategiya", None, "ssenariy: population.strategy_mix (egasi darajasida)", None),
    ):
        rec = _record(params, dispersion) if dispersion else {}
        sources.append(
            BehaviourSource(
                field=field,
                label_uz=label,
                base=base,
                base_source=base_source,
                dispersion_parameter=dispersion,
                dispersion_value=float(params[dispersion]) if dispersion else None,
                identifiability=rec.get("identifiability", "scenario_assumption" if not dispersion else None),
                source=rec.get("source"),
            )
        )
    notes = [NOTE_VIRTUAL_UZ]
    if not all(bool(pop.disclosed[i]) for i in picked):
        notes.append(NOTE_WITHHELD_UZ)
    return AgentPage(
        run_id=str(run_row["id"]),
        role=run_row["role"],
        items=items,
        total=len(picked),
        limit=q.limit,
        offset=q.offset,
        sources=sources,
        notes_uz=notes,
    )
