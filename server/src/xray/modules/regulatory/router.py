"""REST routes of the regulatory registries (contract: xray/contracts/regulatory.py)."""

from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import Field
from sqlalchemy import Connection

from xray.contracts.regulatory import (
    DocumentOut,
    EntryCoverage,
    EntryOut,
    ExchangeCheck,
    ReferenceRateOut,
    RegistryOut,
    RequirementOut,
)
from xray.core.db import DB
from xray.core.errors import ApiError, Conflict, NotFound
from xray.core.schemas import ApiModel, JobRef
from xray.modules.audit import service as audit
from xray.modules.iam.deps import require
from xray.modules.iam.service import Principal
from xray.modules.ops import jobs
from xray.modules.regulatory import service
from xray.modules.regulatory.documents import DOCUMENTS_BY_SLUG
from xray.settings import get_settings

log = logging.getLogger("xray.regulatory")
router = APIRouter(prefix="/regulatory", tags=["regulatory"])
REFRESH_TARGETS = (*DOCUMENTS_BY_SLUG, "cbu-base-rate")


def snapshot_facts() -> tuple[dict[str, list[EntryCoverage]], dict[str, ExchangeCheck]]:
    """From the current snapshot: product_id -> (dataset, data class, label, first and last date) of its observations,
    and product_id -> its exchange check (obs.exchange_coverage, 2.4.0). Both empty without a snapshot; a snapshot
    built before 2.4.0 has no exchange checks."""
    from xray.warehouse.access import context_for

    try:
        ctx = context_for(None)
    except ApiError:
        return {}, {}
    checks: list[Any] = []
    try:
        con = ctx.duck()
        rows = con.execute(
            "SELECT o.product_id, o.dataset_id, o.data_class, coalesce(any_value(d.label), o.dataset_id), "
            "min(o.obs_date), max(o.obs_date) "
            "FROM obs.price_observations o LEFT JOIN meta.datasets d USING (dataset_id) "
            "GROUP BY 1, 2, 3 ORDER BY 1, 2, 3"
        ).fetchall()
        has_checks = con.execute(
            "SELECT count(*) FROM information_schema.tables "
            "WHERE table_schema = 'obs' AND table_name = 'exchange_coverage'"
        ).fetchone()
        if has_checks and has_checks[0]:
            checks = con.execute(
                "SELECT product_id, status, checked_on, contracts_listed, note_uz FROM obs.exchange_coverage"
            ).fetchall()
    except Exception:  # an unreadable snapshot must not break the registry listing
        log.exception("could not read coverage from the snapshot")
        return {}, {}
    finally:
        ctx.close()
    out: dict[str, list[EntryCoverage]] = {}
    for product_id, dataset_id, data_class, label, first, last in rows:
        out.setdefault(str(product_id), []).append(
            EntryCoverage(
                dataset_id=dataset_id, data_class=data_class, label=label, period_start=first, period_end=last
            )
        )
    exchange = {
        str(p): ExchangeCheck(status=s, checked_on=d, contracts_listed=n, note_uz=note)
        for p, s, d, n, note in checks
    }
    return out, exchange


@router.get("/registries", response_model=list[RegistryOut])
def get_registries(
    as_of: date | None = None,
    _: Principal = Depends(require("market.read")),
    conn: Connection = DB,
) -> list[RegistryOut]:
    return service.list_registries(conn, as_of)


@router.get("/products", response_model=list[EntryOut])
def get_products(
    registry_id: Literal["exchange_listed", "essential_goods"] | None = None,
    as_of: date | None = None,
    _: Principal = Depends(require("market.read")),
    conn: Connection = DB,
) -> list[EntryOut]:
    coverage, exchange = snapshot_facts()
    return service.list_entries(conn, registry_id, as_of, coverage, exchange)


@router.get("/documents", response_model=list[DocumentOut])
def get_documents(_: Principal = Depends(require("market.read")), conn: Connection = DB) -> list[DocumentOut]:
    return service.list_documents(conn)


@router.get("/requirements", response_model=list[RequirementOut])
def get_requirements(
    _: Principal = Depends(require("market.read")), conn: Connection = DB
) -> list[RequirementOut]:
    return service.list_requirements(conn)


@router.get("/reference-rates", response_model=list[ReferenceRateOut])
def get_reference_rates(
    rate_id: Annotated[str | None, Query(max_length=64)] = None,
    _: Principal = Depends(require("market.read")),
    conn: Connection = DB,
) -> list[ReferenceRateOut]:
    return [ReferenceRateOut(**r) for r in service.list_reference_rates(conn, rate_id)]


@router.post("/documents/{slug}/refresh", response_model=JobRef, status_code=202)
def refresh_document(
    slug: str,
    principal: Principal = Depends(require("regulatory.manage")),
    conn: Connection = DB,
) -> JobRef:
    if slug not in REFRESH_TARGETS:
        raise NotFound("Bunday hujjat kuzatilmaydi.")
    if not get_settings().allow_network_sources:
        raise Conflict(
            "Tarmoq manbalari o‘chirilgan (XRAY_ALLOW_NETWORK_SOURCES). Saqlangan nusxa ishlatiladi.",
            code="network_disabled",
        )
    job_id = jobs.enqueue(conn, "regulatory.refresh", {"slug": slug}, created_by=principal.user_id)
    audit.record(
        conn,
        action="regulatory.refresh",
        actor_id=str(principal.user_id),
        actor_username=principal.username,
        resource_type="regulatory_document",
        resource_id=slug,
        details={"job_id": str(job_id)},
    )
    return JobRef(job_id=str(job_id), status="queued", kind="regulatory.refresh")


class MapEntryIn(ApiModel):
    product_id: str = Field(min_length=1, max_length=64)
    status: Literal["confirmed", "needs_review", "rejected"] = "confirmed"
    rationale: str = Field(min_length=3, max_length=2000)


class EntryProductOut(ApiModel):
    entry_id: str
    product_id: str
    method: str
    status: str
    confidence: Decimal
    reviewed_at: datetime | None


@router.post("/entries/{entry_id}/products", response_model=EntryProductOut)
def map_entry_product(
    entry_id: UUID,
    body: MapEntryIn,
    principal: Principal = Depends(require("regulatory.manage")),
    conn: Connection = DB,
) -> EntryProductOut:
    row = service.map_entry(conn, entry_id, body.product_id, body.status, principal.user_id, body.rationale)
    audit.record(
        conn,
        action="regulatory.map_entry",
        actor_id=str(principal.user_id),
        actor_username=principal.username,
        resource_type="regulatory_entry",
        resource_id=str(entry_id),
        details={"product_id": body.product_id, "status": body.status},
    )
    return EntryProductOut(
        entry_id=str(row["entry_id"]),
        product_id=row["product_id"],
        method=row["method"],
        status=row["status"],
        confidence=row["confidence"],
        reviewed_at=row["reviewed_at"],
    )
