"""/observations: observed price series per dataset and product key, and economic factors (permission market.read)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from xray.contracts.observations import (
    FactorSeriesRequest,
    MarketWatchOut,
    MarketWatchRequest,
    ObservationDatasetOut,
    ObservationRegionsRequest,
    ObservationSeriesRequest,
)
from xray.contracts.results import AnalyticResult
from xray.core.schemas import Provenance
from xray.modules.iam.deps import require
from xray.modules.iam.service import Principal
from xray.modules.observations import market_watch, service
from xray.warehouse.access import AnalyticsContextImpl, analytics_context

router = APIRouter(prefix="/observations", tags=["observations"])


@router.get(
    "/datasets",
    response_model=list[ObservationDatasetOut],
    summary="Mahsulot bo‘yicha kuzatuv to‘plamlari va ularning qatorlari",
)
def get_datasets(
    product_id: str | None = None,
    data_class: Annotated[list[Provenance] | None, Query()] = None,
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> list[ObservationDatasetOut]:
    return service.datasets(ctx.duck(), product_id, [c.value for c in data_class] if data_class else None)


@router.get("/series", response_model=AnalyticResult, summary="Bitta kuzatilgan narx qatori")
def get_series(
    req: Annotated[ObservationSeriesRequest, Query()],
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return service.series(ctx.duck(), ctx.snapshot_id, req)


@router.get(
    "/regions",
    response_model=AnalyticResult,
    summary="Bitta davr: qatorning hududlar (yoki tumanlar) bo‘yicha qiymatlari va oldingi davrga o‘zgarishi",
)
def get_regions(
    req: Annotated[ObservationRegionsRequest, Query()],
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return service.regions(ctx.duck(), ctx.snapshot_id, req)


@router.get(
    "/factors", response_model=AnalyticResult, summary="Iqtisodiy omil qatori (MB kursi, asosiy stavka)"
)
def get_factors(
    req: Annotated[FactorSeriesRequest, Query()],
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return service.factors(ctx.duck(), ctx.snapshot_id, req)


@router.get(
    "/market-watch",
    response_model=MarketWatchOut,
    summary="Bozor ko‘rinishi: mahsulotlar bo‘yicha so‘nggi solishtiriladigan narx, o‘zgarishlar va qamrov",
)
def get_market_watch(
    req: Annotated[MarketWatchRequest, Query()],
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> MarketWatchOut:
    return market_watch.cached_market_watch(ctx.duck(), ctx.snapshot_id, req, path=ctx.path)
