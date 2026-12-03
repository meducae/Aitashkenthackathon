"""Writes to schema retail (append-only): an uploaded export becomes one run, its source products (new identifiers
only, with their identity proposals) and its observations; identity decisions are new rows, never updates.

A file that cannot be used is still stored as a failed run: from it the snapshot derives COLLECTION_FAILED for the
retailer's expected products, never UNAVAILABLE. A delivered file is stored once (sha256); a failed delivery may be
uploaded again."""

from __future__ import annotations

import hashlib
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, insert, select

from xray.contracts.retail import RETAIL_DATASET, RETAIL_SOURCE, RetailRunOut, RowErrorOut
from xray.core.errors import Conflict, NotFound, UnprocessableData
from xray.core.ids import uuid7
from xray.core.timeutil import utcnow
from xray.db.schema import retail as t
from xray.modules.iam.judge_mode import DRY_RUN_NOTE
from xray.modules.retail import exports, gtin, identity, packs
from xray.modules.retail.identity import ProductFacts
from xray.modules.retail.snapshot import facts_from_row
from xray.modules.sources.products import BY_ID

GTIN_NOTES = {
    "invalid_check_digit": "GTIN tekshiruv raqami noto‘g‘ri: aniq mahsulot sifatida ishlatilmaydi",
    "restricted_circulation": "Ichki (cheklangan muomaladagi) GTIN: aniq mahsulot sifatida ishlatilmaydi",
    "malformed": "GTIN o‘qilmadi",
}


def identifiers_sha256(row: exports.Row) -> str:
    parts = (
        row.gtin or "",
        row.brand or "",
        row.product_name,
        row.package_quantity or "",
        row.package_unit or "",
    )
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def _previous_fingerprint(conn: Connection, source_id: str, retailer_id: str) -> str | None:
    return conn.execute(
        select(t.runs.c.schema_fingerprint)
        .where(
            t.runs.c.source_id == source_id,
            t.runs.c.retailer_id == retailer_id,
            t.runs.c.schema_fingerprint.is_not(None),
        )  # fmt: skip
        .order_by(t.runs.c.created_at.desc(), t.runs.c.id.desc())
        .limit(1)
    ).scalar_one_or_none()


def _evaluate(
    conn: Connection, *, data: bytes, retailer_id: str, listing_complete: bool, source_id: str
) -> tuple[dict[str, Any], exports.Parsed]:
    """The run's outcome for a file, before anything is stored: the duplicate check, validation by line, status and the
    layout fingerprint against the retailer's previous run."""
    sha = hashlib.sha256(data).hexdigest()
    stored = conn.execute(
        select(t.runs.c.id).where(
            t.runs.c.source_id == source_id, t.runs.c.file_sha256 == sha, t.runs.c.status != "failed"
        )  # fmt: skip
    ).first()
    if stored is not None:
        raise Conflict("Bu fayl allaqachon yuklangan.", code="duplicate_file")
    parsed = exports.parse(data, retailer_id)
    previous = _previous_fingerprint(conn, source_id, retailer_id)
    fingerprint = parsed.fingerprint or None
    errors: list[dict[str, Any]] = [
        {"line": line, "code": code, "message_uz": msg} for line, code, msg in parsed.errors
    ]
    if parsed.ignored_columns:
        errors.insert(0, {"line": 1, "code": "columns_ignored",
                          "message_uz": f"{len(parsed.ignored_columns)} ta ustun shartnomadan tashqari: saqlanmadi"})  # fmt: skip
    status = "failed" if parsed.fatal else "complete" if parsed.rejected == 0 else "partial"
    values = {
        "file_sha256": sha, "status": status, "listing_complete": listing_complete and status == "complete",
        "collected_items": 0 if parsed.fatal else len(parsed.rows), "rejected_rows": parsed.rejected,
        "schema_fingerprint": fingerprint,
        "schema_changed": previous is not None and fingerprint is not None and previous != fingerprint,
        "failure_reason": parsed.fatal, "errors": errors,
    }  # fmt: skip
    return values, parsed


def dry_run(
    conn: Connection,
    *,
    data: bytes,
    file_name: str,
    retailer_id: str,
    run_date: date,
    listing_complete: bool,
    expected_items: int | None,
    submitted_by: str | None,
) -> RetailRunOut:
    """A judge persona's upload (decision 51): the full validation result of `ingest`, and nothing is stored."""
    values, _ = _evaluate(conn, data=data, retailer_id=retailer_id, listing_complete=listing_complete,
                          source_id=RETAIL_SOURCE)  # fmt: skip
    values.pop("schema_fingerprint")
    return RetailRunOut(
        id="sinov", source_id=RETAIL_SOURCE, dataset_id=RETAIL_DATASET, retailer_id=retailer_id, origin="upload",
        file_name=file_name, run_date=run_date, expected_items=expected_items, submitted_by=submitted_by,
        created_at=utcnow(), dry_run=True, note_uz=DRY_RUN_NOTE,
        **{**values, "errors": [RowErrorOut(**e) for e in values["errors"]]},
    )  # fmt: skip


def ingest(
    conn: Connection,
    *,
    data: bytes,
    file_name: str,
    retailer_id: str,
    run_date: date,
    listing_complete: bool,
    expected_items: int | None,
    submitted_by: str | None,
    source_id: str = RETAIL_SOURCE,
    dataset_id: str = RETAIL_DATASET,
    origin: str = "upload",
) -> UUID:
    values, parsed = _evaluate(conn, data=data, retailer_id=retailer_id, listing_complete=listing_complete,
                               source_id=source_id)  # fmt: skip
    run_id = uuid7()
    conn.execute(insert(t.runs).values(
        id=run_id, source_id=source_id, dataset_id=dataset_id, retailer_id=retailer_id, origin=origin,
        file_name=file_name, run_date=run_date, expected_items=expected_items, submitted_by=submitted_by, **values,
    ))  # fmt: skip
    if parsed.fatal:
        return run_id
    known: dict[tuple[str, str], UUID] = {
        (r.source_sku, r.identifiers_sha256): r.id
        for r in conn.execute(
            select(
                t.source_products.c.id, t.source_products.c.source_sku, t.source_products.c.identifiers_sha256
            ).where(
                t.source_products.c.source_id == source_id, t.source_products.c.retailer_id == retailer_id
            )
        )
    }
    observations: list[dict[str, Any]] = []
    for row in parsed.rows:
        ident = identifiers_sha256(row)
        sp_id = known.get((row.source_sku, ident))
        parsed_gtin = gtin.parse(row.gtin)
        if sp_id is None:
            sp_id = _new_product(conn, row, ident, parsed_gtin, run_id, source_id)
            known[(row.source_sku, ident)] = sp_id
        note = GTIN_NOTES.get(parsed_gtin.status)
        observations.append({
            "id": uuid7(), "run_id": run_id, "source_product_id": sp_id, "source_row": row.line,
            "owner_id": row.owner_id, "branch_key": row.branch_key, "geographic_scope": row.scope,
            "region_id": row.region_id, "regular_price": row.regular_price, "promotional_price": row.promotional_price,
            "currency": row.currency, "promotion_status": row.promotion_status, "promotion_start": row.promotion_start,
            "promotion_end": row.promotion_end, "availability_status": row.availability_status,
            "observed_at": row.observed_at, "collected_at": row.collected_at, "source_reference": row.source_reference,
            "quality_status": "accepted_with_limitations" if note else "accepted", "quality_note": note,
        })  # fmt: skip
    conn.execute(insert(t.observations), observations)
    return run_id


def _new_product(
    conn: Connection, row: exports.Row, ident: str, parsed_gtin: gtin.Gtin, run_id: UUID, source_id: str
) -> UUID:
    from xray.modules.retail.names import script_of

    package = packs.read(row.package_quantity, row.package_unit, row.product_name)
    sp_id = uuid7()
    facts = ProductFacts(str(sp_id), source_id, row.retailer_id, row.source_sku, parsed_gtin, row.brand,
                         row.product_name, package)  # fmt: skip
    same: list[ProductFacts] = []
    if parsed_gtin.gtin14:
        same = [facts_from_row(r) for r in conn.execute(
            select(t.source_products).where(t.source_products.c.gtin14 == parsed_gtin.gtin14)).mappings()]  # fmt: skip
    conn.execute(insert(t.source_products).values(
        id=sp_id, source_id=source_id, retailer_id=row.retailer_id, source_sku=row.source_sku, gtin_raw=row.gtin,
        gtin14=parsed_gtin.gtin14, gtin_status=parsed_gtin.status, brand=row.brand, product_name=row.product_name,
        name_script=script_of(row.product_name),
        package_quantity=None if row.package_quantity is None else Decimal(row.package_quantity.replace(",", ".")),
        package_unit=row.package_unit, norm_unit=package.norm_unit, norm_quantity=package.norm_quantity,
        package_note=package.note, identifiers_sha256=ident, first_run_id=run_id,
    ))  # fmt: skip
    for p in identity.propose(facts, same):
        conn.execute(insert(t.identity_links).values(
            id=uuid7(), source_product_id=sp_id, relation=p.relation, target_kind=p.target_kind, target_id=p.target_id,
            product_id=p.product_id, norm_unit=p.norm_unit, method=p.method,
            score=None if p.score is None else round(p.score, 3), evidence=p.evidence, initial_status=p.initial_status,
            created_by=None,
        ))  # fmt: skip
    return sp_id


def decide(conn: Connection, link_id: UUID, decision: str, reason: str, decided_by: str) -> dict[str, Any]:
    link = conn.execute(select(t.identity_links).where(t.identity_links.c.id == link_id)).mappings().first()
    if link is None:
        raise NotFound("Bog‘lanish topilmadi.", code="link_not_found")
    conn.execute(insert(t.link_decisions).values(id=uuid7(), link_id=link_id, decision=decision, reason=reason,
                                                 decided_by=decided_by))  # fmt: skip
    return dict(link)


def manual_link(
    conn: Connection, source_product_id: UUID, product_id: str, reason: str, decided_by: str
) -> UUID:
    """An analyst's COMPARABLE_UNIT_PRICE link to a catalogue product: stored as an analyst link with a confirm
    decision, so the review history is uniform. The package must normalize: a unit price needs it."""
    if product_id not in BY_ID:
        raise UnprocessableData("Katalogda bunday tovar yo‘q.", code="product_unknown")
    sp = (
        conn.execute(select(t.source_products).where(t.source_products.c.id == source_product_id))
        .mappings()
        .first()
    )
    if sp is None:
        raise NotFound("Manba mahsuloti topilmadi.", code="source_product_not_found")
    if sp["norm_unit"] is None:
        raise UnprocessableData("Qadoq o‘qilmagan: birlik narxi hisoblanmaydi, bog‘lab bo‘lmaydi.",
                                code="package_unreadable")  # fmt: skip
    existing = conn.execute(
        select(t.identity_links.c.id).where(
            t.identity_links.c.source_product_id == source_product_id,
            t.identity_links.c.relation == "COMPARABLE_UNIT_PRICE",
            t.identity_links.c.target_id == product_id,
        )
    ).scalar_one_or_none()
    link_id = existing
    if link_id is None:
        link_id = uuid7()
        conn.execute(insert(t.identity_links).values(
            id=link_id, source_product_id=source_product_id, relation="COMPARABLE_UNIT_PRICE",
            target_kind="catalogue_product", target_id=product_id, product_id=product_id, norm_unit=sp["norm_unit"],
            method="analyst", score=None,
            evidence={"package_quantity": None if sp["package_quantity"] is None else str(sp["package_quantity"]),
                      "package_unit": sp["package_unit"], "norm_unit": sp["norm_unit"]},
            initial_status="proposed", created_by=decided_by,
        ))  # fmt: skip
    conn.execute(insert(t.link_decisions).values(id=uuid7(), link_id=link_id, decision="confirm", reason=reason,
                                                 decided_by=decided_by))  # fmt: skip
    return link_id
