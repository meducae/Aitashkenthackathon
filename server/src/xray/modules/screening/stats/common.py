"""Shared building blocks of the statistical services: data context, scope filters, typed tables, number hygiene.

Every service reads the snapshot only through `ctx.duck()` with bound parameters. SQL identifiers (period and price
columns) come from the fixed maps below, never from request strings."""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import duckdb
import numpy as np

from xray.contracts.analytics import AnalyticsContext, Freq, PriceMeasure, Reliability, Scope
from xray.contracts.results import (
    MAX_INLINE_ROWS,
    MAX_OBSERVATION_IDS,
    ColumnRole,
    ColumnType,
    Fact,
    ResultColumn,
    ResultTable,
    SourceRef,
)
from xray.core.errors import UnprocessableData
from xray.core.schemas import DataContext, Provenance

REGISTRY_SAMPLE = "uzex_registry_sample"
REGISTRY_SAMPLE_LABEL = "Sintetik baholash — tashkilotchi namunasi"

PERIOD_COLUMN: dict[Freq, str] = {
    Freq.day: "deal_date",
    Freq.week: "week",
    Freq.month: "month",
    Freq.quarter: "quarter",
}
PRICE_COLUMN: dict[PriceMeasure, str] = {
    PriceMeasure.unit_price: "unit_price_uzs_norm",
    PriceMeasure.start_price: "start_price_uzs_norm",
}
FREQ_LABEL: dict[Freq, str] = {Freq.day: "kun", Freq.week: "hafta", Freq.month: "oy", Freq.quarter: "chorak"}
MEASURE_LABEL: dict[PriceMeasure, str] = {
    PriceMeasure.unit_price: "bitim narxi (birlik uchun)",
    PriceMeasure.start_price: "sotuvchi e’lon qilgan boshlang‘ich narx (birlik uchun)",
}
RELIABILITY_SQL: dict[Reliability, str] = {
    Reliability.eligible: "eligible",  # realized AND accepted / accepted_with_limitations
    # every realized deal except `rejected` (verified invalid): quarantined deals are included
    Reliability.all: "is_realized AND reliability_state <> 'rejected'",
}
RELIABILITY_LABEL: dict[Reliability, str] = {
    Reliability.eligible: "faqat yaroqli bitimlar (amalga oshgan, sifat tekshiruvidan o‘tgan)",
    Reliability.all: "barcha amalga oshgan bitimlar (karantindagilar ham, rad etilganlarsiz)",
}
_EPOCH_MONDAY = np.datetime64("2000-01-03", "D")


# ------------------------------------------------------------------------------------------- numbers and dates


def num(value: Any, digits: int = 6) -> float | None:
    """A finite float rounded for the wire, or None. NaN and infinity never leave a service."""
    if value is None:
        return None
    result = float(value)
    if not math.isfinite(result):
        return None
    return round(result, digits)


def pct(log_change: float | None, digits: int = 4) -> float | None:
    """A log change expressed as a percentage change: 100 * (exp(x) - 1)."""
    if log_change is None or not math.isfinite(log_change):
        return None
    return num(100.0 * math.expm1(log_change), digits)


def period_start(day: date, freq: Freq) -> date:
    if freq == Freq.week:
        return day - timedelta(days=day.weekday())
    if freq == Freq.month:
        return day.replace(day=1)
    if freq == Freq.quarter:
        return date(day.year, 3 * ((day.month - 1) // 3) + 1, 1)
    return day


def period_index(periods: Sequence[date], freq: Freq) -> np.ndarray:
    """Integer position of each period on its calendar grid, so gaps are visible as index jumps.

    Days count business days (Monday to Friday): an exchange series has no observations on weekends, so Friday to
    Monday is one step. Weeks, months and quarters count calendar periods."""
    if not periods:
        return np.zeros(0, dtype=np.int64)
    if freq == Freq.day:
        days = np.array(periods, dtype="datetime64[D]")
        return np.busday_count(_EPOCH_MONDAY, days).astype(np.int64)
    if freq == Freq.week:
        return np.array([(p - date(2000, 1, 3)).days // 7 for p in periods], dtype=np.int64)
    if freq == Freq.month:
        return np.array([p.year * 12 + p.month - 1 for p in periods], dtype=np.int64)
    return np.array([p.year * 4 + (p.month - 1) // 3 for p in periods], dtype=np.int64)


# ------------------------------------------------------------------------------------------- request helpers


def single_product(req: Scope) -> str:
    """Per-product analyses take exactly one product_key: different product keys are never pooled."""
    if len(req.product_key) != 1:
        raise UnprocessableData(
            "Bu tahlil bitta mahsulot kaliti (product_key) uchun bajariladi: aynan bittasini yuboring.",
            code="single_product_key_required",
            extra={"field": "product_key", "received": len(req.product_key)},
        )
    return req.product_key[0]


@dataclass(frozen=True)
class DealFilter:
    """WHERE clause over norm.deals with its bound parameters."""

    sql: str
    params: list[Any]


def deal_filter(req: Scope, product_key: str, freq: Freq, sellers: Sequence[str] = ()) -> DealFilter:
    """Scope -> WHERE clause. Dates select whole periods (by period start), so a period median is never computed on a
    partial week or month."""
    period = PERIOD_COLUMN[freq]
    clauses = ["dataset_id = ?", "product_key = ?", RELIABILITY_SQL[req.reliability]]
    params: list[Any] = [req.dataset_id, product_key]
    if sellers:
        clauses.append(f"seller_inn IN ({', '.join('?' for _ in sellers)})")
        params.extend(sellers)
    if req.region_id:
        clauses.append(f"region_id IN ({', '.join('?' for _ in req.region_id)})")
        params.extend(req.region_id)
    if req.date_from is not None:
        clauses.append(f"{period} >= ?")
        params.append(period_start(req.date_from, freq))
    if req.date_to is not None:
        clauses.append(f"{period} <= ?")
        params.append(req.date_to)
    return DealFilter(" AND ".join(clauses), params)


def scope_filters(req: Scope) -> dict[str, Any]:
    """The filters as recorded in SourceRef.filters (JSON-safe)."""
    filters: dict[str, Any] = {"product_key": list(req.product_key), "reliability": req.reliability.value}
    if req.seller_inn:
        filters["seller_inn"] = list(req.seller_inn)
    if req.region_id:
        filters["region_id"] = list(req.region_id)
    if req.date_from is not None:
        filters["date_from"] = req.date_from.isoformat()
    if req.date_to is not None:
        filters["date_to"] = req.date_to.isoformat()
    return filters


# ------------------------------------------------------------------------------------------- snapshot lookups


def duck(ctx: AnalyticsContext) -> duckdb.DuckDBPyConnection:
    con: duckdb.DuckDBPyConnection = ctx.duck()
    return con


def _notes(raw: Any) -> list[str]:
    if raw is None:
        return []
    value = json.loads(raw) if isinstance(raw, str) else raw
    if isinstance(value, list):
        return [str(item) for item in value]
    if isinstance(value, dict):
        return [f"{key}: {item}" for key, item in value.items()]
    return [str(value)]


def data_context(ctx: AnalyticsContext, dataset_id: str) -> DataContext:
    """DataContext from meta.datasets. The organizer sample always carries its fixed honesty label."""
    con = duck(ctx)
    row = con.execute(
        "SELECT label, provenance, coverage_start, coverage_end, notes FROM meta.datasets WHERE dataset_id = ?",
        [dataset_id],
    ).fetchone()
    if row is None:  # invalid input (422), as in screening/signals: no label or class is ever invented
        raise UnprocessableData(
            f"«{dataset_id}» ma’lumotlar to‘plami joriy snapshotda yo‘q.",
            code="unknown_dataset",
            extra={"dataset_id": dataset_id},
        )
    label, provenance, coverage_start, coverage_end, notes = row
    built = con.execute("SELECT max(built_at) FROM meta.snapshot").fetchone()
    as_of = built[0] if built else None
    if isinstance(as_of, datetime):
        as_of = as_of.astimezone(UTC) if as_of.tzinfo else as_of.replace(tzinfo=UTC)
    return DataContext(
        dataset_id=dataset_id,
        dataset_label=REGISTRY_SAMPLE_LABEL if dataset_id == REGISTRY_SAMPLE else str(label),
        provenance=Provenance(provenance),
        snapshot_id=ctx.snapshot_id,
        coverage_start=coverage_start,
        coverage_end=coverage_end,
        as_of=as_of if isinstance(as_of, datetime) else None,
        notes=_notes(notes),
    )


@dataclass(frozen=True)
class ProductInfo:
    product_key: str
    product_id: str
    label_uz: str
    unit: str
    price_unit_label: str


def product_info(ctx: AnalyticsContext, dataset_id: str, product_key: str) -> ProductInfo | None:
    row = (
        duck(ctx)
        .execute(
            "SELECT product_key, product_id, label_uz, unit, price_unit_label FROM norm.product_keys"
            " WHERE dataset_id = ? AND product_key = ?",
            [dataset_id, product_key],
        )
        .fetchone()
    )
    if row is None:
        return None
    return ProductInfo(*(str(value) for value in row))


def deal_ids(
    ctx: AnalyticsContext, flt: DealFilter, extra_sql: str = "", extra_params: Sequence[Any] = ()
) -> list[str]:
    """Observation ids for lineage, capped at the SourceRef limit."""
    rows = (
        duck(ctx)
        .execute(
            f"SELECT deal_id FROM norm.deals WHERE {flt.sql}{extra_sql} ORDER BY deal_id LIMIT {MAX_OBSERVATION_IDS}",
            [*flt.params, *extra_params],
        )
        .fetchall()
    )
    return [str(r[0]) for r in rows]


# ------------------------------------------------------------------------------------------- typed output


def column(
    name: str,
    type_: ColumnType,
    role: ColumnRole,
    label_uz: str,
    unit: str | None = None,
    currency: str | None = None,
    description: str | None = None,
) -> ResultColumn:
    return ResultColumn(
        name=name,
        type=type_,
        role=role,
        label_uz=label_uz,
        unit=unit,
        currency=currency,
        description=description,
    )


def _cell(value: Any) -> Any:
    if value is None or isinstance(value, bool | str | int):
        return value
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, float | np.floating | Decimal):
        return num(value, 10)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def table(
    name: str, title_uz: str, columns: list[ResultColumn], rows: Iterable[Sequence[Any]]
) -> ResultTable:
    """Row-major typed table; every cell passes through the number and date hygiene in `_cell`."""
    clean = [[_cell(v) for v in row] for row in rows]
    for row in clean:
        if len(row) != len(columns):  # pragma: no cover - programming error guard
            raise ValueError(f"table {name}: row has {len(row)} cells for {len(columns)} columns")
    return ResultTable(
        name=name,
        title_uz=title_uz,
        columns=columns,
        rows=clean[:MAX_INLINE_ROWS],
        row_count=len(clean),
        truncated=len(clean) > MAX_INLINE_ROWS,
    )


def fact(name: str, label_uz: str, value: Any, unit: str | None = None, note: str | None = None) -> Fact:
    clean = _cell(value)
    return Fact(name=name, label_uz=label_uz, value=clean, unit=unit, note=note)


def source_ref(
    context: DataContext,
    *,
    filters: dict[str, Any],
    observation_ids: Sequence[str],
    observation_count: int,
    period_start: date | None,
    period_end: date | None,
    method_id: str,
    method_version: str,
    table_name: str = "norm.deals",
) -> SourceRef:
    return SourceRef(
        dataset_id=context.dataset_id,
        provenance=context.provenance,
        snapshot_id=context.snapshot_id,
        table=table_name,
        observation_ids=list(observation_ids)[:MAX_OBSERVATION_IDS],
        observation_count=observation_count,
        period_start=period_start,
        period_end=period_end,
        filters=filters,
        method_id=method_id,
        method_version=method_version,
    )


def now_utc() -> datetime:
    return datetime.now(UTC)


def exchange_limitations(context: DataContext) -> list[str]:
    """Statements every analysis of exchange deals carries (data honesty rules in CONTRACTS.md)."""
    out = [
        "Statistik belgilar skrining uchun ishora: ular til biriktirish yoki qoidabuzarlik isboti emas.",
        "Narxlar tovar-xomashyo birjasi (ulgurji) bitimlari narxi; ular chakana narx emas.",
    ]
    if context.dataset_id == "uzex_registry_sample":
        out.append(
            f"«{context.dataset_label}»: reyestrdagi barcha kompaniyalar, bitimlar va narxlar o‘ylab topilgan; "
            "natija usulni namoyish qiladi, real bozor haqida xulosa emas."
        )
    elif context.provenance == Provenance.synthetic_evaluation:
        out.append("Sun’iy sinov ma’lumoti: natija faqat usulni tekshirish uchun.")
    return out


def thin_period_warning(deals_per_period: Iterable[int], minimum: int = 3) -> str | None:
    thin = sum(1 for n in deals_per_period if n < minimum)
    if not thin:
        return None
    return f"{thin} ta davrda {minimum} tadan kam bitim bor: bu davrlar medianasi beqaror."
