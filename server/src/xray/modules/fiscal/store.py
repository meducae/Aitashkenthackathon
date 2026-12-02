"""Persistence: stored files, receipts with deterministic identity, observations, integrity signals, recorded state
transitions and analyst review decisions. Both input paths use these functions unchanged.

  store_file()       a delivered file (export or submitted transcription) content-addressed in the object store and
                     src.source_files, once per (source, sha256)
  put_receipt()      one canonical receipt: new, an identical re-delivery (one more observation, never a second
                     receipt) or a conflicting re-delivery (kept as an observation, original content kept, FC01 signal)
  evaluate_source()  runs the integrity engine over every receipt of a source, syncs signals (new ones inserted, ones
                     that no longer hold resolved), links refunds and corrections, re-resolves product keys and records
                     each state change in fiscal.reliability_history
  review()           an analyst decision with its rationale; the receipt's state follows it until `restore`
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, func, select, update
from sqlalchemy.dialects.postgresql import insert

from xray.core.errors import NotFound, UnprocessableData
from xray.core.ids import uuid7
from xray.core.objectstore import LocalObjectStore
from xray.core.timeutil import utcnow
from xray.db.schema import fiscal, src
from xray.modules.fiscal import integrity
from xray.modules.fiscal.canon import CanonReceipt
from xray.modules.fiscal.mxik import DATASET_BY_SOURCE, Resolver
from xray.modules.sources import ingest
from xray.modules.sources.adapters.common import RecordError

EXPORT_SOURCE = "soliq_fiscal"
CHECK_SOURCE = "soliq_receipt_check"
SOURCES = (EXPORT_SOURCE, CHECK_SOURCE)
MAX_STORED_ERRORS = 1000


# ------------------------------------------------------------------------------------------------------ sources
def require_source(conn: Connection, source_id: str) -> str:
    """The source's data class. Its src.sources row comes from the sources catalogue (`xray sources seed`)."""
    provenance = conn.execute(select(src.sources.c.provenance).where(src.sources.c.id == source_id)).scalar()
    if provenance is None:
        raise UnprocessableData(
            f"Manba ro‘yxatga olinmagan: {source_id} (xray sources seed).", code="source_not_registered"
        )
    return str(provenance)


def ensure_rules(conn: Connection) -> None:
    for rule in integrity.RULES:
        values = {
            "version": integrity.MODEL_VERSION,
            "title": rule.title,
            "description": rule.description,
            "signal_class": rule.signal_class,
            "severity": rule.severity,
            "params": rule.params,
        }
        stmt = insert(fiscal.integrity_rules).values(rule_id=rule.rule_id, **values)
        conn.execute(stmt.on_conflict_do_update(index_elements=["rule_id"], set_=values))


def store_file(
    conn: Connection,
    store: LocalObjectStore,
    source_id: str,
    data: bytes,
    *,
    original_name: str,
    file_kind: str,
    data_class: str,
    origin: str = "upload",
    origin_ref: str | None = None,
    received_by: UUID | None = None,
) -> tuple[ingest.FileRow, bool]:
    """A file stored once per (source, sha256); the same bytes again return the stored row (created=False)."""
    stored = store.put_bytes(data)
    existing = ingest.find_file(conn, source_id, stored.sha256)
    if existing is not None:
        return existing, False
    file_id = uuid7()
    conn.execute(
        src.source_files.insert().values(
            id=file_id,
            source_id=source_id,
            sha256=stored.sha256,
            bytes=stored.size,
            original_name=original_name[:200],
            storage_key=stored.key,
            origin=origin,
            origin_ref=origin_ref,
            received_by=received_by,
            data_class=data_class,
            file_kind=file_kind,
            status="received",
        )
    )
    return ingest.get_file(conn, file_id), True


def store_errors(conn: Connection, run_id: UUID, file_id: UUID, errors: list[RecordError]) -> None:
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
                "excerpt": None,  # never echo a record: it may carry personal fields that were dropped
            }
            for e in errors[:MAX_STORED_ERRORS]
        ],
    )


# ------------------------------------------------------------------------------------------------------ receipts
def _merchant(conn: Connection, source_id: str, c: CanonReceipt) -> UUID:
    stmt = insert(fiscal.merchants).values(
        id=uuid7(),
        source_id=source_id,
        tin_pseudonym=c.merchant_pseudonym,
        seller_kind=c.seller_kind,
        region_id=c.region_id,
    )
    conn.execute(stmt.on_conflict_do_nothing(index_elements=["source_id", "tin_pseudonym"]))
    row = conn.execute(
        select(fiscal.merchants.c.id, fiscal.merchants.c.seller_kind).where(
            fiscal.merchants.c.source_id == source_id,
            fiscal.merchants.c.tin_pseudonym == c.merchant_pseudonym,
        )
    ).one()
    if row.seller_kind == "unknown" and c.seller_kind != "unknown":
        conn.execute(
            update(fiscal.merchants).where(fiscal.merchants.c.id == row.id).values(seller_kind=c.seller_kind)
        )
    return UUID(str(row.id))


def _branch(conn: Connection, merchant_id: UUID, c: CanonReceipt) -> UUID | None:
    if not c.branch_code:
        return None
    stmt = insert(fiscal.merchant_branches).values(
        id=uuid7(),
        merchant_id=merchant_id,
        branch_code=c.branch_code,
        region_id=c.region_id,
        district=c.district,
    )
    conn.execute(stmt.on_conflict_do_nothing(index_elements=["merchant_id", "branch_code"]))
    return UUID(
        str(
            conn.execute(
                select(fiscal.merchant_branches.c.id).where(
                    fiscal.merchant_branches.c.merchant_id == merchant_id,
                    fiscal.merchant_branches.c.branch_code == c.branch_code,
                )
            ).scalar_one()
        )
    )


@dataclass
class PutOutcome:
    receipt_id: UUID
    outcome: str  # new | duplicate | conflict | already_observed


def put_receipt(
    conn: Connection,
    c: CanonReceipt,
    *,
    source_id: str,
    run_id: UUID,
    file_id: UUID,
    resolver: Resolver,
) -> PutOutcome:
    payload_hash = c.payload_hash()
    existing = conn.execute(
        select(fiscal.receipts.c.id, fiscal.receipts.c.payload_hash).where(
            fiscal.receipts.c.source_id == source_id, fiscal.receipts.c.identity_key == c.identity_key
        )
    ).first()
    now = utcnow()
    if existing is None:
        merchant_id = _merchant(conn, source_id, c)
        receipt_id = uuid7()
        conn.execute(
            fiscal.receipts.insert().values(
                id=receipt_id,
                source_id=source_id,
                identity_key=c.identity_key,
                fiscal_sign=c.fiscal_sign,
                terminal_id=c.fiscal_module_id,
                receipt_number=c.receipt_number,
                receipt_kind=c.receipt_kind,
                purchased_at=c.purchased_at,
                merchant_id=merchant_id,
                branch_id=_branch(conn, merchant_id, c),
                total_amount=c.total_amount,
                discount_amount=c.discount_amount,
                vat_amount=c.vat_amount,
                payload_hash=payload_hash,
                observation_count=1,
                first_seen_at=now,
                last_seen_at=now,
                reliability_state="pending_verification",
                reliability_reason="received",
                eligible_for_analytics=False,
            )
        )
        conn.execute(
            fiscal.reliability_history.insert().values(
                receipt_id=receipt_id, from_state=None, to_state="pending_verification", reason_code="received",
                run_id=run_id,
            )
        )  # fmt: skip
        dataset_id = DATASET_BY_SOURCE[source_id]
        conn.execute(
            fiscal.receipt_lines.insert(),
            [
                {
                    "id": uuid7(),
                    "receipt_id": receipt_id,
                    "line_no": line.line_no,
                    "classification_code": line.classification_code,
                    "gtin": line.gtin,
                    "product_name": line.product_name,
                    "product_key": resolver.key(dataset_id, line.classification_code, line.unit),
                    "quantity": line.quantity,
                    "unit": line.unit,
                    "unit_price": line.unit_price,
                    "line_total": line.line_amount,
                    "discount": line.discount,
                    "vat_rate": line.vat_rate,
                    "committent_pseudonym": line.committent_pseudonym,
                }
                for line in sorted(c.lines, key=lambda x: x.line_no)
            ],
        )
        _observe(conn, receipt_id, run_id, file_id, c, payload_hash)
        return PutOutcome(receipt_id, "new")
    receipt_id = UUID(str(existing.id))
    if not _observe(conn, receipt_id, run_id, file_id, c, payload_hash):
        return PutOutcome(receipt_id, "already_observed")  # the same file and record again: nothing new
    conn.execute(
        update(fiscal.receipts)
        .where(fiscal.receipts.c.id == receipt_id)
        .values(observation_count=fiscal.receipts.c.observation_count + 1, last_seen_at=now)
    )
    if existing.payload_hash == payload_hash:
        return PutOutcome(receipt_id, "duplicate")
    original = _first_raw(conn, receipt_id)
    changed = sorted(k for k in set(original) | set(c.canonical()) if original.get(k) != c.canonical().get(k))
    conn.execute(
        fiscal.integrity_signals.insert().values(
            id=uuid7(),
            receipt_id=receipt_id,
            rule_id="FC01",
            signal_class="consistency_conflict",
            severity=integrity.RULES_BY_ID["FC01"].severity,
            reason_code="redelivery_differs",
            details={"changed_fields": [k for k in changed if k != "evidence"], "file_id": str(file_id),
                     "record_ref": c.record_ref},
            model_version=integrity.MODEL_VERSION,
            run_id=run_id,
        )
    )  # fmt: skip
    return PutOutcome(receipt_id, "conflict")


def _observe(
    conn: Connection, receipt_id: UUID, run_id: UUID, file_id: UUID, c: CanonReceipt, payload_hash: str
) -> bool:
    stmt = insert(fiscal.receipt_observations).values(
        receipt_id=receipt_id,
        ingestion_run_id=run_id,
        source_file_id=file_id,
        record_ref=c.record_ref,
        payload_hash=payload_hash,
        raw=c.raw(),
    )
    result = conn.execute(
        stmt.on_conflict_do_nothing(index_elements=["receipt_id", "source_file_id", "record_ref"]).returning(
            fiscal.receipt_observations.c.id
        )
    )
    return result.first() is not None


def _first_raw(conn: Connection, receipt_id: UUID) -> dict[str, Any]:
    raw = conn.execute(
        select(fiscal.receipt_observations.c.raw)
        .where(fiscal.receipt_observations.c.receipt_id == receipt_id)
        .order_by(fiscal.receipt_observations.c.id)
        .limit(1)
    ).scalar_one()
    return dict(raw)


def put_verification(
    conn: Connection,
    receipt_id: UUID,
    *,
    method: str,
    result: str,
    authority: str | None,
    checked_at: datetime | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        fiscal.verifications.insert().values(
            id=uuid7(),
            receipt_id=receipt_id,
            method=method,
            result=result,
            authority=authority,
            checked_at=checked_at or utcnow(),
            details=details or {},
        )
    )
    conn.execute(
        update(fiscal.receipts).where(fiscal.receipts.c.id == receipt_id).values(verification_status=result)
    )


def receipt_id_by_identity(conn: Connection, source_id: str, identity_key: str) -> UUID | None:
    value = conn.execute(
        select(fiscal.receipts.c.id).where(
            fiscal.receipts.c.source_id == source_id, fiscal.receipts.c.identity_key == identity_key
        )
    ).scalar()
    return UUID(str(value)) if value is not None else None


# ------------------------------------------------------------------------------------------------------ evaluation
def _dec(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _precision_exceeded(raw: dict[str, Any]) -> bool:
    def places(text: Any) -> int:
        if text is None:
            return 0
        exponent = Decimal(str(text)).as_tuple().exponent
        return -exponent if isinstance(exponent, int) and exponent < 0 else 0

    money_fields = (
        "total_amount",
        "discount_amount",
        "vat_amount",
        "cash_amount",
        "card_amount",
        "other_amount",
    )
    if any(places(raw.get(f)) > 2 for f in money_fields):
        return True
    for line in raw.get("lines", []):
        if any(
            places(line.get(f)) > 2 for f in ("line_amount", "discount", "unit_price_given", "vat_amount")
        ):
            return True
        if places(line.get("quantity")) > 3:
            return True
    return False


def _original(value: Any) -> tuple[str, str, str] | None:
    if not value:
        return None
    fm, number, sign = (str(x) for x in value)
    return (fm, number, sign)


def _load(conn: Connection, source_id: str) -> list[integrity.EvalReceipt]:
    first_obs = (
        select(
            fiscal.receipt_observations.c.receipt_id,
            fiscal.receipt_observations.c.raw,
            fiscal.receipt_observations.c.observed_at,
            func.row_number()
            .over(
                partition_by=fiscal.receipt_observations.c.receipt_id,
                order_by=fiscal.receipt_observations.c.id,
            )
            .label("rn"),
        )
        .join(fiscal.receipts, fiscal.receipts.c.id == fiscal.receipt_observations.c.receipt_id)
        .where(fiscal.receipts.c.source_id == source_id)
        .subquery()
    )
    raws = {
        r.receipt_id: (dict(r.raw), r.observed_at)
        for r in conn.execute(select(first_obs).where(first_obs.c.rn == 1))
    }
    line_ids: dict[UUID, dict[int, UUID]] = {}
    for row in conn.execute(
        select(fiscal.receipt_lines.c.receipt_id, fiscal.receipt_lines.c.line_no, fiscal.receipt_lines.c.id)
        .join(fiscal.receipts, fiscal.receipts.c.id == fiscal.receipt_lines.c.receipt_id)
        .where(fiscal.receipts.c.source_id == source_id)
    ):
        line_ids.setdefault(row.receipt_id, {})[row.line_no] = row.id
    verified = {
        r.receipt_id
        for r in conn.execute(
            select(fiscal.verifications.c.receipt_id)
            .join(fiscal.receipts, fiscal.receipts.c.id == fiscal.verifications.c.receipt_id)
            .where(
                fiscal.receipts.c.source_id == source_id,
                fiscal.verifications.c.method.in_(("authority_lookup", "fiscal_sign_check")),
                fiscal.verifications.c.result == "valid",
            )
        )
    }
    out: list[integrity.EvalReceipt] = []
    for row in conn.execute(
        select(fiscal.receipts).where(fiscal.receipts.c.source_id == source_id).order_by(fiscal.receipts.c.id)
    ):
        raw, observed_at = raws[row.id]
        ids = line_ids.get(row.id, {})
        link = (raw.get("evidence") or {}).get("link") or {}
        link_time = link.get("issued_at")
        out.append(
            integrity.EvalReceipt(
                id=row.id,
                source_id=source_id,
                fiscal_module_id=row.terminal_id or "",
                receipt_number=row.receipt_number or "",
                fiscal_sign=row.fiscal_sign or "",
                receipt_kind=row.receipt_kind,
                purchased_at=datetime.fromisoformat(raw["purchased_at"]),
                received_at=observed_at,
                merchant_id=row.merchant_id,
                total_amount=Decimal(raw["total_amount"]),
                discount_amount=Decimal(raw["discount_amount"]),
                payments={k: _dec(raw.get(k)) for k in ("cash_amount", "card_amount", "other_amount")},
                original=_original(raw.get("original")),
                lines=[
                    integrity.EvalLine(
                        id=ids[line["line_no"]],
                        line_no=line["line_no"],
                        classification_code=line.get("classification_code"),
                        product_name=line["product_name"],
                        quantity=Decimal(line["quantity"]),
                        unit=line["unit"],
                        unit_price=(
                            Decimal(line["unit_price_given"])
                            if line.get("unit_price_given") is not None
                            else (
                                Decimal(line["line_amount"]) / Decimal(line["quantity"])
                                if Decimal(line["quantity"]) > 0
                                else Decimal(0)
                            )
                        ),
                        unit_price_given=_dec(line.get("unit_price_given")),
                        line_amount=Decimal(line["line_amount"]),
                        discount=Decimal(line["discount"]),
                        vat_rate=_dec(line.get("vat_rate")),
                        vat_amount=_dec(line.get("vat_amount")),
                    )
                    for line in raw.get("lines", [])
                    if line["line_no"] in ids
                ],
                link_issued_at=datetime.fromisoformat(link_time) if link_time else None,
                manual=source_id == CHECK_SOURCE,
                authority_verified=row.id in verified,
                raw_precision=_precision_exceeded(raw),
            )
        )
    return out


def _latest_decisions(conn: Connection, receipt_ids: list[UUID]) -> dict[UUID, Any]:
    if not receipt_ids:
        return {}
    ranked = (
        select(
            fiscal.review_decisions,
            func.row_number()
            .over(
                partition_by=fiscal.review_decisions.c.receipt_id,
                order_by=(fiscal.review_decisions.c.at.desc(), fiscal.review_decisions.c.id.desc()),
            )
            .label("rn"),
        )
        .where(fiscal.review_decisions.c.receipt_id.in_(receipt_ids))
        .subquery()
    )
    return {r.receipt_id: r for r in conn.execute(select(ranked).where(ranked.c.rn == 1))}


def evaluate_source(conn: Connection, source_id: str, run_id: UUID | None = None) -> dict[str, Any]:
    """Re-run every rule over the source's receipts and record what changed. Deterministic for the same stored data,
    mappings and decisions."""
    ensure_rules(conn)
    run_id = run_id or uuid7()
    receipts = _load(conn, source_id)
    ids = [r.id for r in receipts]
    signals = integrity.evaluate(receipts)
    current = {s.key: s for s in signals}
    stats: dict[str, Any] = {
        "receipts": len(receipts),
        "signals_new": 0,
        "signals_resolved": 0,
        "transitions": 0,
    }
    open_rows = (
        conn.execute(
            select(fiscal.integrity_signals).where(
                fiscal.integrity_signals.c.receipt_id.in_(ids),
                fiscal.integrity_signals.c.resolved_at.is_(None),
            )
        ).all()
        if ids
        else []
    )
    sticky: dict[UUID, list[integrity.Signal]] = {}
    open_keys = set()
    now = utcnow()
    for row in open_rows:
        key = (row.receipt_id, row.line_id, row.rule_id, row.reason_code)
        if row.rule_id in integrity.STICKY:
            sticky.setdefault(row.receipt_id, []).append(
                integrity.Signal(row.receipt_id, row.line_id, row.rule_id, row.reason_code, dict(row.details))
            )
            continue
        if key in current:
            open_keys.add(key)
        else:
            conn.execute(
                update(fiscal.integrity_signals)
                .where(fiscal.integrity_signals.c.id == row.id)
                .values(resolved_at=now)
            )
            stats["signals_resolved"] += 1
    fresh = [s for k, s in sorted(current.items(), key=lambda kv: str(kv[0])) if k not in open_keys]
    if fresh:
        conn.execute(
            fiscal.integrity_signals.insert(),
            [
                {
                    "id": uuid7(),
                    "receipt_id": s.receipt_id,
                    "line_id": s.line_id,
                    "rule_id": s.rule_id,
                    "signal_class": integrity.RULES_BY_ID[s.rule_id].signal_class,
                    "severity": integrity.RULES_BY_ID[s.rule_id].severity,
                    "reason_code": s.reason_code,
                    "details": s.details,
                    "model_version": integrity.MODEL_VERSION,
                    "run_id": run_id,
                }
                for s in fresh
            ],
        )
        stats["signals_new"] = len(fresh)
    by_receipt: dict[UUID, list[integrity.Signal]] = {}
    for s in signals:
        by_receipt.setdefault(s.receipt_id, []).append(s)
    decisions = _latest_decisions(conn, ids)
    states = {
        r.id: (r.reliability_state, r.eligible_for_analytics)
        for r in conn.execute(
            select(fiscal.receipts.c.id, fiscal.receipts.c.reliability_state, fiscal.receipts.c.eligible_for_analytics)
            .where(fiscal.receipts.c.source_id == source_id)
        )
    }  # fmt: skip
    by_state: dict[str, int] = {}
    for r in receipts:
        decision = decisions.get(r.id)
        state, reason = integrity.state_for(
            r, by_receipt.get(r.id, []) + sticky.get(r.id, []), decision.decision if decision else None
        )
        is_eligible = integrity.eligible(state, r.receipt_kind)
        by_state[state] = by_state.get(state, 0) + 1
        before, was_eligible = states[r.id]
        if state == before and is_eligible == was_eligible:
            continue
        conn.execute(
            update(fiscal.receipts)
            .where(fiscal.receipts.c.id == r.id)
            .values(
                reliability_state=state,
                reliability_reason=reason,
                eligible_for_analytics=is_eligible,
                updated_at=now,
                version=fiscal.receipts.c.version + 1,
            )
        )
        if state != before:
            by_review = reason.startswith("review_") or (
                decision is not None and decision.decision == "restore"
            )
            conn.execute(
                fiscal.reliability_history.insert().values(
                    receipt_id=r.id,
                    from_state=before,
                    to_state=state,
                    reason_code=reason,
                    rationale=decision.rationale if by_review and decision is not None else None,
                    actor_id=decision.actor_id if by_review and decision is not None else None,
                    run_id=run_id,
                )
            )
            stats["transitions"] += 1
    _link_events(conn, receipts)
    _resolve_products(conn, source_id)
    stats["by_state"] = dict(sorted(by_state.items()))
    return stats


def _link_events(conn: Connection, receipts: list[integrity.EvalReceipt]) -> None:
    by_identity = {(r.fiscal_module_id.upper(), r.receipt_number, r.fiscal_sign): r for r in receipts}
    for r in receipts:
        if r.original is None:
            continue
        target = by_identity.get((r.original[0].upper(), r.original[1], r.original[2]))
        if target is None:
            continue
        if r.receipt_kind == "correction":
            conn.execute(
                insert(fiscal.corrections)
                .values(id=uuid7(), original_receipt_id=target.id, correcting_receipt_id=r.id, kind="items",
                        recorded_at=r.purchased_at)
                .on_conflict_do_nothing(index_elements=["original_receipt_id", "correcting_receipt_id"])
            )  # fmt: skip
        elif r.receipt_kind == "refund":
            exists = conn.execute(
                select(fiscal.refunds.c.id).where(
                    fiscal.refunds.c.receipt_id == target.id, fiscal.refunds.c.refund_receipt_id == r.id
                )
            ).first()
            if exists is None:
                conn.execute(
                    fiscal.refunds.insert().values(
                        id=uuid7(), receipt_id=target.id, refund_receipt_id=r.id, amount=r.total_amount,
                        refunded_at=r.purchased_at, reason="refund_receipt",
                    )
                )  # fmt: skip


def _resolve_products(conn: Connection, source_id: str) -> None:
    """Re-resolve line product keys after a mapping changed."""
    resolver = Resolver.load(conn)
    dataset_id = DATASET_BY_SOURCE[source_id]
    rows = conn.execute(
        select(
            fiscal.receipt_lines.c.id,
            fiscal.receipt_lines.c.classification_code,
            fiscal.receipt_lines.c.unit,
            fiscal.receipt_lines.c.product_key,
        )
        .join(fiscal.receipts, fiscal.receipts.c.id == fiscal.receipt_lines.c.receipt_id)
        .where(fiscal.receipts.c.source_id == source_id)
    ).all()
    for row in rows:
        key = resolver.key(dataset_id, row.classification_code, row.unit)
        if key != row.product_key:
            conn.execute(
                update(fiscal.receipt_lines)
                .where(fiscal.receipt_lines.c.id == row.id)
                .values(product_key=key)
            )


# ------------------------------------------------------------------------------------------------------ review
def review(conn: Connection, receipt_id: UUID, decision: str, rationale: str, actor_id: UUID) -> str:
    """Record an analyst decision and re-evaluate the receipt's source. Returns the source id."""
    row = conn.execute(select(fiscal.receipts.c.source_id).where(fiscal.receipts.c.id == receipt_id)).first()
    if row is None:
        raise NotFound("Chek topilmadi.")
    previous = conn.execute(
        select(fiscal.review_decisions.c.id)
        .where(fiscal.review_decisions.c.receipt_id == receipt_id)
        .order_by(fiscal.review_decisions.c.at.desc(), fiscal.review_decisions.c.id.desc())
        .limit(1)
    ).scalar()
    conn.execute(
        fiscal.review_decisions.insert().values(
            id=uuid7(), receipt_id=receipt_id, decision=decision, rationale=rationale, actor_id=actor_id,
            supersedes_id=previous, at=utcnow(),
        )
    )  # fmt: skip
    evaluate_source(conn, row.source_id)
    return str(row.source_id)


def latest_purchase(conn: Connection, source_id: str) -> datetime | None:
    return conn.execute(
        select(func.max(fiscal.receipts.c.purchased_at)).where(fiscal.receipts.c.source_id == source_id)
    ).scalar()


def mark_file(conn: Connection, file_id: UUID, status: str, rows: int, columns: list[str]) -> None:
    conn.execute(
        update(src.source_files)
        .where(src.source_files.c.id == file_id)
        .values(status=status, row_count=rows, columns=columns or None, detected_encoding="utf-8")
    )
