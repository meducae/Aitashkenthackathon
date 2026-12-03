"""The benchmark's demo dataset `intl_demo` (README decision 53; the lead's ruling of 2026-12-03).

Where no verified foreign data exists for a product and country, the benchmark runs wholly on this dataset: a domestic
side (Tashkent city), a foreign side (one capital per country), daily exchange rates and price levels, all generated
together, class `synthetic_evaluation`, `demo=true`, badge "Namuna ma’lumot". Nothing here is read from an observed
source: the base levels below are invented round numbers, so a demo comparison never combines observed and generated
values, and no demo price is a country's actual price.

Deterministic: every random stream comes from the build's demo context (`ctx.rng(*parts)`, seeded by the build), and
the months end at `ctx.anchor` (the newest file receipt of the build's inputs), never at the clock.
"""

from __future__ import annotations

import calendar
import json
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any, Protocol

import duckdb
import numpy as np

from xray.contracts.intl import CURRENCIES, DEMO_BADGE_UZ, DEMO_DATASET
from xray.modules.intl.snapshot import ensure_tables
from xray.warehouse.build.observed import insert_rows

GENERATOR = "xray.modules.intl.demo"
GENERATOR_VERSION = "1"
SOURCE_ID = "intl_demo_generator"
MONTHS = 12
LABEL = "Xalqaro taqqoslash: namuna ma’lumot (generatsiya qilingan, haqiqiy narx emas)"
DATA_CLASS = "synthetic_evaluation"
PRICE_TYPE = "demo_average"


class DemoContext(Protocol):
    anchor: date

    def rng(self, *parts: str) -> np.random.Generator: ...


@dataclass(frozen=True)
class DemoProduct:
    product_id: str
    unit: str  # kg | l | pcs
    base_uzs: int  # invented level, so‘m per unit (not read from any source)
    seasonal: bool


# Invented base levels (round numbers), one per catalogue product the product page can show.
PRODUCTS: tuple[DemoProduct, ...] = (
    DemoProduct("sugar", "kg", 14_000, False),
    DemoProduct("flour", "kg", 7_000, False),
    DemoProduct("rice", "kg", 20_000, False),
    DemoProduct("sunflower_oil", "l", 22_000, False),
    DemoProduct("cottonseed_oil", "l", 20_000, False),
    DemoProduct("beef", "kg", 110_000, False),
    DemoProduct("mutton", "kg", 120_000, False),
    DemoProduct("poultry", "kg", 38_000, False),
    DemoProduct("eggs", "pcs", 1_500, False),
    DemoProduct("butter", "kg", 95_000, False),
    DemoProduct("milk_packaged", "l", 13_000, False),
    DemoProduct("bread", "kg", 9_000, False),
    DemoProduct("salt", "kg", 2_500, False),
    DemoProduct("potatoes", "kg", 6_000, True),
    DemoProduct("onions", "kg", 4_000, True),
    DemoProduct("carrots", "kg", 5_000, True),
    DemoProduct("cabbage", "kg", 4_000, True),
    DemoProduct("tomatoes", "kg", 12_000, True),
    DemoProduct("cucumbers", "kg", 10_000, True),
    DemoProduct("apples", "kg", 15_000, True),
    DemoProduct("lemons", "kg", 30_000, False),
)


@dataclass(frozen=True)
class DemoCountry:
    country: str
    geography_id: str
    label: str
    fx_uzs: int  # invented level of the demo exchange rate, so‘m per unit
    ppp_relative: float  # invented centre of the demo price level relative to Uzbekistan


COUNTRIES: tuple[DemoCountry, ...] = (
    DemoCountry("KZ", "kz-astana", "Astana", 25, 1.0),
    DemoCountry("KG", "kg-bishkek", "Bishkek", 150, 0.95),
    DemoCountry("RU", "ru-moskva", "Moskva", 150, 1.1),
    DemoCountry("TJ", "tj-dushanbe", "Dushanbe", 1_200, 0.9),
)
DOMESTIC = ("UZ", "toshkent_shahri", "Toshkent shahri")
PPP_UZ = 3_000.0  # invented demo price level of Uzbekistan, so‘m per international dollar
UNIT_LABEL = {"kg": "so‘m/kg (namuna)", "l": "so‘m/litr (namuna)", "pcs": "so‘m/dona (namuna)"}


def months(anchor: date, count: int = MONTHS) -> list[date]:
    """The `count` full months before the anchor's month, oldest first."""
    first = anchor.replace(day=1)
    out = []
    for _ in range(count):
        first = (first - timedelta(days=1)).replace(day=1)
        out.append(first)
    return out[::-1]


def _q(value: float, places: str = "0.01") -> Decimal:
    return Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_EVEN)


def _row(
    country: str, geo: str, label: str, period: date, product: DemoProduct, price: Decimal, line: int
) -> list[Any]:
    currency = CURRENCIES[country]
    unit_label = UNIT_LABEL[product.unit] if country == "UZ" else f"{currency}/{product.unit} (namuna)"
    return [
        DEMO_DATASET, DATA_CLASS, True, f"demo:{country}:{product.product_id}:{period.isoformat()}", country, geo,
        f"{label} ({DEMO_BADGE_UZ.lower()})", "city", period, "month", f"{product.product_id} (namuna)",
        f"demo:{product.product_id}", product.product_id, unit_label, {"kg": "mass", "l": "volume", "pcs": "count"}[product.unit],
        Decimal(1), product.unit, price, currency, PRICE_TYPE, "retail", "not_stated", None, DEMO_DATASET, line,
    ]  # fmt: skip


def write_demo(con: duckdb.DuckDBPyConnection, ctx: DemoContext) -> dict[str, Any]:
    """Write the demo rows into the `intl` tables; returns what the builder records for meta.datasets."""
    ensure_tables(con)
    periods = months(ctx.anchor)
    rows: list[list[Any]] = []
    fx_rows: list[list[Any]] = []
    ppp_rows: list[list[Any]] = []
    line = 0
    fx_level: dict[str, float] = {}
    for c in COUNTRIES:
        rng = ctx.rng("intl", "fx", c.country)
        fx_level[c.country] = c.fx_uzs * float(rng.uniform(0.97, 1.03))
        for period in periods:
            days = calendar.monthrange(period.year, period.month)[1]
            drift = 1 + 0.002 * (periods.index(period))
            for day in range(1, days + 1):
                value = fx_level[c.country] * drift * (1 + float(rng.normal(0, 0.002)))
                fx_rows.append([DEMO_DATASET, period.replace(day=day), CURRENCIES[c.country], _q(value, "0.000001"),
                                None, DEMO_DATASET])  # fmt: skip
        level = c.ppp_relative * float(ctx.rng("intl", "ppp", c.country).uniform(0.9, 1.1))
        for year in sorted({p.year for p in periods}):
            ppp_rows.append([DEMO_DATASET, True, c.country, year, PPP_UZ / fx_level[c.country] * level,
                             "demo", "Namuna narx darajasi (XTD/PPP), generatsiya qilingan", None, None, None,
                             "Namuna ma’lumot: haqiqiy XTD koeffitsienti emas."])  # fmt: skip
    for year in sorted({p.year for p in periods}):
        ppp_rows.append([DEMO_DATASET, True, "UZ", year, PPP_UZ, "demo",
                         "Namuna narx darajasi (XTD/PPP), generatsiya qilingan", None, None, None,
                         "Namuna ma’lumot: haqiqiy XTD koeffitsienti emas."])  # fmt: skip
    for product in PRODUCTS:
        rng = ctx.rng("intl", "UZ", product.product_id)
        for k, period in enumerate(periods):
            season = 1 + (0.12 * np.sin(2 * np.pi * (period.month - 3) / 12) if product.seasonal else 0.0)
            value = product.base_uzs * (1 + 0.004 * k) * season * (1 + float(rng.normal(0, 0.01)))
            line += 1
            rows.append(_row(*DOMESTIC, period, product, _q(value), line))
        for c in COUNTRIES:
            crng = ctx.rng("intl", c.country, product.product_id)
            relative = float(crng.uniform(0.75, 1.30))
            for k, period in enumerate(periods):
                season = 1 + (0.10 * np.sin(2 * np.pi * (period.month - 4) / 12) if product.seasonal else 0.0)
                uzs = (
                    product.base_uzs
                    * relative
                    * (1 + 0.003 * k)
                    * season
                    * (1 + float(crng.normal(0, 0.012)))
                )
                line += 1
                rows.append(_row(c.country, c.geography_id, c.label, period, product, _q(uzs / fx_level[c.country]),
                                 line))  # fmt: skip
    insert_rows(con, "intl.price_observations", rows)
    insert_rows(con, "intl.fx_rates", fx_rows)
    insert_rows(con, "intl.ppp_factors", ppp_rows)
    geographies = [
        {"country": "UZ", "geography_id": DOMESTIC[1], "label": DOMESTIC[2], "level": "city", "role": "domestic",
         "reason_uz": "Namuna ma’lumot: ichki tomon."},
        *[{"country": c.country, "geography_id": c.geography_id, "label": c.label, "level": "city", "role": "capital",
           "reason_uz": "Namuna ma’lumot: poytaxt."} for c in COUNTRIES],
    ]  # fmt: skip
    notes = [
        "Namuna ma’lumot: barcha narxlar, kurslar va narx darajalari generatsiya qilingan; hech biri haqiqiy narx emas.",
        "Asosiy darajalar o‘ylab topilgan yaxlit sonlar; kuzatilgan manbadan o‘qilmagan.",
        f"Generator {GENERATOR} v{GENERATOR_VERSION}; oylar {periods[0]:%m.%Y}–{periods[-1]:%m.%Y}.",
    ]
    con.execute(
        "INSERT INTO intl.datasets VALUES (" + ", ".join("?" * 15) + ")",
        [DEMO_DATASET, SOURCE_ID, LABEL, DATA_CLASS, True, PRICE_TYPE, "retail", "not_stated",
         "Namuna ma’lumot: QQS holati yo‘q.", f"{DEMO_BADGE_UZ}: {GENERATOR} v{GENERATOR_VERSION}, haqiqiy narx emas",
         None, None, None, json.dumps(geographies, ensure_ascii=False), json.dumps(notes, ensure_ascii=False)],
    )  # fmt: skip
    return {
        "dataset_id": DEMO_DATASET,
        "label": LABEL,
        "data_class": DATA_CLASS,
        "rows": len(rows),
        "coverage_start": periods[0],
        "coverage_end": periods[-1],
        "notes": notes,
        "generator": GENERATOR,
        "generator_version": GENERATOR_VERSION,
    }
