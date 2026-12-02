"""Investigation workspace API (contracts/investigations.py). Each route requires one permission; what a user may do on
a given case (membership, closed cases, decisions) is decided in service.py."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy import Connection
from starlette.concurrency import run_in_threadpool

from xray.contracts.investigations import (
    CaseCreate,
    CaseDetail,
    CaseEventOut,
    CasePatch,
    CaseStatus,
    CaseSummary,
    EvidenceCreate,
    EvidenceDetail,
    EvidenceOut,
    MemberAdd,
    NoteCreate,
    NoteOut,
    Priority,
    ReportOut,
    SignalLink,
    StatusChange,
    UserRef,
)
from xray.core.db import DB, get_engine
from xray.core.errors import NotFound, UnprocessableData
from xray.core.objectstore import LocalObjectStore
from xray.core.schemas import JobRef, Page, Provenance
from xray.modules.iam.deps import client_ip, require
from xray.modules.iam.service import Principal
from xray.modules.investigations import evidence, reports, service
from xray.modules.investigations.service import Actor
from xray.settings import get_settings
from xray.warehouse.access import AnalyticsContextImpl, analytics_context

router = APIRouter(tags=["investigations"])
MAX_SIGNAL_KEYS = 50


def _actor(principal: Principal, request: Request) -> Actor:
    return Actor(
        user_id=principal.user_id,
        username=principal.username,
        permissions=principal.permissions,
        ip=client_ip(request),
    )


def _id(value: str, what: str = "Tekshiruv", code: str = "case_not_found") -> UUID:
    try:
        return UUID(value)
    except ValueError as exc:
        raise NotFound(f"{what} topilmadi.", code=code) from exc


@router.get("/cases", response_model=Page[CaseSummary], summary="Tekshiruvlar navbati")
def get_cases(
    request: Request,
    status: Annotated[list[CaseStatus], Query()] = [],  # noqa: B006 (FastAPI query list)
    priority: Annotated[list[Priority], Query()] = [],  # noqa: B006
    assignee: Annotated[str | None, Query(max_length=64)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    signal_key: Annotated[list[str], Query(max_length=300)] = [],  # noqa: B006 (cases linked to a signal)
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> Page[CaseSummary]:
    if len(signal_key) > MAX_SIGNAL_KEYS:
        raise UnprocessableData(
            f"Bir so‘rovda ko‘pi bilan {MAX_SIGNAL_KEYS} ta signal kaliti.", code="too_many_signal_keys"
        )
    return service.list_cases(
        conn,
        _actor(principal, request),
        status=list(status),
        priority=list(priority),
        assignee=assignee,
        q=q,
        signal_keys=list(signal_key),
        limit=limit,
        offset=offset,
    )


@router.post("/cases", response_model=CaseDetail, status_code=201, summary="Tekshiruv ochish")
def post_case(
    body: CaseCreate,
    request: Request,
    principal: Principal = Depends(require("cases.create")),
    conn: Connection = DB,
) -> CaseDetail:
    actor = _actor(principal, request)
    case_id = service.create_case(conn, actor, body)
    return service.detail(conn, actor, case_id)


# Declared before /cases/{case_id} so that "assignable-users" is never read as a case id.
@router.get(
    "/cases/assignable-users",
    response_model=list[UserRef],
    summary="Tayinlash mumkin bo‘lgan foydalanuvchilar",
)
def get_assignable_users(
    principal: Principal = Depends(require("cases.assign")),
    conn: Connection = DB,
) -> list[UserRef]:
    return service.assignable_users(conn)


@router.get("/cases/{case_id}", response_model=CaseDetail, summary="Tekshiruv")
def get_case(
    case_id: str,
    request: Request,
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> CaseDetail:
    return service.detail(conn, _actor(principal, request), _id(case_id))


@router.patch("/cases/{case_id}", response_model=CaseDetail, summary="Tekshiruvni tahrirlash")
def patch_case(
    case_id: str,
    body: CasePatch,
    request: Request,
    principal: Principal = Depends(require("cases.edit")),
    conn: Connection = DB,
) -> CaseDetail:
    actor = _actor(principal, request)
    service.patch_case(conn, actor, _id(case_id), body)
    return service.detail(conn, actor, _id(case_id))


@router.post("/cases/{case_id}/status", response_model=CaseDetail, summary="Holatni o‘zgartirish")
def post_status(
    case_id: str,
    body: StatusChange,
    request: Request,
    principal: Principal = Depends(require("cases.read")),  # edit or decide, per transition (service.py)
    conn: Connection = DB,
) -> CaseDetail:
    actor = _actor(principal, request)
    service.change_status(conn, actor, _id(case_id), body)
    return service.detail(conn, actor, _id(case_id))


@router.post("/cases/{case_id}/members", response_model=CaseDetail, summary="A’zo tayinlash")
def post_member(
    case_id: str,
    body: MemberAdd,
    request: Request,
    principal: Principal = Depends(require("cases.assign")),
    conn: Connection = DB,
) -> CaseDetail:
    actor = _actor(principal, request)
    service.add_member(conn, actor, _id(case_id), body)
    return service.detail(conn, actor, _id(case_id))


@router.delete(
    "/cases/{case_id}/members/{user_id}", response_model=CaseDetail, summary="A’zoni olib tashlash"
)
def delete_member(
    case_id: str,
    user_id: str,
    request: Request,
    principal: Principal = Depends(require("cases.assign")),
    conn: Connection = DB,
) -> CaseDetail:
    actor = _actor(principal, request)
    service.remove_member(conn, actor, _id(case_id), user_id)
    return service.detail(conn, actor, _id(case_id))


@router.post("/cases/{case_id}/notes", response_model=NoteOut, status_code=201, summary="Izoh qo‘shish")
def post_note(
    case_id: str,
    body: NoteCreate,
    request: Request,
    principal: Principal = Depends(require("cases.edit")),
    conn: Connection = DB,
) -> NoteOut:
    note_id = service.add_note(conn, _actor(principal, request), _id(case_id), body)
    return service.note(conn, note_id)


@router.post("/cases/{case_id}/signals", response_model=CaseDetail, summary="Signal bog‘lash")
def post_signal(
    case_id: str,
    body: SignalLink,
    request: Request,
    principal: Principal = Depends(require("cases.edit")),
    conn: Connection = DB,
) -> CaseDetail:
    actor = _actor(principal, request)
    service.link_signal(conn, actor, _id(case_id), body.signal_id)
    return service.detail(conn, actor, _id(case_id))


@router.post(
    "/cases/{case_id}/evidence", response_model=EvidenceOut, status_code=201, summary="Dalil qo‘shish"
)
def post_evidence(
    case_id: str,
    body: EvidenceCreate,
    request: Request,
    principal: Principal = Depends(require("cases.edit")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> EvidenceOut:
    actor = _actor(principal, request)
    cid = _id(case_id)
    service._accessible(conn, cid, actor, "edit")  # before any computation
    if body.kind == "analysis_result":
        by_result, by_service = body.result_id is not None, bool(body.service or body.params)
        if by_result == by_service:  # exactly one of the two forms
            raise UnprocessableData(
                "Natija identifikatori (result_id) yoki xizmat va parametrlarni bering — ikkalasini emas.",
                code="result_or_service",
            )
        if body.result_id is not None:
            frozen = evidence.freeze_result(conn, actor, body.result_id)
        elif body.service:
            frozen = evidence.freeze_analysis(ctx, actor, body.service, body.params)
        else:
            raise UnprocessableData("Tahlil xizmati ko‘rsatilmagan.", code="service_required")
    elif body.kind == "chart":
        if not body.service or body.chart is None:
            raise UnprocessableData("Grafik uchun xizmat va chart.v1 tavsifi kerak.", code="chart_required")
        frozen = evidence.freeze_chart(ctx, actor, body.service, body.params, body.chart)
    elif body.kind == "signal_snapshot":
        if not body.signal_id:
            raise UnprocessableData("Signal ko‘rsatilmagan.", code="signal_required")
        (signal,) = service.load_signals(conn, [service._uuid(body.signal_id, "Signal", "unknown_signal")])
        con = (
            ctx.duck() if signal.snapshot_id == ctx.snapshot_id else None
        )  # cited rows only from its own snapshot
        frozen = evidence.freeze_signal(conn, con, signal)
    else:  # observation_set
        if not body.dataset_id or not body.observation_ids:
            raise UnprocessableData(
                "Kuzatuvlar dalili uchun ma’lumotlar to‘plami (dataset_id) va kuzatuv identifikatorlari "
                "(observation_ids) kerak.",
                code="observation_ids_required",
            )
        frozen = evidence.freeze_observations(
            ctx.duck(), ctx.snapshot_id, body.dataset_id, body.observation_ids
        )
    return evidence.add_evidence(
        conn, actor, cid, kind=body.kind, title=body.title, description=body.description, frozen=frozen
    )


ATTACHMENT_FORM_OVERHEAD = 64 * 1024


@router.post(
    "/cases/{case_id}/attachments", response_model=EvidenceOut, status_code=201, summary="Ilova fayl"
)
async def post_attachment(
    case_id: str,
    request: Request,
    principal: Principal = Depends(require("cases.edit")),
) -> EvidenceOut:
    """Authorisation and the declared size are checked before the multipart body is parsed; the type is sniffed
    from the bytes."""
    actor = _actor(principal, request)
    cid = _id(case_id)

    def check_access() -> None:
        with get_engine().connect() as conn:
            service._accessible(conn, cid, actor, "edit")

    await run_in_threadpool(check_access)
    length = request.headers.get("content-length")
    limit = evidence.MAX_ATTACHMENT_BYTES + ATTACHMENT_FORM_OVERHEAD
    if length is None or not length.isdigit():
        raise UnprocessableData("Fayl hajmi (Content-Length) ko‘rsatilmagan.", code="length_required")
    if int(length) > limit:
        raise UnprocessableData(
            f"Fayl juda katta (ko‘pi bilan {evidence.MAX_ATTACHMENT_BYTES // (1024 * 1024)} MB).",
            code="attachment_too_large",
        )
    form = await request.form(max_files=1, max_fields=4, max_part_size=16 * 1024)
    upload = form.get("file")
    title = form.get("title")
    data_class = form.get("data_class")
    description = form.get("description")
    if upload is None or isinstance(upload, str):
        raise UnprocessableData("Fayl yuborilmagan.", code="file_required")
    if not isinstance(title, str) or not (3 <= len(title.strip()) <= 200):
        raise UnprocessableData("Sarlavha 3–200 belgi bo‘lishi kerak.", code="title_required")
    try:
        declared = Provenance(str(data_class))
    except ValueError as exc:
        raise UnprocessableData(
            f"Ma’lumot sinfi noma’lum: {data_class}. Ruxsat etilgan: {', '.join(p.value for p in Provenance)}.",
            code="invalid_data_class",
        ) from exc
    data = await upload.read(evidence.MAX_ATTACHMENT_BYTES + 1)
    filename = upload.filename or "fayl"

    def store() -> EvidenceOut:
        frozen = evidence.freeze_attachment(
            LocalObjectStore(get_settings().objects_dir), data, filename, declared.value
        )
        with get_engine().begin() as conn:
            return evidence.add_evidence(
                conn,
                actor,
                cid,
                kind="attachment",
                title=title.strip(),
                description=description.strip()[:4000]
                if isinstance(description, str) and description.strip()
                else None,
                frozen=frozen,
            )

    return await run_in_threadpool(store)


@router.get(
    "/cases/{case_id}/evidence/{evidence_id}",
    response_model=EvidenceDetail,
    summary="Dalil (muzlatilgan nusxa)",
)
def get_evidence(
    case_id: str,
    evidence_id: str,
    request: Request,
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> EvidenceDetail:
    actor = _actor(principal, request)
    row = evidence.evidence_row(conn, actor, _id(case_id), _id(evidence_id, "Dalil", "unknown_evidence"))
    out = service.evidence_out(row, service._users(conn, [row.created_by]))
    return EvidenceDetail(**out.model_dump(), payload=dict(row.payload))


@router.get("/cases/{case_id}/evidence/{evidence_id}/download", summary="Ilova faylni yuklab olish")
def download_evidence(
    case_id: str,
    evidence_id: str,
    request: Request,
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> Response:
    actor = _actor(principal, request)
    row = evidence.evidence_row(conn, actor, _id(case_id), _id(evidence_id, "Dalil", "unknown_evidence"))
    if row.storage_key is None:
        raise NotFound("Bu dalilda yuklab olinadigan fayl yo‘q.", code="no_attachment")
    data = LocalObjectStore(get_settings().objects_dir).path(row.storage_key).read_bytes()
    name = "".join(
        ch for ch in str((row.payload or {}).get("filename", "fayl")) if ch.isalnum() or ch in "._- "
    )[:120]
    return Response(
        content=data,
        media_type=row.media_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{name or "fayl"}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/cases/{case_id}/events", response_model=list[CaseEventOut], summary="Tekshiruv tarixi")
def get_events(
    case_id: str,
    request: Request,
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> list[CaseEventOut]:
    return service.events(conn, _actor(principal, request), _id(case_id))


@router.post("/cases/{case_id}/reports", response_model=JobRef, status_code=202, summary="Hisobot tuzish")
def post_report(
    case_id: str,
    request: Request,
    principal: Principal = Depends(require("cases.export")),
    conn: Connection = DB,
) -> JobRef:
    job_id = reports.request(conn, _actor(principal, request), _id(case_id))
    return JobRef(job_id=str(job_id), status="queued", kind=reports.JOB_KIND)


@router.get("/cases/{case_id}/reports", response_model=list[ReportOut], summary="Tekshiruv hisobotlari")
def get_reports(
    case_id: str,
    request: Request,
    principal: Principal = Depends(require("cases.read")),
    conn: Connection = DB,
) -> list[ReportOut]:
    return reports.list_reports(conn, _actor(principal, request), _id(case_id))


@router.get("/reports/{report_id}/download", summary="Hisobotni yuklab olish")
def download_report(
    report_id: str,
    request: Request,
    principal: Principal = Depends(require("cases.export")),
    conn: Connection = DB,
) -> Response:
    actor = _actor(principal, request)
    row = reports.report_row(conn, actor, _id(report_id, "Hisobot", "unknown_report"))
    number = service._case(conn, row.case_id)["number"]
    data = LocalObjectStore(get_settings().objects_dir).path(row.storage_key).read_bytes()
    return Response(
        content=data,
        media_type="text/html; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{number}-hisobot.html"',
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
            "X-Content-Type-Options": "nosniff",
        },
    )
