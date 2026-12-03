"""Exact money. Amounts are Decimal end to end (parsing, arithmetic, storage as NUMERIC, JSON as strings). Ratios
that are statistical, not financial (median unit prices, returns) may be float; that boundary is explicit here."""

from __future__ import annotations

import re
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation

CENT = Decimal("0.01")
_SPACED = re.compile(r"^-?\d{1,3}(?:[   ]\d{3})*(?:[.,]\d+)?$")
_PLAIN = re.compile(r"^-?\d+(?:[.,]\d+)?$")


class MoneyFormatError(ValueError):
    pass


def parse_decimal(text: str | None) -> Decimal | None:
    """Parse '304 547 938.4', '15 369', '1234,56' or '1234.56'. Empty means None. Anything else raises."""
    if text is None:
        return None
    raw = text.strip()
    if raw == "":
        return None
    if not (_SPACED.match(raw) or _PLAIN.match(raw)):
        raise MoneyFormatError(f"not a decimal amount: {raw!r}")
    cleaned = raw.replace(" ", "").replace(" ", "").replace(" ", "").replace(",", ".")
    try:
        return Decimal(cleaned)
    except InvalidOperation as exc:  # pragma: no cover - guarded by the regexes
        raise MoneyFormatError(f"not a decimal amount: {raw!r}") from exc


def quantize_money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_EVEN)


def safe_ratio(numerator: Decimal, denominator: Decimal, places: str = "0.0001") -> Decimal | None:
    if denominator == 0:
        return None
    return (numerator / denominator).quantize(Decimal(places), rounding=ROUND_HALF_EVEN)


def to_str(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")
