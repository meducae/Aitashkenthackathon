"""/sources: source registry, files and uploads, ingestion runs, freshness, the current snapshot's inventory and
quality, quarantine decisions, lineage and snapshots (screen /manbalar).

Permissions: sources.read for every GET; sources.manage for uploads; quarantine.review for record decisions;
snapshots.build for building and promoting snapshots. Every write is audited.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

import duckdb
from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from sqlalchemy import Connection, text

from xray.contracts.sources import DataFreshnessOut, ExchangeCoverageOut
from xray.core.db import DB
from xray.core.errors import ApiError, Conflict, Forbidden, UnprocessableData
from xray.core.objectstore import LocalObjectStore, ObjectTooLarge
from xray.core.schemas import JobRef, Page, Provenance
from xray.modules.audit import service as audit
from xray.modules.iam.deps import client_ip, current_principal, record_denial, require
from xray.modules.iam.service import Principal
from xray.modules.ops import jobs
from xray.modules.sources import catalog, fetch, ingest, service
from xray.modules.sources.files import guard_archive, sniff_file
from xray.modules.sources.schemas import (
    DatasetInventoryOut,
    DatasetQualityOut,
    FreshnessOut,
    IngestionRunDetail,
    IngestionRunOut,
    LineageOut,
    QuarantineItemOut,
    RecordDecisionIn,
    RecordDecisionOut,
    SnapshotBuildIn,
    SnapshotOut,
    SourceFileOut,
    SourceOut,
    UploadOut,
)
from xray.settings import get_settings
from xray.warehouse.access import AnalyticsContextImpl, analytics_context, current_snapshot, open_snapshot

router = APIRouter(prefix="/sources", tags=["sources"])
NO_UPLOAD_SOURCES = {
    "uzex_registry_sample": "Tashkilotchi reyestri joyida o‘qiladi (XRAY_REGISTRY_DIR), nusxalanmaydi."
}
# Sources an analyst may upload to with observations.submit: their own CSV v1 observations (directive 06 frame 4).
# Every other upload needs sources.manage.
OBSERVATION_UPLOADS = frozenset({"price_observation_csv"})
# The classes an analyst without sources.manage may declare: their own authorized observations, or a labelled
# synthetic test file. Declaring observed_public, aggregated_observations or estimated_parameters would put the file
# in the real-data family of the snapshot, which only sources.manage may do (xray-review U1).
SUBMIT_CLASSES = frozenset({Provenance.observed_authorized, Provenance.synthetic_evaluation})
_MANAGE = require("sources.manage")
_SUBMIT = require("observations.submit")


def require_upload(
    source_id: str, request: Request, principal: Principal = Depends(current_principal)
) -> Principal:
    """sources.manage uploads to any source; observations.submit to OBSERVATION_UPLOADS only. Denials are audited
    and a pending password change blocks the upload, as with every require()."""
    if source_id in OBSERVATION_UPLOADS and not principal.can("sources.manage"):
        return _SUBMIT(request, principal)
    return _MANAGE(request, principal)


def optional_snapshot() -> Iterator[duckdb.DuckDBPyConnection | None]:
    """The current snapshot when one exists (freshness reads its coverage); source lists work without one."""
    snapshot_id, path = current_snapshot()
    if snapshot_id is None or path is None:
        yield None
        return
    con = open_snapshot(snapshot_id, path)
    try:
        yield con
    finally:
        con.close()


# ------------------------------------------------------------------------------------------------- static paths
@router.get("", response_model=list[SourceOut], summary="Manbalar: holat, fayllar, oxirgi yuklash, yangilik")
def get_sources(
    _: Principal = Depends(require("sources.read")),
    conn: Connection = DB,
    con: duckdb.DuckDBPyConnection | None = Depends(optional_snapshot),
) -> list[SourceOut]:
    return service.list_sources(conn, con)


@router.get("/freshness", response_model=list[FreshnessOut], summary="Manbalarning yangiligi")
def get_freshness(
    _: Principal = Depends(require("sources.read")),
    conn: Connection = DB,
    con: duckdb.DuckDBPyConnection | None = Depends(optional_snapshot),
) -> list[FreshnessOut]:
    return service.freshness(conn, con)


@router.get(
    "/data-freshness",
    response_model=DataFreshnessOut,
    summary="Joriy snapshot yangiligi: ma’lumot sinfi va to‘plam bo‘yicha (eng yangi kuzatuv, e’lon, keyingi davr)",
)
def get_data_freshness(
    _: Principal = Depends(require("sources.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> DataFreshnessOut:
    return service.data_freshness(ctx.duck(), ctx.snapshot_id)


@router.get(
    "/exchange-coverage",
    response_model=ExchangeCoverageOut,
    summary="Birja qamrovi: har bir mahsulot uchun birja narxi bormi, ro‘yxatda bormi yoki ochiq ma’lumot yo‘qmi",
)
def get_exchange_coverage(
    _: Principal = Depends(require("sources.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> ExchangeCoverageOut:
    return service.exchange_coverage(ctx.duck(), ctx.snapshot_id)


@router.get("/runs", response_model=Page[IngestionRunOut], summary="Yuklash tarixi")
def get_runs(
    source_id: str | None = None,
    status: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    _: Principal = Depends(require("sources.read")),
    conn: Connection = DB,
) -> Page[IngestionRunOut]:
    items, total = service.list_runs(conn, source_id=source_id, status=status, limit=limit, offset=offset)
    return Page[IngestionRunOut](items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/runs/{run_id}", response_model=IngestionRunDetail, summary="Yuklash tafsiloti va yozuv xatolari"
)
def get_run(
    run_id: UUID, _: Principal = Depends(require("sources.read")), conn: Connection = DB
) -> IngestionRunDetail:
    return service.run_detail(conn, run_id)


@router.get("/datasets", response_model=list[DatasetInventoryOut], summary="Joriy snapshotdagi to‘plamlar")
def get_datasets(
    _: Principal = Depends(require("sources.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> list[DatasetInventoryOut]:
    return service.inventory(ctx.duck(), ctx.snapshot_id)


@router.get("/datasets/{dataset_id}/quality", response_model=DatasetQualityOut, summary="To‘plam sifati")
def get_quality(
    dataset_id: str,
    _: Principal = Depends(require("sources.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> DatasetQualityOut:
    return service.quality(ctx.duck(), ctx.snapshot_id, dataset_id)


@router.get("/quarantine", response_model=Page[QuarantineItemOut], summary="Sifat topilmalari va karantin")
def get_quarantine(
    dataset_id: str,
    state: str | None = None,
    rule_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    _: Principal = Depends(require("sources.read")),
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> Page[QuarantineItemOut]:
    items, total = service.quarantine(
        ctx.duck(), dataset_id, state=state, rule_id=rule_id, limit=limit, offset=offset
    )
    return Page[QuarantineItemOut](items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/quarantine/decisions", response_model=list[RecordDecisionOut], summary="Tahlilchi qarorlari tarixi"
)
def get_decisions(
    dataset_id: str,
    record_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    _: Principal = Depends(require("sources.read")),
    conn: Connection = DB,
) -> list[RecordDecisionOut]:
    return service.decisions(conn, dataset_id, record_id, limit)


@router.post(
    "/quarantine/decisions",
    response_model=RecordDecisionOut,
    status_code=201,
    summary="Yozuv bo‘yicha qaror (keyingi snapshotda qo‘llanadi)",
)
def post_decision(
    body: RecordDecisionIn,
    request: Request,
    principal: Principal = Depends(require("quarantine.review")),
    conn: Connection = DB,
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> RecordDecisionOut:
    out = service.record_decision(conn, ctx.duck(), body, principal.user_id)
    audit.record(
        conn,
        action="sources.record_decision",
        actor_id=str(principal.user_id),
        actor_username=principal.username,
        ip=client_ip(request),
        resource_type="record",
        resource_id=f"{body.dataset_id}:{body.record_id}",
        details={"decision": body.decision, "rule_id": body.rule_id, "rationale": body.rationale,
                 "supersedes_id": out.supersedes_id, "snapshot_id": ctx.snapshot_id},
    )  # fmt: skip
    return out


@router.get("/lineage", response_model=LineageOut, summary="Kuzatuvning kelib chiqishi: fayl, qator, sha256")
def get_lineage(
    dataset_id: str,
    observation_id: str,
    _: Principal = Depends(require("sources.read")),
    conn: Connection = DB,
    ctx: AnalyticsContextImpl = Depends(analytics_context),
) -> LineageOut:
    return service.lineage(conn, ctx.duck(), ctx.snapshot_id, dataset_id, observation_id)


@router.get("/snapshots", response_model=list[SnapshotOut], summary="Snapshotlar")
def get_snapshots(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    _: Principal = Depends(require("sources.read")),
    conn: Connection = DB,
) -> list[SnapshotOut]:
    return service.list_snapshots(conn, limit)


@router.post("/snapshots", response_model=JobRef, status_code=202, summary="Snapshot qurish (fon vazifasi)")
def post_snapshot(
    request: Request,
    body: SnapshotBuildIn | None = None,
    principal: Principal = Depends(require("snapshots.build")),
    conn: Connection = DB,
) -> JobRef:
    conn.execute(
        text("SELECT pg_advisory_xact_lock(hashtext('xray.snapshot.build'))")
    )  # one check-then-enqueue
    active = service.active_build_job(conn)
    if active is not None:  # one build at a time: a second request returns the queued or running job
        return JobRef(job_id=str(active.id), status=active.status, kind=active.kind)
    promote = body.promote if body is not None else True
    job_id = jobs.enqueue(conn, "snapshot.build", {"promote": promote}, created_by=principal.user_id)
    audit.record(
        conn,
        action="snapshots.build",
        actor_id=str(principal.user_id),
        actor_username=principal.username,
        ip=client_ip(request),
        resource_type="job",
        resource_id=str(job_id),
        details={"promote": promote},
    )
    return JobRef(job_id=str(job_id), status="queued", kind="snapshot.build")


@router.post(
    "/snapshots/{snapshot_id}/promote", response_model=SnapshotOut, summary="Snapshotni joriy qilish"
)
def post_promote(
    snapshot_id: str,
    request: Request,
    principal: Principal = Depends(require("snapshots.build")),
    conn: Connection = DB,
) -> SnapshotOut:
    out = service.promote(snapshot_id)
    audit.record(
        conn,
        action="snapshots.promote",
        actor_id=str(principal.user_id),
        actor_username=principal.username,
        ip=client_ip(request),
        resource_type="snapshot",
        resource_id=snapshot_id,
        details={},
    )
    return out


# ------------------------------------------------------------------------------------------------ dynamic paths
@router.post(
    "/{source_id}/refresh", response_model=JobRef, status_code=202, summary="Manbani tarmoqdan yangilash"
)
def post_refresh(
    source_id: str,
    request: Request,
    principal: Principal = Depends(require("sources.manage")),
    conn: Connection = DB,
) -> JobRef:
    """Queue a live fetch (source.refresh). 409 network_disabled unless XRAY_ALLOW_NETWORK_SOURCES; 422 for sources
    without a fetcher (registry, uploads, narxtahlil by robots.txt, base rate via /regulatory). One refresh per
    source at a time: a second request returns the queued or running job."""
    service.get_source(conn, None, source_id)
    fetch.check_refreshable(source_id)
    conn.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"xray.source.refresh:{source_id}"}
    )
    active = service.active_refresh_job(conn, source_id)
    if active is not None:
        return JobRef(job_id=str(active.id), status=active.status, kind=active.kind)
    job_id = jobs.enqueue(conn, "source.refresh", {"source_id": source_id}, created_by=principal.user_id)
    audit.record(
        conn,
        action="sources.refresh",
        actor_id=str(principal.user_id),
        actor_username=principal.username,
        ip=client_ip(request),
        resource_type="source",
        resource_id=source_id,
        details={"job_id": str(job_id)},
    )
    return JobRef(job_id=str(job_id), status="queued", kind="source.refresh")


@router.get("/{source_id}", response_model=SourceOut, summary="Manba")
def get_source(
    source_id: str,
    _: Principal = Depends(require("sources.read")),
    conn: Connection = DB,
    con: duckdb.DuckDBPyConnection | None = Depends(optional_snapshot),
) -> SourceOut:
    return service.get_source(conn, con, source_id)


@router.get("/{source_id}/files", response_model=list[SourceFileOut], summary="Manba fayllari")
def get_files(
    source_id: str, _: Principal = Depends(require("sources.read")), conn: Connection = DB
) -> list[SourceFileOut]:
    service.get_source(conn, None, source_id)
    return service.list_files(conn, source_id)


@router.post("/{source_id}/files", response_model=UploadOut, status_code=202, summary="Fayl yuklash")
def post_file(
    source_id: str,
    request: Request,
    file: Annotated[UploadFile, File()],
    data_class: Annotated[Provenance | None, Form()] = None,
    principal: Principal = Depends(require_upload),
    conn: Connection = DB,
) -> UploadOut:
    spec = catalog.SOURCES_BY_ID.get(source_id)
    if spec is None:
        service.get_source(conn, None, source_id)  # raises NotFound
        raise AssertionError
    if source_id in NO_UPLOAD_SOURCES:
        raise UnprocessableData(NO_UPLOAD_SOURCES[source_id], code="registry_in_place")
    name = (file.filename or "upload").rsplit("/", 1)[-1][:200]
    kind_name = catalog.detect_kind(source_id, name)
    if kind_name is None:
        raise UnprocessableData(f"Fayl turi aniqlanmadi: {name}", code="unknown_file_kind")
    if spec.kind == "upload_contract" and data_class is None:
        raise UnprocessableData("Fayl ma’lumot sinfini e’lon qilishi kerak.", code="data_class_required")
    if not principal.can("sources.manage") and data_class not in SUBMIT_CLASSES:
        record_denial(
            actor_id=str(principal.user_id),
            actor_username=principal.username,
            resource_type="source_file",
            resource_id=f"{source_id}:{data_class.value if data_class else 'none'}",
            reason="data_class_not_permitted",
            permission="sources.manage",
            ip=client_ip(request),
        )
        raise Forbidden(
            "Bu ma’lumot sinfini faqat manbalarni boshqaruvchi e’lon qiladi; o‘z kuzatuvlaringiz uchun "
            "observed_authorized yoki sintetik test fayli uchun synthetic_evaluation tanlang.",
            code="data_class_not_permitted",
            extra={"permission": "sources.manage", "allowed": sorted(c.value for c in SUBMIT_CLASSES)},
        )
    settings = get_settings()
    cap = settings.max_upload_mb * 1024 * 1024
    too_large = ApiError(f"Fayl {settings.max_upload_mb} MB dan katta.", code="upload_too_large", status=413)
    if file.size is not None and file.size > cap:
        raise too_large
    # Every check runs on the spooled upload before anything is stored, so a refused file leaves no object behind.
    detected = sniff_file(file.file)
    if detected in ("xlsx", "zip"):
        guard_archive(file.file)
    kind = catalog.file_kind(source_id, kind_name)
    allowed = {kind.format} | ({"xlsx"} if kind.kind == "price_observation_csv_v1" else set())
    if detected not in allowed:
        raise UnprocessableData(f"Fayl formati {detected}, kutilgan {kind.format}.", code="format_mismatch")
    store = LocalObjectStore(settings.objects_dir)
    file.file.seek(0)
    try:
        stored = store.put_stream(file.file, max_bytes=cap)
    except ObjectTooLarge as exc:
        raise too_large from exc
    existing = ingest.find_file(conn, source_id, stored.sha256)
    if (
        existing is not None
        and data_class is not None
        and existing.data_class not in (None, data_class.value)
    ):
        raise Conflict(
            f"Bu fayl avval {existing.data_class} sinfi bilan yuklangan; sinf o‘zgartirilmaydi.",
            code="data_class_conflict",
        )
    row, created = ingest.register_file(
        conn,
        store,
        source_id,
        original_name=name,
        origin="upload",
        data_class=data_class.value if data_class else None,
        received_by=principal.user_id,
        stored=stored,
    )
    job_ref = None
    run_id = None
    if created or row.status == "received":
        job_id = jobs.enqueue(
            conn,
            "source.ingest_file",
            {"file_id": str(row.id)},
            created_by=principal.user_id,
            idempotency_key=f"source.ingest_file:{row.id}",
        )
        job_ref = JobRef(job_id=str(job_id), status="queued", kind="source.ingest_file")
    else:
        run_id = ingest.record_duplicate_attempt(conn, row, triggered_by=principal.user_id)["run_id"]
    audit.record(
        conn,
        action="sources.file_upload",
        actor_id=str(principal.user_id),
        actor_username=principal.username,
        ip=client_ip(request),
        resource_type="source_file",
        resource_id=str(row.id),
        details={"source_id": source_id, "name": name, "sha256": row.sha256, "bytes": row.bytes,
                 "duplicate": not created, "data_class": row.data_class},
    )  # fmt: skip
    current = ingest.get_file(conn, row.id)
    return UploadOut(
        file=service.file_out(current, service.uploader_names(conn, [current])),
        duplicate=not created,
        job=job_ref,
        run_id=run_id,
    )
