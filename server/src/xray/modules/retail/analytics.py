"""Retail analytics over the current snapshot's `retail.*` tables (contracts/retail.py). One dataset per call: the
authorized exports or the labelled demo, never both (data classes are never mixed).

  overview      retailers, runs and identity coverage
  products      source products with their effective identity and latest listing
  history       a product's daily listings per entity: prices, promotion and availability (derived states included)
  availability  state changes, disappearances and decline before an increase (availability.py)
  promotions    promotion episodes and regular-price changes (promotion.py)
  identity      the links as of the build, with precision on the reviewed sample
  substitutes   category alternatives and curated potential substitutes (relationships only)

Signals are leads for an analyst, never findings: an inflated reference or a decline before an increase can have an
ordinary explanation (a supplier price change, a new delivery cycle)."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from typing import Any

import duckdb

from xray.contracts.results import (
    MAX_OBSERVATION_IDS,
    AnalyticResult,
    ColumnRole,
    ColumnType,
    Fact,
    MethodInfo,
    QualityReport,
    ResultColumn,
    ResultTable,
    SourceRef,
)
from xray.contracts.retail import DATASETS, DEMO_DATASET, RETAIL_DATASET
from xray.core.errors import UnprocessableData
from xray.core.schemas import DataContext, Eligibility, Provenance
from xray.core.timeutil import utcnow
from xray.modules.retail import availability, identity, promotion, substitution
from xray.modules.retail.snapshot import LABELS, NOTES

PROVENANCE = {RETAIL_DATASET: "observed_authorized", DEMO_DATASET: "synthetic_evaluation"}
DISPLAY = {"t": (Decimal(1000), "so‘m/kg"), "l": (Decimal(1), "so‘m/l"), "pcs": (Decimal(1), "so‘m/dona"),
           "m": (Decimal(1), "so‘m/m")}  # fmt: skip
PAYABLE = ("AVAILABLE", "LIMITED_AVAILABILITY")
METHOD_VERSION = "1"
ROW_CAP = 5000
STATE_LABELS = {
    "AVAILABLE": "mavjud", "UNAVAILABLE": "mavjud emas (manba aytgan)", "LIMITED_AVAILABILITY": "cheklangan",
    "UNKNOWN": "noma’lum", "NOT_LISTED": "to‘liq ro‘yxatda yo‘q", "COLLECTION_FAILED": "yig‘ish muvaffaqiyatsiz",
}  # fmt: skip
GAP_NOTE = (
    "COLLECTION_FAILED va UNKNOWN — ma’lumot yo‘qligi, mahsulot yo‘qligi emas: ular holat o‘zgarishiga, yo‘qolishga "
    "va signallarga hisoblanmaydi."
)
ONLINE_NOTE = "Mavjudlik — manba ro‘yxatidagi holat; do‘kondagi qoldiq tasdiqlanmagan."


def _col(name: str, label: str, type_: ColumnType, role: ColumnRole, unit: str | None = None) -> ResultColumn:
    return ResultColumn(name=name, type=type_, role=role, label_uz=label, unit=unit,
                        currency="UZS" if unit and unit.startswith("so‘m") else None)  # fmt: skip


S, D, INT, N, X, B = (ColumnType.string, ColumnType.date, ColumnType.integer, ColumnType.number, ColumnType.decimal,
                    ColumnType.boolean)  # fmt: skip
DIM, MEA, IDN, ANN = ColumnRole.dimension, ColumnRole.measure, ColumnRole.identifier, ColumnRole.annotation


def _money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


def _display(unit_price: float | None, unit: str | None) -> float | None:
    if unit_price is None or unit is None:
        return None
    factor = DISPLAY.get(unit, (Decimal(1), ""))[0]
    return float((Decimal(str(unit_price)) / factor).quantize(Decimal("0.01")))


def _check(dataset_id: str) -> None:
    if dataset_id not in DATASETS:
        raise UnprocessableData("To‘plam: " + " yoki ".join(DATASETS) + ".", code="dataset_unknown")


def _present(con: duckdb.DuckDBPyConnection, dataset_id: str) -> bool:
    try:
        row = con.execute(
            "SELECT count(*) FROM retail.collection_runs WHERE dataset_id = ?", [dataset_id]
        ).fetchone()
    except duckdb.CatalogException:
        return False
    return bool(row and row[0])


def _context(con: duckdb.DuckDBPyConnection, snapshot_id: str, dataset_id: str) -> DataContext:
    row = con.execute(
        "SELECT label, provenance, coverage_start, coverage_end, notes FROM meta.datasets WHERE dataset_id = ?",
        [dataset_id],
    ).fetchone()
    if (
        row is None
    ):  # the demo's meta row is written by the demo stage; a snapshot without it still says what it is
        period = con.execute("SELECT min(obs_date), max(obs_date) FROM retail.listings WHERE dataset_id = ?",
                             [dataset_id]).fetchone()  # fmt: skip
        return DataContext(dataset_id=dataset_id, dataset_label=LABELS[dataset_id],
                           provenance=Provenance(PROVENANCE[dataset_id]), snapshot_id=snapshot_id,
                           coverage_start=period[0] if period else None, coverage_end=period[1] if period else None,
                           notes=list(NOTES[dataset_id]))  # fmt: skip
    notes = json.loads(row[4]) if isinstance(row[4], str) else list(row[4] or [])
    return DataContext(dataset_id=dataset_id, dataset_label=row[0], provenance=Provenance(row[1]),
                       snapshot_id=snapshot_id, coverage_start=row[2], coverage_end=row[3], notes=notes)  # fmt: skip


def _method(kind: str, description: str, parameters: dict[str, Any] | None = None) -> MethodInfo:
    return MethodInfo(
        method_id=kind, version=METHOD_VERSION, description_uz=description, parameters=parameters or {}
    )


def _missing(
    kind: str, title: str, snapshot_id: str, dataset_id: str, params: dict[str, Any]
) -> AnalyticResult:
    return AnalyticResult(
        kind=kind, title_uz=title,
        context=DataContext(dataset_id=dataset_id, dataset_label=LABELS[dataset_id],
                            provenance=Provenance(PROVENANCE[dataset_id]), snapshot_id=snapshot_id,
                            notes=list(NOTES[dataset_id])),
        params=params,
        eligibility=Eligibility(
            eligible=False,
            reasons=["Joriy snapshotda bu chakana to‘plam yo‘q." + (
                " Ruxsatli eksport yuklangach, keyingi snapshotda paydo bo‘ladi." if dataset_id == RETAIL_DATASET
                else " Namuna to‘plami snapshot qurilishida yaratiladi.")],
            requirements={"snapshot": f"{dataset_id} bilan qurilgan snapshot"},
        ),
        method=_method(kind, title), computed_at=utcnow(),
    )  # fmt: skip


def _ref(ctx: DataContext, table: str, ids: list[str], filters: dict[str, Any],
         period: tuple[date | None, date | None] = (None, None)) -> SourceRef:  # fmt: skip
    return SourceRef(dataset_id=ctx.dataset_id, provenance=ctx.provenance, snapshot_id=ctx.snapshot_id, table=table,
                     observation_ids=ids[:MAX_OBSERVATION_IDS], observation_count=len(ids),
                     observation_ids_truncated=len(ids) > MAX_OBSERVATION_IDS, period_start=period[0],
                     period_end=period[1], filters={k: v for k, v in filters.items() if v is not None},
                     method_id=None, method_version=METHOD_VERSION)  # fmt: skip


def _table(name: str, title: str, columns: list[ResultColumn], rows: list[list[Any]]) -> ResultTable:
    return ResultTable(name=name, title_uz=title, columns=columns, rows=rows[:ROW_CAP], row_count=len(rows),
                       truncated=len(rows) > ROW_CAP)  # fmt: skip


def _result(kind: str, title: str, ctx: DataContext, params: dict[str, Any], tables: list[ResultTable],
            facts: list[Fact], method: MethodInfo, refs: list[SourceRef],
            quality: QualityReport | None = None) -> AnalyticResult:  # fmt: skip
    return AnalyticResult(kind=kind, title_uz=title, context=ctx, params=params, eligibility=Eligibility(eligible=True),
                          tables=tables, facts=facts, quality=quality or QualityReport(), method=method,
                          source_refs=refs, computed_at=utcnow())  # fmt: skip


# --------------------------------------------------------------------------------------------------------- overview
def overview(con: duckdb.DuckDBPyConnection, snapshot_id: str, dataset_id: str) -> AnalyticResult:
    kind, title = "retail.overview", "Chakana tarmoqlar: yig‘ish, identifikatsiya va qamrov"
    _check(dataset_id)
    if not _present(con, dataset_id):
        return _missing(kind, title, snapshot_id, dataset_id, {"dataset_id": dataset_id})
    ctx = _context(con, snapshot_id, dataset_id)
    rows = con.execute(
        """WITH p AS (SELECT retailer_id, count(*) AS products,
                             count(*) FILTER (WHERE relation <> 'UNRESOLVED_MATCH') AS resolved
                      FROM retail.source_products WHERE dataset_id = ? GROUP BY 1),
                r AS (SELECT retailer_id, count(DISTINCT _file_id) FILTER (WHERE status = 'complete') AS complete,
                             count(DISTINCT _file_id) FILTER (WHERE status = 'partial') AS partial,
                             count(DISTINCT _file_id) FILTER (WHERE status = 'failed') AS failed,
                             bool_or(schema_changed) AS schema_changed
                      FROM retail.collection_runs WHERE dataset_id = ? GROUP BY 1),
                l AS (SELECT retailer_id, string_agg(DISTINCT geographic_scope, ', ') AS scopes,
                             count(DISTINCT entity_id) AS entities, min(obs_date) AS first, max(obs_date) AS last,
                             count(*) FILTER (WHERE in_series) AS in_series
                      FROM retail.listings WHERE dataset_id = ? GROUP BY 1)
           SELECT r.retailer_id, l.scopes, l.entities, p.products, p.resolved, l.in_series, r.complete, r.partial,
                  r.failed, r.schema_changed, l.first, l.last
           FROM r LEFT JOIN p USING (retailer_id) LEFT JOIN l USING (retailer_id) ORDER BY 1""",
        [dataset_id, dataset_id, dataset_id],
    ).fetchall()
    states = dict(con.execute("SELECT availability_status, count(*) FROM retail.listings WHERE dataset_id = ? "
                              "GROUP BY 1", [dataset_id]).fetchall())  # fmt: skip
    relations = dict(con.execute("SELECT relation, count(*) FROM retail.source_products WHERE dataset_id = ? "
                                 "GROUP BY 1", [dataset_id]).fetchall())  # fmt: skip
    in_series = sum(r[5] or 0 for r in rows)
    columns = [
        _col("retailer_id", "Tarmoq", S, IDN), _col("scopes", "Narx darajasi", S, DIM),
        _col("entities", "Filial / katalog", INT, MEA), _col("products", "Mahsulotlar", INT, MEA),
        _col("resolved", "Identifikatsiya qilingan", INT, MEA), _col("in_series", "Narx qatoridagi kuzatuvlar", INT, MEA),
        _col("runs_complete", "To‘liq urinishlar", INT, MEA), _col("runs_partial", "Qisman urinishlar", INT, MEA),
        _col("runs_failed", "Muvaffaqiyatsiz urinishlar", INT, MEA),
        _col("schema_changed", "Eksport tuzilishi o‘zgargan", B, ANN), _col("first_date", "Birinchi kun", D, DIM),
        _col("last_date", "Oxirgi kun", D, DIM),
    ]  # fmt: skip
    facts = [
        Fact(name="products", label_uz="Manba mahsulotlari", value=sum(relations.values())),
        Fact(name="exact", label_uz="Aniq mahsulot (GTIN)", value=relations.get("EXACT_PRODUCT_MATCH", 0)),
        Fact(name="comparable", label_uz="Birlik narxi solishtiriladigan",
             value=relations.get("COMPARABLE_UNIT_PRICE", 0)),
        Fact(name="unresolved", label_uz="Aniqlanmagan (ko‘rib chiqishda)", value=relations.get("UNRESOLVED_MATCH", 0),
             note="Narx qatoriga kirmaydi."),
        Fact(name="price_rows", label_uz="Narx qatoridagi kuzatuvlar", value=in_series),
        Fact(name="collection_failed", label_uz="Yig‘ish muvaffaqiyatsiz (kuzatuv)",
             value=states.get("COLLECTION_FAILED", 0), note="Mahsulot yo‘qligi sifatida hisoblanmaydi."),
        Fact(name="stated_unavailable", label_uz="Manba aytgan: mavjud emas", value=states.get("UNAVAILABLE", 0)),
        Fact(name="not_listed", label_uz="To‘liq ro‘yxatda yo‘q", value=states.get("NOT_LISTED", 0)),
    ]  # fmt: skip
    warnings = [f"{r[0]}: eksport tuzilishi oldingi yuklashdan farq qiladi." for r in rows if r[9]]
    return _result(
        kind, title, ctx, {"dataset_id": dataset_id},
        [_table("retailers", "Tarmoqlar", columns, [[*r[:9], bool(r[9]), r[10], r[11]] for r in rows])], facts,
        _method(kind, "Yig‘ish urinishlari, manba mahsulotlari va ularning identifikatsiyasi bo‘yicha qamrov."),
        [_ref(ctx, "retail.collection_runs", [], {"dataset_id": dataset_id}, (ctx.coverage_start, ctx.coverage_end))],
        QualityReport(limitations=[ONLINE_NOTE, GAP_NOTE], warnings=warnings,
                      coverage={"retailers": len(rows), "states": states}),
    )  # fmt: skip


# --------------------------------------------------------------------------------------------------------- products
def products(
    con: duckdb.DuckDBPyConnection, snapshot_id: str, dataset_id: str, *, retailer_id: str | None = None,
    relation: str | None = None, product_id: str | None = None,
) -> AnalyticResult:  # fmt: skip
    kind, title = "retail.products", "Manba mahsulotlari va identifikatsiya"
    _check(dataset_id)
    params = {
        "dataset_id": dataset_id,
        "retailer_id": retailer_id,
        "relation": relation,
        "product_id": product_id,
    }
    if not _present(con, dataset_id):
        return _missing(kind, title, snapshot_id, dataset_id, params)
    ctx = _context(con, snapshot_id, dataset_id)
    rows = con.execute(
        """WITH last AS (SELECT source_product_id, max(obs_date) AS last_day, min(obs_date) AS first_day,
                                count(*) FILTER (WHERE availability_basis = 'stated') AS listings,
                                count(*) FILTER (WHERE in_series) AS in_series, count(DISTINCT entity_id) AS entities
                         FROM retail.listings WHERE dataset_id = ? GROUP BY 1)
           SELECT p.source_product_id, p.retailer_id, p.source_sku, p.product_name, p.name_script, p.brand, p.gtin,
                  p.gtin_status, p.package_quantity, p.package_unit, p.norm_unit, p.relation, p.product_id,
                  p.identity_id, p.product_key, last.entities, last.listings, last.in_series, last.first_day,
                  last.last_day
           FROM retail.source_products p LEFT JOIN last USING (source_product_id)
           WHERE p.dataset_id = ? AND (? IS NULL OR p.retailer_id = ?) AND (? IS NULL OR p.relation = ?)
             AND (? IS NULL OR p.product_id = ?)
           ORDER BY p.retailer_id, p.source_sku""",
        [dataset_id, dataset_id, retailer_id, retailer_id, relation, relation, product_id, product_id],
    ).fetchall()
    columns = [
        _col("source_product_id", "Manba mahsuloti", S, IDN), _col("retailer_id", "Tarmoq", S, DIM),
        _col("source_sku", "SKU", S, IDN), _col("product_name", "Manbadagi nom", S, DIM),
        _col("name_script", "Yozuv", S, ANN), _col("brand", "Brend", S, DIM), _col("gtin", "GTIN", S, IDN),
        _col("gtin_status", "GTIN holati", S, ANN), _col("package_quantity", "Qadoq", X, DIM),
        _col("package_unit", "Qadoq birligi", S, DIM), _col("norm_unit", "O‘lchov birligi", S, DIM),
        _col("relation", "Identifikatsiya", S, DIM), _col("product_id", "Katalog tovari", S, IDN),
        _col("identity_id", "Identifikator", S, IDN), _col("product_key", "Narx qatori kaliti", S, IDN),
        _col("entities", "Filial / katalog", INT, MEA), _col("listings", "Kuzatuv", INT, MEA),
        _col("in_series", "Narx qatorida", INT, MEA), _col("first_date", "Birinchi kun", D, DIM),
        _col("last_date", "Oxirgi kun", D, DIM),
    ]  # fmt: skip
    out = [[*r[:8], None if r[8] is None else str(r[8]), *r[9:15], r[15] or 0, r[16] or 0, r[17] or 0, r[18], r[19]]
           for r in rows]  # fmt: skip
    counts = Counter(r[11] for r in rows)
    return _result(
        kind, title, ctx, params, [_table("products", title, columns, out)],
        [Fact(name=k.lower(), label_uz=k, value=v) for k, v in sorted(counts.items())],
        _method(kind, "Avval GTIN (GS1 tekshiruv raqami), keyin nom, qadoq va birlik qoidalari; noaniq moslik "
                      "ko‘rib chiqishga yuboriladi. Manbadagi nom o‘zgarishsiz saqlanadi."),
        [_ref(ctx, "retail.source_products", [], params)],
        QualityReport(limitations=["Aniqlanmagan mahsulotlar narx qatoriga kirmaydi."]),
    )  # fmt: skip


# --------------------------------------------------------------------------------------------------------- history
def history(
    con: duckdb.DuckDBPyConnection, snapshot_id: str, dataset_id: str, *, source_product_id: str | None = None,
    product_key: str | None = None, entity_id: str | None = None, date_from: date | None = None,
    date_to: date | None = None,
) -> AnalyticResult:  # fmt: skip
    kind, title = "retail.history", "Narx va mavjudlik tarixi"
    _check(dataset_id)
    params = {"dataset_id": dataset_id, "source_product_id": source_product_id, "product_key": product_key,
              "entity_id": entity_id, "date_from": date_from, "date_to": date_to}  # fmt: skip
    if (source_product_id is None) == (product_key is None):
        raise UnprocessableData(
            "source_product_id yoki product_key dan bittasi kerak.", code="history_target"
        )
    if not _present(con, dataset_id):
        return _missing(kind, title, snapshot_id, dataset_id, params)
    ctx = _context(con, snapshot_id, dataset_id)
    rows = con.execute(
        """SELECT l.obs_date, l.retailer_id, l.entity_id, l.geographic_scope, l.region_id, l.source_product_id,
                  p.product_name, l.regular_price, l.promotional_price, l.shelf_price, l.unit_price, p.norm_unit,
                  l.promotion_status, l.availability_status, l.availability_basis, l.in_series, l.quality_status,
                  l.observation_id, p.product_key, p.relation
           FROM retail.listings l JOIN retail.source_products p USING (dataset_id, source_product_id)
           WHERE l.dataset_id = ? AND (? IS NULL OR l.source_product_id = ?) AND (? IS NULL OR p.product_key = ?)
             AND (? IS NULL OR l.entity_id = ?) AND (? IS NULL OR l.obs_date >= ?) AND (? IS NULL OR l.obs_date <= ?)
           ORDER BY l.obs_date, l.entity_id, l.source_product_id""",
        [dataset_id, source_product_id, source_product_id, product_key, product_key, entity_id, entity_id,
         date_from, date_from, date_to, date_to],
    ).fetchall()  # fmt: skip
    if not rows:
        raise UnprocessableData("Bu mahsulot uchun kuzatuv yo‘q.", code="history_empty")
    unit = rows[0][11]
    unit_label = DISPLAY.get(unit or "", (Decimal(1), "so‘m"))[1]
    columns = [
        _col("obs_date", "Kun", D, DIM), _col("retailer_id", "Tarmoq", S, DIM), _col("entity_id", "Filial / katalog", S, DIM),
        _col("geographic_scope", "Narx darajasi", S, DIM), _col("region_id", "Hudud", S, DIM),
        _col("source_product_id", "Manba mahsuloti", S, IDN), _col("product_name", "Manbadagi nom", S, DIM),
        _col("regular_price", "Odatiy narx", X, MEA, "so‘m"), _col("promotional_price", "Aksiya narxi", X, MEA, "so‘m"),
        _col("shelf_price", "Javon narxi", X, MEA, "so‘m"), _col("unit_price", "Birlik narxi", N, MEA, unit_label),
        _col("promotion_status", "Aksiya", S, ANN), _col("availability_status", "Mavjudlik", S, ANN),
        _col("availability_basis", "Asos", S, ANN), _col("in_series", "Narx qatorida", B, ANN),
        _col("quality_status", "Sifat", S, ANN), _col("observation_id", "Kuzatuv", S, IDN),
    ]  # fmt: skip
    out = [[r[0], r[1], r[2], r[3], r[4], r[5], r[6], _money(r[7]), _money(r[8]), _money(r[9]),
            _display(r[10], r[11]), r[12], r[13], r[14], r[15], r[16], r[17]] for r in rows]  # fmt: skip
    states = Counter(r[13] for r in rows)
    ids = [r[17] for r in rows if r[14] == "stated"]
    keys = sorted({r[18] for r in rows if r[18]})
    facts = [
        Fact(name="days", label_uz="Kunlar", value=len({r[0] for r in rows})),
        Fact(name="entities", label_uz="Filial / katalog", value=len({r[2] for r in rows})),
        Fact(name="relation", label_uz="Identifikatsiya", value=rows[0][19]),
        Fact(name="product_key", label_uz="Narx qatori kaliti", value=keys[0] if len(keys) == 1 else None,
             note="Market DNA va narx qatorlari shu kalit bilan ochiladi." if keys else "Aniqlanmagan: narx qatori yo‘q."),
        *[Fact(name=f"state_{k.lower()}", label_uz=STATE_LABELS[k], value=v) for k, v in sorted(states.items())],
    ]  # fmt: skip
    return _result(
        kind, title, ctx, params, [_table("history", title, columns, out)], facts,
        _method(kind, "Kunlik ro‘yxat: manba aytgan holat va narxlar; ro‘yxatda bo‘lmagan kutilgan mahsulot uchun "
                      "holat yig‘ish urinishidan chiqariladi. Bo‘sh kunlar to‘ldirilmaydi."),
        [_ref(ctx, "retail.listings", ids, params, (rows[0][0], rows[-1][0]))],
        QualityReport(eligible_observations=sum(1 for r in rows if r[15]),
                      excluded_observations=sum(1 for r in rows if not r[15]),
                      exclusion_reasons=dict(Counter(_why_out(r[13], r[14], r[19], r[10]) for r in rows if not r[15])),
                      limitations=[ONLINE_NOTE, GAP_NOTE]),
    )  # fmt: skip


def _why_out(status: str, basis: str, relation: str, unit_price: float | None) -> str:
    if basis != "stated":
        return status.lower()
    if relation == "UNRESOLVED_MATCH":
        return "unresolved_identity"
    if status == "UNAVAILABLE":
        return "stated_unavailable"
    if unit_price is None:
        return "no_unit_price"
    return "quality"


# ------------------------------------------------------------------------------------------- series per product
def _series(
    con: duckdb.DuckDBPyConnection, dataset_id: str, retailer_id: str | None, product_id: str | None
) -> tuple[dict[tuple[str, str], list[tuple[Any, ...]]], dict[str, tuple[str, str, str | None]]]:
    rows = con.execute(
        """SELECT l.source_product_id, l.entity_id, l.obs_date, l.availability_status, l.regular_price, l.shelf_price,
                  l.promotion_status, l.observation_id
           FROM retail.listings l JOIN retail.source_products p USING (dataset_id, source_product_id)
           WHERE l.dataset_id = ? AND (? IS NULL OR l.retailer_id = ?) AND (? IS NULL OR p.product_id = ?)
           ORDER BY 1, 2, 3""",
        [dataset_id, retailer_id, retailer_id, product_id, product_id],
    ).fetchall()
    series: dict[tuple[str, str], list[tuple[Any, ...]]] = defaultdict(list)
    for r in rows:
        series[(r[0], r[1])].append(r)
    names = {r[0]: (r[1], r[2], r[3]) for r in con.execute(
        "SELECT source_product_id, retailer_id, product_name, product_id FROM retail.source_products "
        "WHERE dataset_id = ?", [dataset_id]).fetchall()}  # fmt: skip
    return series, names


def availability_events(
    con: duckdb.DuckDBPyConnection, snapshot_id: str, dataset_id: str, *, retailer_id: str | None = None,
    product_id: str | None = None,
) -> AnalyticResult:  # fmt: skip
    kind, title = "retail.availability", "Mavjudlik: o‘zgarishlar va narx oshishidan oldingi kamayish"
    _check(dataset_id)
    params = {"dataset_id": dataset_id, "retailer_id": retailer_id, "product_id": product_id}
    if not _present(con, dataset_id):
        return _missing(kind, title, snapshot_id, dataset_id, params)
    ctx = _context(con, snapshot_id, dataset_id)
    series, names = _series(con, dataset_id, retailer_id, product_id)
    events: list[list[Any]] = []
    states: list[list[Any]] = []
    totals: Counter[str] = Counter()
    for (sp, entity), rows in sorted(series.items()):
        points = [availability.Point(r[2], r[3], r[4] if r[3] in PAYABLE and r[6] != "promotion" else None,
                                     r[6] == "promotion") for r in rows]  # fmt: skip
        count = Counter(p.status for p in points)
        totals.update(count)
        retailer, name, pid = names[sp]
        states.append([retailer, entity, sp, name, pid, *(count.get(s, 0) for s in STATE_LABELS)])
        for day, a, b in availability.transitions(points):
            gone = a in PAYABLE and b in availability.OUT
            event = (
                "disappeared"
                if gone
                else ("returned" if b in PAYABLE and a in availability.OUT else "changed")
            )
            events.append([day, retailer, entity, sp, name, pid, event, a, b, None, None, None])
        for d in availability.declines_before_increases(points):
            events.append([d.increase_day, retailer, entity, sp, name, pid, "decline_before_increase", None, None,
                           float(d.increase_pct), ", ".join(x.isoformat() for x in d.decline_days),
                           ", ".join(x.isoformat() for x in d.gap_days) or None])  # fmt: skip
    events.sort(key=lambda e: (e[0], e[1], e[2], e[3]))
    ev_cols = [
        _col("day", "Kun", D, DIM), _col("retailer_id", "Tarmoq", S, DIM), _col("entity_id", "Filial / katalog", S, DIM),
        _col("source_product_id", "Manba mahsuloti", S, IDN), _col("product_name", "Manbadagi nom", S, DIM),
        _col("product_id", "Katalog tovari", S, IDN), _col("event", "Hodisa", S, ANN), _col("from_state", "Oldin", S, ANN),
        _col("to_state", "Keyin", S, ANN), _col("increase_pct", "Narx oshishi", N, MEA, "%"),
        _col("decline_days", "Kamayish kunlari", S, ANN), _col("gap_days", "Ma’lumotsiz kunlar (hisoblanmagan)", S, ANN),
    ]  # fmt: skip
    st_cols = [
        _col("retailer_id", "Tarmoq", S, DIM), _col("entity_id", "Filial / katalog", S, DIM),
        _col("source_product_id", "Manba mahsuloti", S, IDN), _col("product_name", "Manbadagi nom", S, DIM),
        _col("product_id", "Katalog tovari", S, IDN),
        *[_col(s.lower(), STATE_LABELS[s], INT, MEA) for s in STATE_LABELS],
    ]  # fmt: skip
    kinds = Counter(e[6] for e in events)
    facts = [
        Fact(name="disappeared", label_uz="Yo‘qolish (mavjud → yo‘q)", value=kinds.get("disappeared", 0)),
        Fact(name="returned", label_uz="Qaytish", value=kinds.get("returned", 0)),
        Fact(name="decline_before_increase", label_uz="Narx oshishidan oldin kamayish",
             value=kinds.get("decline_before_increase", 0), note="Ta’minot sharoiti haqida ishora, ayblov emas."),
        Fact(name="collection_failed", label_uz=STATE_LABELS["COLLECTION_FAILED"],
             value=totals.get("COLLECTION_FAILED", 0), note="Mahsulot yo‘qligi sifatida hisoblanmaydi."),
        Fact(name="unknown", label_uz=STATE_LABELS["UNKNOWN"], value=totals.get("UNKNOWN", 0)),
    ]  # fmt: skip
    return _result(
        kind, title, ctx, params,
        [_table("events", "Hodisalar", ev_cols, events), _table("states", "Holatlar soni", st_cols, states)], facts,
        _method(kind, "Holat o‘zgarishlari faqat dalil holatlari orasida (AVAILABLE, LIMITED, UNAVAILABLE, NOT_LISTED); "
                      "narx oshishi — aksiyasiz odatiy narxning kamida 5% ko‘tarilishi, kamayish — undan oldingi "
                      "14 kunda.",
                {"lookback_days": availability.LOOKBACK_DAYS,
                 "min_increase_pct": float(availability.MIN_INCREASE_PCT)}),
        [_ref(ctx, "retail.listings", [], params)],
        QualityReport(limitations=[ONLINE_NOTE, GAP_NOTE], coverage={"series": len(series), "states": dict(totals)}),
    )  # fmt: skip


# ------------------------------------------------------------------------------------------------------- promotions
def promotions(
    con: duckdb.DuckDBPyConnection, snapshot_id: str, dataset_id: str, *, retailer_id: str | None = None,
    product_id: str | None = None,
) -> AnalyticResult:  # fmt: skip
    kind, title = "retail.promotions", "Aksiyalar: tugashi, tarkibiy oshish va ma’lum qilingan chegirma"
    _check(dataset_id)
    params = {"dataset_id": dataset_id, "retailer_id": retailer_id, "product_id": product_id}
    if not _present(con, dataset_id):
        return _missing(kind, title, snapshot_id, dataset_id, params)
    ctx = _context(con, snapshot_id, dataset_id)
    series, names = _series(con, dataset_id, retailer_id, product_id)
    episodes: list[list[Any]] = []
    changes: list[list[Any]] = []
    for (sp, entity), rows in sorted(series.items()):
        points = [promotion.Point(r[2], r[5], r[4], r[6] == "promotion") for r in rows
                  if r[5] is not None and r[3] in PAYABLE]  # fmt: skip
        if not points:
            continue
        retailer, name, pid = names[sp]
        for e in promotion.episodes(points):
            episodes.append([e.start, e.end, retailer, entity, sp, name, pid, e.days, _money(e.promo_price),
                             _money(e.stated_regular), _money(e.regular_before),
                             None if e.stated_discount_pct is None else float(e.stated_discount_pct),
                             _money(e.reference_price), e.reference_days,
                             None if e.discount_vs_reference_pct is None else float(e.discount_vs_reference_pct),
                             e.after, _money(e.after_price), ", ".join(e.signals) or None])  # fmt: skip
        for c in promotion.regular_changes(points):
            changes.append([c.day, retailer, entity, sp, name, pid, _money(c.previous), _money(c.price),
                            float(c.change_pct), c.persisted, c.after_promotion])  # fmt: skip
    ep_cols = [
        _col("start", "Boshlanish", D, DIM), _col("end", "Tugash", D, DIM), _col("retailer_id", "Tarmoq", S, DIM),
        _col("entity_id", "Filial / katalog", S, DIM), _col("source_product_id", "Manba mahsuloti", S, IDN),
        _col("product_name", "Manbadagi nom", S, DIM), _col("product_id", "Katalog tovari", S, IDN),
        _col("days", "Kunlar", INT, MEA), _col("promo_price", "Aksiya narxi", X, MEA, "so‘m"),
        _col("stated_regular", "Ko‘rsatilgan odatiy narx", X, MEA, "so‘m"),
        _col("regular_before", "Aksiyadan oldingi narx", X, MEA, "so‘m"),
        _col("stated_discount_pct", "Ma’lum qilingan chegirma", N, MEA, "%"),
        _col("reference_price", "30 kunlik o‘rtacha", X, MEA, "so‘m"), _col("reference_days", "Kuzatilgan kunlar", INT, MEA),
        _col("discount_vs_reference_pct", "30 kunlik o‘rtachaga nisbatan", N, MEA, "%"),
        _col("after", "Aksiyadan keyin", S, ANN), _col("after_price", "Keyingi odatiy narx", X, MEA, "so‘m"),
        _col("signals", "Ko‘rib chiqish signallari", S, ANN),
    ]  # fmt: skip
    ch_cols = [
        _col("day", "Kun", D, DIM), _col("retailer_id", "Tarmoq", S, DIM), _col("entity_id", "Filial / katalog", S, DIM),
        _col("source_product_id", "Manba mahsuloti", S, IDN), _col("product_name", "Manbadagi nom", S, DIM),
        _col("product_id", "Katalog tovari", S, IDN), _col("previous", "Oldingi narx", X, MEA, "so‘m"),
        _col("price", "Yangi narx", X, MEA, "so‘m"), _col("change_pct", "O‘zgarish", N, MEA, "%"),
        _col("persisted", "Saqlandi", B, ANN), _col("after_promotion", "Aksiyadan keyin", B, ANN),
    ]  # fmt: skip
    after = Counter(e[15] for e in episodes)
    signals = Counter(s for e in episodes for s in (e[17] or "").split(", ") if s)
    facts = [
        Fact(name="episodes", label_uz="Aksiya epizodlari", value=len(episodes)),
        Fact(name="returned_to_regular", label_uz="Odatiy narxga qaytdi", value=after.get("returned_to_regular", 0)),
        Fact(name="structural_increase", label_uz="Aksiyadan keyin tarkibiy oshish",
             value=after.get("structural_increase", 0)),
        *[Fact(name=s, label_uz=s, value=v, note="Ko‘rib chiqish uchun ishora, huquqiy xulosa emas.")
          for s, v in sorted(signals.items())],
    ]  # fmt: skip
    return _result(
        kind, title, ctx, params,
        [_table("episodes", "Aksiya epizodlari", ep_cols, episodes),
         _table("regular_changes", "Odatiy narx o‘zgarishlari", ch_cols, changes)], facts,
        _method(kind, "Epizod — aksiyadagi ketma-ket kuzatilgan kunlar. Taqqoslash narxi — boshlanishdan oldingi 30 kun "
                      "javon narxlarining o‘rtachasi (aksiyalar bilan). Keyingi 2 odatiy kuzatuv aksiyadan oldingi "
                      "narxdan 2% dan ortiq yuqori bo‘lsa — tarkibiy oshish, aks holda aksiya tugashi.",
                {"tolerance": float(promotion.TOLERANCE), "reference_days": promotion.REFERENCE_DAYS,
                 "after_days": promotion.AFTER_DAYS, "repeat_window_days": promotion.REPEAT_WINDOW}),
        [_ref(ctx, "retail.listings", [], params)],
        QualityReport(limitations=["Faqat mavjud deb ko‘rsatilgan kunlarning javon narxi ishlatiladi.",
                                   "Bo‘sh kunlar to‘ldirilmaydi: taqqoslash narxi kuzatilgan kunlar soni bilan beriladi."]),
    )  # fmt: skip


# --------------------------------------------------------------------------------------------------------- identity
def identity_links(
    con: duckdb.DuckDBPyConnection, snapshot_id: str, dataset_id: str, *, status: str | None = None
) -> AnalyticResult:
    kind, title = "retail.identity", "Identifikatsiya bog‘lanishlari va aniqlik"
    _check(dataset_id)
    params = {"dataset_id": dataset_id, "status": status}
    if not _present(con, dataset_id):
        return _missing(kind, title, snapshot_id, dataset_id, params)
    ctx = _context(con, snapshot_id, dataset_id)
    rows = con.execute(
        """SELECT k.link_id, k.source_product_id, p.retailer_id, p.product_name, p.gtin_status, k.relation,
                  k.target_kind, k.target_id, k.product_id, k.norm_unit, k.method, k.score, k.status, k.decided_at,
                  k.evidence, p.relation
           FROM retail.identity_links k JOIN retail.source_products p USING (dataset_id, source_product_id)
           WHERE k.dataset_id = ? AND (? IS NULL OR k.status = ?) ORDER BY p.retailer_id, p.source_sku, k.link_id""",
        [dataset_id, status, status],
    ).fetchall()
    decided = [(r[0], r[10], "confirm" if r[12] == "confirmed" else "reject") for r in rows
               if r[13] is not None and r[12] in ("confirmed", "rejected")]  # fmt: skip
    prec = identity.precision(decided)
    cols = [
        _col("link_id", "Bog‘lanish", S, IDN), _col("source_product_id", "Manba mahsuloti", S, IDN),
        _col("retailer_id", "Tarmoq", S, DIM), _col("product_name", "Manbadagi nom", S, DIM),
        _col("gtin_status", "GTIN holati", S, ANN), _col("relation", "Bog‘lanish turi", S, DIM),
        _col("target_kind", "Nishon turi", S, DIM), _col("target_id", "Nishon", S, IDN),
        _col("product_id", "Katalog tovari", S, IDN), _col("norm_unit", "O‘lchov birligi", S, DIM),
        _col("method", "Usul", S, DIM), _col("score", "O‘xshashlik", N, MEA), _col("status", "Holat", S, ANN),
        _col("decided_at", "Qaror vaqti", ColumnType.datetime, DIM), _col("evidence", "Dalil", S, ANN),
        _col("effective_relation", "Natija", S, ANN),
    ]  # fmt: skip
    out = [[*r[:13], r[13], r[14] if isinstance(r[14], str) else json.dumps(r[14], ensure_ascii=False), r[15]]
           for r in rows]  # fmt: skip
    p_cols = [
        _col("method", "Usul", S, DIM), _col("reviewed", "Ko‘rib chiqilgan", INT, MEA),
        _col("confirmed", "Tasdiqlangan", INT, MEA), _col("rejected", "Rad etilgan", INT, MEA),
        _col("precision", "Aniqlik", N, MEA), _col("ci_low", "95% quyi", N, MEA), _col("ci_high", "95% yuqori", N, MEA),
    ]  # fmt: skip
    p_rows = [[m.method, m.reviewed, m.confirmed, m.rejected, m.precision, m.ci_low, m.ci_high] for m in prec]
    statuses = Counter(r[12] for r in rows)
    return _result(
        kind, title, ctx, params,
        [_table("links", "Bog‘lanishlar", cols, out), _table("precision", "Ko‘rib chiqilgan namunadagi aniqlik",
                                                             p_cols, p_rows)],
        [Fact(name=f"links_{k}", label_uz=k, value=v) for k, v in sorted(statuses.items())],
        _method(kind, "Aniqlik — tahlilchi ko‘rib chiqqan bog‘lanishlarda tasdiqlanganlar ulushi (Wilson 95% oralig‘i). "
                      "Ko‘rib chiqilmagan takliflar hisobga olinmaydi."),
        [_ref(ctx, "retail.identity_links", [], params)],
        QualityReport(limitations=["Snapshot qurilgan paytdagi holat; yangi qarorlar keyingi snapshotda ko‘rinadi."]
                      + (["Namuna: qarorlar sintetik, aniqlik usulni ko‘rsatish uchun."] if dataset_id == DEMO_DATASET
                         else [])),
    )  # fmt: skip


# ------------------------------------------------------------------------------------------------------ substitutes
def substitutes(con: duckdb.DuckDBPyConnection, snapshot_id: str, dataset_id: str) -> AnalyticResult:
    kind, title = "retail.substitutes", "Muqobil va o‘rinbosar mahsulotlar (faqat munosabat)"
    _check(dataset_id)
    params = {"dataset_id": dataset_id}
    if not _present(con, dataset_id):
        return _missing(kind, title, snapshot_id, dataset_id, params)
    ctx = _context(con, snapshot_id, dataset_id)
    rows = con.execute(
        "SELECT relation, a_id, b_id, product_id_a, product_id_b, norm_unit, basis_uz, empirical "
        "FROM retail.substitutes WHERE dataset_id = ? ORDER BY 1, 2, 3", [dataset_id]).fetchall()  # fmt: skip
    cols = [
        _col("relation", "Munosabat", S, DIM), _col("a_id", "A", S, IDN), _col("b_id", "B", S, IDN),
        _col("product_id_a", "Katalog tovari A", S, IDN), _col("product_id_b", "Katalog tovari B", S, IDN),
        _col("norm_unit", "O‘lchov birligi", S, DIM), _col("basis_uz", "Asos", S, ANN),
        _col("empirical", "Ma’lumotdan aniqlangan", B, ANN),
    ]  # fmt: skip
    kinds = Counter(r[0] for r in rows)
    return _result(
        kind, title, ctx, params, [_table("pairs", title, cols, [list(r) for r in rows])],
        [Fact(name=k.lower(), label_uz=k, value=v) for k, v in sorted(kinds.items())],
        _method(kind, "Muqobil: bitta katalog tovari va birlikdagi boshqa aniq identifikator. O‘rinbosar: tanlangan "
                      "juftliklar, asosi ko‘rsatilgan. Egiluvchanlik matndan chiqarilmaydi: simulyatsiya uchun faqat "
                      "taxminlar to‘ri.",
                {"elasticity_grid_assumed": list(substitution.ELASTICITY_GRID)}),
        [_ref(ctx, "retail.substitutes", [], params)],
        QualityReport(limitations=["Iste’molchi almashtirishi ma’lumotdan aniqlanmagan (empirical = false)."]),
    )  # fmt: skip
