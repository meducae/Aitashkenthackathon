"""Price observation CSV v1/v1.1 (docs/data/PRICE_OBSERVATION_CSV.md): the judge's or an analyst's upload.

Header, exactly: date,entity,owner,product,spec,unit,price_type,price,quantity,region,source_row
v1.1 may add, after them and all three together: omil_turi,omil_izohi,omil_manbasi (a documented event).
Every column is validated; a rejected row is reported with its line number (the header is line 1, so the first data
row is line 2 in reports) and the reason. The file carries one declared data class, which every row inherits.
The build and surveillance's verify-upload both call parse_price_csv, so they exclude exactly the same rows.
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
    spec_key_text,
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
MAX_NOTE = 500
PRICE_CSV_EVENTS = ("omil_turi", "omil_izohi", "omil_manbasi")  # v1.1, optional, all three or none
TEXT_COLUMNS = (
    "entity",
    "owner",
    "product",
    "spec",
    "unit",
    "price_type",
    "region",
    "source_row",
    *PRICE_CSV_EVENTS,
)
_CONTROL = re.compile(r"[\x00-\x08\x0a-\x1f]")  # control characters; a tab (\x09) is allowed


def market_type(price_type: str) -> str:
    """retail for shelf, receipt and market averages; exchange for types only an exchange publishes; wholesale
    otherwise (a listed or executed price whose market the file does not state)."""
    if price_type in RETAIL_TYPES:
        return "retail"
    return "exchange" if price_type in EXCHANGE_TYPES else "wholesale"


def entity_code(entity: str, prefix: str = "E-") -> str:
    return prefix + hashlib.sha256(entity.encode("utf-8")).hexdigest()[:8]


def _lines_text(lines: list[int]) -> str:
    return ", ".join(map(str, lines)) + ("-qator" if len(lines) == 1 else "-qatorlar")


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
    columns = tuple(h.strip() for h in header)
    if columns not in (PRICE_CSV_V1, PRICE_CSV_V1 + PRICE_CSV_EVENTS):
        out.errors.append(
            RecordError(
                1,
                "header",
                "sarlavha CSV v1 ga mos emas: "
                + ",".join(PRICE_CSV_V1)
                + " (v1.1: oxirida "
                + ",".join(PRICE_CSV_EVENTS)
                + ")",
                ",".join(header)[:300],
            )
        )
        return out
    # key -> price -> first line with that price: the same price again is an exact duplicate (the later row is
    # rejected); a different price is a conflict, and every row of a conflicting key is rejected (second pass).
    seen_prices: dict[tuple[str, ...], dict[Decimal, int]] = {}
    accepted: dict[tuple[str, ...], list[tuple[int, str]]] = {}  # key -> (line, excerpt) of rows kept so far
    seen_rows: dict[str, int] = {}
    end = 1  # the last physical line read; a record's line is its first physical line
    for row in reader:
        index, end = end + 1, reader.line_num
        if not any(cell.strip() for cell in row):
            continue
        out.rows += 1
        problems: list[tuple[str, str]] = []
        if len(row) != len(columns):
            out.errors.append(RecordError(index, "row_width", f"{len(row)} ustun, kutilgan {len(columns)}"))
            continue
        raw = dict(zip(columns, row, strict=True))
        for column in TEXT_COLUMNS:
            bad = _CONTROL.search(raw.get(column, ""))
            if bad:
                problems.append(("text", f"{column}: boshqaruv belgisi U+{ord(bad.group()):04X}"))
        values = {c: v.strip() for c, v in raw.items()}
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
        for column in ("entity", "owner", "spec", "source_row", "omil_turi"):
            if len(values.get(column, "")) > MAX_TEXT:
                problems.append((column, f"{MAX_TEXT} belgidan uzun"))
        for column in ("omil_izohi", "omil_manbasi"):
            if len(values.get(column, "")) > MAX_NOTE:
                problems.append((column, f"{MAX_NOTE} belgidan uzun"))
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
        # One observation per date, seller, product, spec, unit, price type and region: the same seller's price in two
        # regions is two observations, never a duplicate or a conflict. The region joins the key only when the row
        # states one, so observation ids of files without regions stay as they were.
        key: tuple[str, ...] = (
            values["date"], values["entity"], values["product"], spec_key_text(values["spec"]), values["unit"],
            values["price_type"], *((region_id,) if region_id else ()),
        )  # fmt: skip
        if price is not None and price in seen_prices.get(key, {}):
            problems.append(("row", f"xuddi shu kuzatuv {seen_prices[key][price]}-qatorda bor"))
        excerpt = ",".join(row)[:300]
        if problems:
            out.errors.append(
                RecordError(
                    index, "invalid_" + problems[0][0], "; ".join(f"{c}: {m}" for c, m in problems), excerpt
                )
            )
            continue
        assert day is not None and price is not None
        seen_prices.setdefault(key, {})[price] = index
        accepted.setdefault(key, []).append((index, excerpt))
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
        # An event counts only with its note and its source; a type alone, or a note without a source, is dropped.
        stated = bool(values.get("omil_izohi") and values.get("omil_manbasi"))
        if not stated and any(values.get(c) for c in PRICE_CSV_EVENTS):
            out.meta["events_without_source"] = str(int(out.meta.get("events_without_source", "0")) + 1)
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
                spec_key=spec_key_text(values["spec"]),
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
                event_type=(values.get("omil_turi") or None) if stated else None,
                event_note=values["omil_izohi"] if stated else None,
                event_source=values["omil_manbasi"] if stated else None,
            )
        )
    # Conflicting prices ("Zid narx"): one key, different prices -> every such row is rejected, the first included.
    conflicting: dict[int, str] = {}
    for group, rows in accepted.items():
        if len(seen_prices[group]) > 1:
            lines = [line for line, _ in rows]
            for line, excerpt in rows:
                others = [other for other in lines if other != line]
                conflicting[line] = excerpt
                out.errors.append(
                    RecordError(
                        line,
                        "conflicting_price",
                        f"Zid narx: {_lines_text(others)} bilan bir kalit, narxlar farq qiladi",
                        excerpt,
                    )
                )
    if conflicting:
        out.prices = [p for p in out.prices if p.line not in conflicting]
        out.errors.sort(key=lambda e: e.line or 0)
    return out
