"""REST routes of the signals sub-package. Analytics endpoints are GET with the request model as query parameters;
path and permission come from the shared SERVICES contract so they never drift."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Connection

from xray.contracts.analytics import (
    SERVICES_BY_NAME,
    ParallelMovementsRequest,
    ResidualCorrelationRequest,
    SynchronizationRequest,
)
from xray.contracts.results import AnalyticResult
from xray.core.db import DB
from xray.core.schemas import Page
from xray.modules.iam.deps import require
from xray.modules.iam.service import Principal
from xray.modules.screening.signals import retail_service, store
from xray.modules.screening.signals.retail_service import RetailSyncRequest
from xray.modules.screening.signals.service import (
    price_synchronization,
    repeated_parallel_movements,
    residual_correlation,
)
from xray.modules.screening.signals.store import (
    ScreeningRunOut,
    ScreeningRunRef,
    ScreeningRunRequest,
    SignalOut,
    SignalQuery,
    TriageRequest,
)
from xray.warehouse.access import AnalyticsContextImpl, analytics_context

router = APIRouter()

_SYNC = SERVICES_BY_NAME["price_synchronization"]
_RESID = SERVICES_BY_NAME["residual_correlation"]
_PARALLEL = SERVICES_BY_NAME["repeated_parallel_movements"]


@router.get(_SYNC.path, response_model=AnalyticResult, summary=_SYNC.description)
def get_price_synchronization(
    req: Annotated[SynchronizationRequest, Query()],
    _: Principal = Depends(require(_SYNC.permission)),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return price_synchronization(ctx, req)


@router.get(_RESID.path, response_model=AnalyticResult, summary=_RESID.description)
def get_residual_correlation(
    req: Annotated[ResidualCorrelationRequest, Query()],
    _: Principal = Depends(require(_RESID.permission)),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return residual_correlation(ctx, req)


@router.get(_PARALLEL.path, response_model=AnalyticResult, summary=_PARALLEL.description)
def get_repeated_parallel_movements(
    req: Annotated[ParallelMovementsRequest, Query()],
    _: Principal = Depends(require(_PARALLEL.permission)),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return repeated_parallel_movements(ctx, req)


@router.get(
    retail_service.PATH,
    response_model=AnalyticResult,
    summary="AI-11: daily retail shelf-price synchronization.",
)
def get_retail_synchronization(
    req: Annotated[RetailSyncRequest, Query()],
    _: Principal = Depends(require(retail_service.PERMISSION)),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return retail_service.retail_synchronization(ctx, req)


# ------------------------------------------------------------------------------------- cartel-screening runs, signals


@router.post("/screening/runs", response_model=ScreeningRunRef, status_code=202)
def start_screening_run(
    req: ScreeningRunRequest, principal: Principal = Depends(require("screening.run")), conn: Connection = DB
) -> ScreeningRunRef:
    return store.create_run(conn, req, principal.user_id)


@router.get("/screening/runs", response_model=Page[ScreeningRunOut])
def list_screening_runs(
    dataset_id: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: Principal = Depends(require("signals.read")),
    conn: Connection = DB,
) -> Page[ScreeningRunOut]:
    return store.list_runs(conn, dataset_id, limit, offset)


@router.get("/screening/runs/{run_id}", response_model=ScreeningRunOut)
def get_screening_run(
    run_id: UUID, _: Principal = Depends(require("signals.read")), conn: Connection = DB
) -> ScreeningRunOut:
    return store.get_run(conn, run_id)


@router.get("/signals", response_model=Page[SignalOut])
def list_signals(
    q: Annotated[SignalQuery, Query()], _: Principal = Depends(require("signals.read")), conn: Connection = DB
) -> Page[SignalOut]:
    return store.list_signals(conn, q)


@router.get("/signals/{signal_id}", response_model=SignalOut)
def get_signal(
    signal_id: UUID, _: Principal = Depends(require("signals.read")), conn: Connection = DB
) -> SignalOut:
    return store.get_signal(conn, signal_id)


@router.post("/signals/{signal_id}/triage", response_model=SignalOut)
def triage_signal(
    signal_id: UUID,
    req: TriageRequest,
    principal: Principal = Depends(require("signals.triage")),
    conn: Connection = DB,
) -> SignalOut:
    return store.triage(conn, signal_id, req, principal.user_id)
