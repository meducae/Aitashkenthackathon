"""District-level local markets (directive 04 local_market_intelligence, district level only).

No store coordinates exist, so there is no spatial engine: a "geographic market" here is an administrative district
with observed prices. Comparisons are observed medians (the dataset's own data class), never estimates:
  * a district's price in a period is the median over its independent units (entities of one verified owner are
    one unit, priced at their median), and aggregates are never mixed with individual sellers;
  * its relative position is measured against the median of the other districts observed in the same period;
  * dispersion across districts is the IQR of log district prices (≥ 3 districts); within a district, the IQR of
    log unit prices (≥ 3 units).
No market shares are computed from observation counts; catchments need store coordinates and customer flows, which
do not exist and are listed as a prerequisite."""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any

import duckdb
import numpy as np

from xray.contracts.analytics import AnalyticsContext
from xray.contracts.dna import CompetitorsQuery, DistrictObservationsQuery, MarketsQuery
from xray.contracts.results import AnalyticResult, QualityReport
from xray.contracts.results import ColumnRole as Role
from xray.contracts.results import ColumnType as Type
from xray.core.errors import NotFound, UnprocessableData
from xray.core.schemas import Eligibility, Provenance
from xray.modules.observations.service import PRICE_TYPE_LABELS
from xray.modules.screening.stats.common import column, fact, now_utc, num, source_ref, table
from xray.modules.screening.stats.methods import LOCAL_MARKETS
from xray.modules.screening.stats.obs_series import (
    AGGREGATE_ENTITY_TYPES,
    FREQ_RANK,
    DatasetInfo,
    dataset_info,
    entities,
    grid_for,
    has_evidence,
    output_context,
    period_of,
)

KIND_LIST = "local_markets.districts"
KIND_COMPETITORS = "local_markets.district_comparison"
KIND_OBSERVATIONS = "local_markets.district_observations"
# Per-row source column, sheet, URL and the district SOATO code from obs.observation_evidence (snapshot contract
# 2.4.0), read when the snapshot has the table; a row without evidence states none of them.
OPTIONAL_COLUMNS = ("source_column", "source_sheet", "source_url", "soato")
PLAIN_NUMBER = re.compile(r"[-+]?[0-9]+(?:\.[0-9]+)?")
CYRILLIC = dict(
    zip(
        "абвгдеёжзийклмнопрстуфхцчшщъыьэюяўқғҳ",
        [
            "a",
            "b",
            "v",
            "g",
            "d",
            "e",
            "yo",
            "j",
            "z",
            "i",
            "y",
            "k",
            "l",
            "m",
            "n",
            "o",
            "p",
            "r",
            "s",
            "t",
            "u",
            "f",
            "x",
            "ts",
            "ch",
            "sh",
            "sh",
            "",
            "i",
            "",
            "e",
            "yu",
            "ya",
            "o",
            "q",
            "g",
            "h",
        ],
        strict=True,
    )
)
BOUNDARY_NOTE = (
    "Ma’muriy tuman chegarasi iqtisodiy bozor chegarasi emas: xaridorlar tumanlar orasida harakatlanadi, chegaradagi "
    "do‘konlar qo‘shni tuman bilan raqobatlashadi."
)
NO_SHARES_NOTE = "Bozor ulushi kuzatuvlar yoki do‘konlar sonidan hisoblanmaydi: savdo hajmi ma’lumoti yo‘q."
CATCHMENT_NOTE = (
    "Xaridorlar oqimi (catchment) hududlari qurilmaydi: do‘kon koordinatalari va xaridorlar harakati ma’lumoti talab "
    "qilinadi va mavjud emas."
)
PERIOD_SQL = {
    "day": "obs_date",
    "week": "date_trunc('week', obs_date)::DATE",
    "month": "date_trunc('month', obs_date)::DATE",
}


def slug(text: str) -> str:
    """ASCII id part; Uzbek and Russian Cyrillic are transliterated first (they would otherwise vanish)."""
    text = "".join(CYRILLIC.get(ch, ch) for ch in text.lower())
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-") or "na"


def market_id(region_id: str | None, district: str) -> str:
    return f"{slug(region_id or 'hudud')}.{slug(district)}"


def _district_datasets(con: duckdb.DuckDBPyConnection) -> list[str]:
    rows = con.execute(
        "SELECT dataset_id FROM obs.price_observations WHERE district IS NOT NULL AND eligible GROUP BY 1 ORDER BY 1"
    ).fetchall()
    return [str(r[0]) for r in rows]


def _dataset(con: duckdb.DuckDBPyConnection, dataset_id: str | None) -> DatasetInfo:
    if dataset_id is None:
        candidates = _district_datasets(con)
        if len(candidates) != 1:
            raise UnprocessableData(
                "dataset_id ni tanlang: tuman kuzatuvlari "
                + (
                    f"bir nechta to‘plamda bor ({', '.join(candidates)})."
                    if candidates
                    else "joriy snapshotda yo‘q."
                ),
                code="dataset_required" if candidates else "no_district_data",
                extra={"datasets": ", ".join(candidates)},
            )
        dataset_id = candidates[0]
    info = dataset_info(con, dataset_id)
    if info is None:
        raise UnprocessableData(
            f"«{dataset_id}» ma’lumotlar to‘plami joriy snapshotda yo‘q.",
            code="unknown_dataset",
            extra={"dataset_id": dataset_id},
        )
    return info


def _context(con: duckdb.DuckDBPyConnection, info: DatasetInfo, snapshot_id: str) -> Any:
    """Observed medians keep the dataset's own class (they are not estimates)."""
    context = output_context(con, info, snapshot_id, [info.provenance])
    return context.model_copy(update={"provenance": Provenance(info.provenance)})


def _limitations(info: DatasetInfo, aggregate: bool) -> list[str]:
    out = [BOUNDARY_NOTE, NO_SHARES_NOTE, CATCHMENT_NOTE]
    if aggregate:
        out.append("Tuman o‘rtachasi — agregat qator: alohida sotuvchilar xulqi undan aniqlanmaydi.")
    if not info.observed_family:
        out.append("Sintetik baholash ma’lumoti: tumanlar va narxlar sinov uchun, haqiqiy bozor emas.")
    return out


def _result(
    kind: str,
    title: str,
    context: Any,
    params: dict[str, Any],
    eligible: bool,
    reasons: list[str],
    tables: list[Any],
    facts: list[Any],
    quality: QualityReport,
    refs: list[Any],
) -> AnalyticResult:
    return AnalyticResult(
        kind=kind,
        title_uz=title,
        context=context,
        params=params,
        eligibility=Eligibility(
            eligible=eligible, reasons=reasons, requirements=dict(LOCAL_MARKETS.prerequisites)
        ),
        tables=tables,
        facts=facts,
        quality=quality,
        method=LOCAL_MARKETS.info({"level": "district"}),
        source_refs=refs,
        computed_at=now_utc(),
    )


def geographic_markets(ctx: AnalyticsContext, q: MarketsQuery) -> AnalyticResult:
    con = ctx.duck()
    info = _dataset(con, q.dataset_id)
    context = _context(con, info, ctx.snapshot_id)
    clauses = ["p.dataset_id = ?", "p.eligible", "p.district IS NOT NULL"]
    params: list[Any] = [info.dataset_id]
    if q.product_key:
        clauses.append("p.product_key = ?")
        params.append(q.product_key)
    if q.region_id:
        clauses.append("p.region_id = ?")
        params.append(q.region_id)
    rows = con.execute(
        "SELECT p.region_id, p.district, count(DISTINCT p.entity_id),"
        f" count(DISTINCT p.entity_id) FILTER (WHERE e.entity_type IN ({', '.join('?' for _ in AGGREGATE_ENTITY_TYPES)})),"
        " count(DISTINCT p.product_key), string_agg(DISTINCT p.price_type, ', ' ORDER BY p.price_type), count(*),"
        " min(p.obs_date), max(p.obs_date), count(DISTINCT p.obs_date), mode(p.freq)"
        " FROM obs.price_observations p LEFT JOIN obs.entities e"
        " ON e.dataset_id = p.dataset_id AND e.entity_id = p.entity_id"
        f" WHERE {' AND '.join(clauses)} GROUP BY 1, 2 ORDER BY 2, 1",
        [*sorted(AGGREGATE_ENTITY_TYPES), *params],
    ).fetchall()
    cols = [
        column("market_id", Type.string, Role.identifier, "Bozor identifikatori (tuman)"),
        column("region_id", Type.string, Role.dimension, "Hudud"),
        column("district", Type.string, Role.dimension, "Tuman"),
        column("entities", Type.integer, Role.measure, "Kuzatilgan birliklar", "ta"),
        column("aggregate_entities", Type.integer, Role.measure, "Shundan agregat qatorlar", "ta"),
        column("products", Type.integer, Role.measure, "Mahsulot kalitlari", "ta"),
        column("price_types", Type.string, Role.annotation, "Narx turlari"),
        column("observations", Type.integer, Role.measure, "Kuzatuvlar", "ta"),
        column("first_date", Type.date, Role.dimension, "Birinchi kuzatuv"),
        column("last_date", Type.date, Role.dimension, "Oxirgi kuzatuv"),
        column("observed_dates", Type.integer, Role.measure, "Kuzatilgan sanalar", "ta"),
        column("freq", Type.string, Role.annotation, "Kuzatuv chastotasi"),
    ]
    out_rows = [[market_id(r[0], str(r[1])), r[0], r[1], *r[2:]] for r in rows]
    observations = sum(int(r[6]) for r in rows)
    reasons = [] if rows else ["Tanlangan doirada tuman ko‘rsatilgan kuzatuv yo‘q."]
    facts = [
        fact("districts", "Kuzatilgan tumanlar", len(rows), "ta"),
        fact("observations", "Kuzatuvlar", observations, "ta"),
    ]
    quality = QualityReport(
        eligible_observations=observations,
        coverage={"districts": len(rows)},
        limitations=_limitations(info, any(int(r[3]) for r in rows)),
    )
    refs = [
        source_ref(
            context,
            filters=q.model_dump(mode="json"),
            observation_ids=[],
            observation_count=observations,
            period_start=min((r[7] for r in rows), default=None),
            period_end=max((r[8] for r in rows), default=None),
            method_id=LOCAL_MARKETS.method_id,
            method_version=LOCAL_MARKETS.version,
            table_name="obs.price_observations",
        )
    ]
    return _result(
        KIND_LIST,
        "Tuman bozorlari: kuzatuv qamrovi",
        context,
        q.model_dump(mode="json"),
        bool(rows),
        reasons,
        [table("markets", "Tumanlar", cols, out_rows)],
        facts,
        quality,
        refs,
    )


def _iqr(values: list[float]) -> float | None:
    if len(values) < 3:
        return None
    q75, q25 = np.quantile(np.log(values), [0.75, 0.25])
    return float(q75 - q25)


def district_competitors(ctx: AnalyticsContext, market: str, q: CompetitorsQuery) -> AnalyticResult:
    con = ctx.duck()
    info = _dataset(con, q.dataset_id)
    context = _context(con, info, ctx.snapshot_id)
    districts = {
        market_id(r[0], str(r[1])): (r[0], str(r[1]))
        for r in con.execute(
            "SELECT DISTINCT region_id, district FROM obs.price_observations WHERE dataset_id = ? AND eligible"
            " AND district IS NOT NULL",
            [info.dataset_id],
        ).fetchall()
    }
    if market not in districts:
        raise NotFound(
            f"«{market}» tuman bozori «{info.dataset_id}» to‘plamida kuzatilmagan.",
            code="unknown_geographic_market",
            extra={"known": ", ".join(sorted(districts))},
        )
    region_id, district = districts[market]
    params = q.model_dump(mode="json") | {"market_id": market, "dataset_id": info.dataset_id}
    title = f"Tuman bozori: {district}"
    known = entities(con, info.dataset_id)
    products = con.execute(
        "SELECT product_key, price_type, count(*) FROM obs.price_observations WHERE dataset_id = ? AND eligible"
        " AND district = ? AND region_id IS NOT DISTINCT FROM ? GROUP BY 1, 2 ORDER BY 3 DESC, 1, 2",
        [info.dataset_id, district, region_id],
    ).fetchall()
    if q.product_key is None:
        return _product_overview(
            con, ctx, info, context, market, region_id, district, products, params, title, known
        )
    types = [str(r[1]) for r in products if r[0] == q.product_key]
    if not types:
        reason = f"«{q.product_key}» bu tumanda kuzatilmagan."
        quality = QualityReport(limitations=_limitations(info, False))
        return _result(KIND_COMPETITORS, title, context, params, False, [reason], [], [], quality, [])
    price_type = q.price_type
    if price_type is None:
        if len(types) > 1:
            raise UnprocessableData(
                "Bir nechta narx turi bor; price_type ni tanlang.",
                code="price_type_required",
                extra={"price_types": ", ".join(types)},
            )
        price_type = types[0]
    elif price_type not in types:
        raise UnprocessableData(f"«{price_type}» bu tumanda kuzatilmagan.", code="unknown_price_type")
    # One frequency per comparison: the coarsest one observed, so finer rows are summarised, never dropped.
    observed_freqs = {
        str(r[0])
        for r in con.execute(
            "SELECT DISTINCT freq FROM obs.price_observations WHERE dataset_id = ? AND product_key = ?"
            " AND price_type = ? AND eligible AND district IS NOT NULL",
            [info.dataset_id, q.product_key, price_type],
        ).fetchall()
    }
    freq = max(observed_freqs, key=["day", "week", "month"].index)
    rows = con.execute(
        f"SELECT {PERIOD_SQL[freq]} AS period, region_id, district, entity_id, median(price_value)"
        " FROM obs.price_observations WHERE dataset_id = ? AND product_key = ? AND price_type = ? AND eligible"
        " AND district IS NOT NULL AND price_value > 0 GROUP BY 1, 2, 3, 4 ORDER BY 1",
        [info.dataset_id, q.product_key, price_type],
    ).fetchall()
    # A district is identified with its region (district names repeat across regions): key = market id.
    # One kind per comparison: the kind of the selected district's entities (aggregates or individual sellers).
    own_kinds = {
        known[str(r[3])].is_aggregate
        for r in rows
        if market_id(r[1], str(r[2])) == market and str(r[3]) in known
    }
    aggregate = own_kinds == {True}
    excluded_kind = 0
    unit_prices: dict[tuple[date, str], dict[str, list[float]]] = {}
    for period, region, dist, entity_id, price in rows:
        entity = known.get(str(entity_id))
        if entity is None or entity.is_aggregate != aggregate:
            excluded_kind += 1
            continue
        key = (period, market_id(region, str(dist)))
        unit_prices.setdefault(key, {}).setdefault(entity.competitor_unit, []).append(float(price))
    by_period: dict[date, dict[str, tuple[float, int, float | None]]] = {}
    for (period, dist), units in unit_prices.items():
        levels = [float(np.median(v)) for v in units.values()]
        by_period.setdefault(period, {})[dist] = (float(np.median(levels)), len(levels), _iqr(levels))
    out_rows: list[list[Any]] = []
    compared_periods: list[date] = []
    positions = []
    spreads = []
    for period in sorted(by_period):
        values = by_period[period]
        if market not in values:
            continue
        own, n_units, within = values[market]
        others = [v[0] for d, v in values.items() if d != market]
        across = _iqr([v[0] for v in values.values()])
        relative = 100.0 * (own / float(np.median(others)) - 1.0) if others else None
        compared_periods.append(period)
        if relative is not None:
            positions.append(relative)
        if across is not None:
            spreads.append(across)
        out_rows.append(
            [
                period,
                num(own, 2),
                num(float(np.median(others)), 2) if others else None,
                num(relative, 4),
                len(values),
                n_units,
                num(100 * within, 4) if within is not None else None,
                num(100 * across, 4) if across is not None else None,
            ]
        )
    unit = con.execute(
        "SELECT any_value(price_unit_label) FROM obs.price_observations WHERE dataset_id = ? AND product_key = ?",
        [info.dataset_id, q.product_key],
    ).fetchone()[0]
    cols = [
        column("period", Type.date, Role.dimension, "Davr boshlanishi"),
        column(
            "district_price",
            Type.number,
            Role.measure,
            f"{district}: narx (mustaqil birliklar medianasi)",
            unit,
        ),
        column("other_districts_price", Type.number, Role.measure, "Boshqa tumanlar medianasi", unit),
        column("relative_position_pct", Type.number, Role.measure, "Boshqa tumanlarga nisbatan", "%"),
        column("districts_observed", Type.integer, Role.measure, "Shu davrda kuzatilgan tumanlar", "ta"),
        column("units_in_district", Type.integer, Role.measure, "Tumandagi mustaqil birliklar", "ta"),
        column(
            "within_district_iqr_pct",
            Type.number,
            Role.measure,
            "Tuman ichidagi tarqoqlik (log IQR × 100)",
            "%",
        ),
        column(
            "across_districts_iqr_pct",
            Type.number,
            Role.measure,
            "Tumanlar orasidagi tarqoqlik (log IQR × 100)",
            "%",
        ),
    ]
    compared = sum(1 for r in out_rows if r[3] is not None)
    reasons = [] if compared else ["Bu tuman boshqa tuman bilan bir davrda kuzatilmagan."]
    half = len(spreads) // 2
    dispersion_change = (
        100 * (float(np.median(spreads[half:])) - float(np.median(spreads[:half])))
        if len(spreads) >= 4
        else None
    )
    facts = [
        fact("periods_compared", "Taqqoslangan davrlar", compared, "ta"),
        fact(
            "median_relative_position_pct",
            "Nisbiy o‘rin (mediana)",
            num(float(np.median(positions)), 4) if positions else None,
            "%",
        ),
        fact(
            "latest_relative_position_pct",
            "Oxirgi davrdagi nisbiy o‘rin",
            num(positions[-1], 4) if positions else None,
            "%",
        ),
        fact(
            "dispersion_change_pct",
            "Tumanlar orasidagi tarqoqlik o‘zgarishi (2-yarim − 1-yarim)",
            num(dispersion_change, 4),
            "%",
        ),
        fact(
            "comparison_kind",
            "Taqqoslash birligi",
            "agregat qatorlar" if aggregate else "mustaqil sotuvchilar",
        ),
    ]
    warnings = (
        [
            f"Boshqa turdagi {excluded_kind} ta qator taqqoslovga kirmadi (agregat va sotuvchi aralashtirilmaydi)."
        ]
        if excluded_kind
        else []
    )
    quality = QualityReport(
        eligible_observations=len(rows) - excluded_kind,
        excluded_observations=excluded_kind,
        coverage={"periods": len(out_rows), "districts": len({d for v in by_period.values() for d in v})},
        limitations=_limitations(info, aggregate),
        warnings=warnings,
    )
    refs = [
        source_ref(
            context,
            filters=params,
            observation_ids=[],
            observation_count=len(rows) - excluded_kind,
            period_start=compared_periods[0] if compared_periods else None,
            period_end=compared_periods[-1] if compared_periods else None,
            method_id=LOCAL_MARKETS.method_id,
            method_version=LOCAL_MARKETS.version,
            table_name="obs.price_observations",
        )
    ]
    params["price_type"] = price_type
    tables = [table("periods", f"{district}: boshqa tumanlarga nisbatan narx", cols, out_rows)]
    return _result(
        KIND_COMPETITORS, title, context, params, compared > 0, reasons, tables, facts, quality, refs
    )


def _product_overview(
    con: duckdb.DuckDBPyConnection,
    ctx: AnalyticsContext,
    info: DatasetInfo,
    context: Any,
    market: str,
    region_id: str | None,
    district: str,
    products: list[Any],
    params: dict[str, Any],
    title: str,
    known: dict[str, Any],
) -> AnalyticResult:
    """Without a product: what is observed in the district, per product and price type, and in how many districts."""
    rows = []
    for product_key, price_type, n in products:
        spread = con.execute(
            "SELECT count(DISTINCT coalesce(region_id, '') || '|' || district), min(obs_date), max(obs_date)"
            " FROM obs.price_observations"
            " WHERE dataset_id = ? AND product_key = ? AND price_type = ? AND eligible AND district IS NOT NULL",
            [info.dataset_id, product_key, price_type],
        ).fetchone()
        assert spread is not None
        own = con.execute(
            "SELECT count(DISTINCT entity_id), any_value(spec_label) FROM obs.price_observations WHERE dataset_id = ?"
            " AND product_key = ? AND price_type = ? AND district = ? AND region_id IS NOT DISTINCT FROM ?"
            " AND eligible",
            [info.dataset_id, product_key, price_type, district, region_id],
        ).fetchone()
        assert own is not None
        rows.append(
            [product_key, own[1], price_type, int(n), int(own[0]), int(spread[0]), spread[1], spread[2]]
        )
    cols = [
        column("product_key", Type.string, Role.identifier, "Mahsulot kaliti"),
        column("spec_label", Type.string, Role.dimension, "Mahsulot"),
        column("price_type", Type.string, Role.dimension, "Narx turi"),
        column("observations", Type.integer, Role.measure, "Tumandagi kuzatuvlar", "ta"),
        column("entities", Type.integer, Role.measure, "Tumandagi birliklar", "ta"),
        column(
            "districts_with_product", Type.integer, Role.measure, "Shu mahsulot kuzatilgan tumanlar", "ta"
        ),
        column("first_date", Type.date, Role.dimension, "Birinchi kuzatuv"),
        column("last_date", Type.date, Role.dimension, "Oxirgi kuzatuv"),
    ]
    aggregate = any(
        e.district == district and e.region_id == region_id and e.is_aggregate for e in known.values()
    )
    quality = QualityReport(
        eligible_observations=sum(r[3] for r in rows),
        coverage={"products": len(rows)},
        limitations=_limitations(info, aggregate),
    )
    facts = [
        fact("products", "Kuzatilgan mahsulotlar", len(rows), "ta"),
        fact("market_id", "Bozor identifikatori", market),
        fact("region_id", "Hudud", region_id),
    ]
    refs = [
        source_ref(
            context,
            filters=params,
            observation_ids=[],
            observation_count=sum(r[3] for r in rows),
            period_start=None,
            period_end=None,
            method_id=LOCAL_MARKETS.method_id,
            method_version=LOCAL_MARKETS.version,
            table_name="obs.price_observations",
        )
    ]
    tables = [table("products", f"{district}: kuzatilgan mahsulotlar", cols, rows)]
    reasons = [] if rows else ["Tumanda kuzatuv yo‘q."]
    return _result(
        KIND_COMPETITORS, title, context, params, bool(rows), reasons, tables, facts, quality, refs
    )


__all__ = ["district_competitors", "district_observations", "geographic_markets", "market_id"]


def _published(text: str | None) -> Decimal | None:
    """The source's own number text as an exact decimal ("12916.666666666666"), or None unless it is a plain number
    (ASCII digits, an optional sign and decimal point: no exponents, separators or other scripts)."""
    if text is None or PLAIN_NUMBER.fullmatch(text.strip()) is None:
        return None
    return Decimal(text.strip())


def _single(group: list[list[Any]], market: str, period: date) -> list[Any]:
    """The one observation of a district in a period; several are refused, never averaged or picked."""
    if len(group) == 1:
        return group[0]
    ids = ", ".join(str(r[6]) for r in group)
    if len({r[9] for r in group}) > 1:
        raise UnprocessableData(
            f"«{group[0][1]}» tumanida {period} davrida bir nechta birlik bor: qiymatlar o‘rtachalanmaydi; birliklarni "
            "/geographic-markets/{id}/competitors taqqoslaydi.",
            code="several_units_per_district",
            extra={"market_id": market, "period": str(period), "observations": ids},
        )
    raise UnprocessableData(
        f"«{group[0][1]}» tumanida {period} davrida bir nechta kuzatuv bor: qaysi biri manba qiymati ekani noma’lum.",
        code="several_observations_per_period",
        extra={"market_id": market, "period": str(period), "observations": ids},
    )


def _exact(value: Decimal | None) -> str | None:
    """An exact decimal as text without trailing zeros (13000.0000 -> "13000", -83.0000 -> "-83")."""
    if value is None:
        return None
    text = format(value.normalize(), "f")
    return "0" if text == "-0" else text


def _district_price_type(
    con: duckdb.DuckDBPyConnection, dataset_id: str, q: DistrictObservationsQuery
) -> str:
    types = [
        str(r[0])
        for r in con.execute(
            "SELECT DISTINCT price_type FROM obs.price_observations WHERE dataset_id = ? AND product_key = ?"
            " AND eligible AND district IS NOT NULL ORDER BY 1",
            [dataset_id, q.product_key],
        ).fetchall()
    ]
    if not types:
        raise UnprocessableData(
            f"«{q.product_key}» mahsuloti uchun tuman ko‘rsatilgan kuzatuv yo‘q.",
            code="unknown_product_key",
            extra={"product_key": q.product_key},
        )
    if q.price_type is not None:
        if q.price_type not in types:
            raise UnprocessableData(
                f"«{q.price_type}» narx turi bu mahsulotning tuman kuzatuvlarida yo‘q (masalan, faqat viloyat"
                f" qatorlarida bo‘lishi mumkin); tuman qatorlaridagi turlar: {', '.join(types)}. price_type berilmasa,"
                " yagona tur o‘zi tanlanadi.",
                code="unknown_price_type",
                extra={"known": ", ".join(types)},
            )
        return q.price_type
    if len(types) > 1:
        raise UnprocessableData(
            "Bir nechta narx turi bor: price_type ni tanlang (turlar aralashtirilmaydi).",
            code="price_type_required",
            extra={"known": ", ".join(types)},
        )
    return types[0]


def district_observations(ctx: AnalyticsContext, q: DistrictObservationsQuery) -> AnalyticResult:
    """One row per district and period: the published value, the same district's previous observed period, the exact
    change and the source row. Values are never averaged or picked: several units (422 several_units_per_district;
    /competitors compares units) or several observations (422 several_observations_per_period) in one district and
    period are refused when the request uses that period. `missing_periods` counts the unobserved grid periods between
    the two, so a change across a gap is visible. The window selects periods: a date inside a period selects it."""
    if q.date_from and q.date_to and q.date_from > q.date_to:
        raise UnprocessableData("date_from date_to dan keyin.", code="invalid_window")
    con = ctx.duck()
    info = _dataset(con, q.dataset_id)
    context = _context(con, info, ctx.snapshot_id)
    price_type = _district_price_type(con, info.dataset_id, q)
    freqs = [
        str(r[0])
        for r in con.execute(
            "SELECT DISTINCT freq FROM obs.price_observations WHERE dataset_id = ? AND product_key = ?"
            " AND price_type = ? AND eligible AND district IS NOT NULL",
            [info.dataset_id, q.product_key, price_type],
        ).fetchall()
        if str(r[0]) in FREQ_RANK
    ]
    freq = max(freqs, key=FREQ_RANK.__getitem__) if freqs else "day"
    grid = grid_for(con, info, freq)
    evidence = has_evidence(con)
    extra = ", ".join(f"e.{c}" if evidence else "NULL" for c in OPTIONAL_COLUMNS)
    evidence_join = (
        " LEFT JOIN obs.observation_evidence e ON e.dataset_id = p.dataset_id AND e.observation_id = p.observation_id"
        if evidence
        else ""
    )
    clauses = [
        "p.dataset_id = ?",
        "p.product_key = ?",
        "p.price_type = ?",
        "p.eligible",
        "p.district IS NOT NULL",
    ]
    params: list[Any] = [info.dataset_id, q.product_key, price_type]
    if q.region_id:
        clauses.append("p.region_id = ?")
        params.append(q.region_id)
    period_sql = PERIOD_SQL[freq].replace("obs_date", "p.obs_date")
    # One ref row per price row: a file whose line carried several observations would make the join ambiguous, so
    # its published text and date are left out (counted) rather than guessed.
    rows = con.execute(
        f"SELECT p.region_id, p.district, {period_sql} AS grid_period, r.period, p.price, p.price_unit_label,"
        f" p.observation_id, p._file_id, p._line, p.entity_id, r.raw_value, rs.unit, {extra}, coalesce(r.n, 0)"
        " FROM obs.price_observations p"
        " LEFT JOIN (SELECT _file_id, _line, any_value(series_id) AS series_id, any_value(period) AS period,"
        " any_value(raw_value) AS raw_value, count(*) AS n FROM ref.observations GROUP BY 1, 2) r"
        " ON r._file_id = p._file_id AND r._line = p._line"
        " LEFT JOIN ref.series rs ON rs.series_id = r.series_id"
        f"{evidence_join}"
        f" WHERE {' AND '.join(clauses)}"
        " ORDER BY p.district, p.region_id NULLS FIRST, grid_period, p.observation_id",
        params,
    ).fetchall()
    names: dict[str, set[tuple[Any, Any]]] = defaultdict(set)
    groups: dict[str, dict[date, list[list[Any]]]] = defaultdict(lambda: defaultdict(list))
    ambiguous = 0
    for raw in rows:
        row = list(raw)
        if row[16] > 1:
            row[3] = row[10] = row[11] = None
            ambiguous += 1
        market = market_id(row[0], str(row[1]))
        names[market].add((row[0], row[1]))
        groups[market][row[2]].append(row)
    for market, pairs in names.items():
        if len(pairs) > 1:
            raise UnprocessableData(
                f"Bir nechta tuman bir xil bozor identifikatoriga tushdi ({market}): tumanlar ajratib bo‘lmaydi.",
                code="market_id_collision",
                extra={"market_id": market, "districts": ", ".join(sorted(str(p[1]) for p in pairs))},
            )
    first = (
        period_of(q.date_from, freq) if q.date_from else None
    )  # a date inside a period selects that period
    out_rows: list[dict[str, Any]] = []
    used: list[list[Any]] = []
    gaps = unparsed = unplaced = 0
    for market, by_period in groups.items():
        periods = sorted(by_period)
        for i, period in enumerate(periods):
            if (first and period < first) or (q.date_to and period > q.date_to):
                continue
            r = _single(by_period[period], market, period)
            prev = _single(by_period[periods[i - 1]], market, periods[i - 1]) if i else None
            used.extend([r, prev] if prev else [r])
            missing = change = change_pct = published_change = None
            if prev is not None:
                positions = grid.index([prev[2], r[2]])
                if positions[0] >= 0 and positions[1] >= 0:
                    missing = int(positions[1] - positions[0] - 1)
                    gaps += 1 if missing else 0
                else:
                    unplaced += 1
                change = r[4] - prev[4]
                change_pct = num(100.0 * (float(r[4]) / float(prev[4]) - 1.0)) if prev[4] else None
                now_text, before_text = _published(r[10]), _published(prev[10])
                if now_text is not None and before_text is not None and r[11] == prev[11]:
                    published_change = now_text - before_text
                elif r[10] is not None and prev[10] is not None:
                    unparsed += 1
            source_column, source_sheet, source_url, soato = r[12:16]
            out_rows.append(
                {
                    "market_id": market,
                    "region_id": r[0],
                    "district": r[1],
                    "soato": soato,
                    "period": r[2],
                    "source_date": r[3],
                    "value": _exact(r[4]),
                    "published_value": r[10],
                    "published_unit": r[11],
                    "previous_period": prev[2] if prev else None,
                    "previous_source_date": prev[3] if prev else None,
                    "previous_value": _exact(prev[4]) if prev else None,
                    "previous_published_value": prev[10] if prev else None,
                    "change": _exact(change),
                    "published_change": _exact(published_change),
                    "change_pct": change_pct,
                    "missing_periods": missing,
                    "observation_id": r[6],
                    "previous_observation_id": prev[6] if prev else None,
                    "source_column": source_column,
                    "source_sheet": source_sheet,
                    "source_url": source_url,
                    "source_file_id": r[7],
                    "source_line": int(r[8]),
                }
            )
    units = sorted({str(r[5]) for r in used})
    unit = units[0] if len(units) == 1 else None
    published_units = sorted({str(r[11]) for r in used if r[11] is not None})
    published_unit = published_units[0] if len(published_units) == 1 else None
    cols = [
        column("market_id", Type.string, Role.identifier, "Bozor identifikatori (tuman)"),
        column("region_id", Type.string, Role.dimension, "Hudud"),
        column("district", Type.string, Role.dimension, "Tuman"),
        column("soato", Type.string, Role.identifier, "SOATO kodi"),
        column("period", Type.date, Role.dimension, f"Davr boshi ({freq})"),
        column("source_date", Type.date, Role.dimension, "Manbadagi sana"),
        column("value", Type.decimal, Role.measure, "Qiymat (snapshot birligida)", unit),
        column(
            "published_value", Type.string, Role.annotation, "Manbadagi qiymat (asl matn)", published_unit
        ),
        column("published_unit", Type.string, Role.annotation, "Manbadagi birlik"),
        column("previous_period", Type.date, Role.dimension, "Oldingi kuzatilgan davr"),
        column("previous_source_date", Type.date, Role.dimension, "Oldingi manba sanasi"),
        column("previous_value", Type.decimal, Role.measure, "Oldingi qiymat (snapshot birligida)", unit),
        column(
            "previous_published_value",
            Type.string,
            Role.annotation,
            "Oldingi manba qiymati (asl matn)",
            published_unit,
        ),
        column("change", Type.decimal, Role.measure, "O‘zgarish (snapshot birligida)", unit),
        column(
            "published_change",
            Type.decimal,
            Role.measure,
            "O‘zgarish (manba qatorlaridan qayta hisoblangan)",
            published_unit,
        ),
        column("change_pct", Type.number, Role.measure, "O‘zgarish", "%"),
        column("missing_periods", Type.integer, Role.annotation, "Oradagi kuzatilmagan davrlar", "ta"),
        column("observation_id", Type.string, Role.identifier, "Kuzatuv"),
        column("previous_observation_id", Type.string, Role.identifier, "Oldingi kuzatuv"),
        column("source_column", Type.string, Role.annotation, "Manba ustuni"),
        column("source_sheet", Type.string, Role.annotation, "Manba varag‘i"),
        column("source_url", Type.string, Role.annotation, "Manba havolasi"),
        column("source_file_id", Type.string, Role.identifier, "Manba fayli"),
        column("source_line", Type.integer, Role.identifier, "Fayldagi qator"),
    ]
    known = entities(con, info.dataset_id)
    aggregate = any(str(r[9]) in known and known[str(r[9])].is_aggregate for r in rows)
    limitations = _limitations(info, aggregate)
    if not evidence:
        limitations.append(
            "Snapshotda obs.observation_evidence jadvali yo‘q (snapshot shartnomasi 2.4.0): manba ustuni, varag‘i, "
            "havolasi va SOATO ko‘rsatilmaydi; asl satr /sources/lineage orqali fayl va qator raqami bilan ochiladi."
        )
    if unit is None and len(units) > 1:
        limitations.append(f"Birliklar har xil: {', '.join(units)}.")
    if unparsed:
        limitations.append(
            f"{unparsed} ta qatorda manba matni son emas yoki birligi o‘zgargan: published_change hisoblanmadi."
        )
    if gaps:
        limitations.append(
            f"{gaps} ta qatorda oldingi kuzatuv qo‘shni davr emas: o‘zgarish oraliq davrlar ustidan (missing_periods)."
        )
    if unplaced:
        limitations.append(
            f"{unplaced} ta qatorda davr savdo kalendarida yo‘q: oradagi kuzatilmagan davrlar soni aniqlanmadi "
            "(missing_periods bo‘sh)."
        )
    if ambiguous:
        limitations.append(
            f"{ambiguous} ta qatorning manba satrida bir nechta kuzatuv bor: manbadagi matn, sana va birlik "
            "ko‘rsatilmadi."
        )
    if freq != "day":
        limitations.append("Davrlar orasidagi kunlar kuzatilmagan: ular narx sifatida ko‘rsatilmaydi.")
    periods = sorted({r["period"] for r in out_rows})
    districts = len({r["market_id"] for r in out_rows})
    reasons = [] if out_rows else ["Tanlangan doirada tuman kuzatuvi yo‘q."]
    facts = [
        fact("districts", "Tumanlar", districts, "ta"),
        fact("periods", "Davrlar", len(periods), "ta"),
        fact("latest_period", "Oxirgi davr", periods[-1] if periods else None),
        fact("unit", "Birlik", unit),
        fact("published_unit", "Manbadagi birlik", published_unit),
        # The type used: the request's, or the only one with district rows (stated, never mixed).
        fact("price_type", "Narx turi", price_type, note=PRICE_TYPE_LABELS.get(price_type, price_type)),
    ]
    quality = QualityReport(
        eligible_observations=len(out_rows),
        coverage={"districts": districts, "periods": len(periods)},
        limitations=limitations,
    )
    refs = [
        source_ref(
            context,
            filters={**q.model_dump(mode="json"), "price_type": price_type},
            observation_ids=[str(r["observation_id"]) for r in out_rows],
            observation_count=len(out_rows),
            period_start=periods[0] if periods else None,
            period_end=periods[-1] if periods else None,
            method_id=LOCAL_MARKETS.method_id,
            method_version=LOCAL_MARKETS.version,
            table_name="obs.price_observations",
        )
    ]
    return _result(
        KIND_OBSERVATIONS,
        "Tuman kuzatuvlari: davr bo‘yicha qiymat va o‘zgarish",
        context,
        {**q.model_dump(mode="json"), "price_type": price_type, "freq": freq},
        bool(out_rows),
        reasons,
        [table("observations", "Tuman kuzatuvlari", cols, [[r[c.name] for c in cols] for r in out_rows])],
        facts,
        quality,
        refs,
    )
