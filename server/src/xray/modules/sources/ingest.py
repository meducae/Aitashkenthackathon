"""Ingestion: the source registry, immutable files, runs with statistics, drift reports and record errors.

  seed()          writes the catalogue to src.sources and the active src.schema_mappings, registers the committed
                  reference files and (when XRAY_REGISTRY_DIR is set) the organizer registry in place
  register_file() stores a file content-addressed; the same sha256 for a source is never stored twice
  ingest_file()   one run: sniff, header drift against the active mapping, parse, per-record errors, statistics
  parse_stored()  the one way every stored file is read (ingestion and the snapshot builder both use it)

Parsed records are not copied into PostgreSQL: the snapshot builder reads them from the stored files, so a snapshot
can always be rebuilt from src.* and the object store alone.
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, and_, func, select, update
from sqlalchemy.dialects.postgresql import insert

from xray.core.errors import NotFound, UnprocessableData
from xray.core.ids import uuid7
from xray.core.objectstore import LocalObjectStore, StoredObject, sha256_file
from xray.core.timeutil import TASHKENT, utcnow
from xray.db.schema import src
from xray.modules.sources import catalog
from xray.modules.sources.adapters import public, uzex
from xray.modules.sources.adapters.common import Parsed, RecordError
from xray.modules.sources.adapters.price_csv import parse_price_csv
from xray.modules.sources.files import drift as header_drift
from xray.modules.sources.files import guard_archive, sniff, xlsx_to_csv
from xray.settings import Settings, get_settings

MAX_STORED_ERRORS = 1000
REGISTRY_PREFIX = "XRAY_REGISTRY_DIR/"
REFERENCE_PREFIX = "data/reference/"
# uzex.uz /Home/Monitoring (notice seen 02.12.2026): "so‘nggi 4 haftalik ma’lumotlar barcha foydalanuvchilar uchun
# ochiq. 4 haftadan avvalgi ma’lumotlar pulli obuna asosida taqdim etiladi." A page fetched on day D therefore
# contributes only listing dates >= D - 28 days; older rows stay in the stored file, untouched, and never reach a snapshot.
MONITORING_OPEN_DAYS = 28
OPEN_WINDOW_KINDS = ("monitoring_html", "monitoring_csv")
# Stored files whose records never reach a snapshot, by sha256, with the reason shown wherever the file is listed. The
# bytes stay stored and verifiable; only the user's decision (docs/directives/README.md, decision 13) lifts an entry.
_SUGAR_2024 = (
    "Karantin: 02.12.2026 da hackathonuzdec2/collect_uzex.py 2024 yil oynasi uchun olgan; uzex.uz ochiq 4 haftalik "
    "oynasidan eski (undan eskisi pulli obuna). Foydalanuvchi qarorigacha snapshotga kiritilmaydi (13-qaror)."
)
# Decision 13: the removed 2024 file is named on no snapshot or surface; its stored bytes keep their own name.
SHOWN_NAMES: dict[str, str] = {
    "c340f7757b1fbc811951bd6490add90a130248954a142c779d31355b5585e3ba": "2024 yilgi uzex.uz fayli",
    "1e4d2287e0e4597552d9b4a624080d757661e13823f6b7e7dbda8def83c4253b": "2024 yilgi uzex.uz fayli (v1 ko‘chirmasi)",
}


def shown_name(sha256: str, name: str) -> str:
    """The name a snapshot and every surface show for a stored file (decision 13 hides the removed 2024 file)."""
    return SHOWN_NAMES.get(sha256, name)


QUARANTINED: dict[str, str] = {
    # uzex-shakar-2024.csv and its .v1.csv derivative, removed from the repository on 2026-12-03 (decision 13); the
    # hashes stay so that a re-delivered copy is still held back.
    "c340f7757b1fbc811951bd6490add90a130248954a142c779d31355b5585e3ba": _SUGAR_2024,
    "1e4d2287e0e4597552d9b4a624080d757661e13823f6b7e7dbda8def83c4253b": _SUGAR_2024,
    # tuman-kuzatuv.csv: every row cites narxtahlil.uz/api/weekly-price-excel/, a path robots.txt closes to bots, and
    # no record shows a person downloaded it. The user's narx.stat.uz files (narxstat_weekly) replace it.
    "4d1191576368e2e48ee4e17194a19f9272fe8c07e0cdf1124beb311a5d5f1532": (
        "Karantin: har bir qator narxtahlil.uz/api/weekly-price-excel/ manzilidan; robots.txt bu yo‘lni botlarga "
        "taqiqlaydi va faylni inson yuklab olgani qayd etilmagan. O‘rniga narx.stat.uz fayllari (narxstat_weekly)."
    ),
}
# The entitlement rules above (quarantine, open window) apply wherever a stored file is parsed. Only a test of the rules
# switches this off, with monkeypatch, to compare; no setting or caller in the product does.
ENFORCE_ENTITLEMENT = True


@dataclass(frozen=True)
class FileRow:
    id: UUID
    source_id: str
    sha256: str
    bytes: int
    original_name: str
    storage_key: str
    origin: str
    origin_ref: str | None
    file_kind: str
    data_class: str | None
    received_at: datetime
    status: str
    columns: list[str] | None
    row_count: int | None
    received_by: UUID | None = None  # the uploader; None for fetched and registered files

    @classmethod
    def of(cls, row: Any) -> FileRow:
        m = row._mapping
        return cls(**{k: m[k] for k in cls.__dataclass_fields__})


def get_file(conn: Connection, file_id: UUID) -> FileRow:
    row = conn.execute(select(src.source_files).where(src.source_files.c.id == file_id)).first()
    if row is None:
        raise NotFound("Fayl topilmadi.")
    return FileRow.of(row)


def find_file(conn: Connection, source_id: str, sha256: str) -> FileRow | None:
    """The file already stored for this source with these bytes (files are unique per source and sha256)."""
    row = conn.execute(
        select(src.source_files).where(
            src.source_files.c.source_id == source_id, src.source_files.c.sha256 == sha256
        )
    ).first()
    return FileRow.of(row) if row is not None else None


# --------------------------------------------------------------------------------------------------------- seed
def seed_sources(conn: Connection) -> dict[str, int]:
    """Upsert src.sources (analyst-set config keys are kept) and keep one active mapping per file kind."""
    mappings = 0
    for spec in catalog.SOURCES:
        existing = conn.execute(
            select(src.sources.c.config).where(src.sources.c.id == spec.id)
        ).scalar_one_or_none()
        config = {**spec.config, **(existing or {})}
        values = {
            "name": spec.name,
            "kind": spec.kind,
            "provenance": spec.provenance,
            "adapter": spec.adapter,
            "adapter_version": spec.adapter_version,
            "config": config,
            "integration_state": spec.integration_state,
            "integration_note": spec.integration_note,
            "description": spec.description,
            "license": spec.license,
            "homepage_url": spec.homepage_url,
            "expected_cadence": spec.expected_cadence,
        }
        stmt = insert(src.sources).values(id=spec.id, **values)
        conn.execute(
            stmt.on_conflict_do_update(index_elements=["id"], set_={**values, "updated_at": func.now()})
        )
        for fk in spec.file_kinds:
            mapping = {
                "patterns": list(fk.column_patterns),
                "format": fk.format,
                "name_pattern": fk.name_pattern,
            }
            active = conn.execute(
                select(src.schema_mappings).where(
                    src.schema_mappings.c.source_id == spec.id,
                    src.schema_mappings.c.file_kind == fk.kind,
                    src.schema_mappings.c.status == "active",
                )
            ).first()
            if (
                active
                and list(active.expected_columns) == list(fk.expected_columns)
                and active.mapping == mapping
            ):
                continue
            version = (
                conn.execute(
                    select(func.max(src.schema_mappings.c.version)).where(
                        src.schema_mappings.c.source_id == spec.id, src.schema_mappings.c.file_kind == fk.kind
                    )
                ).scalar_one()
                or 0
            )
            if active:
                conn.execute(
                    update(src.schema_mappings)
                    .where(src.schema_mappings.c.id == active.id)
                    .values(status="retired")
                )
            conn.execute(
                src.schema_mappings.insert().values(
                    id=uuid7(),
                    source_id=spec.id,
                    file_kind=fk.kind,
                    version=version + 1,
                    status="active",
                    expected_columns=list(fk.expected_columns),
                    mapping=mapping,
                    notes=fk.notes or None,
                )
            )
            mappings += 1
    return {"sources": len(catalog.SOURCES), "new_mappings": mappings}


def seed(conn: Connection, store: LocalObjectStore, settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    out: dict[str, Any] = seed_sources(conn)
    registered: list[dict[str, Any]] = []
    for spec in catalog.SOURCES:
        for rel, kind in spec.reference_files:
            path = settings.reference_dir / rel
            row, created = register_file(
                conn,
                store,
                spec.id,
                data=path.read_bytes(),
                original_name=path.name,
                origin="registered_path",
                origin_ref=REFERENCE_PREFIX + rel,
                file_kind=kind,
            )
            if created or row.status == "received":
                ingest_file(conn, store, row.id, mode="full")
            registered.append({"source": spec.id, "file": rel, "new": created})
    if settings.registry_dir:
        for path in sorted(p for p in settings.registry_dir.iterdir() if p.suffix == ".csv"):
            registry_kind = catalog.detect_kind("uzex_registry_sample", path.name)
            if registry_kind is None:
                continue
            row, created = register_file(
                conn,
                store,
                "uzex_registry_sample",
                path=path,
                original_name=path.name,
                origin="registered_path",
                origin_ref=REGISTRY_PREFIX + path.name,
                file_kind=registry_kind,
            )
            if created or row.status == "received":
                ingest_file(conn, store, row.id, mode="full")
            registered.append({"source": "uzex_registry_sample", "file": path.name, "new": created})
    out["files"] = registered
    return out


# ------------------------------------------------------------------------------------------------------- files
def register_file(
    conn: Connection,
    store: LocalObjectStore,
    source_id: str,
    *,
    original_name: str,
    origin: str,
    data: bytes | None = None,
    path: Path | None = None,
    origin_ref: str | None = None,
    file_kind: str | None = None,
    data_class: str | None = None,
    received_by: UUID | None = None,
    stored: StoredObject | None = None,
) -> tuple[FileRow, bool]:
    """Store a file once per (source, sha256). A registry file is hashed in place and never copied."""
    spec = catalog.SOURCES_BY_ID.get(source_id)
    if spec is None:
        raise NotFound("Manba topilmadi.")
    kind = file_kind or catalog.detect_kind(source_id, original_name)
    if kind is None or kind not in {fk.kind for fk in spec.file_kinds}:
        raise UnprocessableData(f"Fayl turi aniqlanmadi: {original_name}", code="unknown_file_kind")
    if spec.kind == "upload_contract" and data_class is None:
        raise UnprocessableData("Fayl ma’lumot sinfini e’lon qilishi kerak.", code="data_class_required")
    if stored is not None:  # an upload already streamed into the object store under the size cap
        sha, size, key = stored.sha256, stored.size, stored.key
    elif path is not None and data is None and origin == "registered_path":
        sha, size, key = sha256_file(path), path.stat().st_size, None
    else:
        if data is None and path is not None:
            data = path.read_bytes()
        assert data is not None
        stored = store.put_bytes(data)
        sha, size, key = stored.sha256, stored.size, stored.key
    existing = find_file(conn, source_id, sha)
    if existing is not None:
        return existing, False
    file_id = uuid7()
    conn.execute(
        src.source_files.insert().values(
            id=file_id,
            source_id=source_id,
            sha256=sha,
            bytes=size,
            original_name=original_name,
            media_type=None,
            storage_key=key or sha,
            origin=origin,
            origin_ref=origin_ref,
            received_by=received_by,
            data_class=data_class,
            file_kind=kind,
            status="received",
        )
    )
    return get_file(conn, file_id), True


def read_bytes(row: FileRow, store: LocalObjectStore, settings: Settings | None = None) -> bytes:
    """The stored bytes, verified against the recorded sha256."""
    import hashlib

    settings = settings or get_settings()
    missing = UnprocessableData(f"Fayl topilmadi: {row.original_name}", code="object_missing")
    try:
        if row.origin == "registered_path" and row.origin_ref and row.origin_ref.startswith(REGISTRY_PREFIX):
            if settings.registry_dir is None:
                raise UnprocessableData("XRAY_REGISTRY_DIR sozlanmagan.", code="registry_dir_missing")
            data = (settings.registry_dir / row.origin_ref.removeprefix(REGISTRY_PREFIX)).read_bytes()
        elif store.exists(row.storage_key):
            with store.open(row.storage_key) as fh:
                data = fh.read()
        elif row.origin_ref and row.origin_ref.startswith(REFERENCE_PREFIX):
            data = (settings.reference_dir / row.origin_ref.removeprefix(REFERENCE_PREFIX)).read_bytes()
        else:
            raise missing
    except OSError as exc:  # never surface a server path
        raise missing from exc
    if hashlib.sha256(data).hexdigest() != row.sha256:
        raise UnprocessableData(
            f"Fayl o‘zgargan (sha256 mos emas): {row.original_name}", code="sha256_mismatch"
        )
    return data


def registry_path(row: FileRow, settings: Settings | None = None) -> Path:
    settings = settings or get_settings()
    if not (row.origin_ref and row.origin_ref.startswith(REGISTRY_PREFIX)) or settings.registry_dir is None:
        raise UnprocessableData("Reyestr fayli joyida emas.", code="registry_dir_missing")
    return settings.registry_dir / row.origin_ref.removeprefix(REGISTRY_PREFIX)


def contract_context(
    rows: list[FileRow], store: LocalObjectStore, settings: Settings | None = None
) -> tuple[dict[str, uzex.ContractInfo], list[tuple[FileRow, Parsed]]]:
    """Per contract: the published name and unit from the newest page that has it (uzex.uz ContractsSumNew listing or
    the Trade/List deal register). `rows` are uzex_contracts files oldest first, as a snapshot's inputs list them; the snapshot build and the proof
    re-parse (sources.verify) both use this, so a monitoring page is read with the same units both times."""
    info: dict[str, uzex.ContractInfo] = {}
    parsed_pages: list[tuple[FileRow, Parsed]] = []
    for row in rows:
        parsed = parse_stored(row, read_bytes(row, store, settings))
        parsed_pages.append((row, parsed))
        stamp = row.received_at.date().isoformat()
        page = (
            "uzex.uz bitimlar reyestri (Trade/List)"
            if row.file_kind == "deals_html"
            else "uzex.uz shartnomalar ro‘yxati (ContractsSumNew)"
        )
        for c in parsed.contracts:
            known = info.get(c.contract_id)
            # The register names the product grade only; a listing name (with the seller) is kept when there is one.
            name = known.name if known and row.file_kind == "deals_html" else c.name
            # Only the listing states the lot; a register row keeps the listing's lot while the unit is the same.
            if row.file_kind == "deals_html":
                lot = known.lot if known and known.unit_raw == c.unit_raw else None
            else:
                lot = uzex.parse_lot(c.lot)
            info[c.contract_id] = uzex.ContractInfo(c.contract_id, name, c.unit_raw, f"{page}, {stamp}", lot)
    return info, parsed_pages


# ------------------------------------------------------------------------------------------------------- parse
def _registry_csv(data: bytes) -> Parsed:
    """Structure of an organizer CSV: header, row widths (record errors carry line numbers), row count. The record
    rules (S/R/V/L/U) run in the snapshot builder over all files together."""
    text = data.decode("utf-8")  # strict: raises on any invalid byte
    reader = csv.reader(io.StringIO(text, newline=""))
    header = next(reader, [])
    out = Parsed(columns=header, encoding="utf-8", rows=0)
    for line, row in enumerate(reader, start=1):
        out.rows += 1
        if len(row) != len(header):
            out.errors.append(RecordError(line, "row_width", f"{len(row)} ustun, kutilgan {len(header)}"))
    return out


def _query_value(url: str | None, key: str) -> str | None:
    if not url:
        return None
    m = re.search(rf"[?&]{key}=([^&]+)", url, flags=re.IGNORECASE)
    return m.group(1) if m else None


def open_window_start(row: FileRow) -> date | None:
    """The first listing date a fetched monitoring page may contribute: its retrieval day (Tashkent) minus 28 days."""
    if row.file_kind not in OPEN_WINDOW_KINDS:
        return None
    return row.received_at.astimezone(TASHKENT).date() - timedelta(days=MONITORING_OPEN_DAYS)


def _entitled(row: FileRow, parsed: Parsed) -> Parsed:
    """Drops the records this file may not contribute: all of a quarantined file's, and a monitoring document's
    listing dates before its open window. Counts and the reason go to `meta` (run stats, dataset notes)."""
    if not ENFORCE_ENTITLEMENT:
        return parsed
    reason = QUARANTINED.get(row.sha256)
    if reason is not None:
        held = len(parsed.prices) + len(parsed.factors)
        parsed.prices, parsed.factors, parsed.missing = [], [], []
        parsed.meta["quarantined"] = reason
        parsed.meta["quarantined_records"] = str(held)
        return parsed
    start = open_window_start(row)
    if start is None:
        return parsed
    kept = [p for p in parsed.prices if p.obs_date >= start]
    outside = len(parsed.prices) - len(kept)
    parsed.prices = kept
    parsed.missing = [m for m in parsed.missing if m[1] >= start]
    parsed.meta["open_window_start"] = start.isoformat()
    if outside:
        parsed.meta["outside_open_window"] = str(outside)
    return parsed


def parse_stored(
    row: FileRow,
    data: bytes,
    *,
    contracts: dict[str, uzex.ContractInfo] | None = None,
    data_class: str | None = None,
) -> Parsed:
    """A stored file's records as every consumer sees them (ingestion stats, snapshot build, lineage, re-parse proof):
    parsed by its adapter, then limited to what the file is entitled to contribute (`_entitled`)."""
    return _entitled(row, _parse(row, data, contracts=contracts, data_class=data_class))


def _parse(
    row: FileRow,
    data: bytes,
    *,
    contracts: dict[str, uzex.ContractInfo] | None,
    data_class: str | None,
) -> Parsed:
    kind = row.file_kind
    if kind in ("deals", "contracts", "participants", "brokers", "usd_rates"):
        return _registry_csv(data)
    if kind == "monitoring_csv":
        return uzex.parse_monitoring_csv(data, contracts)
    if kind == "monitoring_html":
        parts = row.original_name.split("_")
        contract_id = _query_value(row.origin_ref, "contractid") or (parts[1] if len(parts) > 1 else "")
        if not contract_id.isdigit():
            raise UnprocessableData("Monitoring sahifasi shartnoma raqamisiz.", code="contract_id_missing")
        # a file uploaded without its page URL still names its contract: its rows cite that contract's page
        page = row.origin_ref or uzex.monitoring_page(contract_id)
        return uzex.parse_monitoring_html(data, contract_id, page, contracts)
    if kind == "contracts_html":
        return uzex.parse_contracts_html(data)
    if kind == "deals_html":
        return uzex.parse_deals_html(data)
    if kind == "weekly_quotes_html":
        return uzex.parse_weekly_quotes_html(data, row.origin_ref)
    if kind == "siat_csv":
        return public.parse_siat_csv(
            data, row.origin_ref if (row.origin_ref or "").startswith("http") else None
        )
    if kind == "district_csv":
        return public.parse_district_csv(data)
    if kind == "narxstat_weekly_csv":
        return public.parse_narxstat_csv(data)
    if kind == "cbu_csv":
        return public.parse_cbu_csv(data)
    if kind == "cbu_json":
        return public.parse_cbu_json(data, row.origin_ref)
    if kind == "price_observation_csv_v1":
        if sniff(data) == "xlsx":
            data = xlsx_to_csv(data)
        return parse_price_csv(data, data_class or row.data_class or "", row.received_at.date())
    raise UnprocessableData(f"Bu fayl turi uchun adapter yo‘q: {kind}", code="no_adapter")


# ------------------------------------------------------------------------------------------------------- runs
def start_run(
    conn: Connection,
    source_id: str,
    *,
    mode: str,
    job_id: UUID | None = None,
    triggered_by: UUID | None = None,
    checkpoint_before: dict[str, Any] | None = None,
) -> UUID:
    run_id = uuid7()
    conn.execute(
        src.ingestion_runs.insert().values(
            id=run_id,
            source_id=source_id,
            job_id=job_id,
            status="running",
            mode=mode,
            triggered_by=triggered_by,
            started_at=utcnow(),
            checkpoint_before=checkpoint_before,
        )
    )
    return run_id


def finish_run(
    conn: Connection,
    run_id: UUID,
    *,
    status: str,
    stats: dict[str, Any],
    file_ids: list[UUID],
    drift: dict[str, Any] | None = None,
    error: dict[str, Any] | None = None,
    checkpoint_after: dict[str, Any] | None = None,
    mapping_id: UUID | None = None,
) -> None:
    conn.execute(
        update(src.ingestion_runs)
        .where(src.ingestion_runs.c.id == run_id)
        .values(
            status=status,
            stats=stats,
            file_ids=file_ids,
            drift=drift,
            error=error,
            checkpoint_after=checkpoint_after,
            schema_mapping_id=mapping_id,
            finished_at=utcnow(),
        )
    )


def _active_mapping(conn: Connection, source_id: str, kind: str) -> Any:
    return conn.execute(
        select(src.schema_mappings).where(
            src.schema_mappings.c.source_id == source_id,
            src.schema_mappings.c.file_kind == kind,
            src.schema_mappings.c.status == "active",
        )
    ).first()


def _store_errors(conn: Connection, run_id: UUID, file_id: UUID, errors: list[RecordError]) -> None:
    if not errors:
        return
    conn.execute(
        src.ingestion_errors.insert(),
        [
            {
                "run_id": run_id,
                "source_file_id": file_id,
                "record_ref": str(e.line) if e.line is not None else None,
                "code": e.code,
                "message": e.message[:2000],
                "excerpt": (e.excerpt or "")[:300] or None,
            }
            for e in errors[:MAX_STORED_ERRORS]
        ],
    )


@dataclass
class FileOutcome:
    file_id: UUID
    status: str  # ingested | rejected
    stats: dict[str, Any]
    drift: dict[str, Any] | None
    mapping_id: UUID | None


def ingest_into_run(
    conn: Connection, store: LocalObjectStore, run_id: UUID, row: FileRow, settings: Settings | None = None
) -> FileOutcome:
    """Validate one stored file inside an existing run and mark it ingested or rejected."""
    stats: dict[str, Any] = {"file": row.original_name, "file_kind": row.file_kind}
    mapping = _active_mapping(conn, row.source_id, row.file_kind)
    kind_spec = catalog.file_kind(row.source_id, row.file_kind)
    try:
        data = read_bytes(row, store, settings)
        detected = sniff(data)
        if detected in ("xlsx", "zip"):
            guard_archive(data)
        allowed = {kind_spec.format} | ({"xlsx"} if row.file_kind == "price_observation_csv_v1" else set())
        if detected not in allowed:
            raise UnprocessableData(
                f"Fayl formati {detected}, kutilgan {kind_spec.format}.", code="format_mismatch"
            )
        parsed = parse_stored(row, data)
    except UnprocessableData as exc:
        _store_errors(conn, run_id, row.id, [RecordError(None, exc.code or "unprocessable", exc.detail)])
        conn.execute(
            update(src.source_files).where(src.source_files.c.id == row.id).values(status="rejected")
        )
        stats.update(read=0, accepted=0, rejected=0, error=exc.detail)
        return FileOutcome(row.id, "rejected", stats, None, mapping.id if mapping else None)
    except UnicodeDecodeError as exc:
        _store_errors(conn, run_id, row.id, [RecordError(None, "encoding", f"UTF-8 emas: {exc.reason}")])
        conn.execute(
            update(src.source_files).where(src.source_files.c.id == row.id).values(status="rejected")
        )
        stats.update(read=0, accepted=0, rejected=0, error="encoding")
        return FileOutcome(row.id, "rejected", stats, None, mapping.id if mapping else None)
    expected = list(mapping.expected_columns) if mapping else list(kind_spec.expected_columns)
    patterns = (
        list((mapping.mapping or {}).get("patterns", [])) if mapping else list(kind_spec.column_patterns)
    )
    d = header_drift(parsed.columns, expected, patterns)
    file_errors = [e for e in parsed.errors if e.line is None]
    record_errors = [e for e in parsed.errors if e.line is not None]
    keys = [p.key for p in parsed.prices if p.key]
    duplicates = len(keys) - len(set(keys))
    rejected_lines = {e.line for e in record_errors}
    stats.update(
        read=parsed.rows,
        accepted=parsed.rows - len(rejected_lines),
        rejected=len(rejected_lines),
        duplicates=duplicates,
        price_records=len(parsed.prices),
        factor_records=len(parsed.factors),
        contract_records=len(parsed.contracts),
        errors_by_code=_count_codes(parsed.errors),
        **(
            {"outside_open_window": int(parsed.meta["outside_open_window"])}
            if "outside_open_window" in parsed.meta
            else {}
        ),
        **({"quarantined": parsed.meta["quarantined"]} if "quarantined" in parsed.meta else {}),
        columns=len(parsed.columns),
        **({"meta": parsed.meta} if parsed.meta else {}),
    )
    _store_errors(conn, run_id, row.id, parsed.errors)
    blocking = d.blocking or bool(file_errors) or (parsed.rows > 0 and len(rejected_lines) == parsed.rows)
    status = "rejected" if blocking else "ingested"
    conn.execute(
        update(src.source_files)
        .where(src.source_files.c.id == row.id)
        .values(
            status=status,
            row_count=parsed.rows,
            columns=parsed.columns,
            detected_encoding=parsed.encoding,
            media_type={"csv": "text/csv", "html": "text/html", "json": "application/json"}.get(
                kind_spec.format
            ),
        )
    )
    return FileOutcome(row.id, status, stats, d.as_dict() if d.any else None, mapping.id if mapping else None)


def _count_codes(errors: list[RecordError]) -> dict[str, int]:
    out: dict[str, int] = {}
    for e in errors:
        out[e.code] = out.get(e.code, 0) + 1
    return out


def run_status(outcomes: list[FileOutcome]) -> str:
    if not outcomes:
        return "succeeded"
    if all(o.status == "rejected" for o in outcomes):
        return "failed"
    if any(o.status == "rejected" or o.stats.get("rejected") or o.drift for o in outcomes):
        return "partially_succeeded"
    return "succeeded"


def ingest_file(
    conn: Connection,
    store: LocalObjectStore,
    file_id: UUID,
    *,
    mode: str = "full",
    job_id: UUID | None = None,
    triggered_by: UUID | None = None,
) -> dict[str, Any]:
    """One ingestion run for one stored file. A file already ingested is a no-op run (stats.skipped)."""
    row = get_file(conn, file_id)
    run_id = start_run(conn, row.source_id, mode=mode, job_id=job_id, triggered_by=triggered_by)
    if row.status == "ingested" and mode != "reprocess":
        stats = {
            "file": row.original_name,
            "skipped": 1,
            "duplicates": 1,
            "note": "allaqachon qabul qilingan",
        }
        finish_run(conn, run_id, status="succeeded", stats=stats, file_ids=[row.id])
        return {"run_id": str(run_id), "status": "succeeded", "stats": stats}
    outcome = ingest_into_run(conn, store, run_id, row)
    status = run_status([outcome])
    finish_run(
        conn,
        run_id,
        status=status,
        stats=outcome.stats,
        file_ids=[row.id],
        drift=outcome.drift,
        mapping_id=outcome.mapping_id,
        error={"message": outcome.stats["error"]} if "error" in outcome.stats else None,
    )
    return {"run_id": str(run_id), "status": status, "file_status": outcome.status, "stats": outcome.stats}


def record_duplicate_attempt(
    conn: Connection, row: FileRow, *, triggered_by: UUID | None = None, job_id: UUID | None = None
) -> dict[str, Any]:
    """Import history for a re-sent file: a succeeded run that changed nothing."""
    run_id = start_run(conn, row.source_id, mode="incremental", job_id=job_id, triggered_by=triggered_by)
    stats = {"file": row.original_name, "skipped": 1, "duplicates": 1, "duplicate_of": str(row.id)}
    finish_run(conn, run_id, status="succeeded", stats=stats, file_ids=[row.id])
    return {"run_id": str(run_id), "status": "succeeded", "stats": stats}


# -------------------------------------------------------------------------------------------------- checkpoints
def get_checkpoint(conn: Connection, source_id: str) -> dict[str, Any]:
    value = conn.execute(
        select(src.checkpoints.c.cursor).where(src.checkpoints.c.source_id == source_id)
    ).scalar()
    return dict(value or {})


def set_checkpoint(conn: Connection, source_id: str, cursor: dict[str, Any], run_id: UUID | None) -> None:
    stmt = insert(src.checkpoints).values(source_id=source_id, cursor=cursor, run_id=run_id)
    conn.execute(
        stmt.on_conflict_do_update(
            index_elements=["source_id"], set_={"cursor": cursor, "run_id": run_id, "updated_at": func.now()}
        )
    )


def ingested_files(conn: Connection, source_id: str | None = None) -> list[FileRow]:
    q = select(src.source_files).where(src.source_files.c.status == "ingested")
    if source_id:
        q = q.where(src.source_files.c.source_id == source_id)
    return [
        FileRow.of(r) for r in conn.execute(q.order_by(src.source_files.c.received_at, src.source_files.c.id))
    ]


def latest_run_by_source(conn: Connection) -> dict[str, Any]:
    sub = (
        select(src.ingestion_runs.c.source_id, func.max(src.ingestion_runs.c.created_at).label("at"))
        .group_by(src.ingestion_runs.c.source_id)
        .subquery()
    )
    rows = conn.execute(
        select(src.ingestion_runs).join(
            sub,
            and_(
                sub.c.source_id == src.ingestion_runs.c.source_id, sub.c.at == src.ingestion_runs.c.created_at
            ),
        )
    ).all()
    return {r.source_id: r for r in rows}


def jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value, default=str))


def today() -> date:
    from xray.core.timeutil import tashkent_today

    return tashkent_today()
