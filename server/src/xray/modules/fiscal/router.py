"""/fiscal: the receipt connector (authorized export import, public receipt check), receipt integrity and the receipt
price series (screen /cheklar).

Permissions: fiscal.read for receipts, integrity and series; fiscal.read or sources.read for status and the import
contract; fiscal.submit for the public receipt check; fiscal.import for authorized exports; fiscal.review for review
decisions and reprocessing. Every write is audited.
"""

from __future__ import annotations

import hashlib
import re
import tempfile
from datetime import date
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from sqlalchemy import Connection

from xray.contracts.fiscal import (
    FiscalContract,
    FiscalStatus,
    MerchantQuality,
    ReceiptSummary,
    ReviewDecision,
)
from xray.contracts.results import AnalyticResult
from xray.core.db import DB
from xray.core.errors import ApiError
from xray.core.objectstore import LocalObjectStore
from xray.core.schemas import JobRef, Page
from xray.modules.audit import service as audit
from xray.modules.fiscal import analytics, demo, mapping, paths, service, store
from xray.modules.fiscal.link import parse_link
from xray.modules.fiscal.schemas import (
    FiscalDemoOut,
    FiscalSourceOut,
    ImportErrorOut,
    ImportOut,
    MxikOut,
    ReceiptCheckIn,
    ReceiptCheckOut,
    ReceiptDetailOut,
    ReceiptLinkIn,
    ReceiptLinkOut,
)
from xray.modules.iam.deps import client_ip, require, require_any
from xray.modules.iam.judge_mode import DRY_RUN_NOTE
from xray.modules.iam.service import Principal
from xray.modules.ops import jobs
from xray.modules.sources import ingest
from xray.settings import get_settings
from xray.warehouse.access import AnalyticsContextImpl, analytics_context

router = APIRouter(prefix="/fiscal", tags=["fiscal"])
SourceQuery = Annotated[str, Query(pattern="^(soliq_receipt_check|soliq_fiscal)$")]
DatasetQuery = Annotated[str, Query(pattern="^(fiscal_receipt_check|fiscal_authorized_export)$")]


DIGIT_RUN = re.compile(r"\d{9,}")


def _safe_name(filename: str | None) -> str:
    """The upload's base name without path separators or control characters, with every run of 9 or more digits
    masked: a TIN (9) or a personal ID (14) in a file name must not reach the stored name or the audit log."""
    base = re.split(r"[\\/]", filename or "")[-1]
    clean = "".join(ch for ch in base if ch.isprintable()).strip()
    masked = DIGIT_RUN.sub(lambda m: "*" * len(m.group()), clean)
    return masked[:200] or "eksport"


def _audit(
    conn: Connection, request: Request, principal: Principal, action: str, rid: str, details: dict[str, Any]
) -> None:
    audit.record(
        conn,
        action=action,
        actor_id=str(principal.user_id),
        actor_username=principal.username,
        ip=client_ip(request),
        resource_type="fiscal_receipt" if action.startswith("fiscal.receipt") else "fiscal",
        resource_id=rid,
        details=details,
    )


# ------------------------------------------------------------------------------------------------------ status
@router.get("/status", response_model=FiscalStatus, summary="Ruxsatli eksport holati (kirish kutilmoqda)")
def get_status(
    _: Principal = Depends(require_any("fiscal.read", "sources.read")), conn: Connection = DB
) -> FiscalStatus:
    return service.status(conn)


@router.get(
    "/sources", response_model=list[FiscalSourceOut], summary="Ikki kirish yo‘li: holat va haqiqiy sonlar"
)
def get_sources(
    _: Principal = Depends(require_any("fiscal.read", "sources.read")), conn: Connection = DB
) -> list[FiscalSourceOut]:
    return service.sources_overview(conn)


@router.get(
    "/demo",
    response_model=FiscalDemoOut,
    summary="Namuna ma’lumot: sintetik cheklar (haqiqiy emas, qaror 53)",
)
def get_demo(_: Principal = Depends(require("fiscal.read"))) -> FiscalDemoOut:
    """The synthetic sample a path without receipts shows: computed by the real integrity engine and analytics, never
    stored, never mixed with observed receipts (modules/fiscal/demo.py)."""
    return demo.bundle()


@router.get("/contract", response_model=FiscalContract, summary="Ruxsatli eksport formati (fiscal_export v1)")
def get_contract(
    _: Principal = Depends(require_any("fiscal.read", "sources.read", "fiscal.import")),
) -> FiscalContract:
    return mapping.contract()


# ------------------------------------------------------------------------------------------------------ path (b)
@router.post("/receipt-checks/link", response_model=ReceiptLinkOut, summary="Chek QR havolasini tekshirish")
def post_link(
    body: ReceiptLinkIn, _: Principal = Depends(require("fiscal.submit")), conn: Connection = DB
) -> ReceiptLinkOut:
    """Parses and validates the link only. The server never opens it."""
    link = parse_link(body.url)
    existing = None
    if link.fiscal_sign:
        from xray.modules.fiscal.canon import identity_key

        rid = store.receipt_id_by_identity(
            conn, store.CHECK_SOURCE, identity_key(link.terminal_id, link.receipt_number, link.fiscal_sign)
        )
        existing = str(rid) if rid else None
    return ReceiptLinkOut(
        url=link.url,
        kind=link.kind,  # type: ignore[arg-type]
        terminal_id=link.terminal_id,
        receipt_number=link.receipt_number,
        issued_raw=link.issued_raw,
        issued_at=link.issued_at,
        fiscal_sign=link.fiscal_sign,
        existing_receipt_id=existing,
    )


@router.post("/receipt-checks", response_model=ReceiptCheckOut, status_code=201, summary="Chekni yuborish")
def post_receipt_check(
    body: ReceiptCheckIn,
    request: Request,
    principal: Principal = Depends(require("fiscal.submit")),
    conn: Connection = DB,
) -> ReceiptCheckOut:
    if principal.judge:
        return _receipt_check_dry_run(conn, request, principal, body)
    result = paths.submit_receipt_check(
        conn, LocalObjectStore(get_settings().objects_dir), body, actor_id=principal.user_id
    )
    detail = service.receipt_detail(conn, result["receipt_id"])
    _audit(conn, request, principal, "fiscal.receipt_check_submit", detail.id,
           {"outcome": result["outcome"], "lines": len(body.lines), "link": detail.receipt_link,
            "mappings_created": result["mappings_created"]})  # fmt: skip
    return ReceiptCheckOut(
        receipt_id=detail.id,
        outcome=result["outcome"],
        reliability_state=detail.reliability_state,
        signals=detail.signal_count,
        mappings_created=result["mappings_created"],
    )


def _receipt_check_dry_run(
    conn: Connection, request: Request, principal: Principal, body: ReceiptCheckIn
) -> ReceiptCheckOut:
    """A judge persona's submission (decision 51): the real submission and evaluation inside a savepoint that is
    rolled back, with a throwaway object store, so the outcome is exact and nothing is kept."""
    with tempfile.TemporaryDirectory(prefix="hakam-sinov-") as tmp:
        savepoint = conn.begin_nested()
        try:
            result = paths.submit_receipt_check(
                conn, LocalObjectStore(Path(tmp)), body, actor_id=principal.user_id
            )
            detail = service.receipt_detail(conn, result["receipt_id"])
        finally:
            savepoint.rollback()
    _audit(conn, request, principal, "fiscal.receipt_check_dry_run", "sinov",
           {"outcome": result["outcome"], "lines": len(body.lines)})  # fmt: skip
    return ReceiptCheckOut(
        receipt_id="sinov",
        outcome=result["outcome"],
        reliability_state=detail.reliability_state,
        signals=detail.signal_count,
        mappings_created=result["mappings_created"],
        dry_run=True,
        note_uz=DRY_RUN_NOTE,
    )


# ------------------------------------------------------------------------------------------------------ path (a)
@router.post(
    "/imports", response_model=ImportOut, status_code=202, summary="Ruxsatli fiskal eksportni yuklash"
)
def post_import(
    request: Request,
    file: Annotated[UploadFile, File()],
    mapping_version: Annotated[int, Form()] = mapping.ACTIVE_VERSION,
    mode: Annotated[str, Form(pattern="^(incremental|backfill)$")] = "incremental",
    principal: Principal = Depends(require("fiscal.import")),
    conn: Connection = DB,
) -> ImportOut:
    settings = get_settings()
    cap = settings.max_upload_mb * 1024 * 1024
    too_large = ApiError(f"Fayl {settings.max_upload_mb} MB dan katta.", code="upload_too_large", status=413)
    if file.size is not None and file.size > cap:
        raise too_large
    file.file.seek(0)
    data = file.file.read(
        cap + 1
    )  # in memory only: the delivered bytes carry clear TINs and are never stored
    if len(data) > cap:
        raise too_large
    name = _safe_name(file.filename)
    if principal.judge:  # decision 51: parsed and validated in memory, nothing stored, no job
        parsed = paths.parse_export(data, mapping_version=mapping_version, settings=settings)
        sha = hashlib.sha256(data).hexdigest()
        del data
        _audit(conn, request, principal, "fiscal.import_dry_run", "sinov",
               {"name": name, "sha256": sha, "records": parsed.records, "errors": len(parsed.errors)})  # fmt: skip
        return ImportOut(
            file_id="sinov", sha256=sha, duplicate=False, job_id=None, run_id=None, dry_run=True,
            note_uz=DRY_RUN_NOTE, records=parsed.records, receipts=len(parsed.receipts),
            errors=[ImportErrorOut(line=e.line, code=e.code, message=e.message) for e in parsed.errors[:200]],
        )  # fmt: skip
    row, created = paths.stage_export(
        conn, LocalObjectStore(settings.objects_dir), data, original_name=name, mapping_version=mapping_version,
        received_by=principal.user_id, settings=settings,
    )  # fmt: skip
    del data
    job_id = None
    run_id = None
    if created or row.status == "received":
        job_id = jobs.enqueue(
            conn,
            "fiscal.import",
            {"file_id": str(row.id), "mode": mode},
            created_by=principal.user_id,
            idempotency_key=f"fiscal.import:{row.id}",
        )
    else:
        run_id = ingest.record_duplicate_attempt(conn, row, triggered_by=principal.user_id)["run_id"]
    _audit(conn, request, principal, "fiscal.import_upload", str(row.id),
           {"name": name, "sha256": row.sha256, "bytes": row.bytes, "duplicate": not created})  # fmt: skip
    return ImportOut(
        file_id=str(row.id), sha256=row.sha256, duplicate=not created, job_id=str(job_id) if job_id else None,
        run_id=run_id,
    )  # fmt: skip


@router.post(
    "/reprocess", response_model=JobRef, status_code=202, summary="Yaxlitlik qoidalarini qayta ishlatish"
)
def post_reprocess(
    request: Request, principal: Principal = Depends(require("fiscal.review")), conn: Connection = DB
) -> JobRef:
    job_id = jobs.enqueue(conn, "fiscal.reprocess", {}, created_by=principal.user_id)
    _audit(conn, request, principal, "fiscal.reprocess", str(job_id), {})
    return JobRef(job_id=str(job_id), status="queued", kind="fiscal.reprocess")


# ------------------------------------------------------------------------------------------------------ receipts
@router.get("/receipts", response_model=Page[ReceiptSummary], summary="Cheklar (bitta manba)")
def get_receipts(
    source_id: SourceQuery,
    state: str | None = None,
    merchant_id: UUID | None = None,
    rule_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    _: Principal = Depends(require("fiscal.read")),
    conn: Connection = DB,
) -> Page[ReceiptSummary]:
    return service.list_receipts(
        conn, source_id, state=state, merchant_id=merchant_id, rule_id=rule_id, date_from=date_from,
        date_to=date_to, limit=limit, offset=offset,
    )  # fmt: skip


@router.get(
    "/receipts/{receipt_id}", response_model=ReceiptDetailOut, summary="Chek: satrlar, signallar, tarix"
)
def get_receipt(
    receipt_id: UUID, _: Principal = Depends(require("fiscal.read")), conn: Connection = DB
) -> ReceiptDetailOut:
    return service.receipt_detail(conn, receipt_id)


@router.post("/receipts/{receipt_id}/review", response_model=ReceiptDetailOut, summary="Ishonchlilik qarori")
def post_review(
    receipt_id: UUID,
    body: ReviewDecision,
    request: Request,
    principal: Principal = Depends(require("fiscal.review")),
    conn: Connection = DB,
) -> ReceiptDetailOut:
    before = service.receipt_detail(conn, receipt_id).reliability_state
    store.review(conn, receipt_id, body.decision, body.rationale, principal.user_id)
    detail = service.receipt_detail(conn, receipt_id)
    _audit(conn, request, principal, "fiscal.review", str(receipt_id),
           {"decision": body.decision, "from_state": before, "to_state": detail.reliability_state})  # fmt: skip
    return detail


@router.get("/merchants", response_model=Page[MerchantQuality], summary="Sotuvchilar sifati (kodlar)")
def get_merchants(
    source_id: SourceQuery,
    sort: Annotated[str, Query(pattern="^(receipts|eligible_share|quarantined)$")] = "receipts",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    _: Principal = Depends(require("fiscal.read")),
    conn: Connection = DB,
) -> Page[MerchantQuality]:
    return service.merchant_quality(conn, source_id, sort=sort, limit=limit, offset=offset)


@router.get("/integrity/summary", response_model=AnalyticResult, summary="Yaxlitlik: holatlar va qoidalar")
def get_integrity_summary(
    source_id: SourceQuery,
    date_from: date | None = None,
    date_to: date | None = None,
    _: Principal = Depends(require("fiscal.read")),
    conn: Connection = DB,
) -> AnalyticResult:
    return service.integrity_summary(conn, source_id, date_from, date_to)


@router.get("/mxik", response_model=MxikOut, summary="MXIK → reyestr tovari moslashtirish va dalillari")
def get_mxik(_: Principal = Depends(require("fiscal.read")), conn: Connection = DB) -> MxikOut:
    return service.mxik_overview(conn)


# ------------------------------------------------------------------------------------------------------ snapshot
@router.get("/series", response_model=AnalyticResult, summary="Kunlik narx qatori: filial va SKU")
def get_series(
    dataset_id: DatasetQuery,
    product_key: str | None = None,
    entity_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    include_ineligible: bool = False,
    _: Principal = Depends(require("fiscal.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return analytics.series(
        ctx.duck(), ctx.snapshot_id, dataset_id, product_key=product_key, entity_id=entity_id,
        date_from=date_from, date_to=date_to, include_ineligible=include_ineligible,
    )  # fmt: skip


@router.get("/impact", response_model=AnalyticResult, summary="Istisnolarning narxga ta’siri")
def get_impact(
    dataset_id: DatasetQuery,
    product_key: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    _: Principal = Depends(require("fiscal.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return analytics.impact(
        ctx.duck(), ctx.snapshot_id, dataset_id, product_key=product_key, date_from=date_from, date_to=date_to
    )


@router.get("/sampling", response_model=AnalyticResult, summary="Namuna qamrovi va cheklovlari")
def get_sampling(
    dataset_id: DatasetQuery,
    _: Principal = Depends(require("fiscal.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> AnalyticResult:
    return analytics.sampling(ctx.duck(), ctx.snapshot_id, dataset_id)
