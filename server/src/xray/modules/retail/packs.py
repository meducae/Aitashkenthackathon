"""Package quantity and unit: from the export's own columns, or else read from the product's description.

The package decides comparability: a 1 kg and a 5 kg pack of the same flour are different products, and only the
unit price per normalized unit (snapshot contract: t, l, pcs) compares them. A package that cannot be read, or whose
columns and description disagree, leaves the product without a unit price: it is not comparable by unit until an
analyst resolves it. Units follow the receipts' table (xray.modules.fiscal.canon.UNITS), plus the retail spellings
"ta" and "dona" for pieces.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from xray.modules.fiscal.canon import UNITS, unit_key

RETAIL_UNITS: dict[str, tuple[str, Decimal]] = {
    **UNITS,
    "ta": ("pcs", Decimal(1)),
    "дона": ("pcs", Decimal(1)),
    "шт.": ("pcs", Decimal(1)),
    "litr": ("l", Decimal(1)),
    "kilogramm": ("t", Decimal("0.001")),
    "gramm": ("t", Decimal("0.000001")),
}
_UNIT_WORDS = sorted(RETAIL_UNITS, key=len, reverse=True)
_UNIT_ALT = "|".join(re.escape(u) for u in _UNIT_WORDS)
_NUMBER = r"\d+(?:[.,]\d+)?"
# "2x1 kg", "2 × 0,5 l", "10 dona", "900г", "1л"; a unit must end at a word boundary ("1 litr", not "1 lavash").
_PACK = re.compile(
    rf"(?:(?P<count>\d+)\s*[x×*]\s*)?(?P<qty>{_NUMBER})\s*(?P<unit>{_UNIT_ALT})(?![\w])", re.IGNORECASE
)


@dataclass(frozen=True)
class Package:
    quantity: Decimal | None  # as stated (the multipack's total when "N x Q")
    unit: str | None  # as stated
    norm_unit: str | None  # t | l | pcs | m
    norm_quantity: Decimal | None  # the package in normalized units
    origin: str  # columns | description | none
    note: str | None = None  # why the package is not usable, or a reading worth stating


def _decimal(text: str) -> Decimal | None:
    try:
        value = Decimal(text.replace(",", ".").strip())
    except InvalidOperation:
        return None
    return value if value.is_finite() and value > 0 else None


def _normalized(quantity: Decimal, unit: str) -> tuple[str, Decimal] | None:
    norm = RETAIL_UNITS.get(unit_key(unit))
    return (norm[0], quantity * norm[1]) if norm else None


def from_description(text: str) -> list[tuple[Decimal, str, int]]:
    """Every package reading in a description: (total quantity, unit, count)."""
    out = []
    for m in _PACK.finditer(text):
        qty = _decimal(m.group("qty"))
        if qty is None:
            continue
        count = int(m.group("count") or 1)
        out.append((qty * count, m.group("unit"), count))
    return out


def read(quantity: str | None, unit: str | None, description: str) -> Package:
    """The package from the columns when both are given; otherwise the single reading in the description."""
    readings = from_description(description)
    if quantity and unit:
        q = _decimal(quantity)
        norm = _normalized(q, unit) if q is not None else None
        if q is None or norm is None:
            return Package(
                q, unit, None, None, "columns", f"o‘lchov birligi yoki miqdor o‘qilmadi: {quantity} {unit}"
            )
        others = {_normalized(rq, ru) for rq, ru, _ in readings} - {None}
        if others and norm not in others:
            return Package(q, unit, None, None, "columns",
                           "qadoq ustunlari va mahsulot nomidagi qadoq mos emas")  # fmt: skip
        return Package(q, unit, norm[0], norm[1], "columns")
    distinct = {(_normalized(rq, ru), rq, ru) for rq, ru, _ in readings if _normalized(rq, ru)}
    norms = {d[0] for d in distinct}
    if len(norms) == 1:
        (norm, rq, ru), *_ = sorted(distinct, key=str)
        assert norm is not None
        multipack = next((c for _, _, c in readings if c > 1), None)
        note = f"{multipack} donali to‘plam" if multipack else None
        return Package(rq, ru, norm[0], norm[1], "description", note)
    if len(norms) > 1:
        return Package(None, None, None, None, "description", "nomda bir nechta qadoq yozilgan")
    return Package(None, None, None, None, "none", "qadoq ko‘rsatilmagan")
