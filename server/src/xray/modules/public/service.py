"""Public landing data (contract: xray/contracts/public.py), computed through the analytics services.

- Highlights read only observed-family datasets (observed_public, aggregated_observations) of the current snapshot
  through the observations service. Every result is checked again before it leaves: a result of any other class is
  dropped, never relabelled.
- Nothing names or codes a seller. Series are product-level (median across sellers, seller count per period), and the
  observation ids in source_refs are removed because uzex.uz ids carry the contract number, which identifies one
  seller; the observation count and the source files stay.
- The registry coverage joins Registry B (stored legal text, PostgreSQL) with the observed classes of the snapshot.
- The simulation teaser is the only place simulation_output appears, with its label; it needs a finished scenario
  run whose parameter set came from a finished calibration against observed targets.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import duckdb
from sqlalchemy import Connection, select

from xray.contracts.observations import (
    RANGE_PAIR,
    SERIES_TABLE,
    FactorSeriesRequest,
    ObservationSeriesRequest,
)
from xray.contracts.public import (
    PublicHighlight,
    PublicHighlights,
    PublicRegistryCoverage,
    PublicRegistryItem,
    PublicSimulationTeaser,
)
from xray.contracts.results import (
    MAX_INLINE_ROWS,
    AnalyticResult,
    ColumnRole,
    ColumnType,
    Fact,
    MethodInfo,
    QualityReport,
    ResultColumn,
    ResultTable,
)
from xray.core.errors import UnprocessableData
from xray.core.schemas import DataContext, Eligibility, Provenance
from xray.core.timeutil import utcnow
from xray.db.schema import reg, sim
from xray.modules.observations import service as observations
from xray.modules.regulatory import service as regulatory
from xray.modules.sources import catalog

log = logging.getLogger("xray.public")

METHOD_VERSION = "1.0"
OBSERVED: tuple[Provenance, ...] = (Provenance.observed_public, Provenance.aggregated_observations)
CLASS_LABELS = {
    Provenance.observed_public: "Kuzatilgan · ochiq manba",
    Provenance.aggregated_observations: "Agregat kuzatuv",
}
SIMULATION_LABEL = "Simulyatsiya natijasi — kuzatuv emas"
ESSENTIAL_GOODS = "essential_goods"
SUGAR = "sugar"
UZEX_URL = "https://www.uzex.uz"  # uzex.uz terms: data shown from the site links to www.uzex.uz
SOURCE_LABELS = {
    "uzex": "uzex.uz",
    "cbu": "O‘zbekiston Respublikasi Markaziy banki (cbu.uz)",
    "siat": "O‘zbekiston Respublikasi Milliy statistika qo‘mitasi (siat.stat.uz)",
    "narxtahlil": "narxtahlil.uz",
}
MONTHS_UZ = (
    "yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr",
)  # fmt: skip


# ------------------------------------------------------------------------------------------------------- helpers
def _source(source_id: str) -> tuple[str, str] | None:
    """(label, url) for a source; uzex.uz always links to www.uzex.uz. None when the source has no public URL."""
    prefix = source_id.split("_", 1)[0]
    if prefix == "uzex":
        return SOURCE_LABELS["uzex"], UZEX_URL
    spec = catalog.SOURCES_BY_ID.get(source_id)
    if spec is None or not spec.homepage_url:
        return None
    return SOURCE_LABELS.get(prefix, spec.name), spec.homepage_url


def _public(result: AnalyticResult) -> AnalyticResult:
    """Drop observation ids (they can identify a seller); keep counts, periods, files and the method."""
    refs = [r.model_copy(update={"observation_ids": []}) for r in result.source_refs]
    return result.model_copy(update={"source_refs": refs})


def _rows_with_data(result: AnalyticResult) -> list[list[Any]]:
    table = next((t for t in result.tables if t.name == SERIES_TABLE), None)
    if table is None:
        return []
    names = [c.name for c in table.columns]
    if "observations" in names:
        i = names.index("observations")
        return [r for r in table.rows if r[i]]
    return [r for r in table.rows if r[1] is not None]


def _uz_date(d: date) -> str:
    return f"{d.year}-yil {d.day}-{MONTHS_UZ[d.month - 1]}"


# ---------------------------------------------------------------------------------------------------- highlights
def _sugar_ranges(con: duckdb.DuckDBPyConnection) -> list[tuple[str, str, str]]:
    """(dataset_id, product_key, source_id) of observed daily min/max sugar series, most observed first."""
    classes = [c.value for c in OBSERVED]
    return [
        (r[0], r[1], r[2])
        for r in con.execute(
            f"""
            SELECT o.dataset_id, o.product_key, any_value(d.source_id), count(*) AS n
            FROM obs.price_observations o JOIN meta.datasets d USING (dataset_id)
            WHERE o.product_id = ? AND o.price_type IN ('range_min', 'range_max') AND o.freq = 'day' AND o.eligible
              AND d.provenance IN ({", ".join("?" * len(classes))}) AND o.data_class = d.provenance
            GROUP BY 1, 2 ORDER BY n DESC, 1, 2
            """,
            [SUGAR, *classes],
        ).fetchall()
    ]


def _series(
    con: duckdb.DuckDBPyConnection, snapshot_id: str, dataset_id: str, product_key: str
) -> AnalyticResult:
    """The daily min/max series of the whole period; when that is longer than one inline table, the most recent window
    that fits. Always daily, so the labels that say "kunlik" stay true; the item's period shows the window."""
    req = ObservationSeriesRequest(
        dataset_id=dataset_id, product_key=product_key, price_type=RANGE_PAIR, freq="day"
    )
    try:
        return observations.series(con, snapshot_id, req)
    except UnprocessableData as exc:
        if exc.code != "window_too_long":
            raise
    last = con.execute(
        "SELECT max(obs_date) FROM obs.price_observations WHERE dataset_id = ? AND product_key = ? "
        "AND price_type IN ('range_min', 'range_max') AND eligible",
        [dataset_id, product_key],
    ).fetchone()[0]  # type: ignore[index]
    window = req.model_copy(update={"date_from": last - timedelta(days=MAX_INLINE_ROWS - 1), "date_to": last})
    return observations.series(con, snapshot_id, window)


def _seller_sets(
    con: duckdb.DuckDBPyConnection, dataset_id: str, product_key: str
) -> dict[str, tuple[str, ...]]:
    """Per day, the sellers counted in that day of the range series (same rule as observations.series: eligible and
    publishing both bounds). Used only to match days; seller ids never leave this module."""
    rows = con.execute(
        """
        WITH pairs AS (
            SELECT entity_id, obs_date FROM obs.price_observations
            WHERE dataset_id = ? AND product_key = ? AND price_type IN ('range_min', 'range_max') AND eligible
            GROUP BY 1, 2 HAVING count(DISTINCT price_type) = 2)
        SELECT obs_date, list(entity_id ORDER BY entity_id) FROM pairs GROUP BY 1
        """,
        [dataset_id, product_key],
    ).fetchall()
    return {d.isoformat(): tuple(ids) for d, ids in rows}


def comparison_days(days: list[tuple[str, int]], sets: dict[str, tuple[str, ...]]) -> list[str]:
    """The days the headline may compare: those of the seller set observed on the most days (ties: the larger set,
    then the later last day), at least two sellers and at least two days. `days` are (period, seller count) of the
    series in order; a day whose set disagrees with its count is skipped. Empty when no such set exists."""
    by_set: dict[tuple[str, ...], list[str]] = {}
    for period, count in days:
        members = sets.get(period)
        if members and len(members) == count and count >= 2:
            by_set.setdefault(members, []).append(period)
    candidates = [(members, ps) for members, ps in by_set.items() if len(ps) >= 2]
    if not candidates:
        return []
    return max(candidates, key=lambda c: (len(c[1]), len(c[0]), c[1][-1]))[1]


def _item(
    kind: str, title: str, result: AnalyticResult, source: tuple[str, str], start: date, end: date
) -> PublicHighlight:
    provenance = result.context.provenance
    return PublicHighlight(
        kind=kind,  # type: ignore[arg-type]
        title_uz=title,
        data_class=provenance,
        data_class_label=CLASS_LABELS[provenance],
        period_start=start,
        period_end=end,
        source_label=source[0],
        source_url=source[1],
        result=_public(result),
    )


def _headline(
    series: AnalyticResult, sets: dict[str, tuple[str, ...]]
) -> tuple[AnalyticResult, date, date] | None:
    """Change of the published daily minimum (median across sellers) between the first and the last trading day of
    the same set of sellers (comparison_days), so both ends are medians over identical sellers."""
    table = next(t for t in series.tables if t.name == SERIES_TABLE)
    names = [c.name for c in table.columns]
    i_period, i_min, i_ent = names.index("period"), names.index("value_min"), names.index("entities")
    rows = [r for r in table.rows if r[i_min] is not None and r[i_ent]]
    keep = set(comparison_days([(r[i_period], int(r[i_ent])) for r in rows], sets))
    matched = [r for r in rows if r[i_period] in keep]
    if len(matched) < 2:
        return None
    full = int(matched[0][i_ent])
    first, last = matched[0], matched[-1]
    start, end = date.fromisoformat(first[i_period]), date.fromisoformat(last[i_period])
    v0, v1 = Decimal(first[i_min]), Decimal(last[i_min])
    if start >= end or v0 <= 0:
        return None
    change = float(round((v1 / v0 - 1) * 100, 2))
    unit = table.columns[i_min].unit
    product = table.title_uz.split(":", 1)[0]
    result = AnalyticResult(
        kind="public.headline",
        title_uz=f"{product}: e’lon qilingan kunlik minimal narx o‘zgarishi",
        context=series.context,
        params={**series.params, "metric": "value_min", "sellers": full},
        eligibility=Eligibility(eligible=True),
        tables=[],
        facts=[
            Fact(name="change_pct", label_uz="Minimal narx o‘zgarishi", value=change, unit="%"),
            Fact(
                name="start_value",
                label_uz="Boshlang‘ich minimal narx",
                value=first[i_min],
                unit=unit,
                exact=True,
            ),
            Fact(name="end_value", label_uz="Oxirgi minimal narx", value=last[i_min], unit=unit, exact=True),
            Fact(name="start_date", label_uz="Boshlang‘ich kun", value=start.isoformat()),
            Fact(name="end_date", label_uz="Oxirgi kun", value=end.isoformat()),
            Fact(name="sellers", label_uz="Sotuvchilar", value=full, unit="sotuvchi"),
        ],
        quality=QualityReport(
            eligible_observations=series.quality.eligible_observations,
            coverage={"matched_days": len(matched), "days_with_data": len(rows)},
            limitations=[
                "Faqat bir xil sotuvchilar to‘plami kuzatilgan savdo kunlari solishtiriladi (eng ko‘p kun kuzatilgan "
                "to‘plam, kamida 2 sotuvchi): ikkala uchda bir xil sotuvchilar.",
                "Minimal narx manbada e’lon qilingan chegara; bitim narxi yoki chakana narx emas.",
                *series.quality.limitations,
            ],
        ),
        method=MethodInfo(
            method_id="public.headline",
            version=METHOD_VERSION,
            description_uz=(
                "Kunlik minimal narxning (sotuvchilar medianasi) bir xil sotuvchilar to‘plami kuzatilgan birinchi va "
                "oxirgi savdo kunlari orasidagi o‘zgarishi: 100 × (oxirgi / birinchi − 1)."
            ),
            parameters={
                "metric": "value_min",
                "matching": "same_seller_set_most_days",
                "source_method": "observations.series",
            },
        ),
        source_refs=[
            r.model_copy(update={"period_start": start, "period_end": end}) for r in series.source_refs
        ],
        computed_at=utcnow(),
    )
    return result, start, end


def highlights(con: duckdb.DuckDBPyConnection, snapshot_id: str) -> PublicHighlights:
    items: list[PublicHighlight] = []
    headline: PublicHighlight | None = None
    for dataset_id, product_key, source_id in _sugar_ranges(con):
        source = _source(source_id)
        if source is None:
            continue
        result = _series(con, snapshot_id, dataset_id, product_key)
        rows = _rows_with_data(result)
        if result.context.provenance not in OBSERVED or not rows:
            continue
        start, end = date.fromisoformat(rows[0][0]), date.fromisoformat(rows[-1][0])
        title = result.tables[0].title_uz.split(":", 1)[0]
        items.append(
            _item(
                "sugar_daily_range", f"{title}: kunlik minimal va maksimal narx", result, source, start, end
            )
        )
        if headline is None:
            made = _headline(result, _seller_sets(con, dataset_id, product_key))
            if made is not None:
                headline = _item("headline", made[0].title_uz, made[0], source, made[1], made[2])

    try:
        fx_dataset = observations.default_factor_dataset(con, "usd_uzs")
    except UnprocessableData:
        fx_dataset = None
    if fx_dataset is not None:
        meta = con.execute(
            "SELECT source_id, provenance FROM meta.datasets WHERE dataset_id = ?", [fx_dataset]
        ).fetchone()
        source = _source(meta[0]) if meta else None
        if meta and source and meta[1] in {c.value for c in OBSERVED}:
            fx = observations.factors(
                con, snapshot_id, FactorSeriesRequest(factor_id="usd_uzs", dataset_id=fx_dataset)
            )
            rows = _rows_with_data(fx)
            if fx.context.provenance in OBSERVED and rows:
                start, end = date.fromisoformat(rows[0][0]), date.fromisoformat(rows[-1][0])
                items.append(
                    _item("usd_uzs", "AQSh dollarining rasmiy kursi (USD/UZS)", fx, source, start, end)
                )

    return PublicHighlights(
        snapshot_id=snapshot_id,
        generated_at=utcnow(),
        items=([headline] if headline else []) + items,
    )


# ------------------------------------------------------------------------------------------- registry coverage
def _observed_products(con: duckdb.DuckDBPyConnection) -> dict[str, list[tuple[str, str, date]]]:
    """product_id -> [(dataset_id, dataset label, latest observation)] over observed classes only."""
    classes = [c.value for c in OBSERVED]
    out: dict[str, list[tuple[str, str, date]]] = {}
    for product_id, dataset_id, label, latest in con.execute(
        f"""
        SELECT o.product_id, o.dataset_id, any_value(d.label), max(o.obs_date)
        FROM obs.price_observations o JOIN meta.datasets d USING (dataset_id)
        WHERE o.eligible AND d.provenance IN ({", ".join("?" * len(classes))}) AND o.data_class = d.provenance
        GROUP BY 1, 2 ORDER BY 1, 2
        """,
        classes,
    ).fetchall():
        out.setdefault(str(product_id), []).append((dataset_id, label, latest))
    return out


def registry_coverage(
    conn: Connection, con: duckdb.DuckDBPyConnection, snapshot_id: str
) -> PublicRegistryCoverage:
    registry = conn.execute(
        select(reg.registries.c.name_uz, reg.documents.c.slug, reg.documents.c.number, reg.documents.c.adopted_on,
               reg.documents.c.issuer, reg.documents.c.url)
        .join(reg.documents, reg.documents.c.id == reg.registries.c.document_id)
        .where(reg.registries.c.id == ESSENTIAL_GOODS)
    ).first()  # fmt: skip
    if registry is None:
        return PublicRegistryCoverage(
            registry_id=ESSENTIAL_GOODS,
            title_uz="",
            legal_basis="",
            source_url="",
            snapshot_id=snapshot_id,
            items=[],
        )
    observed = _observed_products(con)
    entries = regulatory.list_entries(conn, ESSENTIAL_GOODS)
    items = []
    for e in entries:
        covering = [c for p in e.product_ids for c in observed.get(p, [])]
        labels = sorted({c[1] for c in covering})
        items.append(
            PublicRegistryItem(
                entry_id=e.id,
                position=int(e.position),
                name_uz=e.name_uz or e.official_name,
                coverage="observed" if covering else "not_observed",
                datasets=labels,
                latest_observation=max((c[2] for c in covering), default=None),
            )
        )
    editions = sorted({e.edition_date for e in entries if e.edition_date})
    issuer = registry.issuer.removeprefix("Oʻzbekiston Respublikasi ").removeprefix(
        "O‘zbekiston Respublikasi "
    )
    basis = f"{issuer}ning {_uz_date(registry.adopted_on)}dagi {registry.number}-son qarori bilan tasdiqlangan Nizomga 1-ilova"
    if editions:
        basis += f" (lex.uz tahriri: {editions[-1].strftime('%d.%m.%Y')})"
    return PublicRegistryCoverage(
        registry_id=ESSENTIAL_GOODS,
        title_uz=registry.name_uz,
        legal_basis=basis,
        source_url=registry.url,
        snapshot_id=snapshot_id,
        items=items,
    )


# ---------------------------------------------------------------------------------------------- simulation teaser
def latest_calibrated_run(conn: Connection) -> dict[str, Any] | None:
    """The newest finished scenario run whose parameter set came from a finished calibration, with a finished pair."""
    r, b, p, c = sim.runs, sim.runs.alias("baseline"), sim.parameter_sets, sim.calibration_runs
    row = (
        conn.execute(
            select(r, c.c.targets.label("calibration_targets"), sim.scenarios.c.name.label("scenario_name"))
            .join(p, p.c.id == r.c.parameter_set_id)
            .join(c, c.c.id == p.c.calibration_run_id)
            .join(sim.scenarios, sim.scenarios.c.id == r.c.scenario_id)
            .join(b, b.c.id == r.c.paired_run_id)
            .where(
                r.c.role == "scenario",
                r.c.status == "succeeded",
                r.c.artifact_key.is_not(None),
                r.c.data_class == Provenance.simulation_output.value,
                b.c.status == "succeeded",
                c.c.status == "succeeded",
            )
            .order_by(r.c.finished_at.desc().nulls_last(), r.c.created_at.desc())
            .limit(1)
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


def _targets(stored: dict[str, Any]) -> list[str]:
    out = []
    for t in stored.get("calibration", []):
        if t.get("status") != "ok":
            continue
        window = t.get("window") or {}
        datasets = ", ".join(t.get("dataset_ids") or [])
        out.append(f"{t['name']} — {datasets} ({window.get('start')} … {window.get('end')})")
    return out


def simulation_teaser(conn: Connection, run: dict[str, Any]) -> PublicSimulationTeaser | None:
    """The teaser of a calibrated run, or None. The section is optional on a public page: when the run's stored
    results are missing from this server's object store, it is left out (and logged) rather than answering 500."""
    try:
        return _teaser(conn, run)
    except FileNotFoundError as exc:
        log.warning(
            "public teaser skipped: results of run %s missing from the object store (%s)", run["id"], exc
        )
        return None


def _teaser(conn: Connection, run: dict[str, Any]) -> PublicSimulationTeaser | None:
    from xray.modules.simulation import runs as sim_runs
    from xray.modules.simulation.impact import ImpactQuery, consumer_impact
    from xray.modules.simulation.results import ResultsQuery, run_results

    targets = _targets(run["calibration_targets"] or {})
    if not targets:
        return None  # not calibrated against any observed target
    scenario, baseline = sim_runs.pair_rows(conn, run["id"])
    if baseline is None:
        return None
    scen = run_results(scenario, ResultsQuery(freq="week"))
    base = run_results(baseline, ResultsQuery(freq="week"))
    paths = next(t for t in scen.tables if t.name == "price_paths")
    names = [c.name for c in paths.columns]
    if not paths.rows:
        return None
    product = sorted({r[names.index("product_key")] for r in paths.rows})[0]

    def by_period(result: AnalyticResult) -> dict[str, list[Any]]:
        t = next(t for t in result.tables if t.name == "price_paths")
        n = [c.name for c in t.columns]
        return {str(r[n.index("period")])[:10]: r for r in t.rows if r[n.index("product_key")] == product}

    s_rows, b_rows = by_period(scen), by_period(base)
    ix = {k: names.index(k) for k in ("price_wavg", "price_wavg_lo", "price_wavg_hi")}
    unit = paths.columns[ix["price_wavg"]].unit
    rows = [
        [period, s[ix["price_wavg"]], s[ix["price_wavg_lo"]], s[ix["price_wavg_hi"]],
         b_rows[period][ix["price_wavg"]] if period in b_rows else None]
        for period, s in sorted(s_rows.items())
    ]  # fmt: skip
    series = ResultTable(
        name=SERIES_TABLE,
        title_uz=f"Simulyatsiya: {product} narx yo‘li (ssenariy va bazaviy)",
        columns=[
            ResultColumn(name="period", type=ColumnType.date, role=ColumnRole.dimension, label_uz="Hafta"),
            ResultColumn(name="value", type=ColumnType.number, role=ColumnRole.measure, label_uz="Ssenariy", unit=unit),
            ResultColumn(name="value_lo", type=ColumnType.number, role=ColumnRole.measure,
                         label_uz="Ssenariy — 2,5%", unit=unit),
            ResultColumn(name="value_hi", type=ColumnType.number, role=ColumnRole.measure,
                         label_uz="Ssenariy — 97,5%", unit=unit),
            ResultColumn(name="baseline", type=ColumnType.number, role=ColumnRole.measure, label_uz="Bazaviy",
                         unit=unit),
        ],
        rows=rows,
        row_count=len(rows),
    )  # fmt: skip
    impact = consumer_impact(scenario, baseline, ImpactQuery(group_by="total"))
    facts = (
        [f for f in impact.facts if isinstance(f.value, int | float)] if impact.eligibility.eligible else []
    )
    result = AnalyticResult(
        kind="public.simulation_teaser",
        title_uz=f"Simulyatsiya: {run['scenario_name']}",
        context=DataContext(
            dataset_id=f"sim:{scenario['id']}",
            dataset_label=scen.context.dataset_label,
            provenance=Provenance.simulation_output,
            as_of=scenario.get("finished_at"),
            notes=list(scen.context.notes),
        ),
        params={"product_key": product, "freq": "week"},
        eligibility=Eligibility(eligible=bool(rows)),
        tables=[series],
        facts=facts,
        quality=QualityReport(limitations=[*scen.quality.limitations, *impact.quality.limitations]),
        method=scen.method,
        source_refs=[*scen.source_refs, *base.source_refs],
        computed_at=utcnow(),
    )
    return PublicSimulationTeaser(
        data_class="simulation_output",
        label_uz=SIMULATION_LABEL,
        run_id=str(scenario["id"]),
        scenario_label=str(run["scenario_name"]),
        calibration_targets=targets,
        result=result,
    )
