"""/intl: international price benchmarks (market.read) and match review (entities.review). Contract:
xray.contracts.intl. Registered through app_modules.MODULES ("intl"), which the lead adds."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import Connection

from xray.contracts.intl import (
    IntlBenchmarkOut,
    IntlBenchmarkRequest,
    IntlMatchListRequest,
    IntlOverviewOut,
    IntlOverviewRequest,
    IntlSeriesOut,
    IntlSeriesRequest,
    MatchDecisionIn,
    ProductMatchOut,
)
from xray.core.db import DB
from xray.modules.iam.deps import client_ip, require
from xray.modules.iam.service import Principal
from xray.modules.intl import review, service
from xray.warehouse.access import AnalyticsContextImpl, analytics_context

router = APIRouter(prefix="/intl", tags=["intl"])


@router.get(
    "/benchmarks",
    response_model=IntlBenchmarkOut,
    summary="Xalqaro narx taqqoslashi: bitta mahsulot, bitta oy (kontekst, xulosa emas)",
)
def get_benchmarks(
    req: Annotated[IntlBenchmarkRequest, Query()],
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> IntlBenchmarkOut:
    return service.benchmarks(ctx.duck(), ctx.snapshot_id, req)


@router.get(
    "/matches", response_model=list[ProductMatchOut], summary="Xorijiy tovar moslashtirishlari va qarorlari"
)
def get_matches(
    req: Annotated[IntlMatchListRequest, Query()],
    _: Principal = Depends(require("market.read")),
    conn: Connection = DB,
) -> list[ProductMatchOut]:
    return review.list_matches(conn, req)


@router.post(
    "/matches/{match_id}/decisions",
    response_model=ProductMatchOut,
    status_code=201,
    summary="Moslashtirish bo‘yicha qaror (keyingi snapshotdan kuchga kiradi)",
)
def post_decision(
    match_id: UUID,
    body: MatchDecisionIn,
    request: Request,
    principal: Principal = Depends(require("entities.review")),
    conn: Connection = DB,
) -> ProductMatchOut:
    return review.decide(
        conn, match_id, body, actor_id=principal.user_id, username=principal.username, ip=client_ip(request)
    )


@router.get(
    "/benchmarks/overview",
    response_model=IntlOverviewOut,
    summary="Nisbiy xalqaro farq: har mahsulot uchun bitta qator (kuzatilgan va namuna alohida)",
)
def get_overview(
    req: Annotated[IntlOverviewRequest, Query()],
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> IntlOverviewOut:
    return service.overview(ctx.duck(), ctx.snapshot_id, req)


@router.get(
    "/benchmarks/series",
    response_model=IntlSeriesOut,
    summary="Nisbiy xalqaro farq oyma-oy: narx grafigi uchun qadamli qator",
)
def get_series(
    req: Annotated[IntlSeriesRequest, Query()],
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> IntlSeriesOut:
    return service.series(ctx.duck(), ctx.snapshot_id, req)
