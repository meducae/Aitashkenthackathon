"""GET /intl/benchmarks: international comparisons of one catalogue product over the current snapshot.

For each foreign country: verified data first. A comparison on verified data needs an approved match whose domestic
series is in this snapshot, the foreign city's published price and the domestic series' value for the same month (read
through the canonical observations reader, xray.modules.observations.service.series), and the official CBU rate of that
month. Where no verified foreign data exists for the product and country (no approved match with prices), the
comparison runs wholly on the demo dataset (decision 53). A country with verified data never falls back to demo; a
month it lacks is stated instead. Matches waiting for review are listed, never used.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import duckdb

from xray.contracts.intl import (
    COUNTRY_LABELS_UZ,
    DEMO_DATASET,
    FOREIGN_COUNTRIES,
    FX_FACTORS,
    METHOD_ID,
    METHOD_VERSION,
    UNIT_LABELS_UZ,
    BenchmarkComparison,
    IntlBenchmarkOut,
    IntlBenchmarkRequest,
    IntlSourceInfo,
    MatchRef,
    PendingMatch,
)
from xray.contracts.observations import ObservationSeriesRequest
from xray.contracts.results import MethodInfo
from xray.core.errors import NotFound, UnprocessableData
from xray.core.schemas import Provenance
from xray.core.timeutil import utcnow
from xray.modules.intl import engine
from xray.modules.intl.snapshot import PPP_DATASET
from xray.modules.intl.units import DOMESTIC_UNITS
from xray.modules.observations import service as observations

DOMESTIC_ENTITY_LEVEL = {"city_aggregate": "city", "region_aggregate": "region"}
METHOD = MethodInfo(
    method_id=METHOD_ID,
    version=METHOD_VERSION,
    description_uz=(
        "Xalqaro taqqoslash: bitta katalog mahsuloti, bitta oy, bitta xorijiy shahar va bitta ichki qator. Qadamlar: "
        "manbadagi narx, 1 birlikka keltirish, oy ichidagi rasmiy kurslar o‘rtachasi bilan so‘mga o‘tkazish, QQS "
        "(faqat ikkala tomon bir xil bo‘lsa), farq va alohida XTD (PPP) ko‘rinishi; logistika va sifat — izoh. "
        "Taqqoslash kontekst, xulosa emas."
    ),
    parameters={"fx": "mean_of_daily_official_rates_in_month", "geography": "city_to_city", "freq": "month"},
    requirements={
        "match": "Tasdiqlangan moslashtirish (ta’rif, birlik va spetsifikatsiya bo‘yicha)",
        "same_class": "Ikkala tomon bitta ma’lumot sinfida",
        "same_month": "Ikkala tomon bir oy uchun",
        "fx": "O‘sha oy uchun rasmiy kurs (CBU)",
    },
)


def _has_intl(con: duckdb.DuckDBPyConnection) -> bool:
    row = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'intl' AND table_name = 'price_observations'"
    ).fetchone()
    return bool(row and row[0])


def _month(day: date | None) -> date | None:
    return day.replace(day=1) if day else None


def _month_end(period: date) -> date:
    nxt = (period.replace(day=28) + timedelta(days=4)).replace(day=1)
    return nxt - timedelta(days=1)


def _dataset(con: duckdb.DuckDBPyConnection, dataset_id: str) -> dict[str, Any] | None:
    row = con.execute("SELECT * FROM intl.datasets WHERE dataset_id = ?", [dataset_id]).fetchone()
    if row is None:
        return None
    names = [d[0] for d in con.description]
    return dict(zip(names, row, strict=True))


def _source_info(d: dict[str, Any]) -> IntlSourceInfo:
    return IntlSourceInfo(
        dataset_id=d["dataset_id"],
        source_id=d["source_id"],
        label=d["label"],
        data_class=Provenance(d["data_class"]),
        demo=bool(d["demo"]),
        attribution_uz=d["attribution"],
        source_url=d["source_url"],
        terms_url=d["terms_url"],
        licence=d["licence"],
    )


def _vat(con: duckdb.DuckDBPyConnection, countries: tuple[str, ...]) -> dict[str, engine.VatInput]:
    rows = con.execute(
        "SELECT country, rate, status, legal_reference, source_url FROM intl.vat_rates WHERE scope = 'standard' "
        f"AND country IN ({', '.join('?' * len(countries))})",
        list(countries),
    ).fetchall()
    return {r[0]: engine.VatInput(r[0], r[1], r[2], r[3], r[4]) for r in rows}


def _ppp(con: duckdb.DuckDBPyConnection, dataset_id: str, country: str, year: int) -> engine.PppInput | None:
    """The factor of the period's year, else the newest earlier year (stated in the step)."""
    row = con.execute(
        "SELECT year, value, coalesce(source_url, indicator_label), demo FROM intl.ppp_factors "
        "WHERE dataset_id = ? AND country = ? AND year <= ? ORDER BY year DESC LIMIT 1",
        [dataset_id, country, year],
    ).fetchone()
    return engine.PppInput(country, int(row[0]), float(row[1]), str(row[2]), bool(row[3])) if row else None


def _official_fx(con: duckdb.DuckDBPyConnection, currency: str, period: date) -> engine.FxInput | None:
    factor = FX_FACTORS.get(currency)
    if factor is None:
        return None
    try:
        dataset_id = observations.default_factor_dataset(con, factor)
    except UnprocessableData:
        return None
    row = con.execute(
        "SELECT avg(value), count(*), min(obs_date), max(obs_date), any_value(source_url) FROM obs.factor_observations "
        "WHERE dataset_id = ? AND factor_id = ? AND obs_date BETWEEN ? AND ?",
        [dataset_id, factor, period, _month_end(period)],
    ).fetchone()
    if not row or not row[1]:
        return None
    source = f"{dataset_id} ({factor})" + (f": {row[4]}" if row[4] else "")
    return engine.FxInput(currency, Decimal(str(row[0])), int(row[1]), row[2], row[3], source)


def _demo_fx(con: duckdb.DuckDBPyConnection, currency: str, period: date) -> engine.FxInput | None:
    row = con.execute(
        "SELECT avg(uzs_per_unit), count(*), min(rate_date), max(rate_date) FROM intl.fx_rates "
        "WHERE dataset_id = ? AND currency = ? AND rate_date BETWEEN ? AND ?",
        [DEMO_DATASET, currency, period, _month_end(period)],
    ).fetchone()
    if not row or not row[1]:
        return None
    return engine.FxInput(
        currency,
        Decimal(str(row[0])),
        int(row[1]),
        row[2],
        row[3],
        f"{DEMO_DATASET} (namuna kurs)",
        demo=True,
    )


def _domestic_shape(
    con: duckdb.DuckDBPyConnection, dataset_id: str, product_key: str
) -> dict[str, Any] | None:
    """The domestic series' geography and unit: one region, one aggregate entity type, one unit, retail."""
    row = con.execute(
        """SELECT list(DISTINCT o.region_id), list(DISTINCT e.entity_type), list(DISTINCT o.unit),
                  list(DISTINCT o.market_type), list(DISTINCT e.display_label), any_value(o.spec_label),
                  list(DISTINCT o.price_unit_label)
           FROM obs.price_observations o LEFT JOIN obs.entities e
             ON e.dataset_id = o.dataset_id AND e.entity_id = o.entity_id
           WHERE o.dataset_id = ? AND o.product_key = ?""",
        [dataset_id, product_key],
    ).fetchone()
    if row is None or not row[0]:
        return None
    regions, types, unit_list, markets, labels, spec, unit_labels = row
    if len(regions) != 1 or len(types) != 1 or len(unit_list) != 1 or len(markets) != 1 or regions[0] is None:
        return None
    level = DOMESTIC_ENTITY_LEVEL.get(types[0])
    if level is None:
        return None
    region_label = con.execute(
        "SELECT name_uz FROM norm.regions WHERE region_id = ?", [regions[0]]
    ).fetchone()
    return {
        "region_id": regions[0],
        "level": level,
        "unit": unit_list[0],
        "market_type": markets[0],
        "label": region_label[0] if region_label else labels[0],
        "spec_label": spec,
        "unit_label": unit_labels[0] if unit_labels else unit_list[0],
    }


def _domestic_values(
    con: duckdb.DuckDBPyConnection, snapshot_id: str, m: dict[str, Any], start: date, end: date
) -> dict[date, tuple[Decimal, int]]:
    result = observations.series(
        con,
        snapshot_id,
        ObservationSeriesRequest(
            dataset_id=m["domestic_dataset_id"],
            product_key=m["domestic_product_key"],
            price_type=m["domestic_price_type"],
            freq="month",
            date_from=start,
            date_to=_month_end(end),
        ),
    )
    table = result.tables[0]
    names = [c.name for c in table.columns]
    out = {}
    for row in table.rows:
        rec = dict(zip(names, row, strict=True))
        if rec.get("value") is not None and rec.get("observations"):
            out[date.fromisoformat(str(rec["period"]))] = (
                Decimal(str(rec["value"])),
                int(rec["observations"]),
            )
    return out


def _domestic_lineage(
    con: duckdb.DuckDBPyConnection, snapshot_id: str, m: dict[str, Any], period: date
) -> tuple[tuple[str, ...], str | None, str | None]:
    result = observations.series(
        con,
        snapshot_id,
        ObservationSeriesRequest(
            dataset_id=m["domestic_dataset_id"],
            product_key=m["domestic_product_key"],
            price_type=m["domestic_price_type"],
            freq="month",
            date_from=period,
            date_to=_month_end(period),
        ),
    )
    ref = result.source_refs[0] if result.source_refs else None
    ids = tuple(ref.observation_ids) if ref else ()
    file_id = ref.source_files[0].file_id if ref and ref.source_files else None
    meta = observations._dataset_meta(con, m["domestic_dataset_id"])  # noqa: SLF001 - the reader's own metadata
    url = observations._source_url(meta[1])  # noqa: SLF001 - the reader's own attribution link
    return ids, file_id, url


def _real_comparisons(
    con: duckdb.DuckDBPyConnection,
    snapshot_id: str,
    m: dict[str, Any],
    period: date | None,
    used: dict[str, dict[str, Any]],
    limitations: list[str],
) -> list[BenchmarkComparison]:
    country = m["country"]
    cname = COUNTRY_LABELS_UZ[country]
    found = con.execute(
        "SELECT dataset_id FROM intl.datasets WHERE source_id = ? AND NOT demo ORDER BY dataset_id",
        [m["source_id"]],
    ).fetchone()
    src = _dataset(con, found[0]) if found else None
    if src is None:
        return []
    if not m["domestic_product_key"]:
        limitations.append(
            f"{cname}: «{m['foreign_item']}» uchun ichki qator ({m['domestic_spec_label']}) bu snapshotda yo‘q."
        )
        return []
    shape = _domestic_shape(con, m["domestic_dataset_id"], m["domestic_product_key"])
    if shape is None or shape["market_type"] != src["market_type"]:
        limitations.append(
            f"{cname}: ichki qator bitta shahar yoki hududning chakana qatori emas; taqqoslanmadi."
        )
        return []
    unit_map = DOMESTIC_UNITS.get(shape["unit"])
    if unit_map is None or unit_map[0] != m["comparison_unit"]:
        limitations.append(f"{cname}: ichki qator birligi ({shape['unit']}) taqqoslash birligiga mos emas.")
        return []
    geos = [g for g in json.loads(src["geographies"]) if g["country"] == country and g["role"] != "domestic"]
    out: list[BenchmarkComparison] = []
    for geo in geos:
        frows = con.execute(
            "SELECT period, price, unit_quantity, unit_label, observation_id, _file_id, _line, source_url, comparison_unit, "
            "currency, item FROM intl.price_observations WHERE dataset_id = ? AND item_key = ? AND geography_id = ? "
            "ORDER BY period",
            [src["dataset_id"], m["item_key"], geo["geography_id"]],
        ).fetchall()
        if not frows:
            continue
        by_period = {r[0]: r for r in frows}
        dom = _domestic_values(con, snapshot_id, m, min(by_period), max(by_period))
        common = sorted(set(by_period) & set(dom))
        target = period if period is not None else (common[-1] if common else None)
        if target is None or target not in by_period or target not in dom:
            when = f"{target:%m.%Y}" if target else "biror oy"
            limitations.append(
                f"{cname}, {geo['label']}: {when} uchun ikkala tomonning narxi yo‘q (xorijiy oylar: "
                f"{', '.join(f'{p:%m.%Y}' for p in sorted(by_period))})."
            )
            continue
        fr = by_period[target]
        if fr[8] != m["comparison_unit"]:
            limitations.append(f"{cname}: xorijiy birlik ({fr[8]}) moslashtirish birligiga mos emas.")
            continue
        dvalue, dcount = dom[target]
        ids, dfile, durl = _domestic_lineage(con, snapshot_id, m, target)
        dmeta = observations._dataset_meta(con, m["domestic_dataset_id"])  # noqa: SLF001
        domestic = engine.SideInput(
            side="domestic", data_class=Provenance(dmeta[3]), demo=False, dataset_id=m["domestic_dataset_id"],
            dataset_label=dmeta[2], country="UZ", geography_id=shape["region_id"], geography_label=shape["label"],
            geography_level=shape["level"], item_label=shape["spec_label"], price_type=m["domestic_price_type"],
            market_type=shape["market_type"], period=target, published_price=dvalue,
            published_unit=shape["unit_label"], currency="UZS", to_unit_factor=unit_map[1],
            unit_note=f"Manba birligi {shape['unit_label']} → so‘m/{UNIT_LABELS_UZ[m['comparison_unit']]} "
                      f"(× {engine.fmt(unit_map[1], 3)}).",
            observations=dcount, vat_inclusion="not_stated", product_key=m["domestic_product_key"],
            observation_ids=ids, source_url=durl, source_file_id=dfile,
        )  # fmt: skip
        foreign = engine.SideInput(
            side="foreign", data_class=Provenance(src["data_class"]), demo=False, dataset_id=src["dataset_id"],
            dataset_label=src["label"], country=country, geography_id=geo["geography_id"],
            geography_label=geo["label"], geography_level=geo["level"], item_label=fr[10],
            price_type=src["price_type"], market_type=src["market_type"], period=target, published_price=fr[1],
            published_unit=fr[3], currency=fr[9], to_unit_factor=Decimal(1) / fr[2],
            unit_note=f"Manba birligi «{fr[3]}» = {engine.fmt(fr[2], 3)} {UNIT_LABELS_UZ[m['comparison_unit']]}.",
            observations=1, vat_inclusion=src["vat_inclusion"], observation_ids=(fr[4],), source_url=fr[7],
            source_file_id=fr[5], source_line=int(fr[6]),
        )  # fmt: skip
        used[src["dataset_id"]] = src
        comparison = engine.compute(
            engine.ComparisonInputs(
                domestic=domestic,
                foreign=foreign,
                comparison_unit=m["comparison_unit"],
                fx=_official_fx(con, fr[9], target),
                vat=_vat(con, ("UZ", country)),
                ppp={
                    c: p
                    for c in ("UZ", country)
                    if (p := _ppp(con, PPP_DATASET, c, target.year)) is not None
                },
                match=MatchRef(
                    match_id=m["match_id"], status=m["status"], origin=m["origin"], basis_uz=m["basis_uz"],
                    spec_notes=list(json.loads(m["spec_notes"])), decided_at=m["decided_at"],
                ),
                spec_notes=tuple(json.loads(m["spec_notes"])),
                geography_note=f"{shape['label']} ↔ {geo['label']}: {geo['reason_uz']}",
                limitations=(
                    f"Ichki tomon: {dmeta[2]}; xorijiy tomon: {src['label']}.",
                    "Ikki tomon ham ko‘plab sotuvchilar narxining rasmiy o‘rtachasi, bitta do‘kon narxi emas.",
                ),
            )
        )  # fmt: skip
        out.append(comparison)
    return out


def _demo_comparison(
    con: duckdb.DuckDBPyConnection,
    product_id: str,
    product_label: str,
    country: str,
    period: date | None,
    used: dict[str, dict[str, Any]],
) -> BenchmarkComparison | None:
    demo = _dataset(con, DEMO_DATASET)
    if demo is None:
        return None
    rows = con.execute(
        "SELECT country, period, price, unit_label, comparison_unit, currency, geography_id, geography_label, "
        "observation_id, item FROM intl.price_observations WHERE dataset_id = ? AND product_id = ? AND country IN ('UZ', ?) "
        "ORDER BY period",
        [DEMO_DATASET, product_id, country],
    ).fetchall()
    dom = {r[1]: r for r in rows if r[0] == "UZ"}
    fgn = {r[1]: r for r in rows if r[0] == country}
    common = sorted(set(dom) & set(fgn))
    if not common:
        return None
    target = period if period in dom and period in fgn else (common[-1] if period is None else None)
    if target is None:
        return None
    d, f = dom[target], fgn[target]
    unit = d[4]
    used[DEMO_DATASET] = demo
    cls = Provenance.synthetic_evaluation

    def side(r: tuple[Any, ...], which: str) -> engine.SideInput:
        return engine.SideInput(
            side=which, data_class=cls, demo=True, dataset_id=DEMO_DATASET, dataset_label=demo["label"],
            country=r[0], geography_id=r[6], geography_label=r[7], geography_level="city",
            item_label=f"{product_label} (namuna)",
            price_type=demo["price_type"], market_type="retail", period=target, published_price=r[2],
            published_unit=r[3], currency=r[5], to_unit_factor=Decimal(1),
            unit_note="Namuna ma’lumot 1 birlik uchun generatsiya qilingan.", observations=1,
            vat_inclusion="not_stated", observation_ids=(r[8],),
        )  # fmt: skip

    return engine.compute(
        engine.ComparisonInputs(
            domestic=side(d, "domestic"),
            foreign=side(f, "foreign"),
            comparison_unit=unit,
            fx=_demo_fx(con, f[5], target),
            ppp={c: p for c in ("UZ", country) if (p := _ppp(con, DEMO_DATASET, c, target.year)) is not None},
            geography_note="Namuna ma’lumot: poytaxt ↔ Toshkent shahri.",
            limitations=(
                "Namuna ma’lumot: ikkala tomon, kurs va narx darajasi generatsiya qilingan; haqiqiy narx emas.",
            ),
        )
    )


def benchmarks(
    con: duckdb.DuckDBPyConnection, snapshot_id: str | None, req: IntlBenchmarkRequest
) -> IntlBenchmarkOut:
    product = con.execute(
        "SELECT name_uz FROM norm.products WHERE product_id = ?", [req.product_id]
    ).fetchone()
    if product is None:
        raise NotFound(f"Katalogda bunday mahsulot yo‘q: {req.product_id}")
    period = _month(req.period)
    countries = tuple(req.country) if req.country else FOREIGN_COUNTRIES
    out = IntlBenchmarkOut(
        product_id=req.product_id,
        product_label=product[0],
        snapshot_id=snapshot_id,
        requested_period=period,
        comparisons=[],
        method=METHOD,
        computed_at=utcnow(),
    )
    if not _has_intl(con):
        out.limitations.append(
            "Bu snapshot xalqaro taqqoslash qatlamidan oldin qurilgan: keyingi qurishda paydo bo‘ladi."
        )
        return out
    used: dict[str, dict[str, Any]] = {}
    match_cols = [r[0] for r in con.execute("DESCRIBE intl.product_matches").fetchall()]
    matches = [
        dict(zip(match_cols, r, strict=True))
        for r in con.execute(
            "SELECT * FROM intl.product_matches WHERE product_id = ? ORDER BY country, match_id",
            [req.product_id],
        ).fetchall()
    ]
    verified: set[str] = set()
    for m in matches:
        if m["country"] not in countries:
            continue
        has_prices = con.execute(
            "SELECT count(*) FROM intl.price_observations WHERE item_key = ? AND country = ? AND NOT demo",
            [m["item_key"], m["country"]],
        ).fetchone()
        if not has_prices or not has_prices[0]:
            continue
        if m["status"] != "approved":
            out.pending_review.append(
                PendingMatch(
                    match_id=m["match_id"], country=m["country"], source_id=m["source_id"],
                    foreign_item=m["foreign_item"], status=m["status"], reason_uz=m["decision_reason_uz"],
                )
            )  # fmt: skip
            continue
        verified.add(m["country"])
        out.comparisons.extend(_real_comparisons(con, snapshot_id or "", m, period, used, out.limitations))
    for country in countries:
        if country in verified:
            continue
        demo = _demo_comparison(con, req.product_id, product[0], country, period, used)
        if demo is not None:
            out.comparisons.append(demo)
        else:
            when = f"{period:%m.%Y} uchun" if period else "bu mahsulot uchun"
            out.limitations.append(f"{COUNTRY_LABELS_UZ[country]}: {when} taqqoslash hisoblanmadi.")
    out.comparisons.sort(key=lambda c: (c.demo, c.country, c.foreign.geography_id))
    out.sources = [_source_info(d) for _, d in sorted(used.items())]
    if any(not c.eligible for c in out.comparisons):
        out.limitations.append(
            "Ba’zi taqqoslashlar uchun o‘sha oyning rasmiy kursi snapshotda yo‘q: farq hisoblanmadi."
        )
    return out
