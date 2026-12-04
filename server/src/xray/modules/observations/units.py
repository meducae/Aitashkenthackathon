"""Published units for display (directive 14 §4: preserve source-specific units; directive 12 §5.3).

Retail statistics publish per kilogram, litre or 10 pieces; the snapshot stores each product in its catalogue unit
(sugar and beef per tonne, eggs per piece), and every engine computes on those stored values. Screens show a retail key
in the unit its source published, converted here by an exact factor, so one series reads the same on every surface:
12 211 so‘m/kg for SIAT sugar (stored 12 211 000 so‘m/t), 13 014,6 so‘m/10 dona for narx.stat.uz eggs (stored per piece).
Exchange keys keep their own unit. Stored values never change.

Every surface that shows retail values uses `published_units` and `to_published`; nothing converts on its own."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

import duckdb


@dataclass(frozen=True)
class PublishedUnit:
    unit: str  # unit code shown: kg, 10pcs
    label: str  # "so‘m/kg", "so‘m/10 dona"
    factor: Decimal  # shown value = stored value × factor (exact)


# (stored unit, the source's own unit text in ref.series.unit) -> what a screen shows. Only exact, published
# relationships; a pair not listed is shown as stored.
PUBLISHED: dict[tuple[str, str], PublishedUnit] = {
    ("t", "so‘m/kg"): PublishedUnit("kg", "so‘m/kg", Decimal("0.001")),
    ("pcs", "so‘m (10 dona)"): PublishedUnit("10pcs", "so‘m/10 dona", Decimal(10)),
    ("pcs", "so‘m/10 dona"): PublishedUnit("10pcs", "so‘m/10 dona", Decimal(10)),
}


def published_units(
    con: duckdb.DuckDBPyConnection, dataset_ids: list[str]
) -> dict[tuple[str, str], PublishedUnit]:
    """(dataset_id, product_key) -> the published unit, for retail keys whose source states one unit that differs
    from the stored one."""
    if not dataset_ids:
        return {}
    rows = con.execute(
        f"""SELECT p.dataset_id, p.product_key, list(DISTINCT p.unit), list(DISTINCT rs.unit)
            FROM obs.price_observations p
            JOIN ref.observations r ON r._file_id = p._file_id AND r._line = p._line
            JOIN ref.series rs ON rs.series_id = r.series_id
            WHERE p.market_type = 'retail' AND p.dataset_id IN ({", ".join("?" * len(dataset_ids))})
            GROUP BY 1, 2""",
        list(dataset_ids),
    ).fetchall()
    out: dict[tuple[str, str], PublishedUnit] = {}
    for dataset_id, key, stored, published in rows:
        if len(stored) == 1 and len(published) == 1 and (stored[0], published[0]) in PUBLISHED:
            out[(dataset_id, key)] = PUBLISHED[(stored[0], published[0])]
    return out


def to_published(value: Decimal | None, unit: PublishedUnit | None) -> Decimal | None:
    if value is None or unit is None:
        return value
    return (Decimal(value) * unit.factor).normalize()
