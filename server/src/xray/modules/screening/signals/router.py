"""REST routes of the signals sub-package. Analytics endpoints are GET with the request model as query parameters;
path and permission come from the shared SERVICES contract so they never drift."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from xray.contracts.analytics import (
    SERVICES_BY_NAME,
    ParallelMovementsRequest,
    ResidualCorrelationRequest,
    SynchronizationRequest,
)
from xray.contracts.results import AnalyticResult
from xray.modules.iam.deps import require
from xray.modules.iam.service import Principal
from xray.modules.screening.signals.service import (
    price_synchronization,
    repeated_parallel_movements,
    residual_correlation,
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
