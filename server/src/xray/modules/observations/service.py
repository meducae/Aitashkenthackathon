"""Observed series and economic factors from the current snapshot's obs.* layer (contract: contracts/observations.py).

One response = one dataset, one product_key, one price type, one frequency, one data class. Within an entity and a
period the value is the median of its observations (a range bound is the period's envelope: the lowest minimum and
the highest maximum); at product level each price column is the median across the entities, and the entity count is
stated. Nothing is averaged across datasets, price types or classes, and a frequency is never finer than the source's.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any, Literal

import duckdb

from xray.contracts.observations import (
    RANGE_PAIR,
    REGIONS_PERIODS_TABLE,
    REGIONS_TABLE,
    SERIES_TABLE,
    FactorSeriesRequest,
    ObservationDatasetOut,
    ObservationPriceType,
    ObservationProductKey,
    ObservationRegionsRequest,
    ObservationSeriesRequest,
)
from xray.contracts.results import (
    MAX_INLINE_ROWS,
    MAX_OBSERVATION_IDS,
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
from xray.core.errors import NotFound, UnprocessableData
from xray.core.schemas import DataContext, Eligibility, Provenance, is_demo_dataset
from xray.core.timeutil import utcnow
from xray.modules.observations.units import published_units, to_published
from xray.modules.sources import catalog, products
from xray.modules.sources import regions as region_ref
from xray.modules.sources.adapters.common import UNKNOWN_UNIT
from xray.warehouse import asof

METHOD_VERSION = "1.0"
FREQ_ORDER = {"day": 0, "week": 1, "month": 2}
TRUNC = {"day": "day", "week": "week", "month": "month"}
STEP = {"day": "INTERVAL 1 DAY", "week": "INTERVAL 7 DAY", "month": "INTERVAL 1 MONTH"}
DAYS_PER_PERIOD = {"day": 1, "week": 7, "month": 31}
MIXED_UNITS = "birliklar har xil: har bir qator o‘z birligida"
STALE_AFTER_DAYS = {
    "day": 14,
    "week": 28,
    "month": 75,
}  # a series ending earlier than this before the build says so


def _product_label(product_id: str) -> str:
    """The product's Uzbek name for display; the id itself only when the catalogue does not know it."""
    product = products.BY_ID.get(product_id)
    return product.uz if product else product_id


def _coverage_note(con: duckdb.DuckDBPyConnection, last: date | None, freq: str) -> str | None:
    built = con.execute("SELECT CAST(max(built_at) AS DATE) FROM meta.snapshot").fetchone()
    if last is None or built is None or built[0] is None:
        return None
    gap = (built[0] - last).days
    if gap <= STALE_AFTER_DAYS.get(freq, 14):
        return None
    return (
        f"Qator {last.isoformat()} da tugaydi: snapshot sanasi ({built[0].isoformat()}) gacha {gap} kun yangi "
        "ma’lumot yo‘q; bu joriy holat emas."
    )


NON_OBSERVED = (Provenance.synthetic_evaluation.value, Provenance.simulation_output.value)
AGGREGATE_ENTITIES = ("market_aggregate", "district_aggregate", "city_aggregate", "region_aggregate")
Geography = Literal["national", "region", "city", "district"]
COARSE_FIRST: tuple[Geography, ...] = ("national", "region", "city", "district")
# The level an aggregate entity stands for. market_aggregate has none of its own (one figure for a whole market).
ENTITY_GEOGRAPHY: dict[str, Geography] = {
    "region_aggregate": "region", "city_aggregate": "city", "district_aggregate": "district",
}  # fmt: skip
# The level a source states for rows that are not regional statistics: exchange data are one national market.
GEOGRAPHY: dict[str, Geography] = {
    "uzex_registry_sample": "national",
    "uzex_monitoring": "national",
    "uzex_weekly_quotes": "national",
    "siat_3780": "city",
    "narxtahlil_districts": "district",
    # fiscal's retail and receipt datasets: branch and regional-catalogue rows carry region_id (sources.regions ids);
    # chain-catalogue rows carry none and stay out of every region
    "retail_authorized_export": "region",
    "demo_retail": "region",
    "fiscal_authorized_export": "region",
    "fiscal_receipt_check": "region",
}
PRICE_TYPE_LABELS = {
    RANGE_PAIR: "Narx oralig‘i (minimal – maksimal)",
    "range_min": "Minimal narx",
    "range_max": "Maksimal narx",
    "executed": "Bitim narxi",
    "initial_offered": "Boshlang‘ich (taklif) narxi",
    "exchange_quote": "Birja kotirovkasi (joriy narx)",
    "average_market": "O‘rtacha bozor narxi",
    "district_average": "Tuman o‘rtacha narxi",
    "retail_shelf": "Javondagi narx",
    "receipt_line": "Chekdagi narx",
    "listed": "E’lon qilingan narx",
    "avg_transaction": "O‘rtacha bitim narxi",
    "weighted_avg": "Hajm bo‘yicha o‘rtacha narx",
    "simulated": "Simulyatsiya narxi",
}
PRIMARY_ORDER = (
    RANGE_PAIR, "executed", "exchange_quote", "average_market", "district_average", "retail_shelf", "receipt_line",
    "listed", "avg_transaction", "weighted_avg", "initial_offered", "simulated",
)  # fmt: skip
FACTOR_UNITS = {"UZS per USD": "so‘m / 1 USD", "% yillik": "% yillik"}
EXCHANGE_QUOTE_TEXT = (
    "E’lon qilingan birja kotirovkasi: manba bu taklif narximi yoki bitim narximi ekanini ko‘rsatmaydi."
)
LABEL_BASES = ("catalogue", "source", "transliteration")
CALENDAR_TEXT = {
    "official_schedule": "Kunlik qator birjaning e’lon qilingan savdo jadvali bo‘yicha savdo kunlarini ko‘rsatadi.",
    "weekday_rule": (
        "Kunlik qator savdo kunlarini ko‘rsatadi: dushanba–juma va kuzatuv e’lon qilingan boshqa kunlar. Bayramlar "
        "belgilanmagan (tasdiqlangan birja jadvali yo‘q), shuning uchun bayram kuni yetishmayotgan kuzatuv sifatida "
        "ko‘rinadi."
    ),
    "observed_activity": (
        "Kunlik qator manbada kamida bitta yozuv bo‘lgan kunlarni savdo kuni deb oladi (to‘liq bitimlar reyestri)."
    ),
}


def _dec(value: Any) -> str | None:
    if value is None:
        return None
    return format(Decimal(str(value)).normalize(), "f")  # exact, no exponent, no trailing zeros


def _dataset_meta(con: duckdb.DuckDBPyConnection, dataset_id: str) -> tuple[Any, ...]:
    row = con.execute(
        "SELECT dataset_id, source_id, label, provenance, observation_kind, coverage_start, coverage_end, notes, "
        "calendar_id FROM meta.datasets WHERE dataset_id = ?",
        [dataset_id],
    ).fetchone()
    if row is None:
        raise UnprocessableData(f"Ma’lumotlar to‘plami topilmadi: {dataset_id}", code="unknown_dataset")
    return row


def _source_url(source_id: str) -> str | None:
    spec = catalog.SOURCES_BY_ID.get(source_id)
    return spec.homepage_url if spec else None


def _primary(types: set[str]) -> str:
    return next((t for t in PRIMARY_ORDER if t in types), sorted(types)[0])


def _price_types(types: set[str]) -> set[str]:
    out = set(types)
    if {"range_min", "range_max"} <= out:
        out.add(RANGE_PAIR)
    return out


def _members(price_type: str) -> tuple[str, ...]:
    return ("range_min", "range_max") if price_type == RANGE_PAIR else (price_type,)


def _type_geography(dataset_id: str, rows: list[tuple[Any, ...]]) -> Geography | None:
    """One price type's level: the statistics' own level when every row is one (a type mixing levels has none),
    else the level the source states, else region when every row names a region."""
    entity_types = {t for r in rows for t in r[12]}
    if entity_types and entity_types <= ENTITY_GEOGRAPHY.keys():
        levels = {ENTITY_GEOGRAPHY[t] for t in entity_types}
        return levels.pop() if len(levels) == 1 else None
    if dataset_id in GEOGRAPHY:
        return GEOGRAPHY[dataset_id]
    return "region" if rows and not any(r[13] for r in rows) else None


# ------------------------------------------------------------------------------------------------------ datasets
def datasets(
    con: duckdb.DuckDBPyConnection, product_id: str | None = None, data_class: list[str] | None = None
) -> list[ObservationDatasetOut]:
    where, params = ["o.eligible"], []
    if product_id:
        where.append("o.product_id = ?")
        params.append(product_id)
    rows = con.execute(
        f"""
        SELECT o.dataset_id, o.product_key, o.price_type, o.freq, o.market_type, o.price_unit_label, o.unit,
               bool_and(e.entity_type IN {AGGREGATE_ENTITIES}) AS aggregate, count(DISTINCT o.region_id),
               min(o.obs_date), max(o.obs_date), count(*), list(DISTINCT coalesce(e.entity_type, '')),
               count(*) FILTER (WHERE o.region_id IS NULL)
        FROM obs.price_observations o
        LEFT JOIN obs.entities e ON e.dataset_id = o.dataset_id AND e.entity_id = o.entity_id
        WHERE {" AND ".join(where)}
        GROUP BY ALL ORDER BY 1, 2, 3
        """,
        params,
    ).fetchall()
    by_dataset: dict[str, list[tuple[Any, ...]]] = {}
    for r in rows:
        by_dataset.setdefault(r[0], []).append(r)
    shown = published_units(
        con, list(by_dataset)
    )  # retail keys in their source's own unit (observations/units.py)
    out = []
    for dataset_id, items in by_dataset.items():
        meta = _dataset_meta(con, dataset_id)
        if data_class and meta[3] not in data_class:
            continue
        keys = sorted({r[1] for r in items})
        labels = {
            row[0]: row[1:]
            for row in con.execute(
                "SELECT product_key, label_uz, json_extract_string(spec, '$.spec'), "
                "json_extract_string(spec, '$.source_label'), json_extract_string(spec, '$.label_basis') "
                f"FROM norm.product_keys WHERE product_key IN ({', '.join('?' * len(keys))})",
                keys,
            ).fetchall()
        }
        types = _price_types({r[2] for r in items})
        primary = _primary(types)
        primary_rows = [r for r in items if r[2] in ((primary,) if primary != RANGE_PAIR else ("range_min",))]
        market = max(
            {r[4] for r in primary_rows}, key=lambda m: sum(x[11] for x in primary_rows if x[4] == m)
        )
        # One label when every key states the same unit (None: the source states none); otherwise MIXED_UNITS, and
        # each series response carries its own unit.
        unit_labels = {
            shown[(dataset_id, r[1])].label
            if (dataset_id, r[1]) in shown
            else (r[5] if r[6] != UNKNOWN_UNIT else None)
            for r in items
        }
        levels = {t: _type_geography(meta[1], [r for r in items if r[2] in _members(t)]) for t in types}
        known = [g for g in levels.values() if g]
        geography = min(known, key=COARSE_FIRST.index) if known else None
        out.append(
            ObservationDatasetOut(
                dataset_id=dataset_id,
                label=meta[2],
                data_class=Provenance(meta[3]),
                demo=is_demo_dataset(dataset_id, meta[3]),
                market_type=market,
                entity_level="product" if all(r[7] for r in items) else "seller",
                geography=geography,
                freq=max((r[3] for r in items), key=lambda f: FREQ_ORDER[f]),
                product_keys=[_product_key(k, labels.get(k)) for k in keys],
                price_types=[
                    ObservationPriceType(
                        price_type=t,
                        label_uz=PRICE_TYPE_LABELS.get(t, t),
                        primary=t == primary,
                        geography=levels[t],
                    )
                    for t in sorted(
                        types,
                        key=lambda t: (t != primary, PRIMARY_ORDER.index(t) if t in PRIMARY_ORDER else 99),
                    )
                ],
                price_unit_label=next(iter(unit_labels)) if len(unit_labels) == 1 else MIXED_UNITS,
                coverage_start=min(r[9] for r in items),
                coverage_end=max(r[10] for r in items),
                source_url=_source_url(meta[1]),
            )
        )
    order = {c.value: i for i, c in enumerate(Provenance)}
    out.sort(key=lambda d: (order.get(d.data_class.value, 99), d.dataset_id))
    return out


def _product_key(key: str, row: tuple[Any, ...] | None) -> ObservationProductKey:
    """label: Uzbek Latin (catalogue, the source's own Latin, or a marked transliteration); source_label: the source's
    text verbatim. A snapshot built before labels had a basis states none (label_basis None)."""
    if row is None:
        return ObservationProductKey(product_key=key, label=key)
    label, spec, source_label, basis = row
    return ObservationProductKey(
        product_key=key,
        label=label,
        spec_label=spec,
        source_label=source_label if basis else spec,
        label_basis=basis if basis in LABEL_BASES else None,
    )


# -------------------------------------------------------------------------------------------------------- series
def _periods(con: duckdb.DuckDBPyConnection, freq: str, start: date, end: date) -> list[date]:
    first = con.execute(f"SELECT CAST(date_trunc('{TRUNC[freq]}', ?::DATE) AS DATE)", [start]).fetchone()[0]  # type: ignore[index]
    rows = con.execute(
        f"SELECT CAST(unnest(generate_series(?::DATE, ?::DATE, {STEP[freq]})) AS DATE)", [first, end]
    ).fetchall()
    return [r[0] for r in rows]


def series(con: duckdb.DuckDBPyConnection, snapshot_id: str, req: ObservationSeriesRequest) -> AnalyticResult:
    meta = _dataset_meta(con, req.dataset_id)
    key_row = con.execute(
        "SELECT min(obs_date), max(obs_date), any_value(product_id), any_value(price_unit_label), any_value(unit), "
        "list(DISTINCT price_type), list(DISTINCT freq), list(DISTINCT data_class) "
        "FROM obs.price_observations WHERE dataset_id = ? AND product_key = ?",
        [req.dataset_id, req.product_key],
    ).fetchone()
    if key_row is None or key_row[0] is None:
        raise UnprocessableData(
            f"Bu to‘plamda mahsulot kaliti yo‘q: {req.product_key}", code="unknown_product_key"
        )
    first, last, product_id, unit_label, unit, types, freqs, classes = key_row
    if len(set(classes)) != 1 or classes[0] != meta[3]:
        raise UnprocessableData("Qatorda ma’lumot sinflari aralashgan.", code="mixed_data_class")
    available = _price_types(set(types))
    if req.price_type not in available:
        raise UnprocessableData(
            f"Narx turi bu qatorda yo‘q: {req.price_type}. Mavjud: {', '.join(sorted(available))}",
            code="unknown_price_type",
        )
    source_freq = max(freqs, key=lambda f: FREQ_ORDER[f])
    freq = req.freq or source_freq
    if FREQ_ORDER[freq] < FREQ_ORDER[source_freq]:
        raise UnprocessableData(
            f"Chastota manbanikidan mayda bo‘lishi mumkin emas: manba {source_freq}, so‘ralgan {freq}.",
            code="freq_finer_than_source",
        )
    if req.entity_id is not None:
        exists = con.execute(
            "SELECT count(*) FROM obs.price_observations WHERE dataset_id = ? AND product_key = ? AND entity_id = ?",
            [req.dataset_id, req.product_key, req.entity_id],
        ).fetchone()[0]  # type: ignore[index]
        if not exists:
            raise NotFound("Bu qatorda bunday subyekt yo‘q.")
    start = req.date_from or first
    end = req.date_to or last
    if end < start:
        raise UnprocessableData("date_to date_from dan oldin.", code="bad_window")

    calendar_basis = None
    if freq == "day" and meta[8]:
        calendar_basis = con.execute(
            "SELECT any_value(basis) FROM obs.trading_calendar WHERE calendar_id = ?", [meta[8]]
        ).fetchone()[0]  # type: ignore[index]
        periods = [
            r[0]
            for r in con.execute(
                "SELECT cal_date FROM obs.trading_calendar WHERE calendar_id = ? AND is_trading_day "
                "AND cal_date BETWEEN ? AND ? ORDER BY 1",
                [meta[8], start, end],
            ).fetchall()
        ]
    else:
        if (end - start).days // DAYS_PER_PERIOD[freq] > MAX_INLINE_ROWS:  # before any period is generated
            raise UnprocessableData(
                f"Oyna juda uzun (eng ko‘pi {MAX_INLINE_ROWS} davr). Oynani qisqartiring yoki chastotani kattalashtiring.",
                code="window_too_long",
            )
        periods = _periods(con, freq, start, end)
    if len(periods) > MAX_INLINE_ROWS:
        raise UnprocessableData(
            f"Oyna juda uzun: {len(periods)} davr (eng ko‘pi {MAX_INLINE_ROWS}). Oynani qisqartiring yoki chastotani "
            "kattalashtiring.",
            code="window_too_long",
        )

    is_range = req.price_type == RANGE_PAIR
    wanted = ["range_min", "range_max"] if is_range else [req.price_type]
    filters = ["dataset_id = ?", "product_key = ?", f"price_type IN ({', '.join('?' * len(wanted))})"]
    params: list[Any] = [req.dataset_id, req.product_key, *wanted]
    filters.append("obs_date BETWEEN ? AND ?")
    params += [start, end]
    if req.entity_id is not None:
        filters.append("entity_id = ?")
        params.append(req.entity_id)
    where = " AND ".join(filters)
    excluded = dict(
        con.execute(
            f"SELECT reliability_state, count(*) FROM obs.price_observations WHERE {where} AND NOT eligible GROUP BY 1",
            params,
        ).fetchall()
    )
    trunc = f"CAST(date_trunc('{TRUNC[freq]}', obs_date) AS DATE)"
    if is_range:
        # Only (entity, day) pairs that publish both bounds; per entity and period the envelope; then the median.
        sql = f"""
            WITH rows AS (SELECT entity_id, obs_date, observation_id, price_type, price FROM obs.price_observations
                          WHERE {where} AND eligible),
                 pairs AS (SELECT entity_id, obs_date FROM rows GROUP BY 1, 2 HAVING count(DISTINCT price_type) = 2),
                 used AS (SELECT r.* FROM rows r JOIN pairs USING (entity_id, obs_date)),
                 per_entity AS (
                    SELECT {trunc} AS period, entity_id, min(price) FILTER (WHERE price_type = 'range_min') AS lo,
                           max(price) FILTER (WHERE price_type = 'range_max') AS hi, count(DISTINCT obs_date) AS n
                    FROM used GROUP BY 1, 2)
            SELECT period, median(lo), median(hi), sum(n), count(*) FROM per_entity GROUP BY 1 ORDER BY 1
        """
        ids_sql = f"""
            WITH rows AS (SELECT entity_id, obs_date, observation_id, price_type FROM obs.price_observations
                          WHERE {where} AND eligible),
                 pairs AS (SELECT entity_id, obs_date FROM rows GROUP BY 1, 2 HAVING count(DISTINCT price_type) = 2)
            SELECT r.observation_id FROM rows r JOIN pairs USING (entity_id, obs_date) ORDER BY 1
        """
    else:
        sql = f"""
            WITH per_entity AS (
                SELECT {trunc} AS period, entity_id, median(price) AS v, count(*) AS n
                FROM obs.price_observations WHERE {where} AND eligible GROUP BY 1, 2)
            SELECT period, median(v), NULL, sum(n), count(*) FROM per_entity GROUP BY 1 ORDER BY 1
        """
        ids_sql = f"SELECT observation_id FROM obs.price_observations WHERE {where} AND eligible ORDER BY 1"
    values = {r[0]: r for r in con.execute(sql, params).fetchall()}
    ids = [r[0] for r in con.execute(ids_sql, params).fetchall()]
    # a retail key reads in its source's own unit (observations/units.py), as on every other surface
    shown = published_units(con, [req.dataset_id]).get((req.dataset_id, req.product_key))
    rows: list[list[Any]] = []
    for p in periods:
        v = values.get(p)
        if is_range:
            rows.append([p.isoformat(), _dec(to_published(v[1], shown)) if v else None,
                         _dec(to_published(v[2], shown)) if v else None,
                         int(v[3]) if v else 0, int(v[4]) if v else 0])  # fmt: skip
        else:
            rows.append(
                [p.isoformat(), _dec(to_published(v[1], shown)) if v else None, int(v[3]) if v else 0,
                 int(v[4]) if v else 0]
            )  # fmt: skip
    unit_out = shown.label if shown else (None if unit == UNKNOWN_UNIT else unit_label)
    product_label = con.execute(
        "SELECT label_uz FROM norm.product_keys WHERE product_key = ?", [req.product_key]
    ).fetchone()
    title_label = product_label[0] if product_label else req.product_key
    product_level = req.entity_id is None
    price_cols = (
        [
            ResultColumn(name="value_min", type=ColumnType.decimal, role=ColumnRole.measure, label_uz="Minimal narx",
                         unit=unit_out, currency="UZS"),
            ResultColumn(name="value_max", type=ColumnType.decimal, role=ColumnRole.measure, label_uz="Maksimal narx",
                         unit=unit_out, currency="UZS"),
        ]
        if is_range
        else [
            ResultColumn(name="value", type=ColumnType.decimal, role=ColumnRole.measure,
                         label_uz=PRICE_TYPE_LABELS.get(req.price_type, req.price_type), unit=unit_out, currency="UZS")
        ]
    )  # fmt: skip
    table = ResultTable(
        name=SERIES_TABLE,
        title_uz=f"{title_label}: {PRICE_TYPE_LABELS.get(req.price_type, req.price_type)}",
        columns=[
            ResultColumn(name="period", type=ColumnType.date, role=ColumnRole.dimension, label_uz="Davr"),
            *price_cols,
            ResultColumn(name="observations", type=ColumnType.integer, role=ColumnRole.measure,
                         label_uz="Kuzatuvlar", unit="kuzatuv"),
            ResultColumn(name="entities", type=ColumnType.integer, role=ColumnRole.measure, label_uz="Subyektlar",
                         unit="subyekt"),
        ],
        rows=rows,
        row_count=len(rows),
    )  # fmt: skip
    with_data = sum(1 for r in rows if r[-2] > 0)
    limitations: list[str] = []
    if calendar_basis:
        limitations.append(CALENDAR_TEXT.get(calendar_basis, f"Savdo kalendari asosi: {calendar_basis}."))
    elif freq == "day":
        limitations.append("Bu to‘plam uchun savdo kalendari yo‘q: har bir kalendar kuni ko‘rsatiladi.")
    if unit == UNKNOWN_UNIT:
        limitations.append(
            "Manba narx birligini ko‘rsatmaydi (birlik ko‘rsatilmagan); birlik taxmin qilinmagan."
        )
    if product_level:
        limitations.append(
            "Mahsulot darajasi: har bir davrda har bir subyektning qiymati (davrdagi kuzatuvlari medianasi), so‘ng "
            "subyektlar bo‘yicha mediana; subyektlar soni ko‘rsatilgan."
        )
    if is_range:
        limitations.append(
            "Minimal va maksimal narx manbada e’lon qilingan; ular bitim yoki taklif chegarasi ekanligi "
            "ko‘rsatilmagan. Faqat ikkala chegara e’lon qilingan kunlar olinadi; davr ichida eng past minimal va "
            "eng yuqori maksimal."
        )
    if req.price_type == "exchange_quote":
        limitations.append(EXCHANGE_QUOTE_TEXT)
    if freq != source_freq:
        limitations.append(f"Manba chastotasi {source_freq}; qator {freq} bo‘yicha yig‘ilgan.")
    if note := _coverage_note(con, last, source_freq):
        limitations.append(note)
    if meta[3] == Provenance.synthetic_evaluation.value:
        limitations.append("Sintetik baholash — tashkilotchi namunasi: bozor yoki chakana narx emas.")
    if meta[3] == Provenance.simulation_output.value:
        limitations.append("Simulyatsiya natijasi: kuzatilgan ma’lumot emas.")
    files = con.execute(
        f"""SELECT DISTINCT f.file_id, f.name, f.sha256 FROM obs.price_observations o
            JOIN meta.source_files f ON f.file_id = o._file_id WHERE {" AND ".join("o." + c for c in filters)}
            ORDER BY 1""",
        params,
    ).fetchall()
    built_at = con.execute("SELECT built_at FROM meta.snapshot").fetchone()
    eligible_total = len(ids)
    return AnalyticResult(
        kind="observations.series",
        title_uz=table.title_uz,
        context=DataContext(
            dataset_id=req.dataset_id,
            dataset_label=meta[2],
            provenance=Provenance(meta[3]),
            snapshot_id=snapshot_id,
            coverage_start=meta[5],
            coverage_end=meta[6],
            as_of=built_at[0] if built_at else None,
            notes=list(json.loads(meta[7])),
        ),
        params={
            **req.model_dump(mode="json"),
            "freq": freq,
            "date_from": start.isoformat(),
            "date_to": end.isoformat(),
        },
        eligibility=Eligibility(
            eligible=eligible_total > 0,
            reasons=[] if eligible_total else ["Tanlangan oynada qabul qilingan kuzatuv yo‘q."],
        ),
        tables=[table],
        facts=[
            Fact(name="periods", label_uz="Davrlar", value=len(rows), unit="davr"),
            Fact(name="periods_with_data", label_uz="Kuzatuvi bor davrlar", value=with_data, unit="davr"),
            Fact(name="observations", label_uz="Kuzatuvlar", value=eligible_total, unit="kuzatuv"),
            Fact(name="product", label_uz="Mahsulot", value=_product_label(product_id)),
        ],
        quality=QualityReport(
            eligible_observations=eligible_total,
            excluded_observations=sum(excluded.values()),
            exclusion_reasons={str(k): int(v) for k, v in excluded.items()},
            coverage={"periods_with_data": with_data, "periods": len(rows), "calendar_basis": calendar_basis},
            limitations=limitations,
        ),
        method=MethodInfo(
            method_id="observations.series",
            version=METHOD_VERSION,
            description_uz=(
                "Kuzatilgan narx qatori: bitta to‘plam, mahsulot kaliti, narx turi, chastota va ma’lumot sinfi. "
                "Mahsulot darajasida subyektlar bo‘yicha mediana."
            ),
            parameters={
                "aggregation": "median_of_entity_medians",
                "range": "envelope_then_median",
                "freq": freq,
            },
        ),
        source_refs=[
            SourceRef(
                dataset_id=req.dataset_id,
                provenance=Provenance(meta[3]),
                snapshot_id=snapshot_id,
                table="obs.price_observations",
                observation_ids=ids[:MAX_OBSERVATION_IDS],
                observation_count=eligible_total,
                period_start=start,
                period_end=end,
                filters={k: v for k, v in req.model_dump(mode="json").items() if v is not None},
                method_id="observations.series",
                method_version=METHOD_VERSION,
                source_files=[SourceFileRef(file_id=f[0], name=f[1], sha256=f[2]) for f in files],
            )
        ],
        computed_at=utcnow(),
    )


# ------------------------------------------------------------------------------------------------------- factors
def default_factor_dataset(con: duckdb.DuckDBPyConnection, factor_id: str) -> str:
    rows = con.execute(
        "SELECT dataset_id, any_value(data_class) FROM obs.factor_observations WHERE factor_id = ? GROUP BY 1 "
        "ORDER BY 1",
        [factor_id],
    ).fetchall()
    observed = [r for r in rows if r[1] not in NON_OBSERVED]
    if not observed:
        raise UnprocessableData(
            f"Bu omil uchun kuzatilgan rasmiy manba yo‘q: {factor_id}", code="no_observed_factor_source"
        )
    official = [r for r in observed if r[1] == Provenance.observed_public.value]
    return (official or observed)[0][0]


def factors(con: duckdb.DuckDBPyConnection, snapshot_id: str, req: FactorSeriesRequest) -> AnalyticResult:
    dataset_id = req.dataset_id or default_factor_dataset(con, req.factor_id)
    meta = _dataset_meta(con, dataset_id)
    span = con.execute(
        "SELECT min(obs_date), max(obs_date), any_value(unit), list(DISTINCT data_class), any_value(freq) "
        "FROM obs.factor_observations WHERE dataset_id = ? AND factor_id = ?",
        [dataset_id, req.factor_id],
    ).fetchone()
    if span is None or span[0] is None:
        raise UnprocessableData(f"To‘plamda bu omil yo‘q: {req.factor_id}", code="unknown_factor")
    first, last, unit, classes, source_freq = span
    if len(classes) != 1:
        raise UnprocessableData("Omil qatorida ma’lumot sinflari aralashgan.", code="mixed_data_class")
    if FREQ_ORDER[req.freq] < FREQ_ORDER.get(source_freq, 0):
        raise UnprocessableData(
            "Chastota manbanikidan mayda bo‘lishi mumkin emas.", code="freq_finer_than_source"
        )
    start, end = req.date_from or first, req.date_to or last
    trunc = f"CAST(date_trunc('{TRUNC[req.freq]}', obs_date) AS DATE)"
    rows = con.execute(
        f"""SELECT {trunc} AS period, arg_max(value, obs_date), count(*), max(obs_date)
            FROM obs.factor_observations WHERE dataset_id = ? AND factor_id = ? AND obs_date BETWEEN ? AND ?
            GROUP BY 1 ORDER BY 1""",
        [dataset_id, req.factor_id, start, end],
    ).fetchall()
    truncated = len(rows) > req.limit
    rows = rows[-req.limit :]
    unit_label = FACTOR_UNITS.get(unit, unit)
    table = ResultTable(
        name=SERIES_TABLE,
        title_uz=f"{meta[2]}",
        columns=[
            ResultColumn(name="period", type=ColumnType.date, role=ColumnRole.dimension, label_uz="Davr"),
            ResultColumn(name="value", type=ColumnType.number, role=ColumnRole.measure, label_uz=meta[2],
                         unit=unit_label),
            ResultColumn(name="observations", type=ColumnType.integer, role=ColumnRole.measure,
                         label_uz="Kuzatuvlar", unit="kuzatuv"),
            ResultColumn(name="as_of", type=ColumnType.date, role=ColumnRole.annotation,
                         label_uz="Qiymat sanasi"),
        ],
        rows=[[r[0].isoformat(), float(r[1]), int(r[2]), r[3].isoformat()] for r in rows],
        row_count=len(rows),
        truncated=truncated,
    )  # fmt: skip
    limitations = []
    if req.freq != "day":
        limitations.append(
            "Har bir davr uchun davrdagi oxirgi e’lon qilingan qiymat olinadi (o‘rtacha emas)."
        )
    if req.factor_id == "cbu_base_rate":
        limitations.append(
            "Asosiy stavka cbu.uz jadvalidagi amal qilish davrlaridan kunlik qatorga yoyilgan; yangi qaror bo‘lmagan "
            "kunlarda oldingi qiymat amal qiladi."
        )
    if truncated:
        limitations.append(f"Faqat oxirgi {req.limit} davr ko‘rsatilgan.")
    if note := _coverage_note(con, last, source_freq):
        limitations.append(note)
    if classes[0] in NON_OBSERVED:
        limitations.append("Sintetik baholash to‘plamining o‘z kursi: rasmiy MB kursi emas.")
    files = con.execute(
        "SELECT DISTINCT f.file_id, f.name, f.sha256 FROM obs.factor_observations o JOIN meta.source_files f "
        "ON f.file_id = o._file_id WHERE o.dataset_id = ? AND o.factor_id = ? ORDER BY 1",
        [dataset_id, req.factor_id],
    ).fetchall()
    built_at = con.execute("SELECT built_at FROM meta.snapshot").fetchone()
    count = sum(int(r[2]) for r in rows)
    return AnalyticResult(
        kind="observations.factors",
        title_uz=meta[2],
        context=DataContext(
            dataset_id=dataset_id,
            dataset_label=meta[2],
            provenance=Provenance(classes[0]),
            snapshot_id=snapshot_id,
            coverage_start=meta[5],
            coverage_end=meta[6],
            as_of=built_at[0] if built_at else None,
            notes=list(json.loads(meta[7])),
        ),
        params={
            **req.model_dump(mode="json"),
            "dataset_id": dataset_id,
            "date_from": start.isoformat(),
            "date_to": end.isoformat(),
        },  # fmt: skip
        eligibility=Eligibility(
            eligible=bool(rows), reasons=[] if rows else ["Tanlangan oynada qiymat yo‘q."]
        ),
        tables=[table],
        facts=[
            Fact(
                name="last_value",
                label_uz="Oxirgi qiymat",
                value=float(rows[-1][1]) if rows else None,
                unit=unit_label,
            ),
            Fact(name="last_date", label_uz="Oxirgi sana", value=rows[-1][3].isoformat() if rows else None),
        ],  # fmt: skip
        quality=QualityReport(eligible_observations=count, limitations=limitations),
        method=MethodInfo(
            method_id="observations.factors",
            version=METHOD_VERSION,
            description_uz="Iqtisodiy omil qatori (rasmiy kuzatilgan manba sukut bo‘yicha); davr oxiridagi qiymat.",
            parameters={"freq": req.freq, "aggregation": "last_in_period"},
        ),
        source_refs=[
            SourceRef(
                dataset_id=dataset_id,
                provenance=Provenance(classes[0]),
                snapshot_id=snapshot_id,
                table="obs.factor_observations",
                observation_count=count,
                period_start=start,
                period_end=end,
                filters={"factor_id": req.factor_id},
                method_id="observations.factors",
                method_version=METHOD_VERSION,
                source_files=[SourceFileRef(file_id=f[0], name=f[1], sha256=f[2]) for f in files],
            )
        ],
        computed_at=utcnow(),
    )


# ------------------------------------------------------------------------------------------------------- regions
def _period_start(day: date, freq: str) -> date:
    if freq == "week":
        return date.fromordinal(day.toordinal() - day.weekday())
    if freq == "month":
        return day.replace(day=1)
    return day


def _change(value: Any, previous: Any) -> tuple[str | None, str | None]:
    if value is None or previous is None:
        return None, None
    v, p = Decimal(str(value)), Decimal(str(previous))
    pct = _dec(((v - p) / p * 100).quantize(Decimal("0.01"))) if p else None
    return _dec(v - p), pct


PLAIN_NUMBER = re.compile(r"[-+]?[0-9]+(?:\.[0-9]+)?")


def _plain_number(text: str | None) -> Decimal | None:
    """The source's own number text as an exact decimal, or None unless it is a plain number (ASCII digits, an
    optional sign and decimal point: no exponents, separators or other scripts)."""
    if text is None or PLAIN_NUMBER.fullmatch(text.strip()) is None:
        return None
    return Decimal(text.strip())


def _exact_text(value: Decimal) -> str:
    """An exact decimal as text without trailing zeros (13000.0000 -> "13000")."""
    text = format(value.normalize(), "f")
    return "0" if text == "-0" else text


def regions(
    con: duckdb.DuckDBPyConnection, snapshot_id: str, req: ObservationRegionsRequest
) -> AnalyticResult:
    """One period of one series across regions or districts. Each unit's value is the median of its entities'
    period medians (the same reading as series), so a region's number here equals its series. The comparison period
    is the newest earlier period with data; nothing is interpolated and a missing region stays empty."""
    meta = _dataset_meta(con, req.dataset_id)
    if req.price_type == RANGE_PAIR:
        raise UnprocessableData(
            "Minimal–maksimal juftligi xaritada ko‘rsatilmaydi: bitta narx turini tanlang.",
            code="range_not_mapped",
        )
    where = "o.dataset_id = ? AND o.product_key = ? AND o.price_type = ?"
    params: list[Any] = [req.dataset_id, req.product_key, req.price_type]
    info = con.execute(
        f"""SELECT count(*), list(DISTINCT o.freq), list(DISTINCT coalesce(e.entity_type, '')),
                   count(*) FILTER (WHERE o.region_id IS NULL), list(DISTINCT o.data_class),
                   any_value(o.product_id), any_value(o.price_unit_label), any_value(o.unit)
            FROM obs.price_observations o
            LEFT JOIN obs.entities e ON e.dataset_id = o.dataset_id AND e.entity_id = o.entity_id
            WHERE {where}""",
        params,
    ).fetchone()
    if info is None or not info[0]:
        raise UnprocessableData(
            "Bu to‘plamda bunday mahsulot kaliti va narx turi yo‘q.", code="unknown_series"
        )
    _, freqs, entity_types, no_region, classes, product_id, unit_label, unit = info
    if len(set(classes)) != 1 or classes[0] != meta[3]:
        raise UnprocessableData("Qatorda ma’lumot sinflari aralashgan.", code="mixed_data_class")
    level = _type_geography(req.dataset_id, [(None,) * 12 + (entity_types, no_region)])
    if level not in ("region", "district"):
        raise UnprocessableData(
            f"Bu narx turi hududlar bo‘yicha e’lon qilinmagan (daraja: {level or 'noma’lum'}).",
            code="not_regional",
        )
    freq = max(freqs, key=lambda f: FREQ_ORDER[f])
    trunc = f"CAST(date_trunc('{TRUNC[freq]}', o.obs_date) AS DATE)"
    periods = [
        r[0]
        for r in con.execute(
            f"SELECT DISTINCT {trunc} FROM obs.price_observations o WHERE {where} AND o.eligible ORDER BY 1",
            params,
        ).fetchall()
    ]
    chosen = _period_start(req.period, freq) if req.period else (periods[-1] if periods else None)
    previous = max((p for p in periods if chosen and p < chosen), default=None)
    unit_key = "o.entity_id" if level == "district" else "o.region_id"
    values: dict[tuple[date, Any], tuple[Any, ...]] = {}
    ids: list[str] = []
    # a retail key reads in its source's own unit (observations/units.py), the same number as its series
    shown = published_units(con, [req.dataset_id]).get((req.dataset_id, req.product_key))
    if chosen is not None:
        wanted = [p for p in (chosen, previous) if p is not None]
        for r in con.execute(
            f"""WITH per_entity AS (
                    SELECT {trunc} AS period, o.region_id, o.entity_id, median(o.price) AS v, count(*) AS n
                    FROM obs.price_observations o
                    WHERE {where} AND o.eligible AND {trunc} IN ({", ".join("?" * len(wanted))})
                    GROUP BY 1, 2, 3)
                SELECT period, {unit_key.replace("o.", "")}, any_value(region_id), median(v), sum(n), count(*)
                FROM per_entity GROUP BY 1, 2""",
            [*params, *wanted],
        ).fetchall():
            values[(r[0], r[1])] = (r[2], to_published(r[3], shown), *r[4:])
        ids = [
            r[0]
            for r in con.execute(
                f"SELECT o.observation_id FROM obs.price_observations o WHERE {where} AND o.eligible "
                f"AND {trunc} = ? ORDER BY 1",
                [*params, chosen],
            ).fetchall()
        ]

    # The source's own text, unit and published day, only where a unit's period value is exactly one observation
    # whose source line maps to exactly one published cell; otherwise null, never guessed.
    published: dict[tuple[date, Any], tuple[Any, ...]] = {}
    ref_lines = (
        "SELECT _file_id, _line, any_value(series_id) AS series_id, any_value(period) AS day, "
        "any_value(raw_value) AS raw_value, count(*) AS n FROM ref.observations GROUP BY 1, 2"
    )
    if chosen is not None:
        for r in con.execute(
            f"""WITH single AS (
                    SELECT {trunc} AS period, {unit_key} AS unit, any_value(o.observation_id) AS oid,
                           any_value(o._file_id) AS f, any_value(o._line) AS l
                    FROM obs.price_observations o
                    WHERE {where} AND o.eligible AND {trunc} IN ({", ".join("?" * len(wanted))})
                    GROUP BY 1, 2 HAVING count(*) = 1)
                SELECT s.period, s.unit, s.oid,
                       CASE WHEN r.n = 1 THEN r.raw_value END, CASE WHEN r.n = 1 THEN rs.unit END,
                       CASE WHEN r.n = 1 THEN r.day END
                FROM single s LEFT JOIN ({ref_lines}) r ON r._file_id = s.f AND r._line = s.l
                LEFT JOIN ref.series rs ON rs.series_id = r.series_id""",
            [*params, *wanted],
        ).fetchall():
            published[(r[0], r[1])] = r[2:]
    period_rows = [
        [r[0], r[1] if r[2] == 1 and not r[3] else None, int(r[4])]
        for r in con.execute(
            f"""SELECT {trunc} AS period, any_value(r.day), count(DISTINCT r.day),
                       count(*) FILTER (WHERE r.day IS NULL OR r.n <> 1), count(DISTINCT {unit_key})
                FROM obs.price_observations o
                LEFT JOIN ({ref_lines}) r ON r._file_id = o._file_id AND r._line = o._line
                WHERE {where} AND o.eligible GROUP BY 1 ORDER BY 1""",
            params,
        ).fetchall()
    ]

    def published_cells(unit: Any) -> list[Any]:
        """published_value, published_unit, source_day, observation_id, previous_published_value,
        previous_source_day, published_change (in the published unit, when both texts are plain numbers)."""
        now = published.get((chosen, unit)) if chosen else None
        before = published.get((previous, unit)) if previous else None
        change = None
        if now and before and now[3] is not None and now[2] == before[2]:
            a, b = _plain_number(now[1]), _plain_number(before[1])
            change = _exact_text(a - b) if a is not None and b is not None else None
        return [
            now[1] if now else None,
            now[2] if now else None,
            now[3] if now else None,
            now[0] if now else None,
            before[1] if before else None,
            before[3] if before else None,
            change,
        ]

    # One fixed domain for maps and replays (directive 11 §7): every period of the series at this level, each unit's
    # value read as in the table (entity period medians, then their median); changes between consecutive periods.
    domain: dict[date, dict[Any, Decimal]] = defaultdict(dict)
    for r in con.execute(
        f"""WITH per_entity AS (
                SELECT {trunc} AS period, o.region_id, o.entity_id, median(o.price) AS v
                FROM obs.price_observations o WHERE {where} AND o.eligible GROUP BY 1, 2, 3)
            SELECT period, {unit_key.replace("o.", "")}, median(v) FROM per_entity
            WHERE {unit_key.replace("o.", "")} IS NOT NULL GROUP BY 1, 2""",
        params,
    ).fetchall():
        domain[r[0]][r[1]] = to_published(Decimal(str(r[2])), shown) or Decimal(0)
    all_values = [v for by_unit in domain.values() for v in by_unit.values()]
    ordered = sorted(domain)
    pct_max: Decimal | None = None
    for before_p, now_p in zip(ordered, ordered[1:], strict=False):
        for unit, now_v in domain[now_p].items():
            before_v = domain[before_p].get(unit)
            if before_v:
                step = abs((now_v - before_v) / before_v * 100).quantize(Decimal("0.01"))
                pct_max = step if pct_max is None else max(pct_max, step)

    def region_label(region_id: Any) -> str | None:
        region = region_ref.BY_ID.get(region_id) if region_id else None
        return region.uz if region else region_id

    rows: list[list[Any]] = []
    values_now = {k[1]: v for k, v in values.items() if k[0] == chosen}
    values_before = {k[1]: v for k, v in values.items() if previous is not None and k[0] == previous}
    if level == "region":
        known = [r.id for r in region_ref.REGIONS]
        extra = sorted({k[1] for k in values if k[1] and k[1] not in known})
        for region_id in [*known, *extra]:
            now = values_now.get(region_id)
            before = values_before.get(region_id)
            change, pct = _change(now[1] if now else None, before[1] if before else None)
            rows.append([region_id, region_label(region_id), _dec(now[1]) if now else None,
                         _dec(before[1]) if before else None, change, pct,
                         int(now[2]) if now else 0, int(now[3]) if now else 0,
                         *published_cells(region_id)])  # fmt: skip
    else:
        labels = dict(
            con.execute(
                "SELECT entity_id, display_label FROM obs.entities WHERE dataset_id = ?", [req.dataset_id]
            ).fetchall()
        )
        for entity_id in sorted(values_now, key=lambda e: labels.get(e) or e):
            now = values_now[entity_id]
            before = values_before.get(entity_id)
            change, pct = _change(now[1], before[1] if before else None)
            rows.append([entity_id, labels.get(entity_id) or entity_id, now[0], region_label(now[0]), _dec(now[1]),
                         _dec(before[1]) if before else None, change, pct, int(now[2]),
                         *published_cells(entity_id)])  # fmt: skip
    unit_out = shown.label if shown else (None if unit == UNKNOWN_UNIT else unit_label)
    money = {"unit": unit_out, "currency": "UZS"}
    head = (
        [
            ResultColumn(
                name="region_id", type=ColumnType.string, role=ColumnRole.identifier, label_uz="Hudud kodi"
            ),
            ResultColumn(name="region", type=ColumnType.string, role=ColumnRole.dimension, label_uz="Hudud"),
        ]
        if level == "region"
        else [
            ResultColumn(
                name="entity_id", type=ColumnType.string, role=ColumnRole.identifier, label_uz="Tuman kodi"
            ),
            ResultColumn(
                name="district", type=ColumnType.string, role=ColumnRole.dimension, label_uz="Tuman"
            ),
            ResultColumn(
                name="region_id", type=ColumnType.string, role=ColumnRole.identifier, label_uz="Hudud kodi"
            ),
            ResultColumn(name="region", type=ColumnType.string, role=ColumnRole.annotation, label_uz="Hudud"),
        ]
    )
    tail = [
        ResultColumn(name="value", type=ColumnType.decimal, role=ColumnRole.measure,
                     label_uz=PRICE_TYPE_LABELS.get(req.price_type, req.price_type), **money),
        ResultColumn(name="previous_value", type=ColumnType.decimal, role=ColumnRole.measure,
                     label_uz="Oldingi davr", **money),
        ResultColumn(name="change", type=ColumnType.decimal, role=ColumnRole.measure, label_uz="O‘zgarish", **money),
        ResultColumn(name="change_pct", type=ColumnType.decimal, role=ColumnRole.measure, label_uz="O‘zgarish, %",
                     unit="%"),
    ]  # fmt: skip
    if level == "region":
        tail += [
            ResultColumn(name="observations", type=ColumnType.integer, role=ColumnRole.measure,
                         label_uz="Kuzatuvlar", unit="kuzatuv"),
            ResultColumn(name="entities", type=ColumnType.integer, role=ColumnRole.measure, label_uz="Subyektlar",
                         unit="subyekt"),
        ]  # fmt: skip
    else:
        tail.append(ResultColumn(name="observations", type=ColumnType.integer, role=ColumnRole.measure,
                                 label_uz="Kuzatuvlar", unit="kuzatuv"))  # fmt: skip
    tail += [
        ResultColumn(name="published_value", type=ColumnType.string, role=ColumnRole.annotation,
                     label_uz="Manbadagi qiymat (matn)"),
        ResultColumn(name="published_unit", type=ColumnType.string, role=ColumnRole.annotation,
                     label_uz="Manbadagi birlik"),
        ResultColumn(name="source_day", type=ColumnType.date, role=ColumnRole.annotation,
                     label_uz="Manbadagi sana"),
        ResultColumn(name="observation_id", type=ColumnType.string, role=ColumnRole.identifier,
                     label_uz="Kuzatuv"),
        ResultColumn(name="previous_published_value", type=ColumnType.string, role=ColumnRole.annotation,
                     label_uz="Oldingi davr, manbadagi qiymat"),
        ResultColumn(name="previous_source_day", type=ColumnType.date, role=ColumnRole.annotation,
                     label_uz="Oldingi davr, manbadagi sana"),
        ResultColumn(name="published_change", type=ColumnType.decimal, role=ColumnRole.measure,
                     label_uz="O‘zgarish, manba birligida"),
    ]  # fmt: skip
    product_label = con.execute(
        "SELECT label_uz FROM norm.product_keys WHERE product_key = ?", [req.product_key]
    ).fetchone()
    title_label = product_label[0] if product_label else req.product_key
    level_uz = "viloyatlar" if level == "region" else "tumanlar"
    table = ResultTable(
        name=REGIONS_TABLE,
        title_uz=f"{title_label}: {PRICE_TYPE_LABELS.get(req.price_type, req.price_type)}, {level_uz} bo‘yicha",
        columns=[*head, *tail],
        rows=rows,
        row_count=len(rows),
    )
    with_data = sum(1 for r in rows if r[len(head)] is not None)
    aggregate = bool(entity_types) and set(entity_types) <= set(AGGREGATE_ENTITIES)
    limitations: list[str] = []
    if aggregate:
        limitations.append(
            "Qiymatlar manbaning hudud statistikasi (o‘rtacha narx), sotuvchi narxi emas; biz ularni qayta "
            "hisoblamaymiz."
        )
    else:
        limitations.append(
            "Hudud qiymati: hududdagi subyektlar davr medianalarining medianasi; subyektlar soni ko‘rsatilgan."
        )
    if previous is not None:
        limitations.append(
            f"Taqqoslash davri: kuzatuvi bor eng yaqin oldingi davr ({previous.isoformat()}); oraliq to‘ldirilmagan."
        )
    if level == "region" and with_data < len(region_ref.REGIONS):
        limitations.append(
            f"{len(region_ref.REGIONS) - with_data} ta hududda bu davr uchun qiymat yo‘q: ular bo‘sh ko‘rsatiladi."
        )
    if unit == UNKNOWN_UNIT:
        limitations.append(
            "Manba narx birligini ko‘rsatmaydi (birlik ko‘rsatilmagan); birlik taxmin qilinmagan."
        )
    if meta[3] == Provenance.synthetic_evaluation.value:
        limitations.append("Sintetik baholash — tashkilotchi namunasi: bozor yoki chakana narx emas.")
    if meta[3] == Provenance.simulation_output.value:
        limitations.append("Simulyatsiya natijasi: kuzatilgan ma’lumot emas.")
    available = None
    if chosen is not None:
        pub = (
            con.execute(
                "SELECT publication_lag_days, lag_kind FROM meta.dataset_publication WHERE dataset_id = ?",
                [req.dataset_id],
            ).fetchone()
            if con.execute(
                "SELECT count(*) FROM information_schema.tables "
                "WHERE table_schema = 'meta' AND table_name = 'dataset_publication'"
            ).fetchone()[0]  # type: ignore[index]
            else None
        )
        available = asof.available_from(chosen, freq, pub[0] if pub else None, pub[1] if pub else None)
        if available.retrospective_basis:
            limitations.append(
                f"Bu davr {available.available_from.isoformat()} dan ma’lum deb olinadi (manba e’lon sanasini "
                "aniq ko‘rsatmaydi): retrospektiv asos."
            )
    built_at = con.execute("SELECT built_at FROM meta.snapshot").fetchone()
    return AnalyticResult(
        kind="observations.regions",
        title_uz=table.title_uz,
        context=DataContext(
            dataset_id=req.dataset_id,
            dataset_label=meta[2],
            provenance=Provenance(meta[3]),
            snapshot_id=snapshot_id,
            coverage_start=meta[5],
            coverage_end=meta[6],
            as_of=built_at[0] if built_at else None,
            notes=list(json.loads(meta[7])),
        ),
        params={
            **req.model_dump(mode="json"),
            "period": chosen.isoformat() if chosen else None,
            "previous_period": previous.isoformat() if previous else None,
            "freq": freq,
            "level": level,
        },
        eligibility=Eligibility(
            eligible=with_data > 0,
            reasons=[] if with_data else ["Tanlangan davrda qabul qilingan kuzatuv yo‘q."],
        ),
        tables=[
            table,
            ResultTable(
                name=REGIONS_PERIODS_TABLE,
                title_uz=f"{title_label}: kuzatuvi bor davrlar",
                columns=[
                    ResultColumn(
                        name="period", type=ColumnType.date, role=ColumnRole.dimension, label_uz="Davr"
                    ),
                    ResultColumn(
                        name="source_day",
                        type=ColumnType.date,
                        role=ColumnRole.annotation,
                        label_uz="Manbadagi sana",
                    ),
                    ResultColumn(
                        name="units_with_data",
                        type=ColumnType.integer,
                        role=ColumnRole.measure,
                        label_uz="Qiymati bor birliklar",
                        unit="hudud" if level == "region" else "tuman",
                    ),
                ],
                rows=period_rows,
                row_count=len(period_rows),
            ),
        ],  # fmt: skip
        facts=[
            Fact(name="period", label_uz="Davr", value=chosen.isoformat() if chosen else None),
            Fact(
                name="previous_period",
                label_uz="Taqqoslash davri",
                value=previous.isoformat() if previous else None,
            ),
            Fact(name="level", label_uz="Daraja", value=level),
            Fact(name="units_with_data", label_uz="Qiymati bor hududlar", value=with_data, unit="hudud"),
            Fact(
                name="series_value_min",
                label_uz="Qatorning eng kichik qiymati (barcha davrlar)",
                value=_dec(min(all_values)) if all_values else None,
                unit=unit_out,
                exact=True,
            ),
            Fact(
                name="series_value_max",
                label_uz="Qatorning eng katta qiymati (barcha davrlar)",
                value=_dec(max(all_values)) if all_values else None,
                unit=unit_out,
                exact=True,
            ),
            Fact(
                name="series_change_pct_abs_max",
                label_uz="Ketma-ket davrlar orasidagi eng katta o‘zgarish (mutlaq)",
                value=_dec(pct_max) if pct_max is not None else None,
                unit="%",
                exact=True,
            ),
            Fact(name="product", label_uz="Mahsulot", value=_product_label(product_id)),
            Fact(
                name="available_from",
                label_uz="Ma’lum bo‘lgan sana",
                value=available.available_from.isoformat() if available else None,
            ),
        ],  # fmt: skip
        quality=QualityReport(
            eligible_observations=len(ids),
            coverage={"units_with_data": with_data, "units": len(rows), "level": level},
            limitations=limitations,
        ),
        method=MethodInfo(
            method_id="observations.regions",
            version=METHOD_VERSION,
            description_uz=(
                "Bitta davr, bitta qator: har bir hudud yoki tuman uchun subyektlar davr medianalarining medianasi "
                "(series bilan bir xil o‘qish); taqqoslash kuzatuvi bor eng yaqin oldingi davr bilan."
            ),
            parameters={"aggregation": "median_of_entity_medians", "freq": freq, "level": level},
        ),
        source_refs=[
            SourceRef(
                dataset_id=req.dataset_id,
                provenance=Provenance(meta[3]),
                snapshot_id=snapshot_id,
                table="obs.price_observations",
                observation_ids=ids[:MAX_OBSERVATION_IDS],
                observation_count=len(ids),
                observation_ids_truncated=len(ids) > MAX_OBSERVATION_IDS,
                period_start=chosen,
                period_end=chosen,
                filters={k: v for k, v in req.model_dump(mode="json").items() if v is not None},
            )
        ],
        computed_at=utcnow(),
    )
