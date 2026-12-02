"""REST routes of daily surveillance (paths and models: xray.contracts.surveillance). Database access goes through
`DB` (function scope: the transaction commits before the response is sent)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import Connection

from xray.contracts.analytics import StrictModel
from xray.contracts.surveillance import (
    EnterpriseSeries,
    Episode,
    EpisodeQuery,
    MatrixRequest,
    MatrixResponse,
    MonitoringRule,
    SignalQuery,
    SurveillanceDataset,
    SurveillanceRunOut,
    SurveillanceRunRequest,
    SurveillanceSignal,
    UploadVerification,
)
from xray.core.db import DB
from xray.core.errors import NotFound, UnprocessableData
from xray.core.schemas import JobRef, Page, Provenance
from xray.core.timeutil import tashkent_today, utcnow
from xray.modules.audit import service as audit
from xray.modules.iam.deps import client_ip, require
from xray.modules.iam.service import Principal
from xray.modules.ops import jobs
from xray.modules.surveillance import data, export, service, store, upload
from xray.modules.surveillance.engine import RateTable
from xray.modules.surveillance.rules import (
    RuleSet,
    apply_requirements,
    list_rules,
    load_active_rules,
    load_base_rates,
)
from xray.warehouse.access import AnalyticsContextImpl, analytics_context

router = APIRouter(prefix="/surveillance", tags=["surveillance"])
JOB_KIND = "surveillance.run"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class EnterpriseQuery(StrictModel):
    dataset_id: str
    product_key: str | None = None
    price_type: str | None = None


def _rules_and_rates(conn: Connection) -> tuple[RuleSet, RateTable]:
    return apply_requirements(conn, load_active_rules(conn)), load_base_rates(conn)


@router.get(
    "/datasets",
    response_model=list[SurveillanceDataset],
    summary="Kunlik narx qatorlari bor ma’lumotlar to‘plamlari",
)
def get_datasets(
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> list[SurveillanceDataset]:
    return service.datasets(ctx.duck())


@router.get("/uzex/matrix", response_model=MatrixResponse, summary="Korxona × sana narx matritsasi")
def get_matrix(
    req: Annotated[MatrixRequest, Query()],
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> MatrixResponse:
    rules, rates = _rules_and_rates(conn)
    return service.matrix(ctx.duck(), ctx.snapshot_id, req, rules, rates)


@router.get("/uzex/matrix.xlsx", summary="Matritsa Excel faylida (qo‘llangan filtrlar bilan)")
def get_matrix_xlsx(
    req: Annotated[MatrixRequest, Query()],
    request: Request,
    principal: Principal = Depends(require("market.export")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> Response:
    rules, rates = _rules_and_rates(conn)
    con = ctx.duck()
    resp = service.matrix(con, ctx.snapshot_id, req, rules, rates, all_rows=True)
    exported = resp.rows[: service.EXPORT_MAX_ROWS]
    meta = data.require_dataset(con, req.dataset_id)
    price_type = next(
        (t for t in (req.price_type, *data.daily_price_types(con, req.dataset_id)) if t is not None), "—"
    )
    body = export.build_workbook(
        resp.model_copy(update={"rows": exported}), req, price_type, meta.source_url, len(exported), utcnow()
    )
    audit.record(
        conn,
        action="surveillance.matrix_export",
        actor_id=str(principal.user_id),
        actor_username=principal.username,
        ip=client_ip(request),
        resource_type="dataset",
        resource_id=req.dataset_id,
        details={
            "filters": req.model_dump(mode="json"),
            "rows": len(exported),
            "snapshot_id": ctx.snapshot_id,
        },
    )
    return Response(
        content=body,
        media_type=XLSX,
        headers={
            "Content-Disposition": f'attachment; filename="{export.filename(req.dataset_id, tashkent_today())}"'
        },
    )


@router.get("/uzex/enterprises/{entity_id}", response_model=EnterpriseSeries, summary="Korxona narx qatori")
def get_enterprise(
    entity_id: str,
    q: Annotated[EnterpriseQuery, Query()],
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> EnterpriseSeries:
    rules, rates = _rules_and_rates(conn)
    run_id = store.latest_run_id(conn, q.dataset_id, ctx.snapshot_id)
    return service.enterprise_series(
        ctx.duck(),
        ctx.snapshot_id,
        q.dataset_id,
        entity_id,
        q.product_key,
        q.price_type,
        rules,
        rates,
        resolve_ids=lambda eps, sigs: store.resolve_ids(conn, run_id, eps, sigs),
    )


def _current_run(conn: Connection, ctx: AnalyticsContextImpl, dataset_id: str) -> UUID | None:
    data.require_dataset(ctx.duck(), dataset_id)
    return store.latest_run_id(conn, dataset_id, ctx.snapshot_id)


@router.get("/price-episodes", response_model=Page[Episode], summary="Narx o‘sish epizodlari (oxirgi hisob)")
def get_episodes(
    q: Annotated[EpisodeQuery, Query()],
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> Page[Episode]:
    return store.episodes_page(conn, _current_run(conn, ctx, q.dataset_id), q)


@router.get("/signals", response_model=Page[SurveillanceSignal], summary="Kuzatuv signallari (oxirgi hisob)")
def get_signals(
    q: Annotated[SignalQuery, Query()],
    _: Principal = Depends(require("signals.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> Page[SurveillanceSignal]:
    return store.signals_page(conn, _current_run(conn, ctx, q.dataset_id), q)


@router.get(
    "/signals/{signal_id}", response_model=SurveillanceSignal, summary="Signal va uning dalil qatorlari"
)
def get_signal(
    signal_id: str,
    _: Principal = Depends(require("signals.read")),
    conn: Connection = DB,
) -> SurveillanceSignal:
    try:
        sid = UUID(signal_id)
    except ValueError as exc:
        raise NotFound("Signal topilmadi.") from exc
    found = store.get_signal(conn, sid)
    if found is None:
        raise NotFound("Signal topilmadi.")
    return found


@router.get("/rules", response_model=list[MonitoringRule], summary="Kuzatuv qoidalari va versiyalari")
def get_rules(_: Principal = Depends(require("market.read")), conn: Connection = DB) -> list[MonitoringRule]:
    return list_rules(conn)


@router.get(
    "/runs", response_model=list[SurveillanceRunOut], summary="Kuzatuv hisoblari (eng yangisi birinchi)"
)
def get_runs(
    dataset_id: Annotated[str, Query(min_length=1, max_length=200)],
    _: Principal = Depends(require("market.read")),
    conn: Connection = DB,
) -> list[SurveillanceRunOut]:
    return store.list_runs(conn, dataset_id)


@router.post("/runs", response_model=JobRef, status_code=202, summary="Epizod va signallarni hisoblash")
def post_run(
    body: SurveillanceRunRequest,
    request: Request,
    principal: Principal = Depends(require("screening.run")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> JobRef:
    con = ctx.duck()
    data.require_dataset(con, body.dataset_id)
    if not data.daily_price_types(con, body.dataset_id):
        raise UnprocessableData(
            "Bu ma’lumotlar to‘plamida kunlik narx qatorlari yo‘q.", code="no_daily_series"
        )
    active = store.active_run_job(conn, body.dataset_id)
    if active is not None:
        return JobRef(job_id=str(active.id), status=active.status, kind=JOB_KIND)
    job_id = jobs.enqueue(conn, JOB_KIND, {"dataset_id": body.dataset_id}, created_by=principal.user_id)
    audit.record(
        conn,
        action="surveillance.run_requested",
        actor_id=str(principal.user_id),
        actor_username=principal.username,
        ip=client_ip(request),
        resource_type="dataset",
        resource_id=body.dataset_id,
        details={"job_id": str(job_id), "snapshot_id": ctx.snapshot_id},
    )
    return JobRef(job_id=str(job_id), status="queued", kind=JOB_KIND)


@router.post(
    "/verify-upload", response_model=UploadVerification, summary="Yuklangan CSV bo‘yicha qayta hisoblash"
)
def post_verify_upload(
    request: Request,
    file: Annotated[UploadFile, File()],
    data_class: Annotated[str, Form()],
    principal: Principal = Depends(require("market.read")),
    conn: Connection = DB,
) -> UploadVerification:
    try:
        declared = Provenance(data_class)
    except ValueError as exc:
        raise UnprocessableData(
            f"Ma’lumot sinfi noma’lum: {data_class}. Ruxsat etilgan: {', '.join(p.value for p in Provenance)}.",
            code="invalid_data_class",
        ) from exc
    raw = file.file.read(upload.MAX_BYTES + 1)
    rules, rates = _rules_and_rates(conn)
    result = upload.verify_upload(raw, declared, rules, rates)
    audit.record(
        conn,
        action="surveillance.upload_verified",
        actor_id=str(principal.user_id),
        actor_username=principal.username,
        ip=client_ip(request),
        resource_type="upload",
        resource_id=result.file_sha256,
        details={
            "data_class": declared.value,
            "rows_read": result.rows_read,
            "rows_accepted": result.rows_accepted,
            "episodes": len(result.episodes),
            "signals": len(result.signals),
        },
    )
    return result
