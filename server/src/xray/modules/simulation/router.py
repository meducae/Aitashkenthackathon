"""REST routes of the simulation laboratory (/api/v1). Writes need `simulation.run`, reads `market.read`.
Every response that carries numbers is labelled simulation_output (or estimated_parameters for calibration)."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import Field
from sqlalchemy import Connection

from xray.contracts.analytics import StrictModel
from xray.contracts.results import AnalyticResult
from xray.contracts.simulation import RunRequest, ValidationReport
from xray.core.db import DB
from xray.core.schemas import JobRef, Page
from xray.modules.iam.deps import require
from xray.modules.iam.service import Principal
from xray.modules.simulation import agents_api, runs
from xray.modules.simulation.agents_api import AgentPage, AgentsQuery
from xray.modules.simulation.calibration import service as calibration
from xray.modules.simulation.calibration.service import CalibrationRef, CalibrationRequest, CalibrationRunOut
from xray.modules.simulation.evaluation import service as evaluation
from xray.modules.simulation.evaluation.service import (
    DetectorEvaluationOut,
    DetectorEvaluationRequest,
    EvaluationRef,
)
from xray.modules.simulation.impact import ImpactQuery, consumer_impact
from xray.modules.simulation.parameters_api import ParameterSetOut, current_parameters
from xray.modules.simulation.price_scenario import PriceScenarioRequest, price_scenario
from xray.modules.simulation.results import (
    CompareRequest,
    ObservationPage,
    ObservationsQuery,
    ResultsQuery,
    RunPaths,
    compare_runs,
    observations_page,
    run_cards,
    run_paths,
    run_price_unit,
    run_results,
)
from xray.modules.simulation.runs import RunList, ScenarioSpecIn, ScenarioWithMechanisms
from xray.warehouse.access import AnalyticsContextImpl, analytics_context

router = APIRouter(tags=["simulation"])

WRITE = "simulation.run"
READ = "market.read"


@router.post("/simulation/scenarios", response_model=ScenarioWithMechanisms, status_code=201)
def create_scenario(
    spec: ScenarioSpecIn,
    principal: Principal = Depends(require(WRITE)),
    conn: Connection = DB,
) -> ScenarioWithMechanisms:
    return runs.create_scenario(conn, spec, principal.user_id)


@router.get("/simulation/scenarios", response_model=Page[ScenarioWithMechanisms])
def list_scenarios(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require(READ)),
    conn: Connection = DB,
) -> Page[ScenarioWithMechanisms]:
    items, total = runs.list_scenarios(conn, limit, offset)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/simulation/scenarios/{scenario_id}", response_model=ScenarioWithMechanisms)
def get_scenario(
    scenario_id: UUID, _: Principal = Depends(require(READ)), conn: Connection = DB
) -> ScenarioWithMechanisms:
    return runs.get_scenario(conn, scenario_id)


@router.post("/simulation/scenarios/{scenario_id}/validate", response_model=ValidationReport)
def validate_scenario(
    scenario_id: UUID, _: Principal = Depends(require(WRITE)), conn: Connection = DB
) -> ValidationReport:
    return runs.validate_scenario(conn, scenario_id)


@router.post("/simulation/runs", response_model=JobRef, status_code=202)
def start_run(
    req: RunRequest, principal: Principal = Depends(require(WRITE)), conn: Connection = DB
) -> JobRef:
    job_id, _ = runs.create_runs(conn, req, principal.user_id)
    return JobRef(job_id=str(job_id), status="queued", kind=runs.JOB_KIND)


@router.get("/simulation/runs", response_model=Page[RunList])
def list_runs(
    scenario_id: UUID | None = None,
    job_id: UUID | None = None,
    calibrated: bool | None = None,
    product_key: str | None = Query(default=None, max_length=200),
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"] | None = None,
    evaluation: bool | None = None,
    showcase: str | None = Query(default=None, max_length=80),
    include_history: bool = False,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require(READ)),
    conn: Connection = DB,
) -> Page[RunList]:
    items, total = runs.list_runs(
        conn,
        scenario_id=scenario_id,
        job_id=job_id,
        limit=limit,
        offset=offset,
        calibrated=calibrated,
        product_key=product_key,
        status=status,
        evaluation=evaluation,
        showcase=showcase,
        include_history=include_history,
    )
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/simulation/runs/{run_id}/agents", response_model=AgentPage)
def get_run_agents(
    run_id: UUID,
    q: Annotated[AgentsQuery, Query()],
    _: Principal = Depends(require(READ)),
    conn: Connection = DB,
) -> AgentPage:
    return agents_api.run_agents(conn, runs.get_run_row(conn, run_id), q)


@router.get("/simulation/runs/{run_id}", response_model=RunList)
def get_run(run_id: UUID, _: Principal = Depends(require(READ)), conn: Connection = DB) -> RunList:
    return runs.with_admissibility(conn, [runs.get_run_row(conn, run_id)])[0]


@router.get("/simulation/runs/{run_id}/results", response_model=AnalyticResult)
def get_results(
    run_id: UUID,
    q: Annotated[ResultsQuery, Query()],
    _: Principal = Depends(require(READ)),
    conn: Connection = DB,
) -> AnalyticResult:
    row = runs.get_run_row(conn, run_id)
    return run_results(row, q, unit=run_price_unit(conn, row))


class PathsQuery(StrictModel):
    product_key: list[str] = Field(default_factory=list, max_length=30)
    freq: Literal["day", "week"] = "day"


@router.get("/simulation/runs/{run_id}/paths", response_model=RunPaths)
def get_paths(
    run_id: UUID,
    q: Annotated[PathsQuery, Query()],
    _: Principal = Depends(require(READ)),
    conn: Connection = DB,
) -> RunPaths:
    """A finished run's price paths as a typed payload (simulation_output): the stored spec and its sha256, the
    paired run, the replicate interval, the agents' 10-90th percentile dispersion and the per-replicate change band
    from the base period. Read from the stored artefact only."""
    return run_paths(conn, run_id, product_keys=q.product_key, freq=q.freq)


@router.get("/simulation/runs/{run_id}/observations", response_model=ObservationPage)
def get_observations(
    run_id: UUID,
    q: Annotated[ObservationsQuery, Query()],
    _: Principal = Depends(require(READ)),
    conn: Connection = DB,
) -> ObservationPage:
    return observations_page(runs.get_run_row(conn, run_id), q)


@router.post("/simulation/runs/{run_id}/cancel", response_model=RunList)
def cancel_run(run_id: UUID, me: Principal = Depends(require(WRITE)), conn: Connection = DB) -> RunList:
    return runs.cancel_run(conn, run_id, me.user_id)


@router.post("/simulation/compare", response_model=AnalyticResult)
def compare(
    req: CompareRequest, _: Principal = Depends(require(READ)), conn: Connection = DB
) -> AnalyticResult:
    base, scen = runs.runs_for_compare(conn, _uuid(req.baseline_run_id), _uuid(req.scenario_run_id))
    return compare_runs(base, scen, req, unit=run_price_unit(conn, scen))


@router.get("/simulation/runs/{run_id}/consumer-impact", response_model=AnalyticResult)
def get_consumer_impact(
    run_id: UUID,
    q: Annotated[ImpactQuery, Query()],
    _: Principal = Depends(require(READ)),
    conn: Connection = DB,
) -> AnalyticResult:
    scenario, baseline = runs.pair_rows(conn, run_id)
    if scenario["status"] != "succeeded" or (baseline is not None and baseline["status"] != "succeeded"):
        baseline = None
    return consumer_impact(scenario, baseline, q, unit=run_price_unit(conn, scenario))


@router.get("/simulation/parameters", response_model=ParameterSetOut)
def get_parameters(_: Principal = Depends(require(READ)), conn: Connection = DB) -> ParameterSetOut:
    return current_parameters(conn)


@router.post("/simulation/price-scenario", response_model=AnalyticResult)
def post_price_scenario(
    req: PriceScenarioRequest,
    _: Principal = Depends(require(READ)),
    conn: Connection = DB,
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    """A deterministic one-month conditional price scenario per observed seller (nothing is stored)."""
    return price_scenario(ctx, conn, req)


@router.get("/simulation/runs/{run_id}/cards", response_model=AnalyticResult)
def get_cards(run_id: UUID, _: Principal = Depends(require(READ)), conn: Connection = DB) -> AnalyticResult:
    return run_cards(runs.get_run_row(conn, run_id))


@router.post("/detector-evaluations", response_model=EvaluationRef, status_code=202)
def start_evaluation(
    req: DetectorEvaluationRequest, principal: Principal = Depends(require(WRITE)), conn: Connection = DB
) -> EvaluationRef:
    return evaluation.create_evaluation(conn, req, principal.user_id)


@router.get("/detector-evaluations", response_model=Page[DetectorEvaluationOut])
def list_evaluations(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require(READ)),
    conn: Connection = DB,
) -> Page[DetectorEvaluationOut]:
    items, total = evaluation.list_evaluations(conn, limit, offset)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/detector-evaluations/{evaluation_id}", response_model=DetectorEvaluationOut)
def get_evaluation(
    evaluation_id: UUID, _: Principal = Depends(require(READ)), conn: Connection = DB
) -> DetectorEvaluationOut:
    return evaluation.get_evaluation(conn, evaluation_id)


@router.post("/calibration/runs", response_model=CalibrationRef, status_code=202)
def start_calibration(
    req: CalibrationRequest, principal: Principal = Depends(require(WRITE)), conn: Connection = DB
) -> CalibrationRef:
    return calibration.create_calibration(conn, req, principal.user_id)


@router.get("/calibration/runs", response_model=Page[CalibrationRunOut])
def list_calibrations(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require(READ)),
    conn: Connection = DB,
) -> Page[CalibrationRunOut]:
    items, total = calibration.list_calibrations(conn, limit, offset)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/calibration/runs/{run_id}", response_model=CalibrationRunOut)
def get_calibration(
    run_id: UUID, _: Principal = Depends(require(READ)), conn: Connection = DB
) -> CalibrationRunOut:
    return calibration.get_calibration(conn, run_id)


def _uuid(value: str) -> UUID:
    from xray.core.errors import UnprocessableData

    try:
        return UUID(value)
    except ValueError as exc:
        raise UnprocessableData("Identifikator noto‘g‘ri.", code="invalid_id") from exc
