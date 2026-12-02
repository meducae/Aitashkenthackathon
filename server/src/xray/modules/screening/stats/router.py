"""REST endpoints of the statistical services: GET at the contract path, request model as query parameters.

Paths and permissions come from xray.contracts.analytics.SERVICES so the router cannot drift from the contract. The
permission check runs before the snapshot is opened."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from xray.contracts.analytics import SERVICES_BY_NAME, AnomalyRequest, StructuralChangeRequest
from xray.contracts.results import AnalyticResult
from xray.modules.iam.deps import require
from xray.modules.iam.service import Principal
from xray.modules.screening.stats import service
from xray.warehouse.access import AnalyticsContextImpl, analytics_context

router = APIRouter()

_ANOMALIES = SERVICES_BY_NAME["detect_anomalies"]
_STRUCTURAL = SERVICES_BY_NAME["detect_structural_changes"]


@router.get(_ANOMALIES.path, response_model=AnalyticResult, summary=_ANOMALIES.description)
def get_anomalies(
    req: Annotated[AnomalyRequest, Query()],
    _: Principal = Depends(require(_ANOMALIES.permission)),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return service.detect_anomalies(ctx, req)


@router.get(_STRUCTURAL.path, response_model=AnalyticResult, summary=_STRUCTURAL.description)
def get_structural_changes(
    req: Annotated[StructuralChangeRequest, Query()],
    _: Principal = Depends(require(_STRUCTURAL.permission)),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return service.detect_structural_changes(ctx, req)
