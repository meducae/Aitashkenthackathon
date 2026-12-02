"""GET /surveillance/upload-template.csv and .xlsx: an empty CSV v1 table (docs/data/PRICE_OBSERVATION_CSV.md) with one
example row that says it is a test row to delete (SINOV), so a template sent back unchanged never passes for an
observation of a real seller. The workbook's first worksheet is the table (sources.files.xlsx_to_csv reads only that
one); the second lists each column's rule, with the optional v1.1 event columns."""

from __future__ import annotations

import csv
import io

from openpyxl import Workbook
from openpyxl.styles import Font

from xray.modules.sources.adapters.price_csv import PRICE_CSV_EVENTS, PRICE_TYPES_V1, UNITS_V1
from xray.modules.sources.catalog import PRICE_CSV_V1

CSV_NAME = "narx-kuzatuv-shablon-v1.csv"
XLSX_NAME = "narx-kuzatuv-shablon-v1.xlsx"
EXAMPLE = {
    "date": "2026-01-05",
    "entity": "SINOV (o‘chiring)",
    "owner": "",
    "product": "sugar",
    "spec": "",
    "unit": "t",
    "price_type": "executed",
    "price": "1000.00",
    "quantity": "",
    "region": "",
    "source_row": "sinov-1",
}
REQUIRED = frozenset({"date", "entity", "product", "unit", "price_type", "price"})
RULES_UZ = {
    "date": "YYYY-MM-DD; fayl yuborilgan kundan keyingi sana bo‘lmasin.",
    "entity": "Sotuvchi, do‘kon yoki filial manbadagi nomi bilan (≤ 200 belgi).",
    "owner": "Tasdiqlangan mustaqil egasi (≤ 200 belgi). Bo‘sh bo‘lsa, mustaqillik tasdiqlanmagan hisoblanadi.",
    "product": "Katalog identifikatori, masalan sugar, flour, cement.",
    "spec": "Nav, qadoq yoki xususiyat manbadagidek (≤ 200 belgi). Har xil xususiyat — alohida narx qatori.",
    "unit": "Narx qaysi birlik uchun: " + ", ".join(UNITS_V1) + ".",
    "price_type": "Quyidagilardan biri: "
    + ", ".join(PRICE_TYPES_V1)
    + ". simulated faqat simulyatsiya faylida.",
    "price": "Bir birlik narxi so‘mda: musbat son, nuqta bilan, ko‘pi bilan 4 kasr (12300000.00).",
    "quantity": "Manfiy bo‘lmagan son, nuqta bilan, birlikda.",
    "region": "Hudud identifikatori (toshkent_shahri), lotin, kirill yoki rus tilidagi nomi, yoki ISO 3166-2 kodi.",
    "source_row": "Yuboruvchi tizimidagi qator identifikatori; faylda takrorlanmasin.",
    "omil_turi": "v1.1, ixtiyoriy: hujjatlangan omil turi, masalan aksiya (≤ 200 belgi).",
    "omil_izohi": "v1.1, ixtiyoriy: manba nima deydi (≤ 500 belgi).",
    "omil_manbasi": "v1.1, ixtiyoriy: hujjat, e’lon yoki havola (≤ 500 belgi). Izoh va manba birga bo‘lmasa, omil olinmaydi.",
}
NOTE_UZ = (
    "Birinchi varaq — jadval: sarlavha aynan shu tartibda. SINOV qatorini o‘chirib, o‘z qatorlaringizni yozing. "
    "v1.1 ustunlari kerak bo‘lsa, sarlavha oxiriga uchalasini shu tartibda qo‘shing: "
    + ",".join(PRICE_CSV_EVENTS)
    + "."
)


def template_csv() -> bytes:
    """UTF-8 with a BOM, so spreadsheet programs open the Uzbek letters correctly (the parser accepts the BOM)."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(PRICE_CSV_V1)
    writer.writerow([EXAMPLE[c] for c in PRICE_CSV_V1])
    return ("﻿" + buf.getvalue()).encode("utf-8")


def template_xlsx() -> bytes:
    wb = Workbook()
    table = wb.active
    assert table is not None
    table.title = "Narxlar"
    table.append(list(PRICE_CSV_V1))
    table.append([EXAMPLE[c] for c in PRICE_CSV_V1])
    for cell in table[1]:
        cell.font = Font(bold=True)
    # text cells, so a spreadsheet never turns a date or a price into another value
    for column in table.columns:
        for cell in column:
            cell.number_format = "@"
    rules = wb.create_sheet("Ustunlar")
    rules.append(["Ustun", "Majburiy", "Qoida"])
    for cell in rules[1]:
        cell.font = Font(bold=True)
    for column in (*PRICE_CSV_V1, *PRICE_CSV_EVENTS):
        rules.append([column, "ha" if column in REQUIRED else "yo‘q", RULES_UZ[column]])
    rules.append([])
    rules.append([NOTE_UZ])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
