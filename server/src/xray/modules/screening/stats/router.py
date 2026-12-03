"""REST endpoints of the statistical services: GET at the contract path, request model as query parameters.

Paths and permissions come from xray.contracts.analytics.SERVICES so the router cannot drift from the contract. The
permission check runs before the snapshot is opened. The method registry is metadata, not data: it returns a plain
list of MethodOut and opens no snapshot."""

from collections.abc import Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from xray.contracts.analytics import (
    SERVICES_BY_NAME,
    AnomalyRequest,
    BenchmarkRequest,
    ContaminationRequest,
    EconomicContextRequest,
    ForecastRequest,
    LimitationsRequest,
    MethodsRequest,
    RollingIndicatorsRequest,
    ShockIndicatorsRequest,
    StructuralChangeRequest,
)
from xray.contracts.results import AnalyticResult
from xray.modules.iam.deps import require
from xray.modules.iam.service import Principal
from xray.modules.screening.stats import service
from xray.modules.screening.stats.methods import MethodOut
from xray.warehouse.access import AnalyticsContextImpl, analytics_context

router = APIRouter()


def _route(name: str, request: Any, fn: Callable[[AnalyticsContextImpl, Any], AnalyticResult]) -> None:
    spec = SERVICES_BY_NAME[name]
    assert spec.request is request, f"{name}: request model differs from the contract"

    def endpoint(
        req: Annotated[request, Query()],
        _: Principal = Depends(require(spec.permission)),
        ctx: AnalyticsContextImpl = Depends(analytics_context),
    ) -> AnalyticResult:
        return fn(ctx, req)

    endpoint.__name__ = f"get_{name}"
    router.add_api_route(
        spec.path,
        endpoint,
        methods=["GET"],
        response_model=AnalyticResult,
        summary=spec.description,
        name=name,
    )


_route("detect_anomalies", AnomalyRequest, service.detect_anomalies)
_route("detect_structural_changes", StructuralChangeRequest, service.detect_structural_changes)
_route("market_benchmarks", BenchmarkRequest, service.market_benchmarks)
_route("economic_context", EconomicContextRequest, service.economic_context)
_route("market_shock_indicators", ShockIndicatorsRequest, service.market_shock_indicators)
_route("rolling_indicators", RollingIndicatorsRequest, service.rolling_indicators)
_route("forecast_prices", ForecastRequest, service.forecast_prices)
_route("data_contamination", ContaminationRequest, service.data_contamination)
_route("analysis_limitations", LimitationsRequest, service.analysis_limitations)

_METHODS = SERVICES_BY_NAME["detection_methods"]
assert _METHODS.request is MethodsRequest, "detection_methods: request model differs from the contract"


@router.get(
    _METHODS.path, response_model=list[MethodOut], summary=_METHODS.description, name="detection_methods"
)
def get_detection_methods(
    req: Annotated[MethodsRequest, Query()],
    _: Principal = Depends(require(_METHODS.permission)),
) -> list[MethodOut]:
    return service.detection_methods(None, req)
