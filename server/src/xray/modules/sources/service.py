"""Queries and commands behind the /sources API: the source registry, files, runs, freshness, the snapshot's
inventory and quality, quarantine decisions, lineage and snapshots."""

from __future__ import annotations

import csv
import io
import json
import re
from collections import OrderedDict
from collections.abc import Iterable, Mapping
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

import duckdb
from sqlalchemy import Connection, and_, any_, func, select

from xray.contracts.sources import (
    ClassFreshnessOut,
    DataFreshnessOut,
    DatasetFreshnessOut,
    ExchangeCoverageItemOut,
    ExchangeCoverageOut,
)
from xray.core.errors import NotFound, UnprocessableData
from xray.core.ids import uuid7
from xray.core.objectstore import LocalObjectStore
from xray.core.schemas import Provenance, is_demo_dataset
from xray.core.timeutil import tashkent_today, utcnow
from xray.db.schema import ana, iam, ops, src
from xray.modules.sources import catalog, ingest, products
from xray.modules.sources.adapters import uzex
from xray.modules.sources.catalog import REGISTRY_DEALS
from xray.modules.sources.schemas import (
    CalendarBrief,
    ColumnProfileOut,
    DatasetBrief,
    DatasetFileOut,
    DatasetInventoryOut,
    DatasetQualityOut,
    FileKindOut,
    FreshnessOut,
    FreshnessStatus,
    IngestionErrorOut,
    IngestionRunDetail,
    IngestionRunOut,
    LineageOut,
    QualityRuleOut,
    QuarantineItemOut,
    RecordDecisionIn,
    RecordDecisionOut,
    RunBrief,
    SchemaMappingOut,
    SnapshotOut,
    SourceFileOut,
    SourceOut,
)
from xray.settings import get_settings
from xray.warehouse import asof
from xray.warehouse.build.registry import party_code

CADENCE_DAYS = {"P1D": 3, "P7D": 10, "P1M": 45}  # stale after (days since the newest observation)
MAX_RUN_ERRORS = 1000
DECIDABLE_DATASETS = ("uzex_registry_sample",)
# Registry deal columns shown in lineage (an allow-list: any other column is dropped); identity columns become codes.
LINEAGE_CODED = {"ИНН продавца": "S-", "ИНН покупателя": "B-"}
LINEAGE_COLUMNS = REGISTRY_DEALS
_LONG_DIGITS = re.compile(r"\d{9,}")  # INN-like runs in details of snapshots built before codes were keyed


def _usernames(conn: Connection, ids: set[Any]) -> dict[Any, str]:
    ids = {i for i in ids if i is not None}
    if not ids:
        return {}
    return dict(
        conn.execute(select(iam.users.c.id, iam.users.c.username).where(iam.users.c.id.in_(ids))).all()
    )


# ------------------------------------------------------------------------------------------------------- sources
def _coverage_end(con: duckdb.DuckDBPyConnection | None) -> dict[str, date | None]:
    if con is None:
        return {}
    rows = con.execute("SELECT source_id, max(coverage_end) FROM meta.datasets GROUP BY 1").fetchall()
    return {r[0]: r[1] for r in rows}


def freshness(conn: Connection, con: duckdb.DuckDBPyConnection | None) -> list[FreshnessOut]:
    received = dict(
        conn.execute(
            select(src.source_files.c.source_id, func.max(src.source_files.c.received_at)).group_by(
                src.source_files.c.source_id
            )
        ).all()
    )
    success = dict(
        conn.execute(
            select(src.ingestion_runs.c.source_id, func.max(src.ingestion_runs.c.finished_at))
            .where(src.ingestion_runs.c.status.in_(("succeeded", "partially_succeeded")))
            .group_by(src.ingestion_runs.c.source_id)
        ).all()
    )
    coverage = _coverage_end(con)
    today = tashkent_today()
    out = []
    for row in conn.execute(select(src.sources).order_by(src.sources.c.id)):
        end = coverage.get(row.id)
        age = (today - end).days if end else None
        cadence = row.expected_cadence
        note = None
        status: FreshnessStatus
        if cadence == "static" or cadence is None:
            status = "static"
        elif end is None:
            status = "never"
            note = "Joriy snapshotda bu manbadan kuzatuv yo‘q."
        else:
            status = "fresh" if age is not None and age <= CADENCE_DAYS.get(cadence, 45) else "stale"
            if status == "stale":
                note = f"Oxirgi kuzatuv {end:%d.%m.%Y}; kutilgan davriylik: {CADENCE_WORDS.get(cadence, cadence)}."
        out.append(
            FreshnessOut(
                source_id=row.id,
                expected_cadence=cadence,
                status=status,
                last_received_at=received.get(row.id),
                last_success_at=success.get(row.id),
                data_coverage_end=end,
                age_days=age,
                note=note,
            )
        )
    return out


def _run_brief(run: Any) -> RunBrief:
    return RunBrief(
        id=str(run.id),
        status=run.status,
        mode=run.mode,
        started_at=run.started_at,
        finished_at=run.finished_at,
        stats=dict(run.stats or {}),
    )


LIVE_SOURCES = (
    "cbu_rates",
    "uzex_monitoring",
    "uzex_contracts",
    "uzex_weekly_quotes",
    "siat_3780",
    "cbu_base_rate",
)


# Expected cadences in words for the stale note on screens (never the ISO 8601 code).
CADENCE_WORDS: dict[str, str] = {
    "P1D": "har kuni",
    "P7D": "haftalik",
    "P1M": "oylik",
    "P3M": "choraklik",
    "P1Y": "yillik",
}


def integration(
    source_id: str, state: str, note: str | None, network: bool, last_run: Any | None
) -> tuple[str, str | None]:
    """The state a screen shows: "connected" only for a source with a live fetcher while network fetching is enabled;
    otherwise the data comes from stored reference files and the state says so."""
    if state != "connected":
        return state, note
    if source_id not in LIVE_SOURCES or not network:
        return "manual_upload", (
            "Bu serverda jonli yangilash o‘chirilgan: ma’lumot saqlangan manba fayllaridan, qamrovi to‘plam "
            "sanalarida ko‘rsatilgan."
            if source_id in LIVE_SOURCES
            else "Jonli yangilash yo‘q: ma’lumot saqlangan ma’lumotnoma fayllaridan."
        )
    if last_run is not None and last_run.status == "failed":
        return "error", "Oxirgi yangilash muvaffaqiyatsiz tugadi; tafsilot yuklash tarixida."
    return state, note


def list_sources(conn: Connection, con: duckdb.DuckDBPyConnection | None) -> list[SourceOut]:
    latest = ingest.latest_run_by_source(conn)
    counts: dict[tuple[str, str], int] = {
        (r[0], r[1]): r[2]
        for r in conn.execute(
            select(src.source_files.c.source_id, src.source_files.c.status, func.count()).group_by(
                src.source_files.c.source_id, src.source_files.c.status
            )
        )
    }
    versions = {
        (r.source_id, r.file_kind): r.version
        for r in conn.execute(select(src.schema_mappings).where(src.schema_mappings.c.status == "active"))
    }
    fresh = {f.source_id: f for f in freshness(conn, con)}
    network = get_settings().allow_network_sources
    out = []
    for row in conn.execute(select(src.sources).order_by(src.sources.c.id)):
        spec = catalog.SOURCES_BY_ID.get(row.id)
        run = latest.get(row.id)
        state, note = integration(row.id, row.integration_state, row.integration_note, network, run)
        out.append(
            SourceOut(
                id=row.id,
                name=row.name,
                kind=row.kind,
                provenance=row.provenance,
                adapter=row.adapter,
                adapter_version=row.adapter_version,
                integration_state=state,
                integration_note=note,
                description=row.description,
                license=row.license,
                homepage_url=row.homepage_url,
                attribution=spec.attribution if spec else None,
                datasets=[
                    DatasetBrief(
                        dataset_id=d.id, label=d.label, observation_kind=d.observation_kind, freq=d.freq
                    )
                    for d in (spec.datasets if spec else ())
                ],
                file_kinds=[
                    FileKindOut(
                        kind=fk.kind,
                        format=fk.format,
                        expected_columns=list(fk.expected_columns),
                        column_patterns=list(fk.column_patterns),
                        mapping_version=versions.get((row.id, fk.kind)),
                    )
                    for fk in (spec.file_kinds if spec else ())
                ],
                files_ingested=counts.get((row.id, "ingested"), 0),
                files_rejected=counts.get((row.id, "rejected"), 0),
                last_run=_run_brief(run) if run is not None else None,
                freshness=fresh[row.id],
                network_enabled=network,
            )
        )
    return out


def get_source(conn: Connection, con: duckdb.DuckDBPyConnection | None, source_id: str) -> SourceOut:
    for s in list_sources(conn, con):
        if s.id == source_id:
            return s
    raise NotFound("Manba topilmadi.")


# --------------------------------------------------------------------------------------------------------- files
def uploader_names(conn: Connection, rows: Iterable[Any]) -> dict[Any, str]:
    """Usernames of the people who uploaded these source_files rows (fetched and registered files have none)."""
    return _usernames(conn, {r.received_by for r in rows})


def file_out(row: Any, users: Mapping[Any, str] | None = None) -> SourceFileOut:
    return SourceFileOut(
        id=str(row.id),
        source_id=row.source_id,
        original_name=row.original_name,
        sha256=row.sha256,
        bytes=row.bytes,
        origin=row.origin,
        origin_ref=row.origin_ref,
        file_kind=row.file_kind,
        data_class=row.data_class,
        received_at=row.received_at,
        status=row.status,
        row_count=row.row_count,
        columns=list(row.columns) if row.columns else None,
        received_by=(users or {}).get(row.received_by),
    )


def list_files(conn: Connection, source_id: str) -> list[SourceFileOut]:
    rows = conn.execute(
        select(src.source_files)
        .where(src.source_files.c.source_id == source_id)
        .order_by(src.source_files.c.received_at.desc(), src.source_files.c.id)
    )
    files = list(rows)
    users = uploader_names(conn, files)
    return [file_out(r, users) for r in files]


# ---------------------------------------------------------------------------------------------------------- runs
def _run_out(run: Any, error_count: int, users: dict[Any, str]) -> IngestionRunOut:
    return IngestionRunOut(
        id=str(run.id),
        source_id=run.source_id,
        status=run.status,
        mode=run.mode,
        file_ids=[str(f) for f in (run.file_ids or [])],
        stats=dict(run.stats or {}),
        drift=run.drift,
        error=run.error,
        error_count=error_count,
        job_id=str(run.job_id) if run.job_id else None,
        triggered_by=users.get(run.triggered_by),
        started_at=run.started_at,
        finished_at=run.finished_at,
    )


def list_runs(
    conn: Connection, *, source_id: str | None, status: str | None, limit: int, offset: int
) -> tuple[list[IngestionRunOut], int]:
    q = select(src.ingestion_runs)
    count_q = select(func.count()).select_from(src.ingestion_runs)
    if source_id:
        q = q.where(src.ingestion_runs.c.source_id == source_id)
        count_q = count_q.where(src.ingestion_runs.c.source_id == source_id)
    if status:
        q = q.where(src.ingestion_runs.c.status == status)
        count_q = count_q.where(src.ingestion_runs.c.status == status)
    total = conn.execute(count_q).scalar_one()
    runs = conn.execute(
        q.order_by(src.ingestion_runs.c.created_at.desc(), src.ingestion_runs.c.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    errors: dict[Any, int] = dict(
        conn.execute(
            select(src.ingestion_errors.c.run_id, func.count())
            .where(src.ingestion_errors.c.run_id.in_([r.id for r in runs]))
            .group_by(src.ingestion_errors.c.run_id)
        ).all()
    )
    users = _usernames(conn, {r.triggered_by for r in runs})
    return [_run_out(r, errors.get(r.id, 0), users) for r in runs], total


def run_detail(conn: Connection, run_id: UUID) -> IngestionRunDetail:
    run = conn.execute(select(src.ingestion_runs).where(src.ingestion_runs.c.id == run_id)).first()
    if run is None:
        raise NotFound("Yuklash topilmadi.")
    total = conn.execute(
        select(func.count()).select_from(src.ingestion_errors).where(src.ingestion_errors.c.run_id == run_id)
    ).scalar_one()
    errors = conn.execute(
        select(src.ingestion_errors)
        .where(src.ingestion_errors.c.run_id == run_id)
        .order_by(src.ingestion_errors.c.id)
        .limit(MAX_RUN_ERRORS)
    ).all()
    files = conn.execute(
        select(src.source_files)
        .where(src.source_files.c.id.in_(list(run.file_ids or [])))
        .order_by(src.source_files.c.original_name)
    ).all()
    mapping = None
    if run.schema_mapping_id:
        m = conn.execute(
            select(src.schema_mappings).where(src.schema_mappings.c.id == run.schema_mapping_id)
        ).first()
        if m is not None:
            mapping = SchemaMappingOut(
                file_kind=m.file_kind,
                version=m.version,
                status=m.status,
                expected_columns=list(m.expected_columns),
            )
    base = _run_out(run, total, _usernames(conn, {run.triggered_by}))
    uploaders = uploader_names(conn, files)
    return IngestionRunDetail(
        **base.model_dump(),
        files=[file_out(f, uploaders) for f in files],
        errors=[
            IngestionErrorOut(
                file_id=str(e.source_file_id) if e.source_file_id else None,
                record_ref=e.record_ref,
                code=e.code,
                message=e.message,
                excerpt=e.excerpt,
            )
            for e in errors
        ],
        errors_truncated=total > len(errors),
        mapping=mapping,
    )


# ------------------------------------------------------------------------------------------- snapshot: inventory
def _calendar(con: duckdb.DuckDBPyConnection, calendar_id: str | None) -> CalendarBrief | None:
    if not calendar_id:
        return None
    row = con.execute(
        "SELECT any_value(basis), count(*), count(*) FILTER (WHERE is_trading_day) FROM obs.trading_calendar "
        "WHERE calendar_id = ?",
        [calendar_id],
    ).fetchone()
    if row is None or row[0] is None:
        return None
    return CalendarBrief(calendar_id=calendar_id, basis=row[0], days=row[1], trading_days=row[2])


def inventory(con: duckdb.DuckDBPyConnection, snapshot_id: str) -> list[DatasetInventoryOut]:
    files: dict[str, list[DatasetFileOut]] = {}
    for f in con.execute(
        "SELECT dataset_id, file_id, name, sha256, bytes, rows, origin_ref FROM meta.source_files ORDER BY 1, 3"
    ).fetchall():
        files.setdefault(f[0], []).append(
            DatasetFileOut(file_id=f[1], name=f[2], sha256=f[3], bytes=f[4], rows=f[5], origin_ref=f[6])
        )
    out = []
    for d in con.execute(
        "SELECT dataset_id, source_id, label, provenance, observation_kind, coverage_start, coverage_end, rows, notes, "
        "calendar_id FROM meta.datasets ORDER BY dataset_id"
    ).fetchall():
        out.append(
            DatasetInventoryOut(
                dataset_id=d[0],
                source_id=d[1],
                label=d[2],
                data_class=d[3],
                observation_kind=d[4],
                coverage_start=d[5],
                coverage_end=d[6],
                rows=d[7],
                notes=list(json.loads(d[8])),
                calendar=_calendar(con, d[9]),
                files=files.get(d[0], []),
                snapshot_id=snapshot_id,
            )
        )
    return out


def _dataset_class(con: duckdb.DuckDBPyConnection, dataset_id: str) -> str:
    row = con.execute("SELECT provenance FROM meta.datasets WHERE dataset_id = ?", [dataset_id]).fetchone()
    if row is None:
        raise UnprocessableData(f"Ma’lumotlar to‘plami topilmadi: {dataset_id}", code="unknown_dataset")
    return str(row[0])


def quality(con: duckdb.DuckDBPyConnection, snapshot_id: str, dataset_id: str) -> DatasetQualityOut:
    data_class = _dataset_class(con, dataset_id)
    rules = [
        QualityRuleOut(
            rule_id=r[0],
            title=r[1],
            classification=r[2],
            severity=r[3],
            excludes=r[4],
            violations=r[5],
            note=r[6],
        )
        for r in con.execute(
            "SELECT rule_id, title, classification, severity, excludes, violations, note FROM meta.quality_rules "
            "WHERE dataset_id = ? ORDER BY classification, rule_id",
            [dataset_id],
        ).fetchall()
    ]
    table = "norm.deals" if dataset_id in DECIDABLE_DATASETS else "obs.price_observations"
    states = dict(
        con.execute(
            f"SELECT reliability_state, count(*) FROM {table} WHERE dataset_id = ? GROUP BY 1 ORDER BY 1",
            [dataset_id],
        ).fetchall()
    )
    decisions = dict(
        con.execute(
            "SELECT decision, count(DISTINCT record_id) FROM meta.quality_findings WHERE dataset_id = ? "
            "AND decision IS NOT NULL GROUP BY 1",
            [dataset_id],
        ).fetchall()
    )
    missing, unmapped = con.execute(
        "SELECT (SELECT count(*) FROM ref.observations o JOIN ref.series s USING (series_id) "
        "        WHERE s.dataset_id = ? AND o.is_missing), "
        "       (SELECT count(*) FROM ref.series WHERE dataset_id = ? AND product_hint IS NULL)",
        [dataset_id, dataset_id],
    ).fetchone() or (0, 0)
    profiles = [
        ColumnProfileOut(
            table_name=p[0], column_name=p[1], data_type=p[2], non_null=p[3], nulls=p[4], distinct_count=p[5],
            min_value=p[6], max_value=p[7], examples=json.loads(p[8]) if p[8] else None,
        )
        for p in con.execute(
            "SELECT table_name, column_name, data_type, non_null, nulls, distinct_count, min_value, max_value, examples "
            "FROM meta.column_profiles WHERE dataset_id = ? ORDER BY table_name, column_name",
            [dataset_id],
        ).fetchall()
    ]  # fmt: skip
    return DatasetQualityOut(
        dataset_id=dataset_id,
        data_class=Provenance(data_class),
        snapshot_id=snapshot_id,
        rules=rules,
        reliability_states={str(k): int(v) for k, v in states.items()},
        decisions={str(k): int(v) for k, v in decisions.items()},
        missing_published_values=int(missing),
        unmapped_series=int(unmapped),
        profiles=profiles,
    )


# -------------------------------------------------------------------------------------------------- quarantine
def quarantine(
    con: duckdb.DuckDBPyConnection,
    dataset_id: str,
    *,
    state: str | None,
    rule_id: str | None,
    limit: int,
    offset: int,
) -> tuple[list[QuarantineItemOut], int]:
    _dataset_class(con, dataset_id)
    where, params = ["f.dataset_id = ?"], [dataset_id]
    if state:
        where.append("f.resulting_state = ?")
        params.append(state)
    if rule_id:
        where.append("f.rule_id = ?")
        params.append(rule_id)
    clause = " AND ".join(where)
    total = con.execute(f"SELECT count(*) FROM meta.quality_findings f WHERE {clause}", params).fetchone()[0]  # type: ignore[index]
    rows = con.execute(
        f"""SELECT f.dataset_id, f.record_id, f.rule_id, r.classification, f.detail, f.resulting_state, f.decision,
                   f.decision_at
            FROM meta.quality_findings f
            LEFT JOIN meta.quality_rules r ON r.rule_id = f.rule_id AND r.dataset_id = f.dataset_id
            WHERE {clause}
            ORDER BY CASE f.resulting_state WHEN 'quarantined' THEN 0 ELSE 1 END, f.rule_id, f.record_id
            LIMIT ? OFFSET ?""",
        [*params, limit, offset],
    ).fetchall()
    items = [
        QuarantineItemOut(
            dataset_id=r[0], record_id=r[1], rule_id=r[2], classification=r[3],
            detail=_LONG_DIGITS.sub("•••", r[4]) if r[4] else r[4], resulting_state=r[5],
            decision=r[6], decision_at=r[7],
        )
        for r in rows
    ]  # fmt: skip
    return items, int(total)


def _decision_out(row: Any, users: dict[Any, str]) -> RecordDecisionOut:
    return RecordDecisionOut(
        id=str(row.id),
        dataset_id=row.dataset_id,
        record_id=row.record_id,
        rule_id=row.rule_id,
        decision=row.decision,
        rationale=row.rationale,
        actor=users.get(row.actor_id),
        supersedes_id=str(row.supersedes_id) if row.supersedes_id else None,
        at=row.at,
        applies_from="next_snapshot",
    )


def _demo_datasets(con: duckdb.DuckDBPyConnection) -> set[str]:
    exists = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'meta' AND table_name = 'dataset_demo'"
    ).fetchone()
    if not exists or not exists[0]:
        return set()
    return {r[0] for r in con.execute("SELECT dataset_id FROM meta.dataset_demo").fetchall()}


def record_decision(
    conn: Connection, con: duckdb.DuckDBPyConnection, body: RecordDecisionIn, actor_id: UUID
) -> RecordDecisionOut:
    """An analyst decision on one record. It never edits data: the next snapshot build applies the latest decision.

    The organizer registry's deals, and every item of the observation datasets' review queue (decision 69): a record
    with a finding in the current snapshot (data's build checks, the §20 audit, other modules' guards)."""
    if body.dataset_id in DECIDABLE_DATASETS:
        exists = con.execute(
            "SELECT count(*) FROM norm.deals WHERE dataset_id = ? AND deal_id = ?",
            [body.dataset_id, body.record_id],
        ).fetchone()[0]  # type: ignore[index]
        if not exists:
            raise NotFound("Yozuv joriy snapshotda topilmadi.")
    else:
        known = con.execute(
            "SELECT count(*) FROM meta.datasets WHERE dataset_id = ?", [body.dataset_id]
        ).fetchone()[0]  # type: ignore[index]
        if not known or body.dataset_id in _demo_datasets(con):
            raise UnprocessableData(
                "Bu to‘plamda yozuv darajasidagi qarorlar yo‘q.", code="decisions_not_supported"
            )
        queued = con.execute(
            "SELECT count(*) FROM meta.quality_findings WHERE dataset_id = ? AND record_id = ?",
            [body.dataset_id, body.record_id],
        ).fetchone()[0]  # type: ignore[index]
        if not queued:
            raise NotFound(
                "Yozuv joriy snapshotning sifat navbatida yo‘q: unga topilma bo‘lmagan yozuv haqida qaror qabul "
                "qilinmaydi.",
                code="record_not_in_queue",
            )
    if body.rule_id is not None:
        known = con.execute(
            "SELECT count(*) FROM meta.quality_rules WHERE dataset_id = ? AND rule_id = ?",
            [body.dataset_id, body.rule_id],
        ).fetchone()[0]  # type: ignore[index]
        if not known:
            raise UnprocessableData(f"Noma’lum qoida: {body.rule_id}", code="unknown_rule")
    previous = conn.execute(
        select(src.record_decisions.c.id)
        .where(
            src.record_decisions.c.dataset_id == body.dataset_id,
            src.record_decisions.c.record_id == body.record_id,
        )
        .order_by(src.record_decisions.c.at.desc(), src.record_decisions.c.id.desc())
        .limit(1)
    ).scalar()
    decision_id = uuid7()
    conn.execute(
        src.record_decisions.insert().values(
            id=decision_id,
            dataset_id=body.dataset_id,
            record_id=body.record_id,
            rule_id=body.rule_id,
            decision=body.decision,
            rationale=body.rationale,
            actor_id=actor_id,
            supersedes_id=previous,
            at=utcnow(),
        )
    )
    row = conn.execute(select(src.record_decisions).where(src.record_decisions.c.id == decision_id)).one()
    return _decision_out(row, _usernames(conn, {actor_id}))


def decisions(
    conn: Connection, dataset_id: str, record_id: str | None, limit: int
) -> list[RecordDecisionOut]:
    q = select(src.record_decisions).where(src.record_decisions.c.dataset_id == dataset_id)
    if record_id:
        q = q.where(src.record_decisions.c.record_id == record_id)
    rows = conn.execute(
        q.order_by(src.record_decisions.c.at.desc(), src.record_decisions.c.id.desc()).limit(limit)
    )
    rows_list = rows.all()
    users = _usernames(conn, {r.actor_id for r in rows_list})
    return [_decision_out(r, users) for r in rows_list]


# ------------------------------------------------------------------------------------------------------- lineage
def _registry_row(names: list[str], values: tuple[Any, ...]) -> dict[str, str]:
    """A verbatim registry deal row: catalog columns only, INNs replaced by the same codes the snapshot shows."""
    key = get_settings().require_pseudonym_key()
    row = dict(zip(names, values, strict=True))
    out: dict[str, str] = {}
    for name in LINEAGE_COLUMNS:
        if name not in row:
            continue
        value = "" if row[name] is None else str(row[name])
        if name in LINEAGE_CODED and value:
            value = party_code(LINEAGE_CODED[name], value, key)
        out[name] = value
    return out


def lineage(
    conn: Connection, con: duckdb.DuckDBPyConnection, snapshot_id: str, dataset_id: str, observation_id: str
) -> LineageOut:
    # An id from an earlier snapshot (pinned case evidence, an old analyst result) may not resolve here: ids of
    # region-bearing upload rows changed with the region in the key, and datasets can leave a snapshot. Screens show
    # code observation_not_in_snapshot as "eski identifikator" instead of failing.
    missing = NotFound(
        "Eski identifikator: bu kuzatuv joriy snapshotda yo‘q.",
        code="observation_not_in_snapshot",
        extra={"snapshot_id": snapshot_id, "dataset_id": dataset_id, "observation_id": observation_id},
    )
    known = con.execute("SELECT provenance FROM meta.datasets WHERE dataset_id = ?", [dataset_id]).fetchone()
    if known is None:
        raise missing
    data_class = str(known[0])
    row = con.execute(
        """SELECT o.observation_id, o.obs_date, coalesce(e.display_label, o.entity_id), o.product_key, o.price_type,
                  CAST(o.price AS VARCHAR), o.price_unit_label, o.reliability_state, o._file_id, o._line,
                  'obs.price_observations'
           FROM obs.price_observations o
           LEFT JOIN obs.entities e ON e.dataset_id = o.dataset_id AND e.entity_id = o.entity_id
           WHERE o.dataset_id = ? AND o.observation_id = ?
           UNION ALL
           SELECT s.observation_id, s.obs_date, coalesce(e.display_label, s.entity_id), s.product_key, NULL,
                  CAST(s.offered_qty AS VARCHAR), s.unit, NULL, s._file_id, s._line, 'obs.supply_observations'
           FROM obs.supply_observations s
           LEFT JOIN obs.entities e ON e.dataset_id = s.dataset_id AND e.entity_id = s.entity_id
           WHERE s.dataset_id = ? AND s.observation_id = ?""",
        [dataset_id, observation_id, dataset_id, observation_id],
    ).fetchone()
    if row is None:
        raise missing
    f = con.execute(
        "SELECT file_id, name, sha256, bytes, rows, origin_ref FROM meta.source_files WHERE file_id = ?",
        [row[8]],
    ).fetchone()
    file = (
        DatasetFileOut(file_id=f[0], name=f[1], sha256=f[2], bytes=f[3], rows=f[4], origin_ref=f[5])
        if f
        else None
    )
    runs: list[RunBrief] = []
    try:
        file_uuid = UUID(row[8])
    except ValueError:
        file_uuid = None
    if file_uuid is not None:
        runs = [
            _run_brief(r)
            for r in conn.execute(
                select(src.ingestion_runs)
                .where(any_(src.ingestion_runs.c.file_ids) == file_uuid)
                .order_by(src.ingestion_runs.c.created_at)
            )
        ]
    raw = None
    if dataset_id == "uzex_registry_sample":
        cursor = con.execute(
            "SELECT * FROM raw.registry_deals WHERE _file_id = ? AND _line = ?", [row[8], row[9]]
        )
        values = cursor.fetchone()
        if values is not None:
            names = [d[0] for d in cursor.description or []]
            raw = _registry_row(names, values)
    elif (
        file is not None
        and data_class in ("observed_public", "aggregated_observations")
        and file.name.endswith(".csv")
    ):
        raw = _csv_line(conn, file_uuid, row[9])
    elif file is not None and file.name.startswith("monitoring_") and file.name.endswith(".html"):
        raw = _monitoring_row(conn, file_uuid, file.name, (row[1], row[4], row[5]))
    return LineageOut(
        dataset_id=dataset_id,
        data_class=Provenance(data_class),
        observation_id=row[0],
        table=row[10],
        obs_date=row[1],
        entity_label=row[2],
        product_key=row[3],
        price_type=row[4],
        value=row[5],
        unit_label=row[6],
        reliability_state=row[7],
        file=file,
        line=row[9],
        ingestion_runs=runs,
        raw=raw,
        snapshot_id=snapshot_id,
    )


MONITORING_PAGE_MAX_BYTES = (
    2_000_000  # a monitoring page is ~100 KB; anything larger is not parsed on a request
)
_MONITORING_FILE = re.compile(r"^monitoring_(\d+)_")


_PAGE_ROWS: OrderedDict[str, dict[tuple[str, str], tuple[str, str, str]]] = OrderedDict()
_PAGE_ROWS_MAX = 512


def _monitoring_page_rows(
    sha256: str, data: bytes, contract_id: str
) -> dict[tuple[str, str], tuple[str, str, str]]:
    """(obs_date ISO, price_type) -> (page value text, page value, page URL) of one stored monitoring page, parsed once
    per file (sha256) and process (a small LRU). Parsed without the contracts listing: the page's own lot prices."""
    cached = _PAGE_ROWS.get(sha256)
    if cached is not None:
        _PAGE_ROWS.move_to_end(sha256)
        return cached
    parsed = uzex.parse_monitoring_html(data, contract_id, uzex.monitoring_page(contract_id), None)
    rows = {
        (r.obs_date.isoformat(), r.price_type): (str(r.raw_value or ""), format(r.price.normalize(), "f"),
                                                 r.source_url or "")
        for r in parsed.prices
    }  # fmt: skip
    _PAGE_ROWS[sha256] = rows
    while len(_PAGE_ROWS) > _PAGE_ROWS_MAX:
        _PAGE_ROWS.popitem(last=False)
    return rows


def _monitoring_row(
    conn: Connection, file_id: UUID | None, name: str, observation: tuple[Any, ...]
) -> dict[str, str] | None:
    """The uzex.uz monitoring page's row behind this observation, read from the stored page only (never fetched, never
    the 176-page contracts listing: that took 36–86 s per request). The page's own date, price type and value are
    returned. 'narx' (which the screen compares with the stored value) is given only when the page value is the stored
    value: a lot of one unit, as contract 424896. Where the build converted a lot price per unit, the conversion
    cannot be re-checked from the page alone, so the row is shown without 'narx' and stays «tekshirilmagan». No row
    for that date and type: None, never a guess."""
    obs_date, price_type, value = observation
    m = _MONITORING_FILE.match(name)
    if file_id is None or m is None:
        return None
    try:
        row = ingest.get_file(conn, file_id)
        if row.bytes and row.bytes > MONITORING_PAGE_MAX_BYTES:
            return None
        data = ingest.read_bytes(row, LocalObjectStore(get_settings().objects_dir))
    except (NotFound, UnprocessableData, OSError):
        return None
    found = _monitoring_page_rows(row.sha256, data, m.group(1)).get((obs_date.isoformat(), str(price_type)))
    if found is None:
        return None
    text, page_value, url = found
    raw = {"sana": obs_date.isoformat(), "narx_turi": str(price_type), "sahifadagi_qiymat": text,
           "manba": row.origin_ref or url}  # fmt: skip
    if value is not None and Decimal(page_value) == Decimal(str(value)):
        raw["narx"] = page_value
    return raw


def _csv_line(conn: Connection, file_id: UUID | None, line: int) -> dict[str, str] | None:
    """The source CSV row at `line` (the file's line number, header = 1), from the stored file verified by sha256."""
    if file_id is None:
        return None
    try:
        data = ingest.read_bytes(ingest.get_file(conn, file_id), LocalObjectStore(get_settings().objects_dir))
    except (NotFound, UnprocessableData, OSError):
        return None
    text = data.decode("utf-8-sig")
    first = text.split("\n", 1)[0]
    delimiter = ";" if first.count(";") > first.count(",") else ","  # narx.stat.uz files use ';'
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    header = next(reader, None)
    if header is None or line < 2:
        return None
    for values in reader:  # the adapters number records by reader.line_num, so the same count finds them here
        if reader.line_num == line:
            return dict(zip(header, values, strict=False))
        if reader.line_num > line:
            break
    return None


# ----------------------------------------------------------------------------------------------------- snapshots
def _snapshot_out(row: Any, users: dict[Any, str]) -> SnapshotOut:
    stats = dict(row.stats or {})
    return SnapshotOut(
        id=row.id,
        status=row.status,
        is_current=bool(row.is_current),
        contract_version=(row.params or {}).get("contract_version"),
        code_version=row.code_version,
        created_at=row.created_at,
        finished_at=row.finished_at,
        bytes=row.bytes,
        seconds=stats.get("seconds_total"),
        tables={k: int(v) for k, v in (stats.get("tables") or {}).items()},
        datasets=list(stats.get("datasets") or []),
        error=row.error,
        created_by=users.get(row.created_by),
        job_id=str(row.job_id) if row.job_id else None,
    )


def list_snapshots(conn: Connection, limit: int) -> list[SnapshotOut]:
    rows = conn.execute(
        select(ana.snapshots)
        .order_by(ana.snapshots.c.created_at.desc(), ana.snapshots.c.id.desc())
        .limit(limit)
    ).all()
    users = _usernames(conn, {r.created_by for r in rows})
    return [_snapshot_out(r, users) for r in rows]


def get_snapshot(conn: Connection, snapshot_id: str) -> SnapshotOut:
    row = conn.execute(select(ana.snapshots).where(ana.snapshots.c.id == snapshot_id)).first()
    if row is None:
        raise NotFound("Snapshot topilmadi.")
    return _snapshot_out(row, _usernames(conn, {row.created_by}))


def active_build_job(conn: Connection) -> Any:
    return conn.execute(
        select(ops.jobs.c.id, ops.jobs.c.status, ops.jobs.c.kind)
        .where(and_(ops.jobs.c.kind == "snapshot.build", ops.jobs.c.status.in_(("queued", "running"))))
        .order_by(ops.jobs.c.created_at)
        .limit(1)
    ).first()


def active_refresh_job(conn: Connection, source_id: str) -> Any:
    return conn.execute(
        select(ops.jobs.c.id, ops.jobs.c.status, ops.jobs.c.kind)
        .where(
            and_(
                ops.jobs.c.kind == "source.refresh",
                ops.jobs.c.status.in_(("queued", "running")),
                ops.jobs.c.payload["source_id"].astext == source_id,
            )
        )
        .order_by(ops.jobs.c.created_at)
        .limit(1)
    ).first()


def promote(snapshot_id: str) -> SnapshotOut:
    """Make a ready snapshot current in its own transaction, then drop the cached current snapshot, so no request
    can cache the previous one after the switch."""
    from xray.core.db import get_engine
    from xray.warehouse.access import invalidate_cache

    with get_engine().begin() as conn:
        row = conn.execute(select(ana.snapshots).where(ana.snapshots.c.id == snapshot_id)).first()
        if row is None:
            raise NotFound("Snapshot topilmadi.")
        if row.status != "ready":
            raise UnprocessableData("Faqat tayyor snapshot joriy qilinadi.", code="snapshot_not_ready")
        if not row.path or not Path(row.path).exists():
            raise UnprocessableData("Snapshot fayli topilmadi.", code="snapshot_file_missing")
        conn.execute(ana.snapshots.update().where(ana.snapshots.c.is_current).values(is_current=False))
        conn.execute(ana.snapshots.update().where(ana.snapshots.c.id == snapshot_id).values(is_current=True))
    invalidate_cache()
    with get_engine().connect() as conn:
        return get_snapshot(conn, snapshot_id)


# ------------------------------------------------------------------------------------------- snapshot freshness
def _has_table(con: duckdb.DuckDBPyConnection, schema: str, table: str) -> bool:
    row = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_schema = ? AND table_name = ?",
        [schema, table],
    ).fetchone()
    return bool(row and row[0])


def data_freshness(con: duckdb.DuckDBPyConnection, snapshot_id: str) -> DataFreshnessOut:
    """Freshness of every dataset of the current snapshot and per data class, from the snapshot alone: the newest
    observation and its frequency (the obs tables), when it became public (warehouse/asof.py over
    meta.dataset_publication), the newest stored file (meta.source_file_receipts) and whether the next period is
    overdue. Snapshots before contract 2.4.0 have no publication or receipt rows: those fields are None."""
    today = tashkent_today()
    built = con.execute("SELECT built_at, contract_version FROM meta.snapshot LIMIT 1").fetchone()
    newest = {
        r[0]: (r[1], r[2])
        for r in con.execute(
            """WITH o AS (
                   SELECT dataset_id, freq, obs_date FROM obs.price_observations
                   UNION ALL SELECT dataset_id, freq, obs_date FROM obs.factor_observations
                   UNION ALL SELECT dataset_id, freq, obs_date FROM obs.supply_observations)
               SELECT dataset_id, arg_max(freq, obs_date), max(obs_date) FROM o GROUP BY 1"""
        ).fetchall()
    }
    publication: dict[str, tuple[Any, ...]] = {}
    if _has_table(con, "meta", "dataset_publication"):
        publication = {
            r[0]: r[1:]
            for r in con.execute(
                "SELECT dataset_id, publication_lag_days, lag_kind, basis FROM meta.dataset_publication"
            ).fetchall()
        }
    receipts: dict[str, Any] = {}
    if _has_table(con, "meta", "source_file_receipts"):
        receipts = dict(
            con.execute(
                """SELECT f.dataset_id, max(r.received_at) FROM meta.source_files f
                   JOIN meta.source_file_receipts r ON r.file_id = f.file_id GROUP BY 1"""
            ).fetchall()
        )
    datasets = []
    for d in con.execute(
        "SELECT dataset_id, source_id, label, provenance, rows, coverage_end FROM meta.datasets ORDER BY dataset_id"
    ).fetchall():
        freq, last = newest.get(d[0], (None, None))
        last = last or d[5]
        lag, kind, basis = publication.get(d[0], (None, None, None))
        available = retrospective = next_available = overdue = None
        if last is not None and freq is not None:
            now = asof.available_from(last, freq, lag, kind)
            available, retrospective = now.available_from, now.retrospective_basis
            if freq != "day":  # the working or trading days ahead are not known: a daily gap is not judged
                next_available = asof.available_from(
                    asof.period_end(last, freq), freq, lag, kind
                ).available_from
                overdue = today > next_available
        datasets.append(
            DatasetFreshnessOut(
                dataset_id=d[0],
                source_id=d[1],
                label=d[2],
                data_class=Provenance(d[3]),
                demo=is_demo_dataset(d[0], d[3]),
                rows=d[4],
                freq=freq,
                newest_obs_date=last,
                available_from=available,
                retrospective_basis=retrospective,
                publication_lag_days=lag,
                lag_kind=kind,
                publication_basis=basis,
                newest_receipt_at=receipts.get(d[0]),
                age_days=(today - last).days if last else None,
                next_period_available_from=next_available,
                overdue=overdue,
            )
        )
    classes = []
    for data_class in Provenance:  # one entry per class present; classes are never pooled
        members = [d for d in datasets if d.data_class == data_class]
        if not members:
            continue
        dates = [d.newest_obs_date for d in members if d.newest_obs_date]
        received = [d.newest_receipt_at for d in members if d.newest_receipt_at]
        classes.append(
            ClassFreshnessOut(
                data_class=data_class,
                datasets=len(members),
                rows=sum(d.rows for d in members),
                newest_obs_date=max(dates) if dates else None,
                newest_receipt_at=max(received) if received else None,
                overdue=sum(1 for d in members if d.overdue),
            )
        )
    return DataFreshnessOut(
        snapshot_id=snapshot_id,
        contract_version=built[1] if built else None,
        built_at=built[0] if built else None,
        as_of=today,
        classes=classes,
        datasets=datasets,
    )


# -------------------------------------------------------------------------------------------- exchange coverage
def exchange_coverage(con: duckdb.DuckDBPyConnection, snapshot_id: str) -> ExchangeCoverageOut:
    """obs.exchange_coverage of the current snapshot (contract 2.4.0, warehouse/build/exchange.py) with catalogue
    names; products without a row were not checked, which is not the same as absent."""
    if not _has_table(con, "obs", "exchange_coverage"):
        return ExchangeCoverageOut(
            snapshot_id=snapshot_id,
            data_class=Provenance.observed_public,
            supported=False,
            items=[],
            not_checked=sorted(products.BY_ID),
        )
    items = [
        ExchangeCoverageItemOut(
            product_id=r[0],
            product_label=products.BY_ID[r[0]].uz if r[0] in products.BY_ID else r[0],
            status=r[1],
            checked_on=r[2],
            contracts_listed=r[3],
            unmapped_listed=r[4],
            observed_from=r[5],
            observed_to=r[6],
            datasets=list(json.loads(r[7])),
            note_uz=r[8],
        )
        for r in con.execute(
            """SELECT product_id, status, checked_on, contracts_listed, unmapped_listed, observed_from, observed_to,
                      datasets, note_uz FROM obs.exchange_coverage ORDER BY product_id"""
        ).fetchall()
    ]
    checked = {i.product_id for i in items}
    return ExchangeCoverageOut(
        snapshot_id=snapshot_id,
        data_class=Provenance.observed_public,
        supported=True,
        items=items,
        not_checked=sorted(p for p in products.BY_ID if p not in checked),
    )
