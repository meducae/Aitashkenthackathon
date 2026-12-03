"""What of the fiscal data may reach an external model provider (decision 43; directive 09 section 18).

One thing does: aggregate receipt-line prices of the public receipt check (`fiscal_receipt_check`) in the current
snapshot, per registry product key and week or month, over cells large enough that no receipt can be read back. A
cell is shown when it holds at least MIN_LINES lines from at least MIN_RECEIPTS receipts and MIN_MERCHANTS merchants;
smaller cells are only counted. The prices shown are quartiles (p25, median, p75). The minimum and maximum are left
out, and from MIN_LINES lines on the quartiles interpolate between interior prices only, so neither enters what is
shown and the cell's prices cannot be reconstructed from it.

Never in a model payload, whatever the request:
- anything of the authorized export (`fiscal_authorized_export`): no sharing terms exist yet, and none are assumed
  to cover a third-party model provider;
- receipt lines and receipt identity: FM (terminal) number, receipt number, fiscal sign, QR link, purchase time;
- tax numbers (STIR, JSHSHIR) and their keyed codes (merchant M-…, branch and entity codes), printed product names,
  payments, cashier, district (a small area with few merchants re-identifies one), source file references, and the
  MXIK code (a public classification, left out so that the payload scan's digit rule stays strict); the product is
  named by its registry good.

`find_fiscal_identifiers` names what a scan of a provider payload must never find; the fiscal privacy tests use it.
No analyst tool reads fiscal data in this version, so nothing outside this module calls `model_safe` yet.
The engines and the /cheklar screen keep reading the full data under fiscal.read; this module governs only what
leaves for the model provider.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Literal

import duckdb

from xray.contracts.results import AnalyticResult, ColumnRole, ColumnType, Fact, MethodInfo, ResultTable
from xray.core.errors import UnprocessableData
from xray.core.schemas import Eligibility
from xray.core.timeutil import utcnow
from xray.modules.fiscal.analytics import DISPLAY, _col, _context, _dataset, _missing
from xray.modules.fiscal.mxik import DATASET_BY_SOURCE, DEMO_DATASET
from xray.modules.fiscal.snapshot import PRODUCT_LABELS

MODEL_SAFE_DATASETS = frozenset({"fiscal_receipt_check"})
# Every fiscal dataset id of the analytical snapshot. A tool that reads the snapshot by dataset id must refuse these:
# model_safe is the only way fiscal data reaches the model provider.
FISCAL_DATASETS = frozenset({*DATASET_BY_SOURCE.values(), DEMO_DATASET})
MIN_RECEIPTS = 3
MIN_MERCHANTS = 2
# With 5 or more lines, the 25th and 75th percentiles (positions (n-1)/4 and 3(n-1)/4) interpolate between interior
# prices only, so the cheapest and dearest lines never enter what is shown; with 3 lines, p25, median and p75 would
# give back all three prices.
MIN_LINES = 5
METHOD_ID = "fiscal.model_safe"
METHOD_VERSION = "1"
PERIODS = ("week", "month")

#: The only columns a model-safe table carries, in order.
MODEL_SAFE_COLUMNS = (
    "period_start", "product_key", "product_label", "price_unit", "receipts", "merchants", "lines",
    "price_p25", "price_median", "price_p75", "discounted_lines",
)  # fmt: skip
#: The only facts a model-safe result carries.
MODEL_SAFE_FACTS = ("cells_shown", "cells_suppressed", "min_receipts", "min_merchants", "min_lines")

TITLE = "Chek narxlari: model uchun agregat (davr va tovar bo‘yicha)"
DESCRIPTION = (
    "Ochiq chek tekshiruvi satrlari davr (hafta yoki oy) va reyestr tovari bo‘yicha jamlanadi. Katak kamida "
    f"{MIN_LINES} satr, {MIN_RECEIPTS} chek va {MIN_MERCHANTS} sotuvchidan iborat bo‘lsa ko‘rsatiladi, kichigi faqat "
    "sanaladi. Narx: kvartillar (p25, median, p75); eng past va eng yuqori narx bitta chekniki bo‘lgani uchun "
    "berilmaydi va kvartillarga ham kirmaydi. Chek "
    "satri, chek rekvizitlari, STIR va ularning kodlari, sotuvchi va filial kodlari, chekdagi nom, tuman berilmaydi."
)

# What a provider payload must never contain. A run of 9 or more digits covers STIR (9), the fiscal sign (12),
# JSHSHIR (14) and the digits of an FM number; the scan is conservative, so a bare 9+ digit amount is flagged too.
_IDENTIFIERS = (
    ("receipt_link", re.compile(r"(?:https?://)?(?:[\w-]+\.)*soliq\.uz/\S*", re.IGNORECASE)),
    ("merchant_code", re.compile(r"\bM-[0-9a-f]{8}\b")),
    ("digit_run", re.compile(r"(?<!\d)\d{9,}(?!\d)")),
)


_UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE)


def find_fiscal_identifiers(payload: str) -> list[tuple[str, str]]:
    """Every receipt link, merchant code and run of 9+ digits in `payload`, as (kind, text) pairs; [] when clean."""
    found: list[tuple[str, str]] = []
    for kind, pattern in _IDENTIFIERS:
        found.extend((kind, m.group()) for m in pattern.finditer(payload))
    return found


def find_identifiers_in(value: Any) -> list[tuple[str, str]]:
    """The same scan over a decoded JSON payload (dicts, lists, strings, numbers), for every provider payload.

    Identifiers travel as strings, so every string and key is scanned, with UUIDs (result and record ids) taken out
    first. JSON numbers are measures (amounts, values per tonne, counts) and are not scanned, so a deal total of
    125000000 so‘m does not trip the digit rule while the string "300000009" does."""
    found: list[tuple[str, str]] = []
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            found.extend(find_fiscal_identifiers(_UUID.sub(" ", item)))
        elif isinstance(item, dict):
            for key, child in item.items():
                stack.extend((child, str(key)))
        elif isinstance(item, list | tuple):
            stack.extend(item)
    return found


REFUSALS = {
    "fiscal_authorized_export": (
        "Ruxsat etilgan fiskal eksport model provayderiga yuborilmaydi: faqat ochiq chek tekshiruvining agregatlari "
        "beriladi (qaror 43)."
    ),
    DEMO_DATASET: (
        "Namuna ma’lumot (sintetik cheklar) model provayderiga yuborilmaydi: faqat ochiq chek tekshiruvining "
        "agregatlari beriladi (qaror 43, 53)."
    ),
}


def _refused(snapshot_id: str, dataset_id: str, params: dict[str, Any]) -> AnalyticResult:
    return AnalyticResult(
        kind=METHOD_ID,
        title_uz=TITLE,
        context=_context(snapshot_id, dataset_id, None),
        params=params,
        eligibility=Eligibility(
            eligible=False,
            reasons=[REFUSALS.get(dataset_id, REFUSALS["fiscal_authorized_export"])],
        ),
        method=MethodInfo(method_id=METHOD_ID, version=METHOD_VERSION, description_uz=DESCRIPTION),
        computed_at=utcnow(),
    )


def model_safe(
    con: duckdb.DuckDBPyConnection,
    snapshot_id: str,
    dataset_id: str,
    *,
    product_key: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    period: Literal["week", "month"] = "week",
) -> AnalyticResult:
    """Receipt prices of `dataset_id` reduced to what may go to the model provider (see the module docstring)."""
    if period not in PERIODS:
        raise UnprocessableData("Davr: week yoki month.", code="period_unknown")
    params = {"dataset_id": dataset_id, "product_key": product_key, "date_from": date_from, "date_to": date_to,
              "period": period, "min_receipts": MIN_RECEIPTS, "min_merchants": MIN_MERCHANTS,
              "min_lines": MIN_LINES}  # fmt: skip
    meta = _dataset(con, dataset_id)  # refuses an unknown dataset id
    if dataset_id not in MODEL_SAFE_DATASETS:
        return _refused(snapshot_id, dataset_id, params)
    if meta is None:
        return _missing(METHOD_ID, TITLE, snapshot_id, dataset_id, params)
    where = ["o.dataset_id = ?", "o.price_type = 'receipt_line'", "o.eligible"]
    args: list[Any] = [period, dataset_id]
    if product_key:
        where.append("o.product_key = ?")
        args.append(product_key)
    if date_from:
        where.append("o.obs_date >= ?")
        args.append(date_from)
    if date_to:
        where.append("o.obs_date <= ?")
        args.append(date_to)
    cells = con.execute(
        f"""SELECT date_trunc(?, o.obs_date)::DATE AS period_start, o.product_key, o.product_id, o.unit,
                   count(DISTINCT l.receipt_id), count(DISTINCT o.owner_id), count(*),
                   quantile_cont(o.price_value, 0.25), quantile_cont(o.price_value, 0.5),
                   quantile_cont(o.price_value, 0.75), count(*) FILTER (WHERE o.promo = 'yes')
            FROM obs.price_observations o
            JOIN fiscal.line_items l ON l.line_id = o.observation_id
            WHERE {" AND ".join(where)}
            GROUP BY ALL ORDER BY period_start, o.product_key""",
        args,
    ).fetchall()
    shown = [c for c in cells if c[4] >= MIN_RECEIPTS and c[5] >= MIN_MERCHANTS and c[6] >= MIN_LINES]
    rows = []
    for c in shown:
        factor, unit_label = DISPLAY.get(c[3], (1.0, "so‘m"))
        rows.append([
            c[0], c[1], PRODUCT_LABELS.get(c[2], (c[2], ""))[0], unit_label, c[4], c[5], c[6],
            round(c[7] / factor, 2), round(c[8] / factor, 2), round(c[9] / factor, 2), c[10],
        ])  # fmt: skip
    table = ResultTable(
        name="model_safe",
        title_uz="Davr va tovar bo‘yicha chek narxlari (agregat)",
        columns=[
            _col("period_start", "Davr boshi", ColumnType.date, ColumnRole.dimension),
            _col("product_key", "SKU kaliti", ColumnType.string, ColumnRole.identifier),
            _col("product_label", "Tovar", ColumnType.string, ColumnRole.annotation),
            _col("price_unit", "Narx birligi", ColumnType.string, ColumnRole.annotation),
            _col("receipts", "Cheklar", ColumnType.integer, ColumnRole.measure, "chek"),
            _col("merchants", "Sotuvchilar", ColumnType.integer, ColumnRole.measure),
            _col("lines", "Satrlar", ColumnType.integer, ColumnRole.measure, "satr"),
            _col("price_p25", "Narx: 25-persentil", ColumnType.number, ColumnRole.measure, "so‘m"),
            _col("price_median", "Narx: median", ColumnType.number, ColumnRole.measure, "so‘m"),
            _col("price_p75", "Narx: 75-persentil", ColumnType.number, ColumnRole.measure, "so‘m"),
            _col("discounted_lines", "Chegirmali satrlar", ColumnType.integer, ColumnRole.measure, "satr"),
        ],
        rows=rows,
        row_count=len(rows),
    )
    reasons = [] if rows else [
        f"Kamida {MIN_LINES} satr, {MIN_RECEIPTS} chek va {MIN_MERCHANTS} sotuvchidan iborat davr-tovar katagi yo‘q: "
        "kichik kataklar "
        "model provayderiga berilmaydi."
    ]  # fmt: skip
    return AnalyticResult(
        kind=METHOD_ID,
        title_uz=TITLE,
        context=_context(snapshot_id, dataset_id, meta),
        params=params,
        eligibility=Eligibility(eligible=bool(rows), reasons=reasons),
        tables=[table],
        facts=[
            Fact(name="cells_shown", label_uz="Ko‘rsatilgan kataklar", value=len(shown)),
            Fact(
                name="cells_suppressed",
                label_uz="Kichikligi uchun berilmagan kataklar",
                value=len(cells) - len(shown),
            ),
            Fact(name="min_receipts", label_uz="Katakdagi eng kam chek", value=MIN_RECEIPTS, unit="chek"),
            Fact(name="min_merchants", label_uz="Katakdagi eng kam sotuvchi", value=MIN_MERCHANTS),
            Fact(name="min_lines", label_uz="Katakdagi eng kam satr", value=MIN_LINES, unit="satr"),
        ],  # fmt: skip
        method=MethodInfo(
            method_id=METHOD_ID,
            version=METHOD_VERSION,
            description_uz=DESCRIPTION,
            parameters={
                "min_receipts": MIN_RECEIPTS,
                "min_merchants": MIN_MERCHANTS,
                "min_lines": MIN_LINES,
                "period": period,
            },
        ),  # fmt: skip
        computed_at=utcnow(),
    )
