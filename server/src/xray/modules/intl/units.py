"""Units as foreign sources publish them, and the conversions between a stated unit and a comparison unit.

A unit is converted only between kinds that agree (mass, volume, count). Litres and kilograms are never converted into
each other (no density is assumed), and a unit that cannot be read from the source's own text is not guessed: the row
is reported and left out.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from xray.contracts.intl import UNIT_KIND


@dataclass(frozen=True)
class StatedUnit:
    """A published price is per `quantity` × `comparison_unit` (e.g. a dozen eggs: 10 × pcs)."""

    comparison_unit: str  # kg | l | pcs
    quantity: Decimal
    label: str  # the unit text as published

    @property
    def kind(self) -> str:
        return UNIT_KIND[self.comparison_unit]


# A table-wide unit stated in the table's header ("в теңге за килограмм").
_TABLE_UNITS: tuple[tuple[re.Pattern[str], str, Decimal], ...] = (
    (re.compile(r"за\s+килограмм", re.I), "kg", Decimal(1)),
    (re.compile(r"за\s+литр", re.I), "l", Decimal(1)),
    (re.compile(r"за\s+штук", re.I), "pcs", Decimal(1)),
)

# An item's own unit, written after a comma at the end of its name; it overrides the table's unit.
_ITEM_UNITS: tuple[tuple[re.Pattern[str], str, Decimal | None, Decimal], ...] = (
    # (pattern, comparison unit, fixed quantity or None for the captured number, multiplier for the captured number)
    (re.compile(r",\s*литр\.?$", re.I), "l", Decimal(1), Decimal(1)),
    (re.compile(r",\s*десяток\.?$", re.I), "pcs", Decimal(10), Decimal(1)),
    (re.compile(r",\s*(\d+(?:[.,]\d+)?)\s*(?:грамм|г)\.?$", re.I), "kg", None, Decimal("0.001")),
    (re.compile(r",\s*(\d+(?:[.,]\d+)?)\s*(?:килограмм|кг)\.?$", re.I), "kg", None, Decimal(1)),
    (re.compile(r",\s*(\d+(?:[.,]\d+)?)\s*(?:мл|миллилитр)\.?$", re.I), "l", None, Decimal("0.001")),
)
# Names whose trailing comma part states a unit we do not convert (tonnes of coal, cubic metres of firewood, capsules,
# tablets): such an item has no comparison unit.
_UNCONVERTIBLE = re.compile(r",\s*(тонн\w*|куб\s*м\w*|\d+\s*(капсул|таблет)\w*.*|\d+\s*мг.*)$", re.I)


def table_unit(header_text: str) -> StatedUnit | None:
    for pattern, unit, quantity in _TABLE_UNITS:
        if pattern.search(header_text):
            return StatedUnit(unit, quantity, header_text.strip())
    return None


def item_unit(item: str, table: StatedUnit | None) -> StatedUnit | None:
    """The unit an item's price is stated in: its own (after a comma), else the table's; None when not readable."""
    text = item.strip()
    if _UNCONVERTIBLE.search(text):
        return None
    for pattern, unit, fixed, multiplier in _ITEM_UNITS:
        found = pattern.search(text)
        if not found:
            continue
        quantity = fixed if fixed is not None else Decimal(found.group(1).replace(",", ".")) * multiplier
        if quantity <= 0:
            return None
        return StatedUnit(unit, quantity, found.group(0).lstrip(", ").strip())
    return table


def item_key(item: str) -> str:
    """The match key of a published item: whitespace collapsed, lower-cased, ё read as е."""
    return re.sub(r"\s+", " ", item).strip().lower().replace("ё", "е")


# The unit of a domestic series (obs.price_observations.unit) -> (comparison unit, factor from a price per the
# series' unit to a price per comparison unit). A price per tonne is a price per kg × 1000.
DOMESTIC_UNITS: dict[str, tuple[str, Decimal]] = {
    "t": ("kg", Decimal("0.001")),
    "l": ("l", Decimal(1)),
    "pcs": ("pcs", Decimal(1)),
}
