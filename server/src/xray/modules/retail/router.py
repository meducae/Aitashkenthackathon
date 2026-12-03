"""/api/v1/retail: authorized retail exports, the identity review, and the retail analytics over the snapshot.

Permissions (iam unchanged): market.read reads; observations.submit or sources.manage uploads an export;
entities.review decides identity links. Every write is audited. No route collects anything from the web."""

from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from sqlalchemy import Connection

from xray.contracts.results import AnalyticResult
from xray.contracts.retail import (
    CatalogueProductOut,
    IdentityLinkOut,
    LinkDecisionIn,
    ManualLinkIn,
    PrecisionOut,
    RetailContractOut,
    RetailRunOut,
    ReviewQueueOut,
    SourceProductOut,
)
from xray.core.db import DB
from xray.core.errors import ApiError, Forbidden
from xray.core.schemas import Page
from xray.modules.audit import service as audit
from xray.modules.iam.deps import client_ip, current_principal, record_denial, require
from xray.modules.iam.service import Principal
from xray.modules.retail import analytics, exports, service, store
from xray.modules.sources.products import PRODUCTS
from xray.settings import get_settings
from xray.warehouse.access import AnalyticsContextImpl, analytics_context

router = APIRouter(prefix="/retail", tags=["retail"])
DatasetQuery = Annotated[str, Query(pattern="^(retail_authorized_export|demo_retail)$")]
CODE = r"^[A-Za-z0-9][A-Za-z0-9_.:@-]{0,63}$"
Code = Annotated[str, Query(pattern=CODE)]
RELATION = "^(EXACT_PRODUCT_MATCH|COMPARABLE_UNIT_PRICE|UNRESOLVED_MATCH)$"
DIGIT_RUN = re.compile(r"\d{9,}")


def _safe_name(filename: str | None) -> str:
    """The upload's base name without path separators or control characters; runs of 9 or more digits are masked
    (a tax number or personal ID in a file name never reaches storage or the audit log)."""
    base = re.split(r"[\\/]", filename or "")[-1]
    clean = "".join(ch for ch in base if ch.isprintable()).strip()
    return DIGIT_RUN.sub(lambda m: "*" * len(m.group()), clean)[:200] or "eksport.csv"


def _audit(conn: Connection, request: Request, principal: Principal, action: str, rtype: str, rid: str,
           details: dict[str, Any]) -> None:  # fmt: skip
    audit.record(conn, action=action, actor_id=str(principal.user_id), actor_username=principal.username,
                 ip=client_ip(request), resource_type=rtype, resource_id=rid, details=details)  # fmt: skip


# ------------------------------------------------------------------------------------------------ exports and runs
@router.get("/contract", response_model=RetailContractOut, summary="retail_export v1 shartnomasi")
def get_contract(_: Principal = Depends(require("market.read"))) -> RetailContractOut:
    return exports.contract()


def _uploader(request: Request, principal: Principal = Depends(current_principal)) -> Principal:
    """observations.submit or sources.manage. A judge persona holding either uploads as a dry run (decision 51), so
    the shared-state rule of sources.manage does not refuse it: nothing is stored."""
    if principal.holds("observations.submit") or principal.holds("sources.manage"):
        return principal
    record_denial(actor_id=str(principal.user_id), actor_username=principal.username, resource_type="route",
                  resource_id=f"{request.method} {request.url.path}",
                  permission="observations.submit|sources.manage", ip=client_ip(request))  # fmt: skip
    raise Forbidden("Bu amal uchun ruxsatingiz yo‘q.", code="permission_denied")


@router.post(
    "/uploads", response_model=RetailRunOut, status_code=201, summary="Ruxsatli chakana eksportni yuklash"
)
def post_upload(
    request: Request,
    file: Annotated[UploadFile, File()],
    retailer_id: Annotated[str, Form(pattern=CODE)],
    run_date: Annotated[date, Form()],
    listing_complete: Annotated[bool, Form()] = False,
    expected_items: Annotated[int | None, Form(ge=0, le=1_000_000)] = None,
    principal: Principal = Depends(_uploader),
    conn: Connection = DB,
) -> RetailRunOut:
    settings = get_settings()
    cap = settings.max_upload_mb * 1024 * 1024
    too_large = ApiError(f"Fayl {settings.max_upload_mb} MB dan katta.", code="upload_too_large", status=413)
    if file.size is not None and file.size > cap:
        raise too_large
    file.file.seek(0)
    data = file.file.read(cap + 1)
    if len(data) > cap:
        raise too_large
    name = _safe_name(file.filename)
    if principal.judge:  # decision 51: a judge's upload is validated in full and nothing is stored
        dry = store.dry_run(conn, data=data, file_name=name, retailer_id=retailer_id, run_date=run_date,
                            listing_complete=listing_complete, expected_items=expected_items,
                            submitted_by=principal.username)  # fmt: skip
        _audit(conn, request, principal, "retail.upload_dry_run", "retail_run", "sinov",
               {"name": name, "sha256": dry.file_sha256, "retailer_id": retailer_id, "status": dry.status,
                "accepted": dry.collected_items, "rejected": dry.rejected_rows})  # fmt: skip
        return dry
    run_id = store.ingest(conn, data=data, file_name=name, retailer_id=retailer_id, run_date=run_date,
                          listing_complete=listing_complete, expected_items=expected_items,
                          submitted_by=principal.username)  # fmt: skip
    out = service.run(conn, run_id)
    _audit(conn, request, principal, "retail.upload", "retail_run", str(run_id),
           {"name": name, "sha256": out.file_sha256, "retailer_id": retailer_id, "status": out.status,
            "accepted": out.collected_items, "rejected": out.rejected_rows, "listing_complete": out.listing_complete,
            "schema_changed": out.schema_changed})  # fmt: skip
    return out


@router.get(
    "/runs", response_model=Page[RetailRunOut], summary="Yig‘ish urinishlari (muvaffaqiyatsizlari ham)"
)
def get_runs(
    retailer_id: Code | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    _: Principal = Depends(require("market.read")),
    conn: Connection = DB,
) -> Page[RetailRunOut]:
    return service.runs(conn, retailer_id=retailer_id, limit=limit, offset=offset)


@router.get("/runs/{run_id}", response_model=RetailRunOut, summary="Yig‘ish urinishi")
def get_run(
    run_id: UUID, _: Principal = Depends(require("market.read")), conn: Connection = DB
) -> RetailRunOut:
    return service.run(conn, run_id)


# ------------------------------------------------------------------------------------------------------- identity
@router.get("/source-products", response_model=Page[SourceProductOut], summary="Manba mahsulotlari (jonli)")
def get_source_products(
    retailer_id: Code | None = None,
    relation: Annotated[str | None, Query(pattern=RELATION)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    _: Principal = Depends(require("market.read")),
    conn: Connection = DB,
) -> Page[SourceProductOut]:
    return service.products(conn, retailer_id=retailer_id, relation=relation, limit=limit, offset=offset)


@router.get(
    "/source-products/{source_product_id}", response_model=SourceProductOut, summary="Manba mahsuloti"
)
def get_source_product(
    source_product_id: UUID, _: Principal = Depends(require("market.read")), conn: Connection = DB
) -> SourceProductOut:
    return service.product(conn, source_product_id)


@router.get("/review", response_model=ReviewQueueOut, summary="Identifikatsiya: ko‘rib chiqish navbati")
def get_review(
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
    _: Principal = Depends(require("market.read")),
    conn: Connection = DB,
) -> ReviewQueueOut:
    return service.review_queue(conn, limit=limit, offset=offset)


def _link_out(conn: Connection, source_product_id: str, link_id: str) -> IdentityLinkOut:
    product = service.product(conn, UUID(source_product_id))
    return next(x for x in product.links if x.id == link_id)


@router.post(
    "/links/{link_id}/decision",
    response_model=IdentityLinkOut,
    summary="Bog‘lanishni tasdiqlash yoki rad etish",
)
def post_decision(
    link_id: UUID,
    body: LinkDecisionIn,
    request: Request,
    principal: Principal = Depends(require("entities.review")),
    conn: Connection = DB,
) -> IdentityLinkOut:
    link = store.decide(conn, link_id, body.decision, body.reason, principal.username)
    out = _link_out(conn, str(link["source_product_id"]), str(link_id))
    _audit(conn, request, principal, "retail.link_decision", "retail_link", str(link_id),
           {"decision": body.decision, "relation": link["relation"], "method": link["method"],
            "target_id": link["target_id"], "status": out.status})  # fmt: skip
    return out


@router.post(
    "/links", response_model=IdentityLinkOut, status_code=201, summary="Katalog tovariga qo‘lda bog‘lash"
)
def post_link(
    body: ManualLinkIn,
    request: Request,
    principal: Principal = Depends(require("entities.review")),
    conn: Connection = DB,
) -> IdentityLinkOut:
    try:
        sp = UUID(body.source_product_id)
    except ValueError as exc:
        raise ApiError("source_product_id UUID emas.", code="source_product_not_found", status=404) from exc
    link_id = store.manual_link(conn, sp, body.product_id, body.reason, principal.username)
    out = _link_out(conn, str(sp), str(link_id))
    _audit(conn, request, principal, "retail.link_manual", "retail_link", str(link_id),
           {"source_product_id": str(sp), "product_id": body.product_id})  # fmt: skip
    return out


@router.get(
    "/catalogue",
    response_model=list[CatalogueProductOut],
    summary="Katalog tovarlari (qo‘lda bog‘lash uchun)",
)
def get_catalogue(_: Principal = Depends(require("market.read"))) -> list[CatalogueProductOut]:
    """The one product catalogue (xray-data's): what a source product can be linked to."""
    return [CatalogueProductOut(product_id=p.id, uz=p.uz, ru=p.ru, group=p.group) for p in PRODUCTS]


@router.get(
    "/precision", response_model=PrecisionOut, summary="Moslashtirish aniqligi (ko‘rib chiqilgan namuna)"
)
def get_precision(_: Principal = Depends(require("market.read")), conn: Connection = DB) -> PrecisionOut:
    return service.precision(conn)


# ------------------------------------------------------------------------------------------------------- snapshot
@router.get("/overview", response_model=AnalyticResult, summary="Chakana tarmoqlar: qamrov")
def get_overview(
    dataset_id: DatasetQuery,
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return analytics.overview(ctx.duck(), ctx.snapshot_id, dataset_id)


@router.get("/products", response_model=AnalyticResult, summary="Manba mahsulotlari (snapshot)")
def get_products(
    dataset_id: DatasetQuery,
    retailer_id: Code | None = None,
    relation: Annotated[str | None, Query(pattern=RELATION)] = None,
    product_id: Code | None = None,
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return analytics.products(ctx.duck(), ctx.snapshot_id, dataset_id, retailer_id=retailer_id, relation=relation,
                              product_id=product_id)  # fmt: skip


@router.get("/history", response_model=AnalyticResult, summary="Narx va mavjudlik tarixi")
def get_history(
    dataset_id: DatasetQuery,
    source_product_id: Annotated[str | None, Query(max_length=200)] = None,
    product_key: Annotated[str | None, Query(pattern=r"^[a-z0-9_]+~[0-9a-f]{8}$")] = None,
    entity_id: Annotated[str | None, Query(max_length=200)] = None,
    date_from: date | None = None,
    date_to: date | None = None,
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return analytics.history(ctx.duck(), ctx.snapshot_id, dataset_id, source_product_id=source_product_id,
                             product_key=product_key, entity_id=entity_id, date_from=date_from, date_to=date_to)  # fmt: skip


@router.get("/availability", response_model=AnalyticResult, summary="Mavjudlik hodisalari")
def get_availability(
    dataset_id: DatasetQuery,
    retailer_id: Code | None = None,
    product_id: Code | None = None,
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return analytics.availability_events(ctx.duck(), ctx.snapshot_id, dataset_id, retailer_id=retailer_id,
                                         product_id=product_id)  # fmt: skip


@router.get("/promotions", response_model=AnalyticResult, summary="Aksiya epizodlari")
def get_promotions(
    dataset_id: DatasetQuery,
    retailer_id: Code | None = None,
    product_id: Code | None = None,
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return analytics.promotions(ctx.duck(), ctx.snapshot_id, dataset_id, retailer_id=retailer_id,
                                product_id=product_id)  # fmt: skip


@router.get("/identity", response_model=AnalyticResult, summary="Identifikatsiya bog‘lanishlari (snapshot)")
def get_identity(
    dataset_id: DatasetQuery,
    status: Annotated[str | None, Query(pattern="^(proposed|confirmed|rejected)$")] = None,
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return analytics.identity_links(ctx.duck(), ctx.snapshot_id, dataset_id, status=status)


@router.get("/substitutes", response_model=AnalyticResult, summary="Muqobil va o‘rinbosar mahsulotlar")
def get_substitutes(
    dataset_id: DatasetQuery,
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return analytics.substitutes(ctx.duck(), ctx.snapshot_id, dataset_id)
