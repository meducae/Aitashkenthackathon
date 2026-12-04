"""Price explanation and district-level local markets (contracts/dna.py). Permission market.read on every route."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import Field
from sqlalchemy import Connection

from xray.contracts.analytics import StrictModel
from xray.contracts.dna import (
    CompetitorsQuery,
    DistrictObservationsQuery,
    ExplanationOut,
    ExplanationRequest,
    ExplanationSummaryOut,
    MarketsQuery,
)
from xray.contracts.results import AnalyticResult
from xray.core.db import DB
from xray.core.schemas import Page
from xray.modules.explanation import service
from xray.modules.explanation.local_markets import (
    district_competitors,
    district_observations,
    geographic_markets,
)
from xray.modules.iam.deps import require
from xray.modules.iam.service import Principal
from xray.warehouse.access import AnalyticsContextImpl, analytics_context

router = APIRouter(tags=["explanation"])


@router.post("/price-explanations", response_model=ExplanationOut, summary="Explain a price change")
def create_explanation(
    req: ExplanationRequest,
    principal: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> ExplanationOut:
    return service.create(conn, ctx, req, principal.user_id)


class ExplanationListQuery(StrictModel):
    dataset_id: str | None = None
    product_key: str | None = None
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


@router.get(
    "/price-explanations",
    response_model=Page[ExplanationSummaryOut],
    summary="Stored price explanations, newest first (read-only)",
)
def list_explanations(
    q: Annotated[ExplanationListQuery, Query()],
    _: Principal = Depends(require("market.read")),
    conn: Connection = DB,
) -> Page[ExplanationSummaryOut]:
    return service.list_runs(conn, q.dataset_id, q.product_key, q.limit, q.offset)


@router.get(
    "/price-explanations/{run_id}", response_model=ExplanationOut, summary="A stored price explanation"
)
def get_explanation(
    run_id: UUID,
    _: Principal = Depends(require("market.read")),
    conn: Connection = DB,
) -> ExplanationOut:
    return service.get(conn, run_id)


@router.get("/geographic-markets", response_model=AnalyticResult, summary="Districts with observed prices")
def list_geographic_markets(
    q: Annotated[MarketsQuery, Query()],
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return geographic_markets(ctx, q)


@router.get(
    "/geographic-markets/observations",
    response_model=AnalyticResult,
    summary="District values per period with the previous period, the exact change and the source row",
)
def list_district_observations(
    q: Annotated[DistrictObservationsQuery, Query()],
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return district_observations(ctx, q)


@router.get(
    "/geographic-markets/{market_id}/competitors",
    response_model=AnalyticResult,
    summary="District price comparison over time (observed units only; no market shares)",
)
def geographic_market_competitors(
    market_id: str,
    q: Annotated[CompetitorsQuery, Query()],
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return district_competitors(ctx, market_id, q)
