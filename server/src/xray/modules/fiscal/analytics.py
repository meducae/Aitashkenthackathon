"""Market numbers from receipts, over the current snapshot (one fiscal dataset, so one data class, per request).

  series     daily per-branch, per-SKU receipt-line prices (obs.price_observations, price_type receipt_line): lines,
             minimum, median and maximum unit price per day and branch, eligible lines only by default
  impact     how exclusions change the result, per SKU: median and mean unit price over verified-only, eligible and
             all sale lines, their differences and the excluded lines by reliability state (fiscal.line_items)
  sampling   what the sample covers (merchants, branches, regions, days, goods) and what it cannot say

Prices are per normalized unit as stored; mass is shown per kilogram (the stored per-tonne value / 1000) so retail
prices read naturally, and the column says which unit.
"""

from __future__ import annotations

import statistics
from datetime import date
from typing import Any

import duckdb

from xray.contracts.results import (
    AnalyticResult,
    ColumnRole,
    ColumnType,
    Fact,
    MethodInfo,
    QualityReport,
    ResultColumn,
    ResultTable,
    SourceFileRef,
    SourceRef,
)
from xray.core.errors import UnprocessableData
from xray.core.schemas import DataContext, Eligibility, Provenance
from xray.core.timeutil import utcnow
from xray.modules.fiscal.canon import normalize_unit
from xray.modules.fiscal.mxik import DATASET_BY_SOURCE, DEMO_DATASET

# The synthetic sample's dataset is accepted too: it exists only in the sample's own in-memory snapshot (demo.py), and
# the router's dataset pattern keeps it off the shared snapshot's endpoints.
DATASETS = tuple(sorted([*DATASET_BY_SOURCE.values(), DEMO_DATASET]))
DEFAULT_PROVENANCE = {"fiscal_receipt_check": "observed_public", "fiscal_authorized_export": "observed_authorized",
                      DEMO_DATASET: "synthetic_evaluation"}  # fmt: skip
DISPLAY = {"t": (1000.0, "so‘m/kg"), "l": (1.0, "so‘m/l"), "pcs": (1.0, "so‘m/dona"), "m": (1.0, "so‘m/m")}
ROW_CAP = 5000
METHOD_VERSION = "1"


def _col(name: str, label: str, type_: ColumnType, role: ColumnRole, unit: str | None = None) -> ResultColumn:
    return ResultColumn(name=name, type=type_, role=role, label_uz=label, unit=unit,
                        currency="UZS" if unit and unit.startswith("so‘m") else None)  # fmt: skip


def _dataset(con: duckdb.DuckDBPyConnection, dataset_id: str) -> tuple[Any, ...] | None:
    if dataset_id not in DATASETS:
        raise UnprocessableData(
            "To‘plam: fiscal_receipt_check yoki fiscal_authorized_export.", code="dataset_unknown"
        )
    return con.execute(
        "SELECT dataset_id, label, provenance, coverage_start, coverage_end, rows, notes FROM meta.datasets "
        "WHERE dataset_id = ?",
        [dataset_id],
    ).fetchone()


def _context(snapshot_id: str, dataset_id: str, row: tuple[Any, ...] | None) -> DataContext:
    import json

    if row is None:
        provenance = DEFAULT_PROVENANCE[dataset_id]
        return DataContext(dataset_id=dataset_id, dataset_label=dataset_id, provenance=Provenance(provenance),
                           snapshot_id=snapshot_id, notes=[])  # fmt: skip
    return DataContext(
        dataset_id=row[0],
        dataset_label=row[1],
        provenance=Provenance(row[2]),
        snapshot_id=snapshot_id,
        coverage_start=row[3],
        coverage_end=row[4],
        notes=list(json.loads(row[6]) if isinstance(row[6], str) else row[6] or []),
    )


def _missing(
    kind: str, title: str, snapshot_id: str, dataset_id: str, params: dict[str, Any]
) -> AnalyticResult:
    return AnalyticResult(
        kind=kind,
        title_uz=title,
        context=_context(snapshot_id, dataset_id, None),
        params=params,
        eligibility=Eligibility(
            eligible=False,
            reasons=[
                "Joriy snapshotda bu chek to‘plami yo‘q. Chek satrlari narx qatoriga faqat fiskal to‘plam bilan "
                "qurilgan snapshot orqali kiradi."
            ],  # fmt: skip
            requirements={"snapshot": "fiskal to‘plam bilan qurilgan snapshot"},
        ),
        method=MethodInfo(method_id=kind, version=METHOD_VERSION, description_uz=title),
        computed_at=utcnow(),
    )


def series(
    con: duckdb.DuckDBPyConnection,
    snapshot_id: str,
    dataset_id: str,
    *,
    product_key: str | None = None,
    entity_id: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    include_ineligible: bool = False,
) -> AnalyticResult:
    params = {"dataset_id": dataset_id, "product_key": product_key, "entity_id": entity_id,
              "date_from": date_from, "date_to": date_to, "include_ineligible": include_ineligible}  # fmt: skip
    title = "Kunlik chek narxlari: filial va tovar (SKU) bo‘yicha"
    meta = _dataset(con, dataset_id)
    if meta is None:
        return _missing("fiscal.series", title, snapshot_id, dataset_id, params)
    where = ["o.dataset_id = ?", "o.price_type = 'receipt_line'"]
    args: list[Any] = [dataset_id]
    if not include_ineligible:
        where.append("o.eligible")
    if product_key:
        where.append("o.product_key = ?")
        args.append(product_key)
    if entity_id:
        where.append("o.entity_id = ?")
        args.append(entity_id)
    if date_from:
        where.append("o.obs_date >= ?")
        args.append(date_from)
    if date_to:
        where.append("o.obs_date <= ?")
        args.append(date_to)
    rows = con.execute(
        f"""SELECT o.obs_date, o.entity_id, o.owner_id, o.region_id, o.product_key, k.label_uz, o.unit,
                   count(*) AS lines, count(*) FILTER (WHERE o.eligible) AS eligible_lines,
                   count(*) FILTER (WHERE o.promo = 'yes') AS discounted_lines,
                   min(o.price_value), median(o.price_value), max(o.price_value),
                   list(o.observation_id ORDER BY o.observation_id), list(DISTINCT o._file_id)
            FROM obs.price_observations o LEFT JOIN norm.product_keys k USING (product_key)
            WHERE {" AND ".join(where)}
            GROUP BY ALL ORDER BY o.product_key, o.entity_id, o.obs_date""",
        args,
    ).fetchall()
    excluded = con.execute(
        "SELECT reliability_state, count(*) FROM obs.price_observations WHERE dataset_id = ? AND NOT eligible "
        "GROUP BY 1 ORDER BY 1",
        [dataset_id],
    ).fetchall()
    units = sorted({r[6] for r in rows})
    unit_label = DISPLAY.get(units[0], (1.0, "so‘m"))[1] if len(units) == 1 else "so‘m (birlik ustunida)"
    table_rows = []
    for r in rows[:ROW_CAP]:
        factor = DISPLAY.get(r[6], (1.0, ""))[0]
        table_rows.append([
            r[0], r[1], r[2], r[3], r[4], r[5], DISPLAY.get(r[6], (1.0, r[6]))[1], r[7], r[8], r[9],
            round(r[10] / factor, 2), round(r[11] / factor, 2), round(r[12] / factor, 2),
        ])  # fmt: skip
    table = ResultTable(
        name="daily",
        title_uz=title,
        columns=[
            _col("obs_date", "Sana", ColumnType.date, ColumnRole.dimension),
            _col("entity_id", "Filial (kod)", ColumnType.string, ColumnRole.identifier),
            _col("owner_id", "Sotuvchi (kod)", ColumnType.string, ColumnRole.identifier),
            _col("region_id", "Hudud", ColumnType.string, ColumnRole.dimension),
            _col("product_key", "SKU kaliti", ColumnType.string, ColumnRole.identifier),
            _col("product_label", "Tovar", ColumnType.string, ColumnRole.annotation),
            _col("price_unit", "Narx birligi", ColumnType.string, ColumnRole.annotation),
            _col("lines", "Satrlar", ColumnType.integer, ColumnRole.measure, "satr"),
            _col("eligible_lines", "Tahlilga kirgan satrlar", ColumnType.integer, ColumnRole.measure, "satr"),
            _col("discounted_lines", "Chegirmali satrlar", ColumnType.integer, ColumnRole.measure, "satr"),
            _col("price_min", "Eng past narx", ColumnType.number, ColumnRole.measure, unit_label),
            _col("price_median", "Median narx", ColumnType.number, ColumnRole.measure, unit_label),
            _col("price_max", "Eng yuqori narx", ColumnType.number, ColumnRole.measure, unit_label),
        ],
        rows=table_rows,
        row_count=len(rows),
        truncated=len(rows) > ROW_CAP,
    )
    observation_ids = [i for r in rows for i in r[13]]
    file_ids = sorted({f for r in rows for f in r[14]})
    files = {
        r[0]: SourceFileRef(file_id=r[0], name=r[1], sha256=r[2])
        for r in con.execute(
            "SELECT file_id, name, sha256 FROM meta.source_files WHERE dataset_id = ? ORDER BY file_id",
            [dataset_id],
        ).fetchall()
    }
    context = _context(snapshot_id, dataset_id, meta)
    return AnalyticResult(
        kind="fiscal.series",
        title_uz=title,
        context=context,
        params=params,
        eligibility=Eligibility(
            eligible=bool(rows),
            reasons=[] if rows else ["Tanlov bo‘yicha reyestr tovariga moslashtirilgan chek satri yo‘q."],
        ),
        tables=[table],
        facts=[
            Fact(name="days", label_uz="Kunlar", value=len({r[0] for r in rows})),
            Fact(name="branches", label_uz="Filiallar", value=len({r[1] for r in rows})),
            Fact(name="skus", label_uz="SKU", value=len({r[4] for r in rows})),
            Fact(name="lines", label_uz="Chek satrlari", value=sum(r[7] for r in rows), unit="satr"),
        ],
        quality=QualityReport(
            eligible_observations=sum(r[8] for r in rows),
            excluded_observations=sum(n for _, n in excluded),
            exclusion_reasons={str(s): int(n) for s, n in excluded if s is not None},
            limitations=list(context.notes),
        ),
        method=MethodInfo(
            method_id="fiscal_daily_series",
            version=METHOD_VERSION,
            description_uz=(
                "Har bir kun, filial va SKU uchun sotuv cheki satrlarining birlik narxi: eng past, median va eng "
                "yuqori. Faqat tahlilga kiradigan (ishonchli) cheklar; chegirmali satrlar alohida sanaladi."
            ),
        ),
        source_refs=[
            SourceRef(
                dataset_id=dataset_id,
                provenance=context.provenance,
                snapshot_id=snapshot_id,
                table="obs.price_observations",
                observation_ids=observation_ids[:200],
                observation_count=len(observation_ids),
                period_start=min((r[0] for r in rows), default=None),
                period_end=max((r[0] for r in rows), default=None),
                filters={k: v for k, v in params.items() if v not in (None, False)},
                method_id="fiscal_daily_series",
                method_version=METHOD_VERSION,
                source_files=[files[f] for f in file_ids[:50] if f in files],
            )
        ],
        computed_at=utcnow(),
    )


def _per_display(unit_price: Any, printed_unit: str, display_factor: float) -> float | None:
    norm = normalize_unit(printed_unit)
    if norm is None:
        return None
    return float(unit_price) / float(norm[1]) / display_factor


def _stats(values: list[float]) -> tuple[float | None, float | None]:
    if not values:
        return None, None
    return round(statistics.median(values), 2), round(statistics.fmean(values), 2)


def impact(
    con: duckdb.DuckDBPyConnection,
    snapshot_id: str,
    dataset_id: str,
    *,
    product_key: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> AnalyticResult:
    params = {
        "dataset_id": dataset_id,
        "product_key": product_key,
        "date_from": date_from,
        "date_to": date_to,
    }
    title = "Istisnolarning narxga ta’siri"
    meta = _dataset(con, dataset_id)
    if meta is None:
        return _missing("fiscal.impact", title, snapshot_id, dataset_id, params)
    where = ["l.dataset_id = ?", "l.product_key IS NOT NULL"]
    args: list[Any] = [dataset_id]
    if product_key:
        where.append("l.product_key = ?")
        args.append(product_key)
    if date_from:
        where.append("l.purchased_date >= ?")
        args.append(date_from)
    if date_to:
        where.append("l.purchased_date <= ?")
        args.append(date_to)
    rows = con.execute(
        f"""SELECT l.product_key, k.label_uz, k.unit, l.reliability_state, l.eligible, l.unit_price, l.unit
            FROM (SELECT f.*, d.dataset_id FROM fiscal.line_items f
                  JOIN meta.datasets d ON d.source_id = f.source_id) l
            LEFT JOIN norm.product_keys k USING (product_key)
            WHERE {" AND ".join(where)} ORDER BY l.product_key, l.line_id""",
        args,
    ).fetchall()
    groups: dict[str, list[tuple[Any, ...]]] = {}
    for r in rows:
        groups.setdefault(r[0], []).append(r)
    out_rows = []
    excluded_by_state: dict[str, int] = {}
    for key, items in sorted(groups.items()):
        factor, price_unit = DISPLAY.get(items[0][2] or "", (1.0, "so‘m"))
        # fiscal.line_items keeps the price per printed unit (kg, g, ml…): convert to the key's unit, then display
        prices = [(r, _per_display(r[5], r[6], factor)) for r in items]
        all_p = [p for _, p in prices if p is not None]
        elig = [p for r, p in prices if p is not None and r[4]]
        verified = [p for r, p in prices if p is not None and r[3] == "verified"]
        med_all, mean_all = _stats(all_p)
        med_el, mean_el = _stats(elig)
        med_ver, mean_ver = _stats(verified)
        for r in items:
            if not r[4]:
                excluded_by_state[r[3]] = excluded_by_state.get(r[3], 0) + 1
        diff = round((med_el - med_all) / med_all * 100, 2) if med_el is not None and med_all else None
        out_rows.append([key, items[0][1], price_unit, len(all_p), len(elig), len(verified), med_all, med_el, med_ver,
                         mean_all, mean_el, mean_ver, diff, len(all_p) - len(elig)])  # fmt: skip
    context = _context(snapshot_id, dataset_id, meta)
    table = ResultTable(
        name="impact",
        title_uz=title,
        columns=[
            _col("product_key", "SKU kaliti", ColumnType.string, ColumnRole.identifier),
            _col("product_label", "Tovar", ColumnType.string, ColumnRole.annotation),
            _col("price_unit", "Narx birligi", ColumnType.string, ColumnRole.annotation),
            _col("lines_all", "Barcha satrlar", ColumnType.integer, ColumnRole.measure, "satr"),
            _col("lines_eligible", "Tahlilga kirgan", ColumnType.integer, ColumnRole.measure, "satr"),
            _col("lines_verified", "Tasdiqlangan (organ)", ColumnType.integer, ColumnRole.measure, "satr"),
            _col("median_all", "Median: barchasi", ColumnType.number, ColumnRole.measure, "so‘m"),
            _col("median_eligible", "Median: tahlilga kirgan", ColumnType.number, ColumnRole.measure, "so‘m"),
            _col("median_verified", "Median: tasdiqlangan", ColumnType.number, ColumnRole.measure, "so‘m"),
            _col("mean_all", "O‘rtacha: barchasi", ColumnType.number, ColumnRole.measure, "so‘m"),
            _col("mean_eligible", "O‘rtacha: tahlilga kirgan", ColumnType.number, ColumnRole.measure, "so‘m"),
            _col("mean_verified", "O‘rtacha: tasdiqlangan", ColumnType.number, ColumnRole.measure, "so‘m"),
            _col(
                "median_diff_pct",
                "Median farqi (tahlilga kirgan − barchasi)",
                ColumnType.number,
                ColumnRole.measure,
                "%",
            ),
            _col("lines_excluded", "Chiqarilgan satrlar", ColumnType.integer, ColumnRole.measure, "satr"),
        ],  # fmt: skip
        rows=out_rows,
        row_count=len(out_rows),
    )
    return AnalyticResult(
        kind="fiscal.impact",
        title_uz=title,
        context=context,
        params=params,
        eligibility=Eligibility(
            eligible=bool(out_rows),
            reasons=[] if out_rows else ["Reyestr tovariga moslashtirilgan sotuv satri yo‘q."],
        ),
        tables=[table],
        facts=[
            Fact(name="lines", label_uz="Satrlar", value=len(rows), unit="satr"),
            Fact(
                name="excluded",
                label_uz="Chiqarilgan satrlar",
                value=sum(excluded_by_state.values()),
                unit="satr",
            ),
        ],
        quality=QualityReport(
            eligible_observations=sum(r[4] for r in out_rows),
            excluded_observations=sum(excluded_by_state.values()),
            exclusion_reasons=dict(sorted(excluded_by_state.items())),
            limitations=list(context.notes),
        ),
        method=MethodInfo(
            method_id="fiscal_exclusion_impact",
            version=METHOD_VERSION,
            description_uz=(
                "Har bir SKU uchun chek satri birlik narxining median va o‘rtachasi uch to‘plamda: faqat organ "
                "tasdiqlagan, tahlilga kiradigan va barcha sotuv satrlari. Farq istisnolar natijani qancha "
                "o‘zgartirishini ko‘rsatadi."
            ),
        ),
        source_refs=[
            SourceRef(
                dataset_id=dataset_id,
                provenance=context.provenance,
                snapshot_id=snapshot_id,
                table="fiscal.line_items",
                observation_count=len(rows),
            )
        ],  # fmt: skip
        computed_at=utcnow(),
    )


def sampling(con: duckdb.DuckDBPyConnection, snapshot_id: str, dataset_id: str) -> AnalyticResult:
    params = {"dataset_id": dataset_id}
    title = "Namuna qamrovi"
    meta = _dataset(con, dataset_id)
    if meta is None:
        return _missing("fiscal.sampling", title, snapshot_id, dataset_id, params)
    regions = con.execute(
        """SELECT coalesce(l.region_id, '—'), count(DISTINCT l.receipt_id), count(*),
                  count(DISTINCT l.merchant_id), count(DISTINCT l.branch_id), count(DISTINCT l.purchased_date),
                  count(DISTINCT l.product_key)
           FROM fiscal.line_items l JOIN meta.datasets d ON d.source_id = l.source_id
           WHERE d.dataset_id = ? GROUP BY 1 ORDER BY 1""",
        [dataset_id],
    ).fetchall()
    totals = con.execute(
        """SELECT count(DISTINCT l.receipt_id), count(*), count(DISTINCT l.merchant_id), count(DISTINCT l.branch_id),
                  count(DISTINCT l.purchased_date), count(DISTINCT l.product_key),
                  count(*) FILTER (WHERE l.product_key IS NULL)
           FROM fiscal.line_items l JOIN meta.datasets d ON d.source_id = l.source_id WHERE d.dataset_id = ?""",
        [dataset_id],
    ).fetchone()
    assert totals is not None
    context = _context(snapshot_id, dataset_id, meta)
    limitation = (
        "Bu namuna, aholi bo‘yicha baho emas: cheklar tahlilchilar qo‘lidagi cheklardan iborat. Keshbek uchun "
        "ro‘yxatdan o‘tgan cheklar ham tanlangan to‘plam: iste’molchi ishtiroki, savdo nuqtalari, hudud, tovar "
        "turi va chek summasi bo‘yicha siljigan bo‘lishi mumkin. Shuning uchun bu sonlardan butun mamlakat sotuv "
        "hajmi yoki bozor ulushi chiqarilmaydi."
    )
    return AnalyticResult(
        kind="fiscal.sampling",
        title_uz=title,
        context=context,
        params=params,
        eligibility=Eligibility(eligible=totals[0] > 0),
        tables=[
            ResultTable(
                name="by_region",
                title_uz="Hududlar bo‘yicha qamrov",
                columns=[
                    _col("region_id", "Hudud", ColumnType.string, ColumnRole.dimension),
                    _col("receipts", "Cheklar", ColumnType.integer, ColumnRole.measure, "chek"),
                    _col("lines", "Satrlar", ColumnType.integer, ColumnRole.measure, "satr"),
                    _col("merchants", "Sotuvchilar", ColumnType.integer, ColumnRole.measure),
                    _col("branches", "Filiallar", ColumnType.integer, ColumnRole.measure),
                    _col("days", "Kunlar", ColumnType.integer, ColumnRole.measure),
                    _col("skus", "SKU", ColumnType.integer, ColumnRole.measure),
                ],
                rows=[list(r) for r in regions],
                row_count=len(regions),
            )
        ],
        facts=[
            Fact(name="receipts", label_uz="Cheklar", value=totals[0], unit="chek"),
            Fact(name="lines", label_uz="Satrlar", value=totals[1], unit="satr"),
            Fact(name="merchants", label_uz="Sotuvchilar", value=totals[2]),
            Fact(name="branches", label_uz="Filiallar", value=totals[3]),
            Fact(name="days", label_uz="Kunlar", value=totals[4]),
            Fact(name="skus", label_uz="Reyestr tovariga moslashtirilgan SKU", value=totals[5]),
            Fact(
                name="unmapped_lines", label_uz="MXIK moslashtirilmagan satrlar", value=totals[6], unit="satr"
            ),
        ],
        quality=QualityReport(limitations=[limitation, *context.notes]),
        method=MethodInfo(
            method_id="fiscal_sampling",
            version=METHOD_VERSION,
            description_uz="Namunadagi cheklar, sotuvchilar, filiallar, kunlar va tovarlar soni; aholi bahosi emas.",
        ),
        computed_at=utcnow(),
    )
