"""REST routes of daily surveillance (paths and models: xray.contracts.surveillance). Database access goes through
`DB` (function scope: the transaction commits before the response is sent)."""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import Connection, func, select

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
from xray.core.errors import NotFound, TooManyRequests, UnprocessableData
from xray.core.schemas import JobRef, Page, Provenance
from xray.core.timeutil import tashkent_today, utcnow
from xray.db.schema.audit import events as audit_events
from xray.modules.audit import service as audit
from xray.modules.iam.deps import client_ip, require
from xray.modules.iam.service import Principal
from xray.modules.surveillance import data, export, runner, service, store, upload
from xray.modules.surveillance.engine import RateTable
from xray.modules.surveillance.rules import (
    RuleSet,
    apply_requirements,
    list_rules,
    load_active_rules,
    load_base_rates,
)
from xray.settings import get_settings
from xray.warehouse.access import AnalyticsContextImpl, analytics_context

router = APIRouter(prefix="/surveillance", tags=["surveillance"])
JOB_KIND = store.JOB_KIND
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
    resp = service.matrix(
        con, ctx.snapshot_id, req, rules, rates, all_rows=True
    )  # cells for EXPORT_MAX_ROWS rows
    exported = resp.rows[: service.EXPORT_MAX_ROWS]
    window = service.applied_window(con, req, rules)
    meta = data.require_dataset(con, req.dataset_id)
    price_type = next(
        (t for t in (req.price_type, *data.daily_price_types(con, req.dataset_id)) if t is not None), "—"
    )
    body = export.build_workbook(
        resp.model_copy(update={"rows": exported}),
        req,
        price_type,
        meta.source_url,
        len(exported),
        utcnow(),
        window,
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
    if body.dataset_id is not None:  # None: every daily dataset of the current snapshot
        runner.check_dataset(ctx.duck(), body.dataset_id)
    job_id, status, created = runner.enqueue_run(conn, body.dataset_id, created_by=principal.user_id)
    if not created:
        return JobRef(job_id=str(job_id), status=status, kind=JOB_KIND)
    audit.record(
        conn,
        action="surveillance.run_requested",
        actor_id=str(principal.user_id),
        actor_username=principal.username,
        ip=client_ip(request),
        resource_type="dataset",
        resource_id=body.dataset_id or store.ALL_DAILY,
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
    _upload_rate_limit(conn, principal)
    raw = file.file.read(upload.MAX_BYTES + 1)
    rules, rates = _rules_and_rates(conn)
    result = upload.verify_upload(raw, declared, rules, rates)
    audit.record(
        conn,
        action=UPLOAD_ACTION,
        actor_id=str(principal.user_id),
        actor_username=principal.username,
        ip=client_ip(request),
        resource_type="upload",
        resource_id=result.file_sha256,
        details={
            "data_class": declared.value,
            "rows_read": result.rows_read,
            "rows_accepted": result.rows_accepted,
            "episodes": result.episodes_total,
            "signals": result.signals_total,
        },
    )
    return result


UPLOAD_ACTION = "surveillance.upload_verified"


@router.get(
    "/upload-sample",
    summary="Namuna CSV v1 fayli (uzex.uz shakar, 508 qator, observed_public)",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
def get_upload_sample(_: Principal = Depends(require("market.read"))) -> Response:
    """The reference file as stored (data/reference/SOURCES.md gives its source and checksum); upload it as-is with
    data_class observed_public."""
    path = get_settings().reference_dir / upload.SAMPLE_FILE
    if not path.is_file():
        raise NotFound("Namuna fayli serverda topilmadi (XRAY_REFERENCE_DIR).", code="upload_sample_missing")
    return Response(
        content=path.read_bytes(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{upload.SAMPLE_FILE}"',
            "X-Data-Class": upload.SAMPLE_DATA_CLASS.value,
        },
    )


def _upload_rate_limit(conn: Connection, principal: Principal) -> None:
    """At most upload.RATE_LIMIT_PER_MINUTE verifications per user per minute, counted from the audit log (so it holds
    across API processes)."""
    recent = conn.execute(
        select(func.count())
        .select_from(audit_events)
        .where(
            audit_events.c.action == UPLOAD_ACTION,
            audit_events.c.actor_id == principal.user_id,
            audit_events.c.at > func.now() - timedelta(seconds=60),
        )
    ).scalar_one()
    if recent >= upload.RATE_LIMIT_PER_MINUTE:
        raise TooManyRequests(
            f"Daqiqasiga ko‘pi bilan {upload.RATE_LIMIT_PER_MINUTE} ta fayl tekshiriladi. Birozdan keyin urinib ko‘ring.",
            code="upload_rate_limited",
        )
