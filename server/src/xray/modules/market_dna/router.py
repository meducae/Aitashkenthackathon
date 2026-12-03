"""Market DNA endpoints (contracts/dna.py). Reads need market.read; estimation runs as a job (screening.run).

Route order matters: /market-dna/profiles, /market-dna/profiles/{id}, /market-dna/parameters, /market-dna/units and
/market-dna/decision-history are declared before /market-dna/{entity_id}."""

from __future__ import annotations

from datetime import date
from typing import Annotated
from uuid import UUID

import duckdb
from fastapi import APIRouter, Depends, Query
from pydantic import Field
from sqlalchemy import Connection

from xray.contracts.analytics import StrictModel
from xray.contracts.dna import (
    DecisionHistoryOut,
    DecisionHistoryQuery,
    DnaEstimateRequest,
    DnaProfileOut,
)
from xray.contracts.results import AnalyticResult
from xray.core.db import DB
from xray.core.schemas import JobRef, Page
from xray.modules.iam.deps import require
from xray.modules.iam.service import Principal
from xray.modules.market_dna import service
from xray.modules.market_dna.history import decision_history
from xray.modules.market_dna.jobs import KIND
from xray.modules.market_dna.units import units
from xray.modules.ops import jobs
from xray.warehouse.access import AnalyticsContextImpl, analytics_context, context_for

router = APIRouter(prefix="/market-dna", tags=["market_dna"])


class ProfileQuery(StrictModel):
    entity_id: str | None = None
    product_key: str | None = None
    dataset_id: str | None = None
    price_type: str | None = None
    latest: bool = True  # only the newest profile per dataset × entity × product_key × price_type
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class EntityQuery(StrictModel):
    dataset_id: str | None = None


class ParametersQuery(StrictModel):
    dataset_id: str
    entity_id: str
    product_key: str
    price_type: str | None = None  # required when the unit has sets of several price types
    as_of: date | None = None  # only a set whose window was known by then (warehouse.asof)


class UnitsQuery(StrictModel):
    dataset_id: str
    product_key: str | None = None


@router.get(
    "/profiles", response_model=Page[DnaProfileOut], summary="Market DNA profiles (latest by default)"
)
def list_profiles(
    q: Annotated[ProfileQuery, Query()],
    _: Principal = Depends(require("market.read")),
    conn: Connection = DB,
) -> Page[DnaProfileOut]:
    return service.list_profiles(
        conn,
        entity_id=q.entity_id,
        product_key=q.product_key,
        dataset_id=q.dataset_id,
        price_type=q.price_type,
        latest=q.latest,
        limit=q.limit,
        offset=q.offset,
    )


@router.get("/profiles/{profile_id}", response_model=DnaProfileOut, summary="One profile with its parameters")
def get_profile(
    profile_id: UUID,
    _: Principal = Depends(require("market.read")),
    conn: Connection = DB,
) -> DnaProfileOut:
    return service.get_profile(conn, profile_id)


@router.get(
    "/parameters",
    response_model=DnaProfileOut,
    summary="The stored parameter set of a unit and product as of a date (decision 42: reused by id)",
)
def get_parameters(
    q: Annotated[ParametersQuery, Query()],
    principal: Principal = Depends(require("market.read")),
    conn: Connection = DB,
) -> DnaProfileOut:
    def read(con: duckdb.DuckDBPyConnection | None) -> DnaProfileOut:
        return service.parameter_set(
            conn,
            con,
            dataset_id=q.dataset_id,
            entity_id=q.entity_id,
            product_key=q.product_key,
            price_type=q.price_type,
            as_of=q.as_of,
        )

    if q.as_of is None:  # stored sets live in PostgreSQL: a plain read needs no snapshot
        return read(None)
    ctx = context_for(principal)  # the publication lags of the snapshot decide what was known by as_of
    try:
        return read(ctx.duck())
    finally:
        ctx.close()


@router.get(
    "/units",
    response_model=AnalyticResult,
    summary="Units with their own price rows in a dataset (aggregates left out): the decision history's entry list",
)
def list_units(
    q: Annotated[UnitsQuery, Query()],
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return units(ctx, q.dataset_id, q.product_key)


@router.get(
    "/decision-history",
    response_model=DecisionHistoryOut,
    summary="A unit's price decisions on the current snapshot (frame 4): changes with their rows, events, parallel moves",
)
def get_decision_history(
    q: Annotated[DecisionHistoryQuery, Query()],
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> DecisionHistoryOut:
    return decision_history(ctx, q)


@router.post("/estimate", status_code=202, response_model=JobRef, summary="Estimate profiles as a job")
def estimate(
    req: DnaEstimateRequest,
    principal: Principal = Depends(require("screening.run")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> JobRef:
    service.validate_request(ctx.duck(), req)  # 422 before anything is queued
    job_id = jobs.enqueue(
        conn,
        KIND,
        {"request": req.model_dump(mode="json"), "snapshot_id": ctx.snapshot_id},
        created_by=principal.user_id,
    )
    return JobRef(job_id=str(job_id), status="queued", kind=KIND)


@router.get("/{entity_id}", response_model=list[DnaProfileOut], summary="Latest profiles of an entity")
def entity_profiles(
    entity_id: str,
    q: Annotated[EntityQuery, Query()],
    _: Principal = Depends(require("market.read")),
    conn: Connection = DB,
) -> list[DnaProfileOut]:
    return service.entity_profiles(conn, entity_id, q.dataset_id)
