"""Price observation CSV v1 (docs/data/PRICE_OBSERVATION_CSV.md): the judge's or an analyst's upload.

Header, exactly: date,entity,owner,product,spec,unit,price_type,price,quantity,region,source_row
Every column is validated; a rejected row is reported with its line number (the header is line 1, so the first data
row is line 2 in reports) and the reason. The file carries one declared data class, which every row inherits.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from datetime import date
from decimal import Decimal

from xray.modules.sources import products as catalog
from xray.modules.sources import regions
from xray.modules.sources.adapters.common import (
    Parsed,
    PriceRecord,
    RecordError,
    price_per_normalized_unit,
    spec_text,
)
from xray.modules.sources.catalog import PRICE_CSV_V1

UNITS_V1 = {
    "t": "тонна",
    "kg": "килограмм",
    "l": "литр",
    "pcs": "штука",
    "m": "метр",
    "m2": "кв.метр",
    "m3": "куб.метр",
}
PRICE_TYPES_V1 = (
    "initial_offered", "listed", "range_min", "range_max", "avg_transaction", "executed", "weighted_avg",
    "average_market", "district_average", "retail_shelf", "receipt_line", "exchange_quote", "simulated",
)  # fmt: skip
RETAIL_TYPES = ("average_market", "district_average", "retail_shelf", "receipt_line")
EXCHANGE_TYPES = ("range_min", "range_max", "initial_offered", "exchange_quote")  # exist only on an exchange
REAL_IDENTITY_CLASSES = ("observed_public", "observed_authorized")
_DECIMAL = re.compile(r"^\d+(?:\.\d{1,4})?$")
MAX_TEXT = 200


def market_type(price_type: str) -> str:
    """retail for shelf, receipt and market averages; exchange for types only an exchange publishes; wholesale
    otherwise (a listed or executed price whose market the file does not state)."""
    if price_type in RETAIL_TYPES:
        return "retail"
    return "exchange" if price_type in EXCHANGE_TYPES else "wholesale"


def entity_code(entity: str, prefix: str = "E-") -> str:
    return prefix + hashlib.sha256(entity.encode("utf-8")).hexdigest()[:8]


def parse_price_csv(data: bytes, data_class: str, received_on: date) -> Parsed:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        out = Parsed(columns=[], encoding="unknown", rows=0)
        out.errors.append(RecordError(None, "encoding", f"fayl UTF-8 emas: {exc.reason}"))
        return out
    reader = csv.reader(io.StringIO(text, newline=""))
    header = next(reader, [])
    out = Parsed(
        columns=header, encoding="utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8", rows=0
    )
    if tuple(h.strip() for h in header) != PRICE_CSV_V1:
        out.errors.append(
            RecordError(
                1, "header", "sarlavha CSV v1 ga mos emas: " + ",".join(PRICE_CSV_V1), ",".join(header)[:300]
            )
        )
        return out
    seen_keys: dict[tuple[str, ...], int] = {}
    seen_rows: dict[str, int] = {}
    for index, row in enumerate(reader, start=2):
        if not any(cell.strip() for cell in row):
            continue
        out.rows += 1
        problems: list[tuple[str, str]] = []
        if len(row) != len(PRICE_CSV_V1):
            out.errors.append(
                RecordError(index, "row_width", f"{len(row)} ustun, kutilgan {len(PRICE_CSV_V1)}")
            )
            continue
        values = dict(zip(PRICE_CSV_V1, (c.strip() for c in row), strict=True))
        day: date | None = None
        try:
            day = (
                date.fromisoformat(values["date"])
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", values["date"])
                else None
            )
        except ValueError:
            day = None
        if day is None:
            problems.append(("date", "sana YYYY-MM-DD formatida bo‘lishi kerak"))
        elif day > received_on:
            problems.append(("date", f"sana fayl qabul qilingan kundan keyin ({received_on.isoformat()})"))
        if not values["entity"]:
            problems.append(("entity", "bo‘sh"))
        for column in ("entity", "owner", "spec", "source_row"):
            if len(values[column]) > MAX_TEXT:
                problems.append((column, f"{MAX_TEXT} belgidan uzun"))
        if values["product"] not in catalog.BY_ID:
            problems.append(("product", f"katalogda yo‘q: {values['product']!r}"))
        if values["unit"] not in UNITS_V1:
            problems.append(("unit", f"ruxsat etilgan: {', '.join(UNITS_V1)}"))
        if values["price_type"] not in PRICE_TYPES_V1:
            problems.append(("price_type", f"noma’lum: {values['price_type']!r}"))
        elif (values["price_type"] == "simulated") != (data_class == "simulation_output"):
            problems.append(("price_type", "'simulated' faqat simulation_output sinfida va aksincha"))
        price = quantity = None
        if not _DECIMAL.match(values["price"]):
            problems.append(("price", "musbat son, nuqta bilan, ko‘pi bilan 4 kasr xona"))
        else:
            price = Decimal(values["price"])
            if price <= 0:
                problems.append(("price", "musbat bo‘lishi kerak"))
        if values["quantity"]:
            if not _DECIMAL.match(values["quantity"]):
                problems.append(("quantity", "manfiy bo‘lmagan son, nuqta bilan"))
            else:
                quantity = Decimal(values["quantity"])
        region_id = regions.resolve(values["region"]) if values["region"] else None
        if values["region"] and region_id is None:
            problems.append(("region", f"noma’lum hudud: {values['region']!r}"))
        if values["source_row"]:
            first = seen_rows.get(values["source_row"])
            if first is not None:
                problems.append(("source_row", f"{first}-qatorda takrorlangan"))
        key = (
            values["date"], values["entity"], values["product"], spec_text(values["spec"]), values["unit"],
            values["price_type"],
        )  # fmt: skip
        if key in seen_keys:
            problems.append(("row", f"xuddi shu kuzatuv {seen_keys[key]}-qatorda bor"))
        if problems:
            out.errors.append(
                RecordError(
                    index,
                    "invalid_" + problems[0][0],
                    "; ".join(f"{c}: {m}" for c, m in problems),
                    ",".join(row)[:300],
                )
            )
            continue
        assert day is not None and price is not None
        seen_keys[key] = index
        if values["source_row"]:
            seen_rows[values["source_row"]] = index
        published = UNITS_V1[values["unit"]]
        norm_price, unit = price_per_normalized_unit(price, published)
        norm_qty = None
        if quantity is not None:
            norm_qty = quantity * (Decimal("0.001") if values["unit"] == "kg" else Decimal(1))
        real = data_class in REAL_IDENTITY_CLASSES
        # Synthetic and simulated files never carry a name as an identity: the id is the code too.
        entity_label = values["entity"] if real else entity_code(values["entity"])
        owner = values["owner"] if real or not values["owner"] else entity_code(values["owner"], "O-")
        out.prices.append(
            PriceRecord(
                line=index,
                obs_date=day,
                freq="day",
                entity_id=values["entity"] if real else entity_label,
                entity_label=entity_label,
                entity_type="enterprise",
                real_identity=real,
                product_id=values["product"],
                product_name=catalog.BY_ID[values["product"]].uz,
                spec_label=values["spec"] or catalog.BY_ID[values["product"]].uz,
                spec_key=spec_text(values["spec"]),
                unit=unit,
                price_type=values["price_type"],
                price=norm_price,
                raw_value=values["price"],
                published_unit=f"so‘m/{values['unit']}",
                market_type=market_type(values["price_type"]),
                series_id="",
                owner_id=owner or None,
                owner_verified=bool(values["owner"]),
                region_id=region_id,
                quantity=norm_qty,
                key=key,
                notes={"source_row": values["source_row"]} if values["source_row"] else {},
            )
        )
    return out
