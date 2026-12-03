"""Frozen evidence (inv.evidence_items, append-only by trigger).

An evidence item is a copy taken at one snapshot, never a reference that could change: an analysis result is re-run
through its contract service on the current snapshot with the caller's permissions; observations are copied row by row
with their source file and line; a signal is copied with its run, rule versions and the observations it cites; an
attachment is stored as bytes in the content-addressed object store. Each item carries exactly one data class (an
item whose rows span classes is rejected) and a content hash.

Hashes: the payload is first passed through PostgreSQL JSONB (which rewrites numbers, for example 1e+16 as an
integer), hashed in canonical form (sorted keys, no spaces), stored, read back and hashed again; a mismatch aborts the
transaction. Non-finite floats become null."""

from __future__ import annotations

import hashlib
import io
import json
import math
import zipfile
from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Connection, bindparam, select
from sqlalchemy.dialects.postgresql import JSONB

from xray.contracts.analytics import SERVICES_BY_NAME, resolve_service
from xray.contracts.charts import ChartDescriptor
from xray.contracts.investigations import EvidenceCreate, EvidenceOut
from xray.core.errors import Forbidden, NotFound, UnprocessableData
from xray.core.ids import uuid7
from xray.core.schemas import Provenance
from xray.db.schema import ana
from xray.db.schema.inv import evidence_items
from xray.modules.analyst.results import load_results
from xray.modules.investigations import service
from xray.modules.investigations.service import Actor, SignalRow

MAX_PAYLOAD_BYTES = 8 * 1024 * 1024
MAX_OBSERVATIONS = 500
MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024


@dataclass(frozen=True)
class Frozen:
    payload: dict[str, Any]
    data_class: str
    snapshot_id: str | None
    media_type: str | None = None
    storage_key: str | None = None
    content_sha256: str | None = None  # set for attachments: the hash of the bytes themselves


def _clean(value: Any) -> Any:
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Decimal):
        return str(value)  # exact money and quantities stay exact
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_clean(v) for v in value]
    if isinstance(value, UUID):
        return str(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def content_hash(payload: Any) -> str:
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(text.encode()).hexdigest()


def normalise(conn: Connection, payload: dict[str, Any]) -> dict[str, Any]:
    """The payload as PostgreSQL JSONB will return it."""
    cleaned = _clean(payload)
    size = len(json.dumps(cleaned, ensure_ascii=False, allow_nan=False).encode())
    if size > MAX_PAYLOAD_BYTES:
        raise UnprocessableData(
            f"Dalil juda katta ({size // 1024} KB; ko‘pi bilan {MAX_PAYLOAD_BYTES // 1024} KB). Filtrni toraytiring.",
            code="evidence_too_large",
        )
    out = conn.execute(select(bindparam("p", cleaned, type_=JSONB))).scalar_one()
    assert isinstance(out, dict)
    return out


# --------------------------------------------------------------------------------------------------------- freezing


def freeze_analysis(ctx: Any, actor: Actor, service_name: str, params: dict[str, Any]) -> Frozen:
    """Re-run a contract analytics service (xray.contracts.analytics.SERVICES) on ctx's snapshot."""
    spec = SERVICES_BY_NAME.get(service_name)
    if spec is None:
        raise UnprocessableData(f"Tahlil xizmati noma’lum: {service_name}.", code="unknown_service")
    if not actor.can(spec.permission):
        raise Forbidden(f"Bu tahlil uchun {spec.permission} ruxsati kerak.", code="service_permission")
    fn = resolve_service(service_name)
    if fn is None:
        raise UnprocessableData(
            f"Tahlil xizmati hali ishga tushirilmagan: {service_name}.", code="service_unavailable"
        )
    try:
        req = spec.request.model_validate(params)
    except ValidationError as exc:
        raise UnprocessableData(
            "Tahlil parametrlari noto‘g‘ri.",
            code="invalid_service_params",
            extra={"errors": json.loads(exc.json(include_url=False, include_context=False))},
        ) from exc
    result = fn(ctx, req)
    data_class = result.context.provenance.value
    return Frozen(
        payload={
            "service": service_name,
            "params": req.model_dump(mode="json"),
            "result": result.model_dump(mode="json"),
        },
        data_class=data_class,
        snapshot_id=ctx.snapshot_id,
    )


def freeze_result(conn: Connection, actor: Actor, result_id: str) -> Frozen:
    """The caller's own stored analyst result (ai.analysis_results), frozen as it is: not re-run, so it keeps the
    snapshot it was computed on. Another user's result is treated as unknown."""
    stored = load_results(conn, str(actor.user_id), [result_id]).get(result_id)
    if stored is None:
        raise UnprocessableData("Saqlangan tahlil natijasi topilmadi.", code="unknown_result")
    try:
        data_class = Provenance(stored.provenance).value
    except ValueError as exc:
        raise UnprocessableData(
            "Natijaning ma’lumot sinfi yozilmagan: uni dalil sifatida muzlatib bo‘lmaydi.",
            code="result_without_class",
        ) from exc
    return Frozen(
        payload={"result_id": stored.result_id, "result": stored.to_api().model_dump(mode="json")},
        data_class=data_class,
        snapshot_id=stored.snapshot_id,
    )


def freeze_chart(
    ctx: Any, actor: Actor, service_name: str, params: dict[str, Any], chart: dict[str, Any]
) -> Frozen:
    """A chart descriptor with the result it draws, re-run like an analysis result."""
    try:
        descriptor = ChartDescriptor.model_validate(chart)
    except ValidationError as exc:
        raise UnprocessableData(
            "Grafik tavsifi noto‘g‘ri (chart.v1).",
            code="invalid_chart",
            extra={"errors": json.loads(exc.json(include_url=False, include_context=False))},
        ) from exc
    frozen = freeze_analysis(ctx, actor, service_name, params)
    return Frozen(
        payload={**frozen.payload, "chart": descriptor.model_dump(mode="json")},
        data_class=frozen.data_class,
        snapshot_id=frozen.snapshot_id,
    )


def freeze_observations(con: Any, snapshot_id: str, dataset_id: str, observation_ids: list[str]) -> Frozen:
    """Copies of the named observations of one dataset, with their source file, line and the dataset's metadata."""
    ids = list(dict.fromkeys(observation_ids))
    if not ids:
        raise UnprocessableData("Kuzatuvlar ko‘rsatilmagan.", code="no_observations")
    if len(ids) > MAX_OBSERVATIONS:
        raise UnprocessableData(
            f"Bir dalilda ko‘pi bilan {MAX_OBSERVATIONS} kuzatuv.", code="too_many_observations"
        )
    meta = con.execute(
        "SELECT dataset_id, label, provenance, observation_kind, coverage_start, coverage_end FROM meta.datasets "
        "WHERE dataset_id = ?",
        [dataset_id],
    ).fetchone()
    if meta is None:
        raise UnprocessableData(f"Ma’lumotlar to‘plami topilmadi: {dataset_id}.", code="unknown_dataset")
    cur = con.execute(
        "SELECT o.*, f.name AS source_file_name, f.sha256 AS source_file_sha256 "
        "FROM obs.price_observations o LEFT JOIN meta.source_files f ON f.file_id = o._file_id "
        f"WHERE o.dataset_id = ? AND o.observation_id IN ({', '.join('?' * len(ids))}) "
        "ORDER BY o.obs_date, o.observation_id",
        [dataset_id, *ids],
    )
    columns = [d[0] for d in cur.description]
    rows = [dict(zip(columns, r, strict=True)) for r in cur.fetchall()]
    missing = sorted(set(ids) - {r["observation_id"] for r in rows})
    if missing:
        raise UnprocessableData(
            f"Kuzatuv topilmadi: {', '.join(missing[:10])}{' …' if len(missing) > 10 else ''}.",
            code="unknown_observation",
            extra={"observation_ids": missing},
        )
    classes = sorted({r["data_class"] for r in rows})
    if len(classes) != 1:
        raise UnprocessableData(
            f"Bir dalilda turli ma’lumot sinflari: {', '.join(classes)}.", code="mixed_data_class"
        )
    return Frozen(
        payload={
            "dataset": dict(
                zip(
                    (
                        "dataset_id",
                        "label",
                        "provenance",
                        "observation_kind",
                        "coverage_start",
                        "coverage_end",
                    ),
                    meta,
                    strict=True,
                )
            ),
            "observations": rows,
        },
        data_class=classes[0],
        snapshot_id=snapshot_id,
    )


def freeze_signal(conn: Connection, con: Any | None, signal: SignalRow) -> Frozen:
    """A stored signal with its run (snapshot, method, rule versions) and, when its snapshot is the one open in con,
    copies of the observations it cites."""
    run = conn.execute(
        select(
            ana.screening_runs.c.id,
            ana.screening_runs.c.method_id,
            ana.screening_runs.c.snapshot_id,
            ana.screening_runs.c.params,
            ana.screening_runs.c.finished_at,
        )
        .select_from(ana.screening_runs.join(ana.signals, ana.signals.c.run_id == ana.screening_runs.c.id))
        .where(ana.signals.c.id == signal.id)
    ).one()
    row = conn.execute(select(ana.signals).where(ana.signals.c.id == signal.id)).mappings().one()
    payload: dict[str, Any] = {
        "signal": dict(row),
        "run": {
            "id": run.id,
            "method_id": run.method_id,
            "snapshot_id": run.snapshot_id,
            "rule_versions": (run.params or {}).get("rule_versions", {}),
            "finished_at": run.finished_at,
        },
    }
    ids = _cited_observations(signal.evidence_refs)
    if con is not None and ids:
        observations = freeze_observations(con, signal.snapshot_id, signal.dataset_id, ids[:MAX_OBSERVATIONS])
        if observations.data_class != signal.data_class:
            raise UnprocessableData("Signal va uning kuzatuvlari sinfi farq qiladi.", code="mixed_data_class")
        payload["observations"] = observations.payload["observations"]
        payload["observations_truncated"] = len(ids) > MAX_OBSERVATIONS
    return Frozen(payload=payload, data_class=signal.data_class, snapshot_id=signal.snapshot_id)


def _cited_observations(refs: Any) -> list[str]:
    """Observation ids in a signal's evidence_refs (a list of ids, or {"observation_ids": [...]}, or role groups)."""
    out: list[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, str):
            out.append(value)
        elif isinstance(value, list):
            for v in value:
                walk(v)
        elif isinstance(value, dict):
            for k in ("observation_ids", "ids", "observations"):
                if k in value:
                    walk(value[k])

    walk(refs)
    return list(dict.fromkeys(out))


SNIFFERS: tuple[tuple[bytes, str], ...] = (
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
)
OFFICE = {
    "xl/": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "word/": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


TEXT_CONTROLS = frozenset(b"\t\n\r\f")


def sniff(data: bytes, filename: str) -> str:
    """The media type from the bytes themselves (never from the client's header); other types are refused."""
    for magic, media in SNIFFERS:
        if data.startswith(magic):
            return media
    if data.startswith(b"PK\x03\x04"):
        try:
            names = zipfile.ZipFile(io.BytesIO(data)).namelist()
        except zipfile.BadZipFile:
            names = []
        for prefix, media in OFFICE.items():
            if any(n.startswith(prefix) for n in names) and "[Content_Types].xml" in names:
                return media
    if not any(b < 0x20 and b not in TEXT_CONTROLS for b in data):  # binary files carry other control bytes
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            pass
        else:
            return "text/csv" if filename.lower().endswith(".csv") else "text/plain"
    raise UnprocessableData(
        "Fayl turi qabul qilinmaydi (PDF, PNG, JPEG, XLSX, DOCX, CSV yoki UTF-8 matn).",
        code="unsupported_attachment",
    )


# Kinds whose data class is the analyst's declaration, not computed from stored data (review I1): the payload keeps it
# as declared_data_class, and the case page and the report label it DECLARED_CLASS_LABEL.
DECLARED_CLASS_KINDS = frozenset({"attachment", "external_document"})
DECLARED_CLASS_LABEL = "tahlilchi e’lon qilgan sinf"


def freeze_attachment(store: Any, data: bytes, filename: str, data_class: str) -> Frozen:
    if not data:
        raise UnprocessableData("Fayl bo‘sh.", code="empty_attachment")
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise UnprocessableData(
            f"Fayl juda katta (ko‘pi bilan {MAX_ATTACHMENT_BYTES // (1024 * 1024)} MB).",
            code="attachment_too_large",
        )
    media = sniff(data, filename)
    stored = store.put_bytes(data)
    safe_name = "".join(ch for ch in filename if ch.isprintable() and ch not in '/\\"')[:200] or "fayl"
    return Frozen(
        payload={
            "filename": safe_name,
            "bytes": stored.size,
            "sha256": stored.sha256,
            "declared_data_class": data_class,
        },
        data_class=data_class,
        snapshot_id=None,
        media_type=media,
        storage_key=stored.key,
        content_sha256=stored.sha256,
    )


# --------------------------------------------------------------------------------------------------------- storing


def add_evidence(
    conn: Connection,
    actor: Actor,
    case_id: UUID,
    *,
    kind: str,
    title: str,
    description: str | None,
    frozen: Frozen,
) -> EvidenceOut:
    service._accessible(conn, case_id, actor, "edit", lock=True)
    service.check_family(service.case_classes(conn, case_id), [frozen.data_class])
    service.pin_class(conn, case_id, frozen.data_class)
    payload = normalise(conn, frozen.payload)
    digest = frozen.content_sha256 or content_hash(payload)
    evidence_id = uuid7()
    conn.execute(
        evidence_items.insert().values(
            id=evidence_id,
            case_id=case_id,
            kind=kind,
            title=title,
            description=description,
            payload=payload,
            content_sha256=digest,
            storage_key=frozen.storage_key,
            media_type=frozen.media_type,
            snapshot_id=frozen.snapshot_id,
            data_class=frozen.data_class,
            created_by=actor.user_id,
        )
    )
    stored = conn.execute(
        select(evidence_items.c.payload).where(evidence_items.c.id == evidence_id)
    ).scalar_one()
    if content_hash(stored) != content_hash(payload):
        raise RuntimeError(f"evidence {evidence_id}: payload changed in storage")
    service.record_event(
        conn,
        case_id,
        actor,
        "evidence_added",
        {
            "evidence_id": evidence_id,
            "kind": kind,
            "data_class": frozen.data_class,
            "content_sha256": digest,
            "snapshot_id": frozen.snapshot_id,
        },
    )
    row = conn.execute(select(evidence_items).where(evidence_items.c.id == evidence_id)).one()
    return service.evidence_out(row, service._users(conn, [actor.user_id]))


def create_evidence(
    conn: Connection, ctx: Any, actor: Actor, case_id: UUID, body: EvidenceCreate
) -> EvidenceOut:
    """Freeze evidence of any EvidenceCreate kind on a case: the access check runs before any computation; ctx is the
    analytics context of the current snapshot (re-run services, observations, a signal's cited rows)."""
    service._accessible(conn, case_id, actor, "edit")  # before any computation
    if body.kind == "analysis_result":
        by_result, by_service = body.result_id is not None, bool(body.service or body.params)
        if by_result == by_service:  # exactly one of the two forms
            raise UnprocessableData(
                "Natija identifikatori (result_id) yoki xizmat va parametrlarni bering — ikkalasini emas.",
                code="result_or_service",
            )
        if body.result_id is not None:
            frozen = freeze_result(conn, actor, body.result_id)
        elif body.service:
            frozen = freeze_analysis(ctx, actor, body.service, body.params)
        else:
            raise UnprocessableData("Tahlil xizmati ko‘rsatilmagan.", code="service_required")
    elif body.kind == "chart":
        if not body.service or body.chart is None:
            raise UnprocessableData("Grafik uchun xizmat va chart.v1 tavsifi kerak.", code="chart_required")
        frozen = freeze_chart(ctx, actor, body.service, body.params, body.chart)
    elif body.kind == "signal_snapshot":
        if not body.signal_id:
            raise UnprocessableData("Signal ko‘rsatilmagan.", code="signal_required")
        (signal,) = service.load_signals(conn, [service._uuid(body.signal_id, "Signal", "unknown_signal")])
        con = (
            ctx.duck() if signal.snapshot_id == ctx.snapshot_id else None
        )  # cited rows only from its own snapshot
        frozen = freeze_signal(conn, con, signal)
    else:  # observation_set
        if not body.dataset_id or not body.observation_ids:
            raise UnprocessableData(
                "Kuzatuvlar dalili uchun ma’lumotlar to‘plami (dataset_id) va kuzatuv identifikatorlari "
                "(observation_ids) kerak.",
                code="observation_ids_required",
            )
        frozen = freeze_observations(ctx.duck(), ctx.snapshot_id, body.dataset_id, body.observation_ids)
    return add_evidence(
        conn, actor, case_id, kind=body.kind, title=body.title, description=body.description, frozen=frozen
    )


def evidence_row(conn: Connection, actor: Actor, case_id: UUID, evidence_id: UUID) -> Any:
    service._accessible(conn, case_id, actor)
    row = conn.execute(
        select(evidence_items).where(evidence_items.c.id == evidence_id, evidence_items.c.case_id == case_id)
    ).first()
    if row is None:
        raise NotFound("Dalil topilmadi.", code="unknown_evidence")
    return row
