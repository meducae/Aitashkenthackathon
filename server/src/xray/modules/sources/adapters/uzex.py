"""uzex.uz public pages: price-level monitoring per contract, the contract listing and the weekly quotes.

Every surface that shows these rows links www.uzex.uz (the site's terms). robots.txt allows /Home/Monitoring,
/Trade/ContractsSumNew and /WeeklyQuotes; the fetchers in xray.modules.sources.fetch keep to one request per second.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from urllib.parse import parse_qs, urlparse

from xray.modules.sources.adapters.common import (
    UNITS,
    UNKNOWN_UNIT,
    ContractRecord,
    Parsed,
    PriceRecord,
    RecordError,
    entity_key,
    parse_decimal,
    price_per_normalized_unit,
    product_for_name,
    spec_key_text,
    split_seller,
)
from xray.modules.sources.adapters.html import find_table, read_tables


@dataclass(frozen=True)
class ContractInfo:
    """What the exchange publishes about a contract: its name (specification and seller) and unit of measure."""

    contract_id: str
    name: str | None  # as published in the listing or on the monitoring page
    unit_raw: str | None  # 'тонна', 'килограмм', ... from the listing
    unit_source: str | None
    # The lot in units of `unit_raw`, as the ContractsSumNew listing states it ("Lot"); None where no open page states
    # it (the deal register does not). A monitoring price is the price of one lot (verified 2026-12-03 against the
    # register's deal values: contract 57080, lot 1 t, 4 501 090 per lot = per t; contract 413682, deals of 55 t,
    # 28 053 000 per lot; contracts 409213 and 97172, lot 100 kg, 450 009 per lot = 4 500.09 per kg).
    lot: Decimal | None = None


def parse_lot(text: str | None) -> Decimal | None:
    """The listing's "Lot" cell as a positive number of units, or None when it is empty or not a number."""
    try:
        lot = parse_decimal(text) if text else None
    except ValueError:
        return None
    return lot if lot is not None and lot > 0 else None


def _monitoring_record(
    *,
    line: int,
    contract_id: str,
    day: date,
    price_type: str,
    raw: str,
    value: Decimal,
    seller: str,
    spec_label: str,
    published_unit_raw: str | None,
    unit_source: str | None,
    product_name: str,
    url: str | None,
    lot: Decimal | None,
    region_id: str | None = None,
) -> PriceRecord:
    """A monitoring price is the price of one lot. It becomes a price per normalized unit only where the contract's
    unit and lot are both stated; otherwise it stays the published lot price under a key of its own contract (unit
    unknown), so contracts with different lots never share a series and no unit is assumed."""
    product_id = product_for_name(product_name) or product_for_name(spec_label)
    notes = {"contract_id": contract_id}
    if published_unit_raw in UNITS and lot is not None:
        price, unit = price_per_normalized_unit(value, published_unit_raw, per=lot)
        if lot != 1:
            notes["lot"] = f"{lot.normalize():f} {published_unit_raw}"
    else:
        price, unit = value, UNKNOWN_UNIT
        spec_label = f"{spec_label} · shartnoma {contract_id}"
        notes["price_basis"] = (
            "Bir lot narxi; lot hajmi yoki o‘lchov birligi ochiq sahifada e’lon qilinmagan, shuning uchun narx boshqa "
            "shartnomalar bilan solishtirilmaydi."
        )
    if unit_source:
        notes["unit_source"] = unit_source
    owner = (
        entity_key(seller) if seller else ""
    )  # a seller that folds to nothing is no identity: per contract
    return PriceRecord(
        line=line,
        obs_date=day,
        freq="day",
        entity_id=owner or f"contract-{contract_id}",
        entity_label=seller if owner else f"Shartnoma {contract_id}",
        entity_type="enterprise",
        real_identity=bool(owner),
        product_id=product_id,
        product_name=product_name,
        spec_label=spec_label,
        spec_key=spec_key_text(spec_label),
        unit=unit,
        price_type=price_type,
        price=price,
        raw_value=raw,
        published_unit=published_unit_raw or "сум",
        market_type="exchange",
        series_id=f"uzex_monitoring:{contract_id}:{'min' if price_type == 'range_min' else 'max'}",
        owner_id=owner or None,
        region_id=region_id,
        source_url=url,
        key=(contract_id, day.isoformat(), price_type),
        notes=notes,
    )


_CSV_UNITS = {"so‘m/t": "тонна", "so'm/t": "тонна", "so‘m/kg": "килограмм", "so‘m/l": "литр"}


def parse_monitoring_csv(data: bytes, contracts: dict[str, ContractInfo] | None = None) -> Parsed:
    """A CSV copy of monitoring pages (columns sana … manba), one row per date and Minimum/Maksimum, as uploaded. The
    open-window rule applies by the day the file was received; no such file is committed (README decision 13)."""
    text = data.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    out = Parsed(columns=list(reader.fieldnames or []), encoding="utf-8", rows=0)
    for row in reader:
        line = reader.line_num  # the file's own line number (header = 1), as lineage reads it
        out.rows += 1
        try:
            day = date.fromisoformat(row["sana"])
            kind = {"Minimum": "range_min", "Maksimum": "range_max"}[row["narx_turi"]]
            value = parse_decimal(row["narx"])
            url = row["manba"]
            contract_id = parse_qs(urlparse(url).query)["contractid"][0]
        except (KeyError, ValueError, IndexError) as exc:
            out.errors.append(RecordError(line, "invalid_record", str(exc), ",".join(row.values())[:200]))
            continue
        if value <= 0:
            out.errors.append(RecordError(line, "non_positive_price", f"narx {row['narx']}"))
            continue
        info = (contracts or {}).get(contract_id)
        spec = (
            split_seller(info.name)[0]
            if info and info.name
            else f"{row['mahsulot']} {row['nav_qadoq']}".strip()
        )
        # The copy's numbers are the page's lot prices: the listing's unit and lot apply where the listing has the
        # contract. Otherwise the copy's 'birlik' column states the unit and its optional 'lot' column the lot; a
        # copy without a lot keeps the price as a lot price under its own contract (no lot is assumed).
        unit_raw, unit_source, lot = (
            (info.unit_raw, info.unit_source, info.lot)
            if info and info.unit_raw
            else (
                _CSV_UNITS.get(row["birlik"]),
                "jamoa nusxasidagi 'birlik' ustuni",
                parse_lot(row.get("lot")),
            )
        )
        out.prices.append(
            _monitoring_record(
                line=line,
                contract_id=contract_id,
                day=day,
                price_type=kind,
                raw=row["narx"],
                value=value,
                seller=row["sotuvchi"],
                spec_label=spec,
                published_unit_raw=unit_raw,
                unit_source=unit_source if unit_raw else None,
                product_name=info.name if info and info.name else row["mahsulot"],
                url=url,
                lot=lot,
            )
        )
    return out


_PERIOD = re.compile(r"Davr:\s*(\d{2}\.\d{2}\.\d{4})\s*-\s*(\d{2}\.\d{2}\.\d{4})\s*Shartnoma nomi:\s*(.*)$")


# The page sources/fetch.py UZEX_MONITORING collects, without its window.
MONITORING_PAGE = "https://uzex.uz/home/monitoring?contractid={cid}"


def monitoring_page(contract_id: str) -> str:
    """The uzex.uz monitoring page of one contract: the source URL of a stored monitoring file that came without one
    (a collected page uploaded by hand, named monitoring_<contractid>_<date>.html as the collector names it), so its
    rows still lead back to their page (directive 12 §3; surveillance/sources.py sets the dates)."""
    return MONITORING_PAGE.format(cid=contract_id)


def parse_monitoring_html(
    data: bytes, contract_id: str, url: str | None, contracts: dict[str, ContractInfo] | None = None
) -> Parsed:
    """A live page /home/monitoring?contractid=…: per listing date the minimal and maximal price in 'сум'."""
    tables, _ = read_tables(data.decode("utf-8", errors="replace"))
    header = ("Savdoga qo'yish sanasi", "Minimal narx", "Maksimal narx")
    table = find_table(tables, header)
    out = Parsed(columns=list(header), encoding="utf-8", rows=0)
    if table is None:
        out.columns = []
        out.errors.append(RecordError(None, "table_missing", "monitoring jadvali sahifada topilmadi"))
        return out
    name = None
    for row in table[1:]:
        if len(row) == 1:
            m = _PERIOD.search(row[0])
            if m:
                name = m.group(3).strip()
    info = (contracts or {}).get(contract_id)
    published_name = name or (info.name if info else None) or ""
    spec, seller = split_seller(published_name)
    unit_raw = info.unit_raw if info else None
    line = 0
    for row in table[1:]:
        if len(row) != 3:
            continue
        line += 1
        out.rows += 1
        try:
            day = datetime.strptime(row[0], "%Y.%m.%d").date()  # noqa: DTZ007 - calendar date
        except ValueError:
            out.errors.append(RecordError(line, "invalid_date", row[0]))
            continue
        for price_type, cell in (("range_min", row[1]), ("range_max", row[2])):
            try:
                value = parse_decimal(cell)
            except ValueError as exc:
                out.errors.append(RecordError(line, "invalid_price", str(exc), cell))
                continue
            if value <= 0:
                out.errors.append(RecordError(line, "non_positive_price", cell))
                continue
            out.prices.append(
                _monitoring_record(
                    line=line,
                    contract_id=contract_id,
                    day=day,
                    price_type=price_type,
                    raw=cell,
                    value=value,
                    seller=seller,
                    spec_label=spec or published_name,
                    published_unit_raw=unit_raw,
                    unit_source=info.unit_source if info and unit_raw else None,
                    product_name=published_name,
                    url=url,
                    lot=info.lot if info else None,
                )
            )
    out.meta["contract_name"] = published_name
    return out


CONTRACTS_HEADER = (
    "Shartnoma raqami",
    "Nomi",
    "Lot",
    "O'lchov birligi",
    "Bazis narxi",
    "Omborning joylashuvi",
)


def parse_contracts_html(data: bytes) -> Parsed:
    """One page of /Trade/ContractsSumNew: contract number, name (with the seller), lot, unit, base price."""
    tables, _ = read_tables(data.decode("utf-8", errors="replace"))
    table = find_table(tables, CONTRACTS_HEADER)
    out = Parsed(columns=list(CONTRACTS_HEADER) if table else [], encoding="utf-8", rows=0)
    if table is None:
        out.errors.append(RecordError(None, "table_missing", "shartnomalar jadvali topilmadi"))
        return out
    for line, row in enumerate(table[1:], start=1):
        out.rows += 1
        if len(row) != len(CONTRACTS_HEADER) or not row[0].isdigit():
            out.errors.append(RecordError(line, "invalid_record", "kutilmagan qator", " | ".join(row)[:200]))
            continue
        try:
            base = parse_decimal(row[4]) if row[4] else None
        except ValueError:
            base = None
        if row[3] not in UNITS:
            out.errors.append(RecordError(line, "unknown_unit", f"o‘lchov birligi {row[3]!r}"))
        spec, seller = split_seller(row[1])
        out.contracts.append(
            ContractRecord(
                line=line,
                contract_id=row[0],
                name=row[1],
                seller=seller,
                lot=row[2],
                unit_raw=row[3],
                base_price=base,
                warehouse=row[5],
                product_id=product_for_name(row[1]),
            )
        )
    return out


DEALS_HEADER = (
    "Shartnoma sanasi", "Bitim raqami", "Mahsulot narxi (so'm)", "Shartnoma №", "Mahsulot markasi", "Miqdori",
    "O'lchov birligi", "Shartnoma turi", "Bitimning bajarilish holati",
)  # fmt: skip


def parse_deals_html(data: bytes) -> Parsed:
    """One page of /Trade/List, the exchange's register of recent deals (a rolling window of about one week). It tells
    which contracts actually trade: per contract number the product grade and unit of its newest deal on the page. The
    value column ("Mahsulot narxi") is never read: the page does not say whether it is a unit price or a deal total."""
    tables, _ = read_tables(data.decode("utf-8", errors="replace"))
    table = find_table(tables, DEALS_HEADER)
    out = Parsed(columns=list(DEALS_HEADER) if table else [], encoding="utf-8", rows=0)
    if table is None:
        out.errors.append(RecordError(None, "table_missing", "bitimlar reyestri jadvali topilmadi"))
        return out
    newest: dict[str, tuple[date, ContractRecord]] = {}
    days: list[date] = []
    for line, row in enumerate(table[1:], start=1):
        out.rows += 1
        if len(row) != len(DEALS_HEADER) or not row[3].isdigit() or not row[4].strip():
            out.errors.append(RecordError(line, "invalid_record", "kutilmagan qator", " | ".join(row)[:200]))
            continue
        try:
            day = datetime.strptime(row[0].split()[0], "%d/%m/%Y").date()  # noqa: DTZ007 - calendar date
        except (ValueError, IndexError):
            out.errors.append(RecordError(line, "invalid_date", row[0]))
            continue
        if row[6] not in UNITS:
            out.errors.append(RecordError(line, "unknown_unit", f"o‘lchov birligi {row[6]!r}"))
        days.append(day)
        record = ContractRecord(
            line=line,
            contract_id=row[3],
            name=row[4].strip(),
            seller="",
            lot="",
            unit_raw=row[6],
            base_price=None,
            warehouse="",
            product_id=product_for_name(row[4]),
            last_deal=day,
        )
        if row[3] not in newest or day > newest[row[3]][0]:
            newest[row[3]] = (day, record)
    out.contracts = [newest[cid][1] for cid in sorted(newest, key=int)]
    if days:
        out.meta.update(
            first_deal=min(days).isoformat(), last_deal=max(days).isoformat(), deals=str(len(days))
        )
    return out


WEEKLY_HEADER = (
    "№", "Tovar nomi", "Joriy narx", "Narx o'zgarishi", "O'zgarish, %", "Boshlanish sanasi", "Tugash sanasi",
)  # fmt: skip
_IMPORT = re.compile(r"(\d{2}\.\d{2}\.\d{4})\s*-\s*(\d{2}\.\d{2}\.\d{4})\s*\((Внутренние|Экспортные)\)")
_NAME_UNIT = re.compile(r"\((litr|литр|kg|кг)\)\s*$", re.IGNORECASE)


def _d(text: str) -> date:
    return datetime.strptime(text, "%d.%m.%Y").date()  # noqa: DTZ007 - calendar date


def parse_weekly_quotes_html(data: bytes, url: str | None) -> Parsed:
    """One page of /WeeklyQuotes?importId=…: product-level weekly quotes. The table states no unit; a unit written in the
    product name ('… (litr)') is used, otherwise the unit is recorded as not stated."""
    tables, selected = read_tables(data.decode("utf-8", errors="replace"))
    table = find_table(tables, WEEKLY_HEADER)
    out = Parsed(columns=list(WEEKLY_HEADER) if table else [], encoding="utf-8", rows=0)
    m = _IMPORT.search(selected.get("ImportId", ""))
    if table is None or m is None:
        out.errors.append(
            RecordError(None, "table_missing", "haftalik kotirovka jadvali yoki import davri topilmadi")
        )
        return out
    segment = "domestic" if m.group(3) == "Внутренние" else "export"
    out.meta.update(import_start=m.group(1), import_end=m.group(2), segment=segment)
    segment_uz = "ichki" if segment == "domestic" else "eksport"
    for line, row in enumerate(table[1:], start=1):
        out.rows += 1
        if len(row) != len(WEEKLY_HEADER):
            out.errors.append(RecordError(line, "invalid_record", "kutilmagan qator", " | ".join(row)[:200]))
            continue
        name = row[1]
        try:
            value = parse_decimal(row[2])
            start = _d(row[5])
        except ValueError as exc:
            out.errors.append(RecordError(line, "invalid_record", str(exc), " | ".join(row)[:200]))
            continue
        if value <= 0:
            out.errors.append(RecordError(line, "non_positive_price", row[2]))
            continue
        unit_m = _NAME_UNIT.search(name)
        published = None
        if unit_m:
            published = "литр" if unit_m.group(1).lower() in ("litr", "литр") else "килограмм"
        price, unit = price_per_normalized_unit(value, published)
        monday = start - timedelta(days=start.weekday())
        out.prices.append(
            PriceRecord(
                line=line,
                obs_date=monday,
                freq="week",
                entity_id=f"UZEX-{segment.upper()}",
                entity_label=f"UZEX birja kotirovkasi ({segment_uz})",
                entity_type="market_aggregate",
                real_identity=False,
                product_id=product_for_name(name),
                product_name=name,
                spec_label=name,
                spec_key=spec_key_text(name),
                unit=unit,
                price_type="exchange_quote",
                price=price,
                raw_value=row[2],
                published_unit=published or "ko‘rsatilmagan",
                market_type="exchange",
                series_id=f"uzex_weekly:{segment}:{spec_key_text(name)}",
                segment=segment,
                source_url=url,
                key=(segment, spec_key_text(name), monday.isoformat()),
                notes={"quote_start": row[5], "quote_end": row[6], "change": row[3], "change_pct": row[4]},
            )
        )
    return out
