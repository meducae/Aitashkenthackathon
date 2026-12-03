"""Receipt integrity engine (version below): deterministic validation, consistency conflicts and statistical
anomalies, kept as separate signal classes, and the reliability state that follows from them.

Signals are reasons for review, never findings of fraud. A cashback status cannot change a receipt's state (cashback
data is not stored at all). An unusual price on an otherwise valid receipt stays eligible with a limitation, so the
sensitivity view (/fiscal/impact) can show results with and without it.

State, in order of precedence:
  1. an analyst's latest review decision (unless it is `restore`) sets the state, with its rationale. A manual
     transcription is at best accepted_with_limitations: `accept` on it gives accepted_with_limitations;
  2. a correction of the receipt -> corrected; refunds covering its total -> reversed;
  3. a high-severity validation failure -> rejected;
  4. a medium validation failure, or a medium/high consistency conflict -> quarantined;
  5. any other signal, a partial refund, or a manual transcription (public receipt check) -> accepted_with_limitations;
  6. a valid verification by an authority lookup or fiscal-sign check -> verified;
  7. otherwise accepted.
A receipt's lines enter market analytics only when it is a sale (Xarid) in an eligible state.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from xray.db.schema.fiscal import ELIGIBLE_STATES
from xray.modules.fiscal.canon import CENT, PRICE_KIND, normalize_unit

MODEL_VERSION = "fiscal-integrity-1"
TOLERANCE = Decimal(1)  # so'm: printed amounts are rounded per line, so sums may differ by rounding
FUTURE_SLACK = timedelta(minutes=10)
MIN_PEERS = 8  # observations of one product and unit before a statistical rule speaks
OUTLIER_Z = 5.0
MAD_SCALE = 1.4826
QUANTITY_RATIO = 50


@dataclass(frozen=True)
class Rule:
    rule_id: str
    signal_class: str  # validation_failure | consistency_conflict | statistical_anomaly
    severity: str  # info | low | medium | high
    title: str
    description: str
    params: dict[str, Any] = field(default_factory=dict)


RULES: tuple[Rule, ...] = (
    Rule("FV01", "validation_failure", "high", "Miqdor noto‘g‘ri",
         "Sotuv satrida miqdor nol yoki manfiy."),
    Rule("FV02", "validation_failure", "high", "Summa noto‘g‘ri",
         "Sotuv satri summasi yoki chek jami nol yoki manfiy."),
    Rule("FV03", "validation_failure", "medium", "Satr arifmetikasi",
         "Miqdor × berilgan birlik narxi satr summasiga teng emas.", {"tolerance_uzs": "1"}),
    Rule("FV04", "validation_failure", "medium", "Chek jami",
         "Satr summalari yig‘indisi JAMI ga teng emas.", {"tolerance_uzs": "1"}),
    Rule("FV05", "validation_failure", "low", "To‘lovlar mosligi",
         "Naqd, plastik va boshqa to‘lovlar JAMI dan chegirmalar ayirilganiga teng emas.", {"tolerance_uzs": "1"}),
    Rule("FV06", "validation_failure", "medium", "Chegirma summadan katta",
         "Satr chegirmasi satr summasidan yoki chek chegirmasi jami summadan katta."),
    Rule("FV07", "validation_failure", "low", "Pul aniqligi",
         "Summalar tiyindan (2 xona) yoki miqdor 3 xonadan ortiq aniqlikda berilgan."),
    Rule("FV08", "validation_failure", "high", "Vaqt kelajakda",
         "Chek vaqti qabul qilingan vaqtdan keyin.", {"slack_minutes": 10}),
    Rule("FV09", "validation_failure", "medium", "O‘lchov birligi noma’lum",
         "Birlik dona, kg, g, l, ml, m dan biriga keltirilmaydi; narx boshqa birlik narxlari bilan "
         "solishtirilmaydi."),
    Rule("FV10", "validation_failure", "low", "QQS mos emas",
         "Berilgan QQS summasi berilgan stavka bo‘yicha summa ichidagi ulushga (summa × s / (100 + s)) teng emas. "
         "Stavka faqat yozuvning o‘zidan olinadi.", {"tolerance_uzs": "1"}),
    Rule("FV11", "validation_failure", "low", "MXIK kodi shakli",
         "MXIK kodi faqat raqamlardan iborat emas."),
    Rule("FV12", "validation_failure", "high", "Havola bilan mos emas",
         "Chek vaqti QR havoladagi vaqtdan bir daqiqadan ko‘proq farq qiladi."),
    Rule("FC01", "consistency_conflict", "medium", "Qayta yetkazishda boshqa mazmun",
         "Bir xil (FM, chek raqami, fiskal belgi) boshqa mazmun bilan qayta kelgan; asl yozuv saqlangan."),
    Rule("FC02", "consistency_conflict", "high", "Bir FM va raqam, boshqa fiskal belgi",
         "Bir manbada bir xil FM va chek raqami turli fiskal belgilar bilan uchragan."),
    Rule("FC03", "consistency_conflict", "medium", "FM ikki sotuvchida",
         "Bir fiskal modul ikki turli sotuvchi (STIR) cheklarida uchragan."),
    Rule("FC04", "consistency_conflict", "medium", "Qaytarish asl chekdan katta",
         "Qaytarish cheklari yig‘indisi asl chek jamidan katta."),
    Rule("FC05", "consistency_conflict", "low", "Asl chek topilmadi",
         "Qaytarish yoki tuzatish cheki ko‘rsatgan asl chek bu manbada yo‘q."),
    Rule("FS01", "statistical_anomaly", "medium", "Narx odatiydan uzoq",
         "Birlik narxi shu MXIK va birlik bo‘yicha boshqa satrlar medianasidan 5 robust z dan uzoq "
         "(MAD × 1.4826). Bu xato emas, tekshirish uchun belgi.", {"min_peers": MIN_PEERS, "z": OUTLIER_Z}),
    Rule("FS02", "statistical_anomaly", "low", "Miqdor odatiydan katta",
         "Miqdor shu MXIK va birlik bo‘yicha median miqdordan 50 baravar katta.",
         {"min_peers": MIN_PEERS, "ratio": QUANTITY_RATIO}),
)  # fmt: skip
RULES_BY_ID = {r.rule_id: r for r in RULES}
STICKY = frozenset({"FC01"})  # recorded when it happens; not recomputed from the stored state


@dataclass
class EvalLine:
    id: UUID
    line_no: int
    classification_code: str | None
    product_name: str
    quantity: Decimal
    unit: str
    unit_price: Decimal
    unit_price_given: Decimal | None
    line_amount: Decimal
    discount: Decimal
    vat_rate: Decimal | None
    vat_amount: Decimal | None


@dataclass
class EvalReceipt:
    id: UUID
    source_id: str
    fiscal_module_id: str
    receipt_number: str
    fiscal_sign: str
    receipt_kind: str
    purchased_at: datetime
    received_at: datetime
    merchant_id: UUID
    total_amount: Decimal
    discount_amount: Decimal
    payments: dict[str, Decimal | None]
    original: tuple[str, str, str] | None
    lines: list[EvalLine]
    link_issued_at: datetime | None = None
    manual: bool = False  # transcribed by an analyst (public receipt check)
    authority_verified: bool = False
    corrected_by: list[UUID] = field(default_factory=list)
    refunded_amount: Decimal = Decimal(0)
    raw_precision: bool = False  # the delivered record had more than 2 / 3 decimals somewhere


@dataclass(frozen=True)
class Signal:
    receipt_id: UUID
    line_id: UUID | None
    rule_id: str
    reason_code: str
    details: dict[str, Any]

    @property
    def key(self) -> tuple[UUID, UUID | None, str, str]:
        return (self.receipt_id, self.line_id, self.rule_id, self.reason_code)


def _s(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def receipt_signals(r: EvalReceipt) -> list[Signal]:
    """Deterministic validation of one receipt."""
    out: list[Signal] = []

    def add(rule: str, reason: str, line: EvalLine | None = None, **details: Any) -> None:
        out.append(Signal(r.id, line.id if line else None, rule, reason, details))

    sale = r.receipt_kind == PRICE_KIND
    if r.total_amount <= 0 and sale:
        add("FV02", "total_not_positive", total=_s(r.total_amount))
    line_sum = Decimal(0)
    line_discounts = Decimal(0)
    for line in r.lines:
        line_sum += line.line_amount
        line_discounts += line.discount
        if line.quantity <= 0:
            add("FV01", "quantity_not_positive", line, quantity=_s(line.quantity))
        if sale and line.line_amount <= 0:
            add("FV02", "line_amount_not_positive", line, line_amount=_s(line.line_amount))
        if line.unit_price_given is not None and line.quantity > 0:
            expected = line.quantity * line.unit_price_given
            if abs(expected - line.line_amount) > TOLERANCE:
                add("FV03", "qty_times_price", line, quantity=_s(line.quantity),
                    unit_price=_s(line.unit_price_given), line_amount=_s(line.line_amount))  # fmt: skip
        if line.discount < 0 or line.discount > line.line_amount > 0:
            add(
                "FV06",
                "line_discount_exceeds",
                line,
                discount=_s(line.discount),
                line_amount=_s(line.line_amount),
            )
        if normalize_unit(line.unit) is None:
            add("FV09", "unit_unknown", line, unit=line.unit)
        if line.vat_rate is not None and line.vat_amount is not None and line.vat_rate >= 0:
            expected_vat = line.line_amount * line.vat_rate / (Decimal(100) + line.vat_rate)
            if abs(expected_vat - line.vat_amount) > TOLERANCE:
                add("FV10", "vat_included_share", line, rate=_s(line.vat_rate),
                    vat_amount=_s(line.vat_amount), expected=_s(expected_vat.quantize(CENT)))  # fmt: skip
        if line.classification_code and not line.classification_code.isdigit():
            add("FV11", "mxik_not_digits", line, code=line.classification_code[:40])
    if r.lines and abs(line_sum - r.total_amount) > TOLERANCE:
        add("FV04", "lines_sum_differs", lines_sum=_s(line_sum), total=_s(r.total_amount))
    if r.discount_amount < 0 or (r.total_amount > 0 and r.discount_amount > r.total_amount):
        add("FV06", "receipt_discount_exceeds", discount=_s(r.discount_amount), total=_s(r.total_amount))
    paid = [v for v in r.payments.values() if v is not None]
    if paid:
        payable = r.total_amount - line_discounts - r.discount_amount
        if abs(sum(paid, Decimal(0)) - payable) > TOLERANCE:
            add("FV05", "payments_differ", payments=_s(sum(paid, Decimal(0))), payable=_s(payable))
    if r.raw_precision:
        add("FV07", "precision")
    if r.purchased_at > r.received_at + FUTURE_SLACK:
        add(
            "FV08",
            "after_receipt",
            purchased_at=r.purchased_at.isoformat(),
            received_at=r.received_at.isoformat(),
        )
    if r.link_issued_at is not None and abs(r.purchased_at - r.link_issued_at) > timedelta(minutes=1):
        add("FV12", "link_time_differs", purchased_at=r.purchased_at.isoformat(),
            link_time=r.link_issued_at.isoformat())  # fmt: skip
    return out


def cross_signals(receipts: list[EvalReceipt]) -> list[Signal]:
    """Consistency across the receipts of one source."""
    out: list[Signal] = []
    by_fm_no: dict[tuple[str, str], list[EvalReceipt]] = defaultdict(list)
    merchants_by_fm: dict[str, set[UUID]] = defaultdict(set)
    by_identity = {(r.fiscal_module_id.upper(), r.receipt_number, r.fiscal_sign): r for r in receipts}
    refunds: dict[UUID, list[EvalReceipt]] = defaultdict(list)
    for r in receipts:
        by_fm_no[(r.fiscal_module_id.upper(), r.receipt_number)].append(r)
        merchants_by_fm[r.fiscal_module_id.upper()].add(r.merchant_id)
        if r.original is not None:
            target = by_identity.get((r.original[0].upper(), r.original[1], r.original[2]))
            if target is None:
                out.append(Signal(r.id, None, "FC05", "original_missing", {"original": list(r.original)}))
            elif r.receipt_kind == "refund":
                refunds[target.id].append(r)
    for group in by_fm_no.values():
        signs = sorted({r.fiscal_sign for r in group})
        if len(signs) > 1:
            for r in group:
                out.append(Signal(r.id, None, "FC02", "sign_differs", {"fiscal_signs": len(signs)}))
    for r in receipts:
        if len(merchants_by_fm[r.fiscal_module_id.upper()]) > 1:
            out.append(Signal(r.id, None, "FC03", "fm_two_merchants", {"merchants": 2}))
    by_id = {r.id: r for r in receipts}
    for original_id, items in refunds.items():
        total = sum((x.total_amount for x in items), Decimal(0))
        original = by_id[original_id]
        if total > original.total_amount + TOLERANCE:
            for x in items:
                out.append(Signal(x.id, None, "FC04", "refunds_exceed",
                                  {"refunds": _s(total), "original_total": _s(original.total_amount)}))  # fmt: skip
    return out


def link_refunds(receipts: list[EvalReceipt]) -> None:
    """Fill corrected_by and refunded_amount on originals from the refund and correction receipts of the source."""
    by_identity = {(r.fiscal_module_id.upper(), r.receipt_number, r.fiscal_sign): r for r in receipts}
    for r in receipts:
        r.corrected_by = []
        r.refunded_amount = Decimal(0)
    for r in receipts:
        if r.original is None:
            continue
        target = by_identity.get((r.original[0].upper(), r.original[1], r.original[2]))
        if target is None:
            continue
        if r.receipt_kind == "correction":
            target.corrected_by.append(r.id)
        elif r.receipt_kind == "refund":
            target.refunded_amount += r.total_amount


def _peer_key(line: EvalLine) -> tuple[str, str] | None:
    unit = normalize_unit(line.unit)
    if unit is None or not line.classification_code:
        return None
    return (line.classification_code, unit[0])


def statistical_signals(receipts: list[EvalReceipt], valid: set[UUID]) -> list[Signal]:
    """Robust outliers among sale lines of receipts without validation failures (one source, so one data class)."""
    out: list[Signal] = []
    groups: dict[tuple[str, str], list[tuple[EvalReceipt, EvalLine, float, float]]] = defaultdict(list)
    for r in receipts:
        if r.receipt_kind != PRICE_KIND or r.id not in valid:
            continue
        for line in r.lines:
            key = _peer_key(line)
            unit = normalize_unit(line.unit)
            if key is None or unit is None or line.quantity <= 0:
                continue
            per_norm = float(line.unit_price / unit[1])
            groups[key].append((r, line, per_norm, float(line.quantity * unit[1])))
    for (code, unit_norm), items in sorted(groups.items()):
        if len(items) < MIN_PEERS or len({r.id for r, *_ in items}) < 2:
            continue
        prices = [p for *_, p, _ in items]
        med = statistics.median(prices)
        mad = statistics.median(abs(p - med) for p in prices)
        quantities = [q for *_, q in items]
        q_med = statistics.median(quantities)
        for r, line, price, qty in items:
            if mad > 0:
                z = abs(price - med) / (MAD_SCALE * mad)
                if z > OUTLIER_Z:
                    out.append(Signal(r.id, line.id, "FS01", "price_robust_z",
                                      {"code": code, "unit": unit_norm, "z": round(z, 2), "median": round(med, 4),
                                       "mad": round(mad, 4), "peers": len(items)}))  # fmt: skip
            if q_med > 0 and qty >= QUANTITY_RATIO * q_med:
                out.append(Signal(r.id, line.id, "FS02", "quantity_ratio",
                                  {"code": code, "unit": unit_norm, "ratio": round(qty / q_med, 1),
                                   "peers": len(items)}))  # fmt: skip
    return out


def evaluate(receipts: list[EvalReceipt]) -> list[Signal]:
    """Every recomputable signal for the receipts of one source (sticky signals are kept by the store)."""
    link_refunds(receipts)
    signals: list[Signal] = []
    for r in receipts:
        signals.extend(receipt_signals(r))
    signals.extend(cross_signals(receipts))
    failed = {s.receipt_id for s in signals if RULES_BY_ID[s.rule_id].signal_class == "validation_failure"}
    signals.extend(statistical_signals(receipts, {r.id for r in receipts} - failed))
    return signals


DECISION_STATE = {
    "accept": "accepted",
    "accept_with_limitations": "accepted_with_limitations",
    "quarantine": "quarantined",
    "reject": "rejected",
}


def state_for(r: EvalReceipt, signals: list[Signal], decision: str | None) -> tuple[str, str]:
    """(reliability state, reason code) by the precedence in the module docstring."""
    if decision and decision != "restore":
        state = DECISION_STATE[decision]
        if r.manual and state == "accepted":  # a transcription is never more than accepted_with_limitations
            return "accepted_with_limitations", "review_accept_manual"
        return state, f"review_{decision}"
    if r.corrected_by:
        return "corrected", "corrected_by_receipt"
    if r.receipt_kind == "sale" and r.refunded_amount > 0 and r.refunded_amount + TOLERANCE >= r.total_amount:
        return "reversed", "refunded_in_full"
    rules = [RULES_BY_ID[s.rule_id] for s in signals]
    if any(x.signal_class == "validation_failure" and x.severity == "high" for x in rules):
        return "rejected", "validation_high"
    if any(
        (x.signal_class == "validation_failure" and x.severity == "medium")
        or (x.signal_class == "consistency_conflict" and x.severity in ("medium", "high"))
        for x in rules
    ):
        return "quarantined", "validation_or_conflict"
    if rules:
        return "accepted_with_limitations", "signals_low"
    if r.refunded_amount > 0:
        return "accepted_with_limitations", "partially_refunded"
    if r.manual:
        return "accepted_with_limitations", "manual_transcription"
    if r.authority_verified:
        return "verified", "authority_verified"
    return "accepted", "no_signals"


def eligible(state: str, receipt_kind: str) -> bool:
    return receipt_kind == PRICE_KIND and state in ELIGIBLE_STATES
