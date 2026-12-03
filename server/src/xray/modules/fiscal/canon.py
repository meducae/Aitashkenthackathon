"""The canonical receipt model both input paths produce, and the derivations every receipt gets the same way.

Fields follow the receipt layout (the DSX explainer image provided by the user on 2026-12-02 is used as a field
reference only; none of its values is data):
  receipt  fiscal module (FM raqami / the QR link's `t`), receipt number (Chek raqami), fiscal sign (Fiskal belgi),
           receipt kind (Xarid sale, Qaytarish refund, Bo'nak advance, Kredit credit, correction), timestamp, seller
           TIN (STIR, or JSHSHIR for an individual entrepreneur), branch, region, totals (JAMI, VAT included in it),
           receipt-level discount (Diskont + Chegirma), payments (Naqd, Plastik, other). The change given back (Qaytim)
           is not a price and is not stored. The cashier's name is never read.
  line     MXIK code, GTIN (ShT kod), name, quantity, unit, printed line amount (the line total, VAT included), line
           discount, VAT rate and amount when printed, the committent's TIN (Komitent STIRi) for commission goods.

Derivations:
  * list unit price = line amount / quantity, rounded half-even to the tiyin (a given unit price is only checked).
  * effective unit price = (line amount - line discount - allocated receipt discount) / quantity. The receipt-level
    discount is allocated to lines pro rata to their amounts after line discounts, rounded half-even to the tiyin;
    the rounding remainder goes to the line with the largest amount (lowest line number on ties).
  * TINs and claimant ids are replaced by keyed pseudonyms (HMAC-SHA256 with XRAY_PSEUDONYM_KEY) before anything is
    stored; a 14-digit TIN is a JSHSHIR, a personal identifier, so its seller is an individual entrepreneur.
  * identity: (fiscal module, receipt number, fiscal sign). Re-deliveries of the same identity are observations of
    one receipt and never multiply it.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from xray.core.ids import pseudonym, stable_key

CENT = Decimal("0.01")
RECEIPT_KINDS = ("sale", "refund", "advance", "credit", "correction")
SELLER_KINDS = ("legal_entity", "individual_entrepreneur", "unknown")
PRICE_KIND = "sale"  # only a sale (Xarid) yields a price observation

# Units printed on receipts -> (normalized unit of the snapshot contract, factor from the printed unit).
UNITS: dict[str, tuple[str, Decimal]] = {
    "dona": ("pcs", Decimal(1)),
    "d": ("pcs", Decimal(1)),
    "шт": ("pcs", Decimal(1)),
    "штука": ("pcs", Decimal(1)),
    "pcs": ("pcs", Decimal(1)),
    "kg": ("t", Decimal("0.001")),
    "кг": ("t", Decimal("0.001")),
    "килограмм": ("t", Decimal("0.001")),
    "kilogramm": ("t", Decimal("0.001")),
    "g": ("t", Decimal("0.000001")),
    "gr": ("t", Decimal("0.000001")),
    "г": ("t", Decimal("0.000001")),
    "гр": ("t", Decimal("0.000001")),
    "gramm": ("t", Decimal("0.000001")),
    "t": ("t", Decimal(1)),
    "tonna": ("t", Decimal(1)),
    "l": ("l", Decimal(1)),
    "л": ("l", Decimal(1)),
    "litr": ("l", Decimal(1)),
    "литр": ("l", Decimal(1)),
    "ml": ("l", Decimal("0.001")),
    "мл": ("l", Decimal("0.001")),
    "m": ("m", Decimal(1)),
    "м": ("m", Decimal(1)),
}
TIN = re.compile(r"^\d{9}$|^\d{14}$")


def unit_key(text: str) -> str:
    return text.strip().lower().rstrip(".").strip()


def normalize_unit(text: str) -> tuple[str, Decimal] | None:
    return UNITS.get(unit_key(text))


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_EVEN)


def has_more_than_cents(value: Decimal) -> bool:
    return value != value.quantize(CENT)


def merchant_pseudonym(key: bytes, tin: str) -> str:
    """Seller and committent TINs share one namespace, so a firm has one code in both roles."""
    return pseudonym(key, "merchant_tin", tin)


def merchant_code(tin_pseudonym: str) -> str:
    """The code shown for a merchant (M- + 8 hex of its keyed pseudonym), like the registry's S- codes."""
    return "M-" + tin_pseudonym.split("_", 1)[-1][:8]


def claimant_pseudonym(key: bytes, claimant_id: str) -> str:
    return pseudonym(key, "claimant", claimant_id)


def seller_kind_for(tin: str, declared: str | None) -> tuple[str, str | None]:
    """(seller kind, error) for a TIN. A 14-digit TIN is a JSHSHIR (personal ID): an individual entrepreneur."""
    if len(tin) == 14:
        if declared == "legal_entity":
            return "individual_entrepreneur", "14 xonali STIR (JSHSHIR) yuridik shaxsga tegishli bo‘lolmaydi"
        return "individual_entrepreneur", None
    return (declared if declared in SELLER_KINDS else "unknown"), None


@dataclass
class CanonLine:
    line_no: int
    product_name: str
    quantity: Decimal
    unit: str
    line_amount: Decimal  # printed amount: the line total, VAT included
    discount: Decimal = Decimal(0)  # line-level discount
    unit_price_given: Decimal | None = None
    classification_code: str | None = None  # MXIK
    gtin: str | None = None
    vat_rate: Decimal | None = None  # percent, as printed or exported
    vat_amount: Decimal | None = None
    committent_pseudonym: str | None = None
    source_line: int | None = None

    @property
    def unit_price(self) -> Decimal:
        if self.unit_price_given is not None:
            return money(self.unit_price_given)
        return money(self.line_amount / self.quantity) if self.quantity > 0 else Decimal(0)

    def canonical(self) -> dict[str, Any]:
        return {
            "line_no": self.line_no,
            "product_name": self.product_name,
            "quantity": str(self.quantity),
            "unit": self.unit,
            "line_amount": str(self.line_amount),
            "discount": str(self.discount),
            "unit_price_given": None if self.unit_price_given is None else str(self.unit_price_given),
            "classification_code": self.classification_code,
            "gtin": self.gtin,
            "vat_rate": None if self.vat_rate is None else str(self.vat_rate),
            "vat_amount": None if self.vat_amount is None else str(self.vat_amount),
            "committent": self.committent_pseudonym,
        }


@dataclass
class CanonReceipt:
    record_ref: str  # line number of the record (or of its first line) in the delivered file
    fiscal_module_id: str
    receipt_number: str
    fiscal_sign: str
    receipt_kind: str
    purchased_at: datetime  # timezone-aware
    merchant_pseudonym: str
    seller_kind: str
    total_amount: Decimal  # JAMI: the sum of the printed line amounts
    discount_amount: Decimal = Decimal(0)  # receipt-level Diskont + Chegirma
    vat_amount: Decimal | None = None
    cash_amount: Decimal | None = None
    card_amount: Decimal | None = None
    other_amount: Decimal | None = None
    branch_code: str | None = None
    region_id: str | None = None
    district: str | None = None
    original: tuple[str, str, str] | None = (
        None  # (fm, number, fiscal sign) of the receipt a refund/correction targets
    )
    lines: list[CanonLine] = field(default_factory=list)
    evidence: dict[str, Any] = field(
        default_factory=dict
    )  # receipt link, evidence file, attestation (path b)

    @property
    def identity_key(self) -> str:
        return identity_key(self.fiscal_module_id, self.receipt_number, self.fiscal_sign)

    def canonical(self) -> dict[str, Any]:
        """Everything that defines the receipt's content (the payload hash covers exactly this)."""
        return {
            "fiscal_module_id": self.fiscal_module_id,
            "receipt_number": self.receipt_number,
            "fiscal_sign": self.fiscal_sign,
            "receipt_kind": self.receipt_kind,
            "purchased_at": self.purchased_at.isoformat(),
            "merchant": self.merchant_pseudonym,
            "seller_kind": self.seller_kind,
            "total_amount": str(self.total_amount),
            "discount_amount": str(self.discount_amount),
            "vat_amount": None if self.vat_amount is None else str(self.vat_amount),
            "cash_amount": None if self.cash_amount is None else str(self.cash_amount),
            "card_amount": None if self.card_amount is None else str(self.card_amount),
            "other_amount": None if self.other_amount is None else str(self.other_amount),
            "branch_code": self.branch_code,
            "region_id": self.region_id,
            "district": self.district,
            "original": list(self.original) if self.original else None,
            "lines": [line.canonical() for line in sorted(self.lines, key=lambda x: x.line_no)],
        }

    def payload_hash(self) -> str:
        blob = json.dumps(self.canonical(), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    def raw(self) -> dict[str, Any]:
        """The record as stored in receipt_observations.raw: canonical content (pseudonyms only) plus evidence."""
        return {**self.canonical(), **({"evidence": self.evidence} if self.evidence else {})}


def _opt(value: Any) -> Decimal | None:
    return None if value is None else Decimal(value)


def line_from_raw(d: dict[str, Any], source_line: int | None = None) -> CanonLine:
    """The inverse of CanonLine.canonical()."""
    return CanonLine(
        line_no=int(d["line_no"]),
        product_name=d["product_name"],
        quantity=Decimal(d["quantity"]),
        unit=d["unit"],
        line_amount=Decimal(d["line_amount"]),
        discount=Decimal(d["discount"]),
        unit_price_given=_opt(d.get("unit_price_given")),
        classification_code=d.get("classification_code"),
        gtin=d.get("gtin"),
        vat_rate=_opt(d.get("vat_rate")),
        vat_amount=_opt(d.get("vat_amount")),
        committent_pseudonym=d.get("committent"),
        source_line=source_line,
    )


def receipt_from_raw(
    d: dict[str, Any], record_ref: str, line_refs: list[int | None] | None = None
) -> CanonReceipt:
    """The inverse of CanonReceipt.raw(): the same content and payload hash."""
    refs = line_refs or []
    lines = d.get("lines", [])
    original = d.get("original")
    return CanonReceipt(
        record_ref=record_ref,
        fiscal_module_id=d["fiscal_module_id"],
        receipt_number=d["receipt_number"],
        fiscal_sign=d["fiscal_sign"],
        receipt_kind=d["receipt_kind"],
        purchased_at=datetime.fromisoformat(d["purchased_at"]),
        merchant_pseudonym=d["merchant"],
        seller_kind=d["seller_kind"],
        total_amount=Decimal(d["total_amount"]),
        discount_amount=Decimal(d["discount_amount"]),
        vat_amount=_opt(d.get("vat_amount")),
        cash_amount=_opt(d.get("cash_amount")),
        card_amount=_opt(d.get("card_amount")),
        other_amount=_opt(d.get("other_amount")),
        branch_code=d.get("branch_code"),
        region_id=d.get("region_id"),
        district=d.get("district"),
        original=(original[0], original[1], original[2]) if original else None,
        lines=[line_from_raw(x, refs[i] if i < len(refs) else None) for i, x in enumerate(lines)],
        evidence=dict(d.get("evidence") or {}),
    )


def identity_key(fiscal_module_id: str, receipt_number: str, fiscal_sign: str) -> str:
    return stable_key("fiscal", fiscal_module_id.strip().upper(), receipt_number.strip(), fiscal_sign.strip())


def allocate_discount(amounts: list[Decimal], discount: Decimal) -> list[Decimal]:
    """Pro-rata allocation of a receipt-level discount over line amounts (after line discounts), half-even to the
    tiyin; the remainder goes to the largest line (the first one on ties). Sums exactly to `discount`."""
    if not amounts:
        return []
    total = sum(amounts, Decimal(0))
    if discount == 0 or total <= 0:
        return [Decimal(0) for _ in amounts]
    shares = [money(discount * a / total) for a in amounts]
    remainder = discount - sum(shares, Decimal(0))
    if remainder:
        largest = max(range(len(amounts)), key=lambda i: (amounts[i], -i))
        shares[largest] += remainder
    return shares


def effective_unit_prices(receipt: CanonReceipt) -> dict[int, Decimal]:
    """Line number -> effective unit price after the line discount and the allocated receipt discount."""
    ordered = sorted(receipt.lines, key=lambda x: x.line_no)
    net = [line.line_amount - line.discount for line in ordered]
    shares = allocate_discount(net, receipt.discount_amount)
    return {
        line.line_no: (money((n - s) / line.quantity) if line.quantity > 0 else Decimal(0))
        for line, n, s in zip(ordered, net, shares, strict=True)
    }
