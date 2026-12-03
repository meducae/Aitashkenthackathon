"""Builder hook: the international benchmark's layer of the analytical snapshot (schema `intl`, contracts/intl.py).

Session data's snapshot build calls, in this order:
  inputs.intl = gather(conn)                                  PostgreSQL: matches with their newest decision, VAT, PPP
  stats["intl"] = write(con, inputs.intl, inputs.files, read)  after the CBU factors are written

write() is a pure function of its inputs (no clock): stored files are re-parsed by the same adapter ingestion used,
matches are resolved against this snapshot's own obs.* series, and the result is the same for the same inputs. The
demo dataset is not written here: it comes from the registered demo generator (xray.modules.intl.demo).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import duckdb
from sqlalchemy import Connection, func, select

from xray.contracts.intl import INTL_SNAPSHOT_DDL, INTL_SNAPSHOT_SCHEMA
from xray.db.schema import intl as t
from xray.modules.intl import sources as intl_sources
from xray.modules.intl.adapters import kz_stat
from xray.modules.sources.ingest import FileRow
from xray.warehouse.build.observed import insert_rows

PPP_DATASET = "wb_ppp"
# Publication lag of stat.gov.kz T-15-03-M (meta.dataset_publication): the 2026 releases came out 9 to 12 days after the
# month ended (October 2026 on 09.11.2026, April 2026 on 12.05.2026), at most 41 days after the month's first day.
KZ_PUBLICATION = (
    41,
    "observed",
    "stat.gov.kz 2026-yil nashrlari: oy tugaganidan 9–12 kun keyin (masalan, 2026-yil oktyabri 09.11.2026 da); "
    "oyning birinchi kunidan ko‘pi bilan 41 kun.",
)


@dataclass
class IntlInputs:
    matches: list[dict[str, Any]] = field(default_factory=list)
    vat: list[dict[str, Any]] = field(default_factory=list)
    ppp: list[dict[str, Any]] = field(default_factory=list)
    decision_watermark: str | None = None

    def describe(self) -> dict[str, Any]:
        return {
            "matches": len(self.matches),
            "matches_sha256": _sha(
                [
                    [m["match_id"], m["definition_sha256"], m["status"], str(m["decided_at"])]
                    for m in self.matches
                ]
            ),
            "decision_watermark": self.decision_watermark,
            "vat_sha256": _sha([[v["country"], v["scope"], v["content_sha256"]] for v in self.vat]),
            "ppp_documents": sorted({p["document_sha256"] for p in self.ppp}),
        }


def _sha(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def gather(conn: Connection) -> IntlInputs:
    """Every current match definition with its newest decision, the newest VAT record per country and scope, and the
    PPP factors of the newest document. A table that does not exist yet (database before migration 0012) gives none."""
    has_schema = conn.execute(select(func.to_regclass("intl.product_matches"))).scalar()
    if has_schema is None:
        return IntlInputs()
    m, dcs = t.product_matches, t.match_decisions
    newest = select(
        dcs.c.match_id,
        dcs.c.decision,
        dcs.c.reason_uz,
        dcs.c.origin,
        dcs.c.at,
        func.row_number()
        .over(partition_by=dcs.c.match_id, order_by=(dcs.c.at.desc(), dcs.c.id.desc()))
        .label("rn"),
    ).subquery()
    rows = conn.execute(
        select(
            m, newest.c.decision, newest.c.reason_uz, newest.c.origin.label("decision_origin"), newest.c.at
        )
        .join(newest, (newest.c.match_id == m.c.id) & (newest.c.rn == 1))
        .order_by(m.c.created_at.desc(), m.c.id)
    ).mappings()
    matches: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str, str]] = set()
    for r in rows:  # newest definition first: a changed definition replaces the older one for the same pair
        key = (r["source_id"], r["item_key"], r["domestic_dataset_id"], r["domestic_spec_label"])
        if key in seen:
            continue
        seen.add(key)
        matches.append(
            {
                "match_id": str(r["id"]),
                "source_id": r["source_id"],
                "country": r["country"],
                "foreign_item": r["foreign_item"],
                "item_key": r["item_key"],
                "foreign_unit": r["foreign_unit"],
                "product_id": r["product_id"],
                "domestic_dataset_id": r["domestic_dataset_id"],
                "domestic_spec_label": r["domestic_spec_label"],
                "domestic_price_type": r["domestic_price_type"],
                "comparison_unit": r["comparison_unit"],
                "status": r["decision"],
                "origin": r["decision_origin"],
                "basis_uz": r["basis_uz"],
                "spec_notes": list(r["spec_notes"]),
                "decision_reason_uz": r["reason_uz"],
                "decided_at": r["at"],
                "definition_sha256": r["definition_sha256"],
            }
        )
    matches.sort(key=lambda x: x["match_id"])
    watermark = conn.execute(select(func.max(dcs.c.at))).scalar()
    vat_rows = conn.execute(
        select(t.vat_rates).order_by(t.vat_rates.c.created_at.desc(), t.vat_rates.c.id)
    ).mappings()
    vat: dict[tuple[str, str], dict[str, Any]] = {}
    for v in vat_rows:
        vat.setdefault((v["country"], v["scope"]), dict(v))
    ppp_rows = [
        dict(p) for p in conn.execute(select(t.ppp_factors).order_by(t.ppp_factors.c.created_at)).mappings()
    ]
    newest_doc = ppp_rows[-1]["document_sha256"] if ppp_rows else None
    ppp = sorted(
        (p for p in ppp_rows if p["document_sha256"] == newest_doc), key=lambda p: (p["country"], p["year"])
    )
    return IntlInputs(
        matches=matches,
        vat=[vat[k] for k in sorted(vat)],
        ppp=ppp,
        decision_watermark=str(watermark) if watermark else None,
    )


def ensure_tables(con: duckdb.DuckDBPyConnection) -> None:
    """Create the `intl` tables unless the contract already did (warehouse/contract.py registers them at merge)."""
    exists = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_schema = ? AND table_name = 'datasets'",
        [INTL_SNAPSHOT_SCHEMA],
    ).fetchone()
    if exists and exists[0]:
        return
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {INTL_SNAPSHOT_SCHEMA}")
    for statement in INTL_SNAPSHOT_DDL:
        con.execute(statement)


def _dataset_row(src: intl_sources.BenchmarkSource) -> list[Any]:
    geos = [intl_sources.DOMESTIC_CITY, *src.geographies]
    return [
        src.dataset_id, src.source_id, src.label, src.data_class, False, src.price_type, src.market_type,
        src.vat_inclusion, src.vat_basis, src.attribution, src.source_url, src.terms_url, src.licence,
        json.dumps([g.__dict__ for g in geos], ensure_ascii=False), json.dumps(list(src.notes), ensure_ascii=False),
    ]  # fmt: skip


def _write_source(
    con: duckdb.DuckDBPyConnection,
    src: intl_sources.BenchmarkSource,
    files: list[FileRow],
    read: Callable[[FileRow], bytes],
) -> dict[str, Any]:
    chosen: dict[tuple[date, str, str], tuple[kz_stat.ForeignRow, FileRow]] = {}
    errors = 0
    periods: dict[str, str] = {}
    for row in sorted(
        files, key=lambda r: (r.received_at, str(r.id))
    ):  # a later file of the same month replaces
        table = kz_stat.parse_workbook(read(row))
        errors += len(table.errors)
        if table.period is not None:
            periods[str(row.id)] = table.period.isoformat()
        for r in table.rows:
            chosen[(r.period, r.geography_id, r.item_key)] = (r, row)
    values = [
        [src.dataset_id, src.data_class, False, r.observation_id, src.country, r.geography_id, r.geography_label,
         r.geography_level, r.period, "month", r.item, r.item_key, None, r.unit.label, r.unit.kind,
         r.unit.quantity, r.unit.comparison_unit, r.price, "KZT", src.price_type, src.market_type, src.vat_inclusion,
         f.origin_ref if (f.origin_ref or "").startswith("http") else src.source_url, str(f.id), r.line]
        for (_, _, _), (r, f) in sorted(chosen.items())
    ]  # fmt: skip
    insert_rows(con, "intl.price_observations", values)
    con.execute("INSERT INTO intl.datasets VALUES (" + ", ".join("?" * 15) + ")", _dataset_row(src))
    span = con.execute(
        "SELECT min(period), max(period) FROM intl.price_observations WHERE dataset_id = ?", [src.dataset_id]
    ).fetchone()
    assert span is not None
    notes = [*src.notes, src.attribution, f"Shartlar: {src.terms_url}"]
    con.execute(
        "INSERT INTO meta.datasets (dataset_id, source_id, label, provenance, observation_kind, coverage_start, "
        "coverage_end, rows, notes, calendar_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)",
        [src.dataset_id, src.source_id, src.label, src.data_class, "intl_price_observations", span[0], span[1],
         len(values), json.dumps(notes, ensure_ascii=False)],
    )  # fmt: skip
    con.execute(
        "INSERT OR REPLACE INTO meta.dataset_publication VALUES (?, ?, ?, ?)",
        [src.dataset_id, *KZ_PUBLICATION],
    )
    for f in files:
        con.execute(
            "INSERT OR IGNORE INTO meta.source_files VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [str(f.id), src.dataset_id, f.original_name, f.sha256, f.bytes, f.row_count or 0,
             json.dumps(f.columns or [], ensure_ascii=False), "xlsx", f.origin_ref],
        )  # fmt: skip
        con.execute(
            "INSERT OR IGNORE INTO meta.source_file_receipts VALUES (?, ?, ?)",
            [str(f.id), f.received_at, f.origin],
        )
    return {
        "rows": len(values),
        "files": len(files),
        "record_errors": errors,
        "periods": sorted(set(periods.values())),
    }


def _resolve_key(con: duckdb.DuckDBPyConnection, m: dict[str, Any]) -> str | None:
    keys = con.execute(
        "SELECT DISTINCT product_key FROM obs.price_observations WHERE dataset_id = ? AND product_id = ? "
        "AND spec_label = ? AND price_type = ?",
        [m["domestic_dataset_id"], m["product_id"], m["domestic_spec_label"], m["domestic_price_type"]],
    ).fetchall()
    return keys[0][0] if len(keys) == 1 else None


def write(
    con: duckdb.DuckDBPyConnection,
    inputs: IntlInputs,
    files: dict[str, list[FileRow]],
    read: Callable[[FileRow], bytes],
) -> dict[str, Any]:
    ensure_tables(con)
    stats: dict[str, Any] = {}
    for src in intl_sources.SOURCES:
        rows = files.get(src.source_id, [])
        if rows:
            stats[src.dataset_id] = _write_source(con, src, rows, read)
    resolved = unresolved = 0
    match_rows = []
    for m in inputs.matches:
        key = _resolve_key(con, m)
        resolved, unresolved = (resolved + 1, unresolved) if key else (resolved, unresolved + 1)
        decided_at = m["decided_at"]
        match_rows.append(
            [m["match_id"], m["source_id"], m["country"], m["foreign_item"], m["item_key"], m["foreign_unit"],
             m["product_id"], m["domestic_dataset_id"], m["domestic_spec_label"], m["domestic_price_type"], key,
             m["comparison_unit"], m["status"], m["origin"], m["basis_uz"],
             json.dumps(m["spec_notes"], ensure_ascii=False), m["decision_reason_uz"],
             decided_at if isinstance(decided_at, datetime) else datetime.fromisoformat(str(decided_at)),
             m["definition_sha256"]]
        )  # fmt: skip
    if match_rows:
        con.executemany("INSERT INTO intl.product_matches VALUES (" + ", ".join("?" * 19) + ")", match_rows)
    stats["matches"] = {"total": len(match_rows), "resolved": resolved, "unresolved": unresolved}
    for v in inputs.vat:
        con.execute(
            "INSERT INTO intl.vat_rates VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [v["country"], v["scope"], Decimal(str(v["rate"])) if v["rate"] is not None else None,
             json.dumps(v["product_ids"]), v["effective_from"], v["status"], v["legal_reference"], v["source_url"],
             v["quote"], v["document_sha256"], v["retrieved_on"], v["note_uz"]],
        )  # fmt: skip
    for p in inputs.ppp:
        con.execute(
            "INSERT INTO intl.ppp_factors VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [PPP_DATASET, False, p["country"], p["year"], p["value"], p["indicator_id"], p["indicator_label"],
             p["source_url"], p["document_sha256"], p["retrieved_on"], p["note_uz"]],
        )  # fmt: skip
    stats["vat"] = len(inputs.vat)
    stats["ppp"] = len(inputs.ppp)
    return stats
