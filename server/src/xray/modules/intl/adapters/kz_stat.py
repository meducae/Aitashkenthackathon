"""Kazakhstan, Bureau of National Statistics: "Розничные цены на отдельные товары и услуги в Республике Казахстан"
(series 15, table T-15-03-M), monthly xlsx from https://stat.gov.kz/ru/industries/economy/prices/spreadsheets/?name=19087.

Sheet "1", "Розничные цены на основные продовольственные товары в Республике Казахстан в <месяце> <год> года": one row
per food item, one column per geography (Республика Казахстан, then 20 cities), prices in tenge. The table header states
the unit ("в теңге за килограмм"); an item whose name ends in its own unit (", литр", ", десяток", ", 350 грамм") uses
that. Missing cells are "..." (data absent), "-" (no case) or "х" (confidential) and are never prices.

Terms (https://stat.gov.kz/ru/description/, read 2026-12-03): official statistical information may be used for any
purpose, freely and free of charge, including copying, publishing and distributing with a reference to the source.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from xray.modules.intl import units
from xray.modules.sources.adapters.common import Parsed, RecordError

SOURCE_ID = "kz_stat_retail"
FILE_KIND = "intl_kz_t15_03_m"
DATASET_ID = "kz_stat_retail_monthly"
SHEET = "1"
TITLE_PREFIX = "Розничные цены на основные продовольственные товары"
NATIONAL = "Республика Казахстан"
MISSING = {"...", "…", "-", "–", "—", "х", "x", "X", "Х"}
_MONTHS = {
    "январе": 1, "феврале": 2, "марте": 3, "апреле": 4, "мае": 5, "июне": 6, "июле": 7, "августе": 8,
    "сентябре": 9, "октябре": 10, "ноябре": 11, "декабре": 12,
}  # fmt: skip
_TITLE_PERIOD = re.compile(r"\bв\s+(" + "|".join(_MONTHS) + r")\s+(\d{4})\s+года", re.I)
# Geography ids for the table's columns (Latin transliteration of the published names).
GEOGRAPHIES: dict[str, str] = {
    "Республика Казахстан": "kz",
    "Астана": "kz-astana",
    "Алматы": "kz-almaty",
    "Шымкент": "kz-shymkent",
    "Актау": "kz-aktau",
    "Актобе": "kz-aktobe",
    "Атырау": "kz-atyrau",
    "Жезказган": "kz-zhezkazgan",
    "Кокшетау": "kz-kokshetau",
    "Караганда": "kz-karaganda",
    "Конаев": "kz-konaev",
    "Костанай": "kz-kostanay",
    "Кызылорда": "kz-kyzylorda",
    "Уральск": "kz-uralsk",
    "Усть-Каменогорск": "kz-ust-kamenogorsk",
    "Павлодар": "kz-pavlodar",
    "Петропавловск": "kz-petropavlovsk",
    "Семей": "kz-semey",
    "Талдыкорган": "kz-taldykorgan",
    "Тараз": "kz-taraz",
    "Туркестан": "kz-turkestan",
}


@dataclass
class ForeignRow:
    line: int  # the sheet's row number as a spreadsheet shows it
    column: str  # the geography header as published
    period: date
    item: str
    item_key: str
    unit: units.StatedUnit
    price: Decimal  # tenge per unit.quantity × unit.comparison_unit, as published
    geography_id: str
    geography_label: str
    geography_level: str  # national | city

    @property
    def observation_id(self) -> str:
        return f"{self.period.isoformat()}:{self.geography_id}:{self.line}"


@dataclass
class ParsedTable:
    period: date | None
    rows: list[ForeignRow] = field(default_factory=list)
    errors: list[RecordError] = field(default_factory=list)
    columns: list[str] = field(default_factory=list)
    items: int = 0
    missing_cells: int = 0
    unit_header: str | None = None


def _decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number = Decimal(str(value))
        if not number.is_finite():
            raise ValueError(str(value))
        return number
    text = str(value).strip().replace(" ", "").replace(" ", "").replace(",", ".")
    if text in MISSING or not text:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ValueError(text) from None
    if not value.is_finite():
        raise ValueError(text)
    return value


def parse_workbook(data: bytes) -> ParsedTable:
    import openpyxl  # a dependency of the server (xlsx uploads)

    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - any unreadable workbook is one file-level error
        out = ParsedTable(period=None)
        out.errors.append(RecordError(None, "unreadable_workbook", str(exc)[:200]))
        return out
    if SHEET not in wb.sheetnames:
        out = ParsedTable(period=None)
        out.errors.append(RecordError(None, "missing_sheet", f"«{SHEET}» varag‘i yo‘q: {wb.sheetnames}"))
        return out
    grid = [list(r) for r in wb[SHEET].iter_rows(values_only=True)]
    return parse_grid(grid)


def parse_grid(grid: list[list[Any]]) -> ParsedTable:
    """The table as cell values (row 1 first); separated from the workbook reader so tests can build grids."""
    title_row = next(
        (i for i, r in enumerate(grid) if r and isinstance(r[0], str) and TITLE_PREFIX in r[0]), None
    )
    out = ParsedTable(period=None)
    if title_row is None:
        out.errors.append(RecordError(None, "missing_title", f"Sarlavha topilmadi: «{TITLE_PREFIX} …»"))
        return out
    title = str(grid[title_row][0])
    period_match = _TITLE_PERIOD.search(title)
    if not period_match:
        out.errors.append(RecordError(title_row + 1, "missing_period", title[:200]))
        return out
    out.period = date(int(period_match.group(2)), _MONTHS[period_match.group(1).lower()], 1)
    header_row = next(
        (
            i
            for i in range(title_row + 1, min(title_row + 6, len(grid)))
            if NATIONAL in [str(c).strip() for c in grid[i] if c]
        ),
        None,
    )
    if header_row is None:
        out.errors.append(RecordError(None, "missing_header", f"«{NATIONAL}» ustuni topilmadi"))
        return out
    header = [str(c).strip() if c is not None else "" for c in grid[header_row]]
    out.columns = [h for h in header if h]
    table_unit = None
    for i in range(title_row + 1, header_row):
        for cell in grid[i]:
            if isinstance(cell, str) and (found := units.table_unit(cell)):
                table_unit, out.unit_header = found, cell.strip()
    geo_columns: list[tuple[int, str, str, str]] = []
    for j, name in enumerate(header):
        if not name or j == 0:
            continue
        geo_id = GEOGRAPHIES.get(name)
        if geo_id is None:
            out.errors.append(RecordError(header_row + 1, "unknown_geography", name))
            continue
        geo_columns.append((j, name, geo_id, "national" if name == NATIONAL else "city"))
    for i in range(header_row + 1, len(grid)):
        row = grid[i]
        line = i + 1
        first_cell = row[0] if row else None
        if not isinstance(first_cell, str) or not first_cell.strip():
            continue
        values = row[1:]
        if not any(v is not None and str(v).strip() for v in values):
            continue  # a note or signature line, not an item
        out.items += 1
        item = re.sub(r"\s+", " ", first_cell).strip()
        unit = units.item_unit(item, table_unit)
        if unit is None:
            out.errors.append(RecordError(line, "unknown_unit", item[:120]))
            continue
        for j, column, geo_id, level in geo_columns:
            raw = row[j] if j < len(row) else None
            try:
                value = _decimal(raw)
            except ValueError:
                out.errors.append(RecordError(line, "invalid_value", f"{column}: {raw!r}"))
                continue
            if value is None:
                out.missing_cells += 1
                continue
            if value <= 0:
                out.errors.append(RecordError(line, "non_positive_price", f"{column}: {raw!r}"))
                continue
            out.rows.append(
                ForeignRow(
                    line, column, out.period, item, units.item_key(item), unit, value, geo_id, column, level
                )
            )
    return out


def parse_for_ingest(data: bytes) -> Parsed:
    table = parse_workbook(data)
    parsed = Parsed(columns=table.columns, encoding="xlsx", rows=table.items, errors=table.errors)
    if table.period is not None:
        parsed.meta["period"] = table.period.isoformat()
    parsed.meta["prices"] = str(len(table.rows))
    parsed.meta["missing_cells"] = str(table.missing_cells)
    if table.unit_header:
        parsed.meta["unit_header"] = table.unit_header
    return parsed
