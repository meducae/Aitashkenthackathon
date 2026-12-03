"""GTIN (GS1 barcode) validation: the only identifier that makes two retailers' products the same product.

A GTIN is exact identity only when it is well formed (8, 12, 13 or 14 digits), its GS1 check digit is right, and it
is outside the restricted-circulation ranges, whose numbers a retailer assigns itself (in-store and variable-measure
items, coupons, refund receipts) and which therefore mean different things in different shops. The identity form is
the 14-digit GTIN (left-padded with zeros), so a GTIN-13 and its GTIN-14 form are one product.

The GS1 prefix 952 is reserved for demonstrations and examples of the GS1 system: the synthetic demo uses it, so its
numbers can never be a real product's.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from xray.contracts.retail import GtinStatus

LENGTHS = (8, 12, 13, 14)
DEMO_PREFIX = "952"  # GS1: "used for demonstrations and examples of the GS1 system"
_NON_DIGIT = re.compile(r"[\s\-.]")


@dataclass(frozen=True)
class Gtin:
    raw: str | None
    status: GtinStatus
    gtin14: str | None  # the identity form, only when status is valid

    @property
    def identity(self) -> str | None:
        return f"gtin:{self.gtin14}" if self.gtin14 else None


def check_digit(body: str) -> int:
    """GS1 mod-10 check digit of `body` (the GTIN without its last digit): weights 3, 1, 3, ... from the right."""
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return (10 - total % 10) % 10


def _restricted(gtin14: str) -> bool:
    """Restricted circulation numbers (GS1 General Specifications, prefixes of the GTIN-13 / UPC / GTIN-8 forms)."""
    if gtin14.startswith("000000"):  # a GTIN-8 inside the 14-digit form
        eight = gtin14[6:]
        if eight[0] in "02":  # GTIN-8 prefixes 0 and 2: restricted circulation
            return True
    if gtin14.startswith("00") and not gtin14.startswith("000000"):
        # UPC-A (GTIN-12): number systems 2 (variable measure) and 4 (in-store) are restricted
        upc = gtin14[2:]
        if upc[0] in "24":
            return True
    if gtin14[0] == "9":  # GTIN-14 indicator digit 9: a variable-measure trade item, not one fixed product
        return True
    thirteen = gtin14[1:]
    prefix3 = int(thirteen[:3])
    return (
        20 <= prefix3 <= 29  # 020-029 restricted circulation within a company
        or 40 <= prefix3 <= 49  # 040-049 restricted circulation within a company
        or 200 <= prefix3 <= 299  # 200-299 in-store numbers, variable-measure items
        or 980 <= prefix3 <= 999  # 980 refund receipts, 981-984 coupons, 99 coupons
    )


def parse(raw: str | None) -> Gtin:
    if raw is None or not raw.strip():
        return Gtin(None, "missing", None)
    digits = _NON_DIGIT.sub("", raw.strip())
    if not digits.isdigit() or len(digits) not in LENGTHS or not digits.strip("0"):
        return Gtin(raw, "malformed", None)
    if check_digit(digits[:-1]) != int(digits[-1]):
        return Gtin(raw, "invalid_check_digit", None)
    gtin14 = digits.zfill(14)
    if _restricted(gtin14):
        return Gtin(raw, "restricted_circulation", None)
    return Gtin(raw, "valid", gtin14)


def with_check_digit(body: str) -> str:
    """`body` followed by its check digit (the demo builds its 952 numbers this way)."""
    return f"{body}{check_digit(body)}"
