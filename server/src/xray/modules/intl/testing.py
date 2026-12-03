"""Tests: a small analytical snapshot for the international benchmark.

Domestic side: a fixture SIAT-shaped series (dataset siat_3780, Tashkent city aggregate, monthly, so‘m per tonne),
labelled as a test fixture in its notes. Foreign side: the real stat.gov.kz T-15-03-M files committed under
data/reference/intl, parsed by the adapter. Exchange rates: fixture kzt_uzs rows (the CBU KZT series is being added by
session data); the test that checks a comparison by hand states which numbers are fixtures.
"""

from __future__ import annotations

import hashlib
import json
import random
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

from xray.modules.intl import demo, seed, snapshot
from xray.modules.intl.adapters import kz_stat
from xray.modules.sources.ingest import FileRow
from xray.warehouse.contract import CONTRACT_VERSION, create_contract_tables

REFERENCE_DIR = Path(__file__).resolve().parents[5] / "data" / "reference"
KZ_FILES = [REFERENCE_DIR / "intl" / f"kz-stat-t15-03-m-2026-{m}.xlsx" for m in ("08", "09", "10")]
PPP_FILE = REFERENCE_DIR / seed.PPP_DOCUMENT
TASHKENT = "toshkent_shahri"
ENTITY = "toshkent_shahri_bozorlari"
SNAPSHOT_ID = "snp_intl_world"

# Fixture domestic values, so‘m per tonne by month (the source's unit after normalization: so‘m/kg × 1000).
DOMESTIC: dict[str, dict[date, Decimal]] = {
    "sugar": {date(2026, 8, 1): Decimal("14100000"), date(2026, 9, 1): Decimal("14150000"),
              date(2026, 10, 1): Decimal("14200000")},
    "onions": {date(2026, 9, 1): Decimal("3500000"), date(2026, 10, 1): Decimal("3300000")},
    "rice": {date(2026, 10, 1): Decimal("19800000")},
}  # fmt: skip
PRODUCTS = {
    "sugar": ("Shakar", "Сахар"),
    "onions": ("Piyoz", "Лук"),
    "rice": ("Guruch", "Рис"),
    "milk_fresh": ("Yangi sog'ilgan sut (1 litr)", "Молоко"),
    "salt": ("Tuz", "Соль"),
}


def kzt_rate(day: date) -> Decimal:
    """Fixture KZT/UZS rates: September flat at 30 (to show months are never mixed), October 24.00 + 0.01 × day."""
    if day.month == 9:
        return Decimal("30.000000")
    return Decimal("24.000000") + Decimal("0.01") * day.day


def product_key(product_id: str) -> str:
    return f"{product_id}~{hashlib.sha256(product_id.encode()).hexdigest()[:8]}"


def curated_matches(overrides: dict[str, dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """The committed match file in the shape gather() returns, every decision at one fixed time."""
    out = []
    for row in seed.load_reference("matches.json")["matches"]:
        d = {**row, **(overrides or {}).get(row["product_id"], {})}
        sha = seed.definition_sha256(d)
        out.append(
            {
                "match_id": str(seed.match_id(sha)),
                **{k: d[k] for k in seed.DEFINITION_FIELDS},
                "item_key": seed.units.item_key(d["foreign_item"]),
                "status": d["decision"],
                "origin": "curated",
                "decision_reason_uz": d["decision_reason_uz"],
                "decided_at": datetime(2026, 12, 3, 9, 0, tzinfo=UTC),
                "definition_sha256": sha,
            }
        )
    return out


def vat_records() -> list[dict[str, Any]]:
    out = []
    for r in seed.load_reference("vat.json")["rates"]:
        out.append(
            {
                **r,
                "rate": Decimal(r["rate"]) if r["rate"] is not None else None,
                "effective_from": date.fromisoformat(r["effective_from"]) if r["effective_from"] else None,
                "retrieved_on": date.fromisoformat(r["retrieved_on"]) if r["retrieved_on"] else None,
                "content_sha256": seed.canonical_sha256(r),
            }
        )
    return out


def ppp_records() -> list[dict[str, Any]]:
    data = PPP_FILE.read_bytes()
    indicator_id, indicator_label, rows = seed.parse_ppp_document(data)
    sha = hashlib.sha256(data).hexdigest()
    return [
        {"country": c, "year": y, "value": v, "indicator_id": indicator_id, "indicator_label": indicator_label,
         "source_url": seed.PPP_SOURCE_URL, "document_sha256": sha, "retrieved_on": seed.PPP_RETRIEVED,
         "note_uz": seed.PPP_NOTE}
        for c, y, v in rows
    ]  # fmt: skip


def file_row(path: Path, received: datetime) -> FileRow:
    data = path.read_bytes()
    return FileRow(
        id=uuid.uuid5(uuid.NAMESPACE_URL, path.name),
        source_id=kz_stat.SOURCE_ID,
        sha256=hashlib.sha256(data).hexdigest(),
        bytes=len(data),
        original_name=path.name,
        storage_key=f"test/{path.name}",
        origin="manual",
        origin_ref=None,
        file_kind=kz_stat.FILE_KIND,
        data_class="aggregated_observations",
        received_at=received,
        status="ingested",
        columns=None,
        row_count=None,
    )


@dataclass
class FakeDemoContext:
    anchor: date
    seed: int = 20261203

    def rng(self, *parts: str) -> random.Random:  # as data's DemoContext.rng (warehouse/build/demo.py)
        digest = hashlib.sha256("|".join((str(self.seed), *parts)).encode()).digest()
        return random.Random(int.from_bytes(digest[:8], "big"))  # noqa: S311


def _base(con: duckdb.DuckDBPyConnection, domestic: dict[str, dict[date, Decimal]]) -> None:
    create_contract_tables(con)
    con.execute(
        "INSERT INTO meta.snapshot VALUES (?, ?, 'test', ?, ?, '{}')",
        [SNAPSHOT_ID, datetime(2026, 12, 3, tzinfo=UTC), CONTRACT_VERSION, json.dumps({"fixture": "intl"})],
    )
    con.execute(
        "INSERT INTO norm.regions VALUES (?, 'Toshkent shahri', 'город Ташкент', 'Тошкент шаҳри', 'UZ-TK')",
        [TASHKENT],
    )
    for pid, (uz, ru) in PRODUCTS.items():
        con.execute(
            "INSERT INTO norm.products VALUES (?, ?, ?, ?, NULL, NULL, NULL, NULL)", [pid, uz, ru, uz]
        )
    con.execute(
        "INSERT INTO meta.datasets VALUES ('siat_3780', 'siat', 'SIAT 3780 (test fixture)', 'aggregated_observations', "
        "'average_market_prices', '2026-08-01', '2026-10-01', 6, ?, NULL)",
        [json.dumps(["Test fixture: SIAT 3780 shaklidagi qiymatlar, haqiqiy emas."])],
    )
    con.execute(
        "INSERT INTO meta.source_files VALUES ('f-siat', 'siat_3780', 'siat-fixture.csv', 'x', 1, 6, '[]', 'utf-8', NULL)"
    )
    con.execute(
        "INSERT INTO obs.entities VALUES ('siat_3780', ?, 'city_aggregate', 'Toshkent shahri bozorlari (o‘rtacha)', "
        "NULL, false, ?, NULL, false)",
        [ENTITY, TASHKENT],
    )
    line = 0
    for pid, months in domestic.items():
        key = product_key(pid)
        label = PRODUCTS[pid][0]
        con.execute(
            "INSERT INTO norm.product_keys VALUES (?, 'siat_3780', ?, ?, ?, '{}', 't', 'so‘m/t', 'retail', 'none', '[]', "
            "0, 0, NULL, NULL, '[]')",
            [key, pid, label, PRODUCTS[pid][1]],
        )
        for period, price in months.items():
            line += 1
            con.execute(
                "INSERT INTO obs.price_observations VALUES ('siat_3780', 'aggregated_observations', 'siat', ?, ?, NULL, "
                "'month', ?, NULL, NULL, ?, ?, ?, 'retail', NULL, NULL, NULL, ?, NULL, 'average_market', ?, ?, 'UZS', "
                "'t', 'so‘m/t', NULL, NULL, NULL, 'ok', true, 'f-siat', ?)",
                [
                    f"siat:{pid}:{period}",
                    period,
                    ENTITY,
                    pid,
                    key,
                    label,
                    TASHKENT,
                    price,
                    float(price),
                    line,
                ],
            )
    day = date(2026, 9, 1)
    while day <= date(2026, 10, 31):
        con.execute(
            "INSERT INTO obs.factor_observations VALUES ('cbu_rates', 'observed_public', 'kzt_uzs', ?, 'day', ?, "
            "'UZS/KZT', 'https://cbu.uz/uz/arkhiv-kursov-valyut/', 'f-cbu', 1)",
            [day, float(kzt_rate(day))],
        )
        day += timedelta(days=1)


def build_world(
    path: Path,
    *,
    kz: bool = True,
    demo_data: bool = True,
    intl_layer: bool = True,
    match_overrides: dict[str, dict[str, Any]] | None = None,
    domestic: dict[str, dict[date, Decimal]] | None = None,
) -> dict[str, Any]:
    con = duckdb.connect(str(path))
    try:
        _base(con, {**DOMESTIC, **(domestic or {})})
        if (
            not intl_layer
        ):  # a snapshot built before the layer; the contract DDL (2.6.0) now creates its tables
            con.execute("DROP SCHEMA IF EXISTS intl CASCADE")
        stats: dict[str, Any] = {}
        if intl_layer:
            files = (
                {
                    kz_stat.SOURCE_ID: [
                        file_row(p, datetime(2026, 11, 20 + i, tzinfo=UTC)) for i, p in enumerate(KZ_FILES)
                    ]
                }
                if kz
                else {}
            )
            inputs = snapshot.IntlInputs(
                matches=curated_matches(match_overrides), vat=vat_records(), ppp=ppp_records()
            )
            by_id = {
                str(f.id): p for p in KZ_FILES for f in [file_row(p, datetime(2026, 11, 20, tzinfo=UTC))]
            }
            stats = snapshot.write(con, inputs, files, lambda f: by_id[str(f.id)].read_bytes())
            if demo_data:
                stats["demo"] = demo.write_demo(con, FakeDemoContext(anchor=date(2026, 11, 16)))
        return stats
    finally:
        con.close()
