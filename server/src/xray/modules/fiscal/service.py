"""Reads over the operational fiscal store: per-path status, receipts, receipt detail, merchant quality, the integrity
summary and the MXIK mapping. Every list is for one source, so one data class. Merchants are keyed codes (M-…), never
TINs or names. Market numbers over prices (daily series, impact of exclusions, sampling) come from the snapshot
(analytics.py)."""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, Select, and_, func, select

from xray.contracts.fiscal import (
    ClaimOut,
    FiscalStatus,
    IntegritySignalOut,
    LineOut,
    MerchantQuality,
    ReceiptSummary,
    StateChangeOut,
)
from xray.contracts.results import (
    AnalyticResult,
    ColumnRole,
    ColumnType,
    Fact,
    MethodInfo,
    QualityReport,
    ResultColumn,
    ResultTable,
)
from xray.core.errors import NotFound, UnprocessableData
from xray.core.schemas import DATA_CLASS_LABELS_UZ, DataContext, Eligibility, Page, Provenance
from xray.core.timeutil import TASHKENT, utcnow
from xray.db.schema import fiscal, iam, src
from xray.db.schema.fiscal import ELIGIBLE_STATES, RELIABILITY_STATES
from xray.modules.fiscal import integrity, mxik, store
from xray.modules.fiscal.canon import CanonLine, CanonReceipt, effective_unit_prices, merchant_code
from xray.modules.fiscal.schemas import (
    FiscalSourceOut,
    LineDetailOut,
    MxikMappingOut,
    MxikOut,
    ReceiptDetailOut,
    RegistryGoodOut,
)
from xray.modules.sources import products

PATHS = {store.EXPORT_SOURCE: "authorized_export", store.CHECK_SOURCE: "receipt_check"}
LABELS = {
    store.EXPORT_SOURCE: "Ruxsatli fiskal eksport (Soliq)",
    store.CHECK_SOURCE: "Ochiq chek tekshiruvi: tahlilchi yuborgan cheklar",
}
LIMITATIONS = {
    store.EXPORT_SOURCE: (
        "Ruxsatli eksport: kirish kutilmoqda. Import formati tayyor, lekin Soliq bilan ma’lumot almashish kelishuvi "
        "yo‘q; bu manbadan ko‘rsatilgan har bir son faqat haqiqatda import qilingan fayllardan."
    ),
    store.CHECK_SOURCE: (
        "Tahlilchi yuborgan namuna, to‘liq qamrov emas: narxlar faqat yuborilgan cheklarni ifodalaydi va hudud, "
        "do‘kon yoki butun bozor uchun umumlashtirilmaydi. Satrlar rasmiy chek sahifasidan qo‘lda ko‘chirilgan; har "
        "bir chek o‘z QR havolasi bilan qayta tekshiriladi."
    ),
}
PRODUCT_LABELS = {p.id: p.uz for p in products.PRODUCTS}


def require_source_id(source_id: str) -> str:
    if source_id not in PATHS:
        raise UnprocessableData("Manba: soliq_receipt_check yoki soliq_fiscal.", code="fiscal_source_unknown")
    return source_id


def _provenance(conn: Connection, source_id: str) -> Provenance:
    value = conn.execute(select(src.sources.c.provenance).where(src.sources.c.id == source_id)).scalar()
    default = "observed_authorized" if source_id == store.EXPORT_SOURCE else "observed_public"
    return Provenance(value or default)


# ------------------------------------------------------------------------------------------------------ status
def sources_overview(conn: Connection) -> list[FiscalSourceOut]:
    out = []
    for source_id, path in PATHS.items():
        row = conn.execute(select(src.sources).where(src.sources.c.id == source_id)).first()
        counts = conn.execute(
            select(
                func.count(),
                func.count(func.distinct(fiscal.receipts.c.merchant_id)),
                func.count().filter(fiscal.receipts.c.eligible_for_analytics),
                func.min(fiscal.receipts.c.purchased_at),
                func.max(fiscal.receipts.c.purchased_at),
                func.max(fiscal.receipts.c.last_seen_at),
            ).where(fiscal.receipts.c.source_id == source_id)
        ).one()
        lines = conn.execute(
            select(func.count())
            .select_from(fiscal.receipt_lines.join(fiscal.receipts))
            .where(fiscal.receipts.c.source_id == source_id)
        ).scalar_one()
        by_state: dict[str, int] = {
            str(state): int(n)
            for state, n in conn.execute(
                select(fiscal.receipts.c.reliability_state, func.count())
                .where(fiscal.receipts.c.source_id == source_id)
                .group_by(fiscal.receipts.c.reliability_state)
                .order_by(fiscal.receipts.c.reliability_state)
            )
        }
        out.append(
            FiscalSourceOut(
                source_id=source_id,
                path=path,  # type: ignore[arg-type]
                dataset_id=mxik.DATASET_BY_SOURCE[source_id],
                provenance=_provenance(conn, source_id),
                integration_state=row.integration_state if row else "not_registered",
                integration_note=row.integration_note
                if row
                else "Manba ro‘yxatga olinmagan (xray sources seed).",
                label_uz=LABELS[source_id],
                limitation_uz=LIMITATIONS[source_id],
                receipts=counts[0],
                lines=lines,
                merchants=counts[1],
                by_state=by_state,
                eligible_receipts=counts[2],
                first_purchase_at=counts[3],
                last_purchase_at=counts[4],
                last_received_at=counts[5],
            )
        )
    return out


def status(conn: Connection) -> FiscalStatus:
    """The authorized-export path (contract FiscalStatus): awaiting access until an authorized export exists."""
    export = next(s for s in sources_overview(conn) if s.source_id == store.EXPORT_SOURCE)
    last_import = conn.execute(
        select(func.max(src.ingestion_runs.c.finished_at)).where(
            src.ingestion_runs.c.source_id == store.EXPORT_SOURCE
        )
    ).scalar()
    return FiscalStatus(
        integration_state=export.integration_state,
        integration_note=export.integration_note,
        authorized_sources=[store.EXPORT_SOURCE] if export.receipts else [],
        receipts=export.receipts,
        lines=export.lines,
        claims=0,  # cashback claims are never stored (user decision, 2026-12-02)
        by_state=export.by_state,
        last_import_at=last_import,
        evaluation_data_loaded=False,
    )


# ------------------------------------------------------------------------------------------------------ receipts
def _signal_counts() -> Any:
    return (
        select(fiscal.integrity_signals.c.receipt_id, func.count().label("n"))
        .where(fiscal.integrity_signals.c.resolved_at.is_(None))
        .group_by(fiscal.integrity_signals.c.receipt_id)
        .subquery()
    )


def _day_bounds(day_from: date | None, day_to: date | None) -> tuple[datetime | None, datetime | None]:
    start = datetime.combine(day_from, time.min, tzinfo=TASHKENT) if day_from else None
    end = datetime.combine(day_to + timedelta(days=1), time.min, tzinfo=TASHKENT) if day_to else None
    return start, end


def list_receipts(
    conn: Connection,
    source_id: str,
    *,
    state: str | None = None,
    merchant_id: UUID | None = None,
    rule_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> Page[ReceiptSummary]:
    require_source_id(source_id)
    if state is not None and state not in RELIABILITY_STATES:
        raise UnprocessableData("Holat noma’lum.", code="state_unknown")
    counts = _signal_counts()
    conditions = [fiscal.receipts.c.source_id == source_id]
    if state:
        conditions.append(fiscal.receipts.c.reliability_state == state)
    if merchant_id:
        conditions.append(fiscal.receipts.c.merchant_id == merchant_id)
    if rule_id:
        conditions.append(
            fiscal.receipts.c.id.in_(
                select(fiscal.integrity_signals.c.receipt_id).where(
                    fiscal.integrity_signals.c.rule_id == rule_id,
                    fiscal.integrity_signals.c.resolved_at.is_(None),
                )
            )
        )
    start, end = _day_bounds(date_from, date_to)
    if start:
        conditions.append(fiscal.receipts.c.purchased_at >= start)
    if end:
        conditions.append(fiscal.receipts.c.purchased_at < end)
    where = and_(*conditions)
    total = conn.execute(select(func.count()).select_from(fiscal.receipts).where(where)).scalar_one()
    q: Select[Any] = (
        select(
            fiscal.receipts,
            fiscal.merchants.c.tin_pseudonym,
            fiscal.merchant_branches.c.branch_code,
            func.coalesce(counts.c.n, 0).label("signal_count"),
        )
        .join(fiscal.merchants, fiscal.merchants.c.id == fiscal.receipts.c.merchant_id)
        .outerjoin(fiscal.merchant_branches, fiscal.merchant_branches.c.id == fiscal.receipts.c.branch_id)
        .outerjoin(counts, counts.c.receipt_id == fiscal.receipts.c.id)
        .where(where)
        .order_by(fiscal.receipts.c.purchased_at.desc(), fiscal.receipts.c.id.desc())
        .limit(limit)
        .offset(offset)
    )
    items = [_summary(r) for r in conn.execute(q)]
    return Page[ReceiptSummary](items=items, total=total, limit=limit, offset=offset)


def _summary(r: Any) -> ReceiptSummary:
    region = r.region_id if hasattr(r, "region_id") else None
    return ReceiptSummary(
        id=str(r.id),
        purchased_at=r.purchased_at,
        merchant=merchant_code(r.tin_pseudonym),
        branch=r.branch_code,
        region_id=region,
        receipt_kind=r.receipt_kind,
        total_amount=r.total_amount,
        reliability_state=r.reliability_state,
        verification_status=r.verification_status,
        signal_count=r.signal_count,
        claim_count=0,
        observation_count=r.observation_count,
    )


def receipt_detail(conn: Connection, receipt_id: UUID) -> ReceiptDetailOut:
    counts = _signal_counts()
    row = conn.execute(
        select(
            fiscal.receipts,
            fiscal.merchants.c.tin_pseudonym,
            fiscal.merchants.c.seller_kind,
            fiscal.merchant_branches.c.branch_code,
            fiscal.merchant_branches.c.region_id.label("branch_region"),
            func.coalesce(counts.c.n, 0).label("signal_count"),
        )
        .join(fiscal.merchants, fiscal.merchants.c.id == fiscal.receipts.c.merchant_id)
        .outerjoin(fiscal.merchant_branches, fiscal.merchant_branches.c.id == fiscal.receipts.c.branch_id)
        .outerjoin(counts, counts.c.receipt_id == fiscal.receipts.c.id)
        .where(fiscal.receipts.c.id == receipt_id)
    ).first()
    if row is None:
        raise NotFound("Chek topilmadi.")
    raw = conn.execute(
        select(fiscal.receipt_observations.c.raw)
        .where(fiscal.receipt_observations.c.receipt_id == receipt_id)
        .order_by(fiscal.receipt_observations.c.id)
        .limit(1)
    ).scalar_one()
    lines = conn.execute(
        select(fiscal.receipt_lines)
        .where(fiscal.receipt_lines.c.receipt_id == receipt_id)
        .order_by(fiscal.receipt_lines.c.line_no)
    ).all()
    canon = CanonReceipt(
        record_ref="",
        fiscal_module_id="",
        receipt_number="",
        fiscal_sign="",
        receipt_kind=row.receipt_kind,
        purchased_at=row.purchased_at,
        merchant_pseudonym="",
        seller_kind="",
        total_amount=Decimal(raw["total_amount"]),
        discount_amount=Decimal(raw["discount_amount"]),
        lines=[
            CanonLine(
                line_no=x["line_no"],
                product_name="",
                quantity=Decimal(x["quantity"]),
                unit=x["unit"],
                line_amount=Decimal(x["line_amount"]),
                discount=Decimal(x["discount"]),
            )
            for x in raw.get("lines", [])
        ],
    )
    effective = effective_unit_prices(canon)
    signals = conn.execute(
        select(fiscal.integrity_signals)
        .where(fiscal.integrity_signals.c.receipt_id == receipt_id)
        .order_by(fiscal.integrity_signals.c.created_at, fiscal.integrity_signals.c.rule_id)
    ).all()
    history = conn.execute(
        select(fiscal.reliability_history, iam.users.c.display_name)
        .outerjoin(iam.users, iam.users.c.id == fiscal.reliability_history.c.actor_id)
        .where(fiscal.reliability_history.c.receipt_id == receipt_id)
        .order_by(fiscal.reliability_history.c.id)
    ).all()
    corrections = conn.execute(
        select(fiscal.corrections).where(
            (fiscal.corrections.c.original_receipt_id == receipt_id)
            | (fiscal.corrections.c.correcting_receipt_id == receipt_id)
        )
    ).all()
    refunds = conn.execute(
        select(fiscal.refunds).where(
            (fiscal.refunds.c.receipt_id == receipt_id) | (fiscal.refunds.c.refund_receipt_id == receipt_id)
        )
    ).all()
    verifications = conn.execute(
        select(fiscal.verifications)
        .where(fiscal.verifications.c.receipt_id == receipt_id)
        .order_by(fiscal.verifications.c.checked_at)
    ).all()
    link = ((raw.get("evidence") or {}).get("link") or {}).get("url")
    resolver_products = {line.id: (line.product_key or "").split("~", 1)[0] or None for line in lines}
    return ReceiptDetailOut(
        id=str(row.id),
        purchased_at=row.purchased_at,
        merchant=merchant_code(row.tin_pseudonym),
        branch=row.branch_code,
        region_id=row.branch_region or raw.get("region_id"),
        receipt_kind=row.receipt_kind,
        total_amount=row.total_amount,
        reliability_state=row.reliability_state,
        verification_status=row.verification_status,
        signal_count=row.signal_count,
        claim_count=0,
        observation_count=row.observation_count,
        fiscal_sign=row.fiscal_sign,
        terminal_id=row.terminal_id,
        receipt_number=row.receipt_number,
        discount_amount=row.discount_amount,
        vat_amount=row.vat_amount,
        lines=[
            LineOut(
                line_no=x.line_no,
                classification_code=x.classification_code,
                gtin=x.gtin,
                product_name=x.product_name,
                product_key=x.product_key,
                quantity=x.quantity,
                unit=x.unit,
                unit_price=x.unit_price,
                line_total=x.line_total,
                discount=x.discount,
            )
            for x in lines
        ],
        claims=list[ClaimOut](),
        corrections=[
            {
                "original_receipt_id": str(c.original_receipt_id),
                "correcting_receipt_id": str(c.correcting_receipt_id),
                "kind": c.kind,
                "recorded_at": c.recorded_at.isoformat(),
            }
            for c in corrections
        ],  # fmt: skip
        refunds=[
            {
                "receipt_id": str(r.receipt_id),
                "refund_receipt_id": str(r.refund_receipt_id) if r.refund_receipt_id else None,
                "amount": format(r.amount, "f"),
                "refunded_at": r.refunded_at.isoformat(),
            }
            for r in refunds
        ],  # fmt: skip
        verifications=[
            {
                "method": v.method,
                "result": v.result,
                "authority": v.authority,
                "checked_at": v.checked_at.isoformat(),
                "link": (v.details or {}).get("link"),
                "attested": (v.details or {}).get("attested"),
            }
            for v in verifications
        ],  # fmt: skip
        signals=[
            IntegritySignalOut(
                rule_id=s.rule_id,
                signal_class=s.signal_class,
                severity=s.severity,
                reason_code=s.reason_code,
                details=dict(s.details or {}),
                model_version=s.model_version,
                created_at=s.created_at,
                resolved_at=s.resolved_at,
            )
            for s in signals
        ],
        history=[
            StateChangeOut(
                from_state=h.from_state,
                to_state=h.to_state,
                reason_code=h.reason_code,
                rationale=h.rationale,
                actor=h.display_name,
                at=h.at,
            )
            for h in history
        ],
        provenance=_provenance(conn, row.source_id).value,
        source_id=row.source_id,
        dataset_id=mxik.DATASET_BY_SOURCE[row.source_id],
        seller_kind=row.seller_kind,
        receipt_link=link,
        payments={
            k: (Decimal(raw[k]) if raw.get(k) is not None else None)
            for k in ("cash_amount", "card_amount", "other_amount")
        },
        line_details=[
            LineDetailOut(
                line_no=x.line_no,
                classification_code=x.classification_code,
                gtin=x.gtin,
                product_name=x.product_name,
                product_key=x.product_key,
                product_id=resolver_products[x.id],
                quantity=x.quantity,
                unit=x.unit,
                unit_price=x.unit_price,
                effective_unit_price=effective.get(x.line_no, x.unit_price),
                line_total=x.line_total,
                discount=x.discount,
                vat_rate=x.vat_rate,
                committent=merchant_code(x.committent_pseudonym) if x.committent_pseudonym else None,
            )
            for x in lines
        ],
    )


# ------------------------------------------------------------------------------------------------------ merchants
def merchant_quality(
    conn: Connection, source_id: str, *, sort: str = "receipts", limit: int = 50, offset: int = 0
) -> Page[MerchantQuality]:
    require_source_id(source_id)
    receipts = conn.execute(
        select(
            fiscal.merchants.c.id,
            fiscal.merchants.c.tin_pseudonym,
            fiscal.merchants.c.region_id,
            func.count(fiscal.receipts.c.id).label("receipts"),
            func.count().filter(fiscal.receipts.c.reliability_state.in_(ELIGIBLE_STATES)).label("eligible"),
            func.count().filter(fiscal.receipts.c.reliability_state == "quarantined").label("quarantined"),
            func.count().filter(fiscal.receipts.c.reliability_state == "rejected").label("rejected"),
        )
        .join(fiscal.receipts, fiscal.receipts.c.merchant_id == fiscal.merchants.c.id)
        .where(fiscal.merchants.c.source_id == source_id)
        .group_by(fiscal.merchants.c.id)
    ).all()
    signals: dict[UUID, Counter[str]] = {}
    for merchant_id, signal_class, n in conn.execute(
        select(fiscal.receipts.c.merchant_id, fiscal.integrity_signals.c.signal_class, func.count())
        .join(fiscal.receipts, fiscal.receipts.c.id == fiscal.integrity_signals.c.receipt_id)
        .where(fiscal.receipts.c.source_id == source_id, fiscal.integrity_signals.c.resolved_at.is_(None))
        .group_by(fiscal.receipts.c.merchant_id, fiscal.integrity_signals.c.signal_class)
    ):
        signals.setdefault(merchant_id, Counter())[signal_class] = n
    items = [
        MerchantQuality(
            merchant_id=str(r.id),
            merchant=merchant_code(r.tin_pseudonym),
            region_id=r.region_id,
            receipts=r.receipts,
            eligible_share=round(r.eligible / r.receipts, 4) if r.receipts else 0.0,
            quarantined=r.quarantined,
            rejected=r.rejected,
            signals_by_class=dict(sorted(signals.get(r.id, Counter()).items())),
            duplicate_claim_receipts=0,
        )
        for r in receipts
    ]
    keys = {
        "receipts": lambda m: (-m.receipts, m.merchant),
        "eligible_share": lambda m: (m.eligible_share, m.merchant),
        "quarantined": lambda m: (-m.quarantined, m.merchant),
    }
    items.sort(key=keys.get(sort, keys["receipts"]))
    return Page[MerchantQuality](
        items=items[offset : offset + limit], total=len(items), limit=limit, offset=offset
    )


# ------------------------------------------------------------------------------------------------------ integrity
def _context(conn: Connection, source_id: str, start: date | None, end: date | None) -> DataContext:
    provenance = _provenance(conn, source_id)
    return DataContext(
        dataset_id=mxik.DATASET_BY_SOURCE[source_id],
        dataset_label=LABELS[source_id],
        provenance=provenance,
        snapshot_id=None,
        coverage_start=start,
        coverage_end=end,
        as_of=utcnow(),
        notes=[
            "Operatsion ombor (PostgreSQL): ishonchlilik holatlari tahlilchi qarorlari bilan darhol yangilanadi.",
            LIMITATIONS[source_id],
            DATA_CLASS_LABELS_UZ[provenance.value],
        ],
    )


def integrity_summary(
    conn: Connection, source_id: str, date_from: date | None = None, date_to: date | None = None
) -> AnalyticResult:
    require_source_id(source_id)
    start, end = _day_bounds(date_from, date_to)
    conditions = [fiscal.receipts.c.source_id == source_id]
    if start:
        conditions.append(fiscal.receipts.c.purchased_at >= start)
    if end:
        conditions.append(fiscal.receipts.c.purchased_at < end)
    where = and_(*conditions)
    by_state = conn.execute(
        select(
            fiscal.receipts.c.reliability_state,
            func.count(func.distinct(fiscal.receipts.c.id)),
            func.count(fiscal.receipt_lines.c.id),
        )
        .select_from(fiscal.receipts.outerjoin(fiscal.receipt_lines))
        .where(where)
        .group_by(fiscal.receipts.c.reliability_state)
    ).all()
    state_counts = {s: (n, lines) for s, n, lines in by_state}
    by_rule = conn.execute(
        select(
            fiscal.integrity_signals.c.rule_id,
            func.count(func.distinct(fiscal.integrity_signals.c.receipt_id)),
            func.count(),
        )
        .join(fiscal.receipts, fiscal.receipts.c.id == fiscal.integrity_signals.c.receipt_id)
        .where(where, fiscal.integrity_signals.c.resolved_at.is_(None))
        .group_by(fiscal.integrity_signals.c.rule_id)
    ).all()
    rule_counts = {r: (receipts, n) for r, receipts, n in by_rule}
    span = conn.execute(
        select(func.min(fiscal.receipts.c.purchased_at), func.max(fiscal.receipts.c.purchased_at)).where(
            where
        )
    ).one()
    kinds: dict[str, int] = dict(
        conn.execute(
            select(fiscal.receipts.c.receipt_kind, func.count())
            .where(where)
            .group_by(fiscal.receipts.c.receipt_kind)
        ).all()
    )
    return integrity_result(
        context=_context(
            conn,
            source_id,
            span[0].astimezone(TASHKENT).date() if span[0] else None,
            span[1].astimezone(TASHKENT).date() if span[1] else None,
        ),  # fmt: skip
        params={"source_id": source_id, "date_from": date_from, "date_to": date_to},
        state_counts=state_counts,
        rule_counts=rule_counts,
        kinds=kinds,
        eligible_receipts=conn.execute(
            select(func.count()).where(where, fiscal.receipts.c.eligible_for_analytics)
        ).scalar_one(),
        limitation=LIMITATIONS[source_id],
    )


def _exclusions(state_counts: dict[str, tuple[int, int]], excluded: int) -> dict[str, int]:
    """Excluded receipts by reason: each state outside analytics, and `not_a_sale` for refunds, corrections and the
    like that sit in an eligible state (only a sale yields a price)."""
    out = {s: state_counts[s][0] for s in sorted(state_counts) if s not in ELIGIBLE_STATES}
    if excluded > sum(out.values()):
        out["not_a_sale"] = excluded - sum(out.values())
    return out


def integrity_result(
    *,
    context: DataContext,
    params: dict[str, Any],
    state_counts: dict[str, tuple[int, int]],
    rule_counts: dict[str, tuple[int, int]],
    kinds: dict[str, int],
    eligible_receipts: int,
    limitation: str,
) -> AnalyticResult:
    """The integrity summary from its counts: receipts and lines per reliability state, receipts and open signals per
    rule, receipts per kind, and the receipts that enter analytics (sales in an eligible state: a refund or correction
    in state `accepted` does not). Stored receipts (integrity_summary) and the synthetic sample (demo.py) share it."""
    receipts_total = sum(n for n, _ in state_counts.values())
    eligible = eligible_receipts
    state_table = ResultTable(
        name="by_state",
        title_uz="Ishonchlilik holatlari",
        columns=[
            ResultColumn(name="state", type=ColumnType.string, role=ColumnRole.dimension, label_uz="Holat"),
            ResultColumn(
                name="eligible",
                type=ColumnType.boolean,
                role=ColumnRole.annotation,
                label_uz="Tahlilga kiradi",
            ),
            ResultColumn(
                name="receipts",
                type=ColumnType.integer,
                role=ColumnRole.measure,
                label_uz="Cheklar",
                unit="chek",
            ),
            ResultColumn(
                name="lines",
                type=ColumnType.integer,
                role=ColumnRole.measure,
                label_uz="Satrlar",
                unit="satr",
            ),
        ],  # fmt: skip
        rows=[
            [s, s in ELIGIBLE_STATES, state_counts.get(s, (0, 0))[0], state_counts.get(s, (0, 0))[1]]
            for s in RELIABILITY_STATES
        ],  # fmt: skip
        row_count=len(RELIABILITY_STATES),
    )
    rule_table = ResultTable(
        name="by_rule",
        title_uz="Ochiq yaxlitlik signallari qoida bo‘yicha",
        columns=[
            ResultColumn(name="rule_id", type=ColumnType.string, role=ColumnRole.dimension, label_uz="Qoida"),
            ResultColumn(name="title", type=ColumnType.string, role=ColumnRole.annotation, label_uz="Nomi"),
            ResultColumn(
                name="signal_class",
                type=ColumnType.string,
                role=ColumnRole.annotation,
                label_uz="Signal turi",
            ),
            ResultColumn(
                name="severity", type=ColumnType.string, role=ColumnRole.annotation, label_uz="Daraja"
            ),
            ResultColumn(
                name="receipts",
                type=ColumnType.integer,
                role=ColumnRole.measure,
                label_uz="Cheklar",
                unit="chek",
            ),
            ResultColumn(
                name="signals", type=ColumnType.integer, role=ColumnRole.measure, label_uz="Signallar"
            ),
        ],  # fmt: skip
        rows=[
            [
                r.rule_id,
                r.title,
                r.signal_class,
                r.severity,
                rule_counts.get(r.rule_id, (0, 0))[0],
                rule_counts.get(r.rule_id, (0, 0))[1],
            ]
            for r in integrity.RULES
        ],  # fmt: skip
        row_count=len(integrity.RULES),
    )
    excluded = receipts_total - eligible
    return AnalyticResult(
        kind="fiscal.integrity_summary",
        title_uz="Cheklar yaxlitligi",
        context=context,
        params=params,
        eligibility=Eligibility(
            eligible=receipts_total > 0, reasons=[] if receipts_total else ["Cheklar yo‘q."]
        ),
        tables=[state_table, rule_table],
        facts=[
            Fact(name="receipts", label_uz="Cheklar", value=receipts_total, unit="chek"),
            Fact(
                name="sale_receipts",
                label_uz="Sotuv (Xarid) cheklari",
                value=kinds.get("sale", 0),
                unit="chek",
            ),
            Fact(
                name="eligible_receipts", label_uz="Tahlilga kiradigan cheklar", value=eligible, unit="chek"
            ),
            Fact(
                name="excluded_receipts",
                label_uz="Chiqarilgan yoki kutilayotgan cheklar",
                value=excluded,
                unit="chek",
            ),
            Fact(
                name="open_signals", label_uz="Ochiq signallar", value=sum(n for _, n in rule_counts.values())
            ),
        ],  # fmt: skip
        quality=QualityReport(
            eligible_observations=eligible,
            excluded_observations=excluded,
            exclusion_reasons=_exclusions(state_counts, excluded),
            limitations=[limitation],
        ),
        method=MethodInfo(
            method_id="fiscal_integrity",
            version=integrity.MODEL_VERSION,
            description_uz=(
                "Deterministik tekshiruvlar, izchillik ziddiyatlari va statistik g‘ayrioddiylik alohida signal "
                "turlari. Holat faqat qayd etilgan o‘tishlar orqali o‘zgaradi; tahlilchi qarori asoslanishi bilan "
                "ustun turadi. Signal firibgarlik xulosasi emas."
            ),
            parameters={
                "tolerance_uzs": str(integrity.TOLERANCE),
                "min_peers": integrity.MIN_PEERS,
                "outlier_z": integrity.OUTLIER_Z,
            },  # fmt: skip
        ),
        computed_at=utcnow(),
    )


# ------------------------------------------------------------------------------------------------------ mxik
def mxik_overview(conn: Connection) -> MxikOut:
    goods = mxik.registry_products(conn)
    items = mxik.mappings(conn)
    resolver = mxik.Resolver(items)
    lines = conn.execute(
        select(fiscal.receipts.c.source_id, fiscal.receipt_lines.c.classification_code, func.count())
        .join(fiscal.receipts, fiscal.receipts.c.id == fiscal.receipt_lines.c.receipt_id)
        .group_by(fiscal.receipts.c.source_id, fiscal.receipt_lines.c.classification_code)
    ).all()
    by_mapping: Counter[str] = Counter()
    by_good: dict[str, Counter[str]] = {}
    unmapped: Counter[str] = Counter()
    exact_codes = {m.code for m in items if m.evidence.get("match") != "prefix"}
    for source_id, code, n in lines:
        pid = resolver.product_id(code)
        if pid is None:
            if code:
                unmapped[code] += n
            continue
        matched = (
            code
            if code in exact_codes
            else next(
                (
                    m.code
                    for m in sorted(items, key=lambda m: -len(m.code))
                    if code and code.startswith(m.code)
                ),
                code,
            )
        )
        by_mapping[matched or ""] += n
        by_good.setdefault(pid, Counter())[source_id] += n
    return MxikOut(
        mappings=[
            MxikMappingOut(
                code=m.code,
                match="prefix" if m.evidence.get("match") == "prefix" else "exact",
                product_id=m.product_id,
                product_label_uz=PRODUCT_LABELS.get(m.product_id, m.product_id),
                registries=goods.get(m.product_id, []),
                method=m.method,
                status=m.status,
                evidence=m.evidence,
                lines=by_mapping.get(m.code, 0),
                created_at=m.created_at,
            )
            for m in items
        ],
        goods=[
            RegistryGoodOut(
                product_id=pid,
                label_uz=PRODUCT_LABELS.get(pid, pid),
                registries=registries,
                mapped_codes=sum(1 for m in items if m.product_id == pid),
                lines=sum(by_good.get(pid, Counter()).values()),
                lines_by_source=dict(sorted(by_good.get(pid, Counter()).items())),
            )
            for pid, registries in goods.items()
        ],
        unmapped_codes=[
            {"code": c, "lines": n} for c, n in sorted(unmapped.items(), key=lambda x: (-x[1], x[0]))
        ],
    )
