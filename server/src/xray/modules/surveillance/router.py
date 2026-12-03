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
    CaseRef,
    EnterpriseSeries,
    Episode,
    EpisodeContext,
    EpisodeContextQuery,
    EpisodeQuery,
    EventQuery,
    MatrixRequest,
    MatrixResponse,
    MonitoringRule,
    MoversQuery,
    ReplayOut,
    ReplayQuery,
    SignalQuery,
    SummaryQuery,
    SurveillanceDataset,
    SurveillanceEvent,
    SurveillanceMovers,
    SurveillanceOverview,
    SurveillanceRunOut,
    SurveillanceRunRequest,
    SurveillanceSignal,
    SurveillanceSummary,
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
from xray.modules.investigations import api as cases_api
from xray.modules.regulatory.service import monitored_products
from xray.modules.surveillance import (
    context,
    data,
    events,
    export,
    movers,
    replay,
    runner,
    scope,
    service,
    sources,
    store,
    template,
    upload,
)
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


@router.get(
    "/overview",
    response_model=SurveillanceOverview,
    summary="Signallar soni: ma’lumot sinfi bo‘yicha, daraja va holat kesimida",
)
def get_overview(
    _: Principal = Depends(require("signals.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> SurveillanceOverview:
    """The command center's counts (directive 08): the latest run of each daily dataset, one entry per data class."""
    con = ctx.duck()
    daily = [
        (d, m.provenance.value)
        for d in data.daily_datasets(con)
        if (m := data.dataset_meta(con, d)) is not None
    ]
    return store.overview(conn, ctx.snapshot_id, daily)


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
    out = service.enterprise_series(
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
    return out.model_copy(update={"episodes": sources.with_source_pages(ctx.duck(), out.episodes)})


@router.get(
    "/replay",
    response_model=ReplayOut,
    summary="Bozor takrorlanishi: saqlangan kuzatuvlar kunma-kun, epizod va signallar o‘sha kuni ma’lum bo‘lganidek",
)
def get_replay(
    q: Annotated[ReplayQuery, Query()],
    _: Principal = Depends(require("signals.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> ReplayOut:
    rules, _rates = _rules_and_rates(conn)
    return replay.replay(ctx.duck(), ctx.snapshot_id, q, rules)


@router.get(
    "/episode-context",
    response_model=EpisodeContext,
    summary="Epizodning tekshiruv konteksti: korxona, mahsulot, sanalar, taqqoslash, kuzatuvlar, tekshiruv",
)
def get_episode_context(
    q: Annotated[EpisodeContextQuery, Query()],
    request: Request,
    principal: Principal = Depends(require("signals.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> EpisodeContext:
    rules, rates = _rules_and_rates(conn)
    run_id = store.latest_run_id(conn, q.dataset_id, ctx.snapshot_id)
    actor = cases_api.actor_for(principal, client_ip(request))

    def find_case(signal_keys: list[str]) -> CaseRef | None:
        """The open case holding one of these signals, only among the cases this user may see."""
        found = cases_api.open_case_for_any(conn, actor, signal_keys)
        return (
            None
            if found is None
            else CaseRef(id=found.id, number=found.number, status=found.status, title=found.title)
        )

    out = context.episode_context(
        ctx.duck(),
        ctx.snapshot_id,
        q,
        rules,
        rates,
        resolve_ids=lambda eps, sigs: store.resolve_ids(conn, run_id, eps, sigs),
        find_case=find_case,
    )
    [episode] = sources.with_source_pages(ctx.duck(), [out.episode])
    return out.model_copy(update={"episode": episode})


def _scope_keys(ctx: AnalyticsContextImpl, dataset_id: str, wanted: str) -> tuple[str, ...] | None:
    """The product keys of a scope other than «all» (directive 12 §5.1); None keeps every product."""
    if wanted == "all":
        return None
    return scope.resolve(ctx.duck(), dataset_id, "social_basket").product_keys


@router.get(
    "/summary",
    response_model=SurveillanceSummary,
    summary="Ko‘lam bo‘yicha hisoblar: har biri o‘z birligi bilan (hodisa yoki qator)",
)
def get_summary(
    q: Annotated[SummaryQuery, Query()],
    _: Principal = Depends(require("signals.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> SurveillanceSummary:
    con = ctx.duck()
    meta = data.require_dataset(con, q.dataset_id)
    scoped = scope.resolve(con, q.dataset_id, q.scope, q.product_id, q.product_key)
    run_id = store.latest_run_id(conn, q.dataset_id, ctx.snapshot_id)
    found = events.build(con, conn, q.dataset_id, meta.provenance.value, run_id, scoped) if run_id else []
    series, as_of = scope.stats(con, q.dataset_id, scoped)
    return SurveillanceSummary(
        dataset_id=q.dataset_id,
        data_class=meta.provenance.value,
        snapshot_id=ctx.snapshot_id,
        run_id=str(run_id) if run_id else None,
        as_of=as_of,
        scope=q.scope,
        scope_label=scoped.label,
        scope_basis=scoped.basis,
        product_id=q.product_id,
        product_key=list(q.product_key),
        products=scoped.product_count(),
        series=series,
        counts=events.counts(conn, run_id, scoped, found),
    )


@router.get(
    "/events",
    response_model=Page[SurveillanceEvent],
    summary="Hodisalar: bir shartnomaning min va maks epizodlari va signallari bitta davr ostida",
)
def get_events(
    q: Annotated[EventQuery, Query()],
    _: Principal = Depends(require("signals.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> Page[SurveillanceEvent]:
    con = ctx.duck()
    meta = data.require_dataset(con, q.dataset_id)
    run_id = store.latest_run_id(conn, q.dataset_id, ctx.snapshot_id)
    if run_id is None:
        return Page[SurveillanceEvent](items=[], total=0, limit=q.limit, offset=q.offset)
    scoped = scope.resolve(con, q.dataset_id, q.scope, q.product_id, q.product_key)
    found = events.filtered(
        events.build(con, conn, q.dataset_id, meta.provenance.value, run_id, scoped), q.status
    )
    items = events.with_pages(con, conn, q.dataset_id, found[q.offset : q.offset + q.limit])
    return Page[SurveillanceEvent](items=items, total=len(found), limit=q.limit, offset=q.offset)


@router.get(
    "/movers",
    response_model=SurveillanceMovers,
    summary="Eng ko‘p oshgan va pasaygan qatorlar: bitta taqqoslanadigan davr",
)
def get_movers(
    q: Annotated[MoversQuery, Query()],
    _: Principal = Depends(require("market.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> SurveillanceMovers:
    con = ctx.duck()
    meta = data.require_dataset(con, q.dataset_id)
    rules, _rates = _rules_and_rates(conn)
    scoped = scope.resolve(con, q.dataset_id, q.scope, q.product_id)
    return movers.movers(con, meta, rules, scoped, q.limit)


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
    run_id = _current_run(conn, ctx, q.dataset_id)
    page = store.episodes_page(conn, run_id, q, _scope_keys(ctx, q.dataset_id, q.scope))
    return page.model_copy(update={"items": sources.with_source_pages(ctx.duck(), page.items)})


@router.get("/signals", response_model=Page[SurveillanceSignal], summary="Kuzatuv signallari (oxirgi hisob)")
def get_signals(
    q: Annotated[SignalQuery, Query()],
    _: Principal = Depends(require("signals.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
    conn: Connection = DB,
) -> Page[SurveillanceSignal]:
    run_id = _current_run(conn, ctx, q.dataset_id)
    return store.signals_page(conn, run_id, q, _scope_keys(ctx, q.dataset_id, q.scope))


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
    result = upload.verify_upload(
        raw,
        declared,
        rules,
        rates,
        received_on=utcnow().date(),  # as ingest: the UTC date the file is received
        monitored=monitored_products(conn),  # Registry B as the next build copies it
    )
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


@router.get("/upload-sample", summary="Namuna fayl (olib tashlangan)", response_model=None)
def get_upload_sample(_: Principal = Depends(require("market.read"))) -> None:
    """Withdrawn (README decision 13): no reference file is served. The route stays so old links get the reason."""
    raise NotFound(
        "Namuna fayl berilmaydi: ma’lumot manbasidan ruxsat yo‘q. CSV v1 shablonidan foydalaning.",
        code="upload_sample_unavailable",
    )


@router.get(
    "/upload-template.csv", summary="CSV v1 shabloni (bitta SINOV qatori bilan)", response_class=Response
)
def get_upload_template_csv(_: Principal = Depends(require("market.read"))) -> Response:
    return Response(
        content=template.template_csv(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{template.CSV_NAME}"'},
    )


@router.get(
    "/upload-template.xlsx",
    summary="CSV v1 shabloni Excel faylida (ustunlar qoidasi bilan)",
    response_class=Response,
)
def get_upload_template_xlsx(_: Principal = Depends(require("market.read"))) -> Response:
    return Response(
        content=template.template_xlsx(),
        media_type=XLSX,
        headers={"Content-Disposition": f'attachment; filename="{template.XLSX_NAME}"'},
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
