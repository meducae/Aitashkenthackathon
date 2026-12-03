"""matrix.xlsx: the matrix with exactly the applied filters, the data class, the source attribution (uzex.uz requires a
link to www.uzex.uz) and the legend. Formulas are disabled: every cell is written as a value, and text that a
spreadsheet would read as a formula (=, +, -, @) is stored as a string. Red fill marks only documented conditions
(legend tone "flag") and each red cell carries the condition's text as a comment and in the "Belgilar" sheet."""

from __future__ import annotations

import io
import json
from datetime import date, datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from xray.contracts.surveillance import MatrixRequest, MatrixResponse
from xray.core.schemas import DATA_CLASS_LABELS_UZ
from xray.modules.surveillance.detectors import price_type_label
from xray.modules.surveillance.rules import FLAG_TONES

RED = PatternFill("solid", fgColor="F4C7C3")
HEAD = Font(bold=True)
STATUS_TEXT = {"missing": "kuzatilmagan", "non_trading": "savdo kuni emas"}
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _put(ws: Worksheet, row: int, col: int, value: Any) -> Any:
    cell = ws.cell(row=row, column=col)
    if isinstance(value, str):
        cell.value = value
        cell.data_type = "s"  # never a formula, whatever the text starts with
    else:
        cell.value = value
    return cell


def build_workbook(
    resp: MatrixResponse,
    req: MatrixRequest,
    price_type: str,
    source_url: str | None,
    exported_rows: int,
    generated_at: datetime,
    window: tuple[date, date],
) -> bytes:
    """window: the applied date_from and date_to (the filter, not the first and last displayed dates)."""
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Matritsa"
    ctx = resp.context
    meanings = {item.flag: item.meaning_uz for item in resp.legend}
    header: list[tuple[str, Any]] = [
        ("Hisobot", "Kunlik narx kuzatuvi — korxona × sana matritsasi"),
        ("Ma’lumotlar to‘plami", f"{ctx.dataset_label} ({ctx.dataset_id})"),
        (
            "Ma’lumot sinfi",
            f"{DATA_CLASS_LABELS_UZ.get(ctx.provenance.value, ctx.provenance.value)} ({ctx.provenance.value})",
        ),
        (
            "Manba",
            f"Manba: {source_url} — ma’lumot www.uzex.uz saytidan olingan"
            if source_url and "uzex.uz" in source_url
            else (source_url or "Manba havolasi talab qilinmaydi (sintetik yoki ichki ma’lumot)"),
        ),
        ("Snapshot", ctx.snapshot_id or "—"),
        ("Yaratildi (UTC)", generated_at.isoformat(timespec="seconds")),
        ("Qatorlar", f"{exported_rows} / {resp.total_rows}"),
    ]
    filters: list[tuple[str, Any]] = [
        ("dataset_id", req.dataset_id),
        ("registry_id", req.registry_id or "—"),
        ("product_key", ", ".join(req.product_key) or "hammasi"),
        ("entity_id", ", ".join(req.entity_id) or "hammasi"),
        (
            "price_type",
            f"{price_type} ({price_type_label(price_type)})" + ("" if req.price_type else " — standart"),
        ),
        ("date_from", window[0].isoformat() + ("" if req.date_from else " — standart oyna")),
        ("date_to", window[1].isoformat() + ("" if req.date_to else " — ma’lumot oxiri")),
        ("mode", resp.mode),
        (
            "min_move_pct",
            resp.min_move_pct if req.min_move_pct is not None else f"{resp.min_move_pct:g} — qoida",
        ),
        ("sort", req.sort),
    ]
    r = 1
    for key, value in header:
        _put(ws, r, 1, key).font = HEAD
        cell = _put(ws, r, 2, value)
        if key == "Manba" and source_url:
            cell.hyperlink = source_url
            cell.font = Font(color="1F4E9D", underline="single")
        r += 1
    _put(ws, r, 1, "Qo‘llangan filtrlar").font = HEAD
    r += 1
    for key, value in filters:
        _put(ws, r, 1, key)
        _put(ws, r, 2, value)
        r += 1
    r += 1
    fixed = [
        "Korxona",
        "Mahsulot",
        "Narx turi",
        "Birlik",
        "Ketma-ket o‘sishlar",
        "Joriy epizod R, %",
        "Davr o‘zgarishi, %",
    ]
    for c, title in enumerate(fixed, start=1):
        _put(ws, r, c, title).font = HEAD
    for c, d in enumerate(resp.dates, start=len(fixed) + 1):
        _put(ws, r, c, d.isoformat()).font = HEAD
    header_row = r
    r += 1
    flag_rows: list[list[Any]] = []
    for row in resp.rows:
        values: list[Any] = [
            row.entity_label,
            row.spec_label,
            price_type_label(row.price_type),
            row.price_unit_label,
            row.consecutive_increases,
            row.current_episode.cumulative_pct if row.current_episode else None,
            row.period_change_pct,
        ]
        for c, v in enumerate(values, start=1):
            _put(ws, r, c, v)
        for c, cell_data in enumerate(row.cells, start=len(fixed) + 1):
            if cell_data.status != "observed":
                _put(ws, r, c, STATUS_TEXT[cell_data.status])
                continue
            cell = _put(ws, r, c, cell_data.price)
            red = [f for f in cell_data.flags if FLAG_TONES.get(f) == "flag"]
            if red:
                text = "; ".join(meanings.get(f, f) for f in red)
                cell.fill = RED
                cell.comment = Comment(text, "Narxlar skriningi")
                flag_rows.append(
                    [
                        row.entity_label,
                        row.spec_label,
                        price_type_label(row.price_type),
                        cell_data.date.isoformat(),
                        cell_data.price,
                        cell_data.change_pct,
                        text,
                        ", ".join(cell_data.observation_ids),
                    ]
                )
        r += 1
    ws.freeze_panes = ws.cell(row=header_row + 1, column=len(fixed) + 1)
    for c in range(1, len(fixed) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 18
    ws.column_dimensions["A"].width = 28

    fl = wb.create_sheet("Belgilar")
    for c, title in enumerate(
        [
            "Korxona",
            "Mahsulot",
            "Narx turi",
            "Sana",
            "Narx",
            "O‘zgarish, %",
            "Belgi (hujjatlashtirilgan shart)",
            "Kuzatuvlar",
        ],
        start=1,
    ):
        _put(fl, 1, c, title).font = HEAD
    for i, values in enumerate(flag_rows, start=2):
        for c, v in enumerate(values, start=1):
            _put(fl, i, c, v)

    lg = wb.create_sheet("Izoh")
    for c, title in enumerate(["Belgi", "Rang", "Ma’nosi", "Shart (versiya bilan)", "Huquqiy asos"], start=1):
        _put(lg, 1, c, title).font = HEAD
    i = 2
    for item in resp.legend:
        for c, v in enumerate(
            [
                item.flag,
                "qizil" if item.tone == "flag" else "neytral",
                item.meaning_uz,
                item.condition,
                item.legal_basis or "",
            ],
            start=1,
        ):
            _put(lg, i, c, v).alignment = Alignment(wrap_text=True, vertical="top")
        i += 1
    i += 1
    _put(lg, i, 1, "Qoidalar").font = HEAD
    i += 1
    for rule in resp.rules:
        _put(lg, i, 1, rule.rule_id)
        _put(lg, i, 2, f"v{rule.version}")
        _put(lg, i, 3, json.dumps(rule.params, ensure_ascii=False, sort_keys=True))
        _put(lg, i, 4, rule.description_uz)
        _put(lg, i, 5, rule.legal_basis or "")
        i += 1
    i += 1
    _put(lg, i, 1, "Cheklovlar").font = HEAD
    i += 1
    for text in [*resp.limitations, *ctx.notes]:
        _put(lg, i, 1, text)
        i += 1
    for col, width in (("A", 26), ("B", 10), ("C", 40), ("D", 80), ("E", 40)):
        lg.column_dimensions[col].width = width

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def filename(dataset_id: str, today: date) -> str:
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in dataset_id)[:60]
    return f"matrix_{safe}_{today.isoformat()}.xlsx"
