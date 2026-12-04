"""GET /observations/market-watch: the market read model of directive 11 §8-9 (README decision 66).

Contract and definitions: contracts/observations.py, "market watch". Every value comes from the current snapshot's
obs.* layer through the same aggregation as GET /observations/series (each entity's median in a period, then the
median across entities; a range pair's envelope), so a row and its chart agree. Changes use the matched panel of
entities present in both periods. Nothing is interpolated, extrapolated or averaged across datasets, units, price
types or data classes.

Providers (decision 66) are registered in PROVIDERS by their owners. A provider is called after the observed rows are
built, as `fn(con, request, rows) -> ProviderResult`; it may fill only its own fields, or add rows of its own group.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import logging
import statistics
import threading
from collections import OrderedDict, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal

import duckdb

from xray.contracts.observations import (
    MARKET_WATCH_METHOD,
    RANGE_PAIR,
    MarketWatchBenchmark,
    MarketWatchChange,
    MarketWatchCount,
    MarketWatchCoverage,
    MarketWatchDispersion,
    MarketWatchGap,
    MarketWatchGroup,
    MarketWatchGroupId,
    MarketWatchInterval,
    MarketWatchOut,
    MarketWatchPoint,
    MarketWatchProvider,
    MarketWatchQuality,
    MarketWatchRequest,
    MarketWatchRow,
    MarketWatchScale,
    MarketWatchSource,
    MarketWatchValue,
)
from xray.contracts.results import MAX_OBSERVATION_IDS, MethodInfo
from xray.core.schemas import OBSERVED_FAMILY, DataContext, Provenance
from xray.core.timeutil import utcnow
from xray.modules.observations.service import (
    CALENDAR_TEXT,
    ENTITY_GEOGRAPHY,
    EXCHANGE_QUOTE_TEXT,
    GEOGRAPHY,
    PRICE_TYPE_LABELS,
    STALE_AFTER_DAYS,
    Geography,
    _members,
    _price_types,
    _primary,
    _product_label,
)
from xray.modules.observations.units import published_units
from xray.modules.sources import catalog, products, regions
from xray.modules.sources.adapters.common import UNKNOWN_UNIT

log = logging.getLogger("xray.observations.market_watch")
METHOD_VERSION = "1.0"
Q = Decimal("0.0001")
TOLERANCE_DAYS = {"1W": 7, "1M": 14}
Basis = Literal["trading_day", "calendar_day", "week", "month"]
INTERVALS: dict[str, tuple[MarketWatchInterval, ...]] = {
    "day": ("previous", "1W", "1M"),
    "week": ("previous", "1M"),
    "month": ("previous",),
}
GROUP_LABELS: dict[str, str] = {
    "observed": "Kuzatilgan narxlar",
    "synthetic": "Sintetik baholash — tashkilotchi namunasi (bozor narxi emas)",
    "demo": "Namuna ma’lumot (haqiqiy kuzatuv emas)",
}
LOT_NOTE = "Bir lot narxi"
# The curated defaults (lead's review, 2026-12-03): one dataset per market, never the newest upload.
PRIMARY_DATASETS: dict[str, str] = {"exchange": "uzex_monitoring", "retail": "narxstat_weekly"}
SYNTHETIC_PRIMARY = "uzex_registry_sample"
UPLOAD_SOURCE = "price_observation_csv"  # a file someone uploaded, with its self-declared class


# --------------------------------------------------------------------------------------------------- providers
@dataclass
class ProviderResult:
    """What a provider returns: cells for its own fields of existing rows, and rows of its own (with their group)."""

    cells: dict[str, dict[str, MarketWatchCount | MarketWatchBenchmark]] = field(default_factory=dict)
    rows: list[MarketWatchRow] = field(default_factory=list)
    note: str | None = None


@dataclass(frozen=True)
class Provider:
    id: str  # "surveillance.episodes"
    owner: str  # the session owning `entry`
    entry: str  # "module:function", imported lazily: fn(con, request, rows) -> ProviderResult
    fields: tuple[Literal["episodes", "signals", "benchmark"], ...] = ()  # the row fields it may fill
    adds_rows: bool = False  # fiscal.retail: rows of its own
    # Reads state outside the snapshot (PostgreSQL), which changes without a new snapshot: the endpoint's cache
    # (cached_market_watch) never stores its cells and runs it on every request.
    live: bool = False


# One entry per owner request (decision 66); the owner writes `entry` in its own module.
PROVIDERS: tuple[Provider, ...] = (
    # counts, not verdicts: ongoing episodes and open signals of the latest run (surveillance, 2026-12-03). The runs
    # and the signals' triage live in PostgreSQL, so the counts change without a new snapshot: live.
    Provider(
        "surveillance.counts",
        "surveillance",
        "xray.modules.surveillance.market:market_watch_counts",
        ("episodes", "signals"),
        live=True,
    ),
    Provider("intl.benchmark", "intl", "xray.modules.intl.providers:market_watch", ("benchmark",)),
)


# --------------------------------------------------------------------------------------------------- helpers
def _q(value: Decimal | None) -> Decimal | None:
    return None if value is None else value.quantize(Q).normalize()


def _median(values: list[Decimal]) -> Decimal:
    return Decimal(statistics.median(values))


def _months_back(day: date, months: int = 1) -> date:
    y, m = divmod(day.year * 12 + day.month - 1 - months, 12)
    m += 1
    for d in (day.day, 30, 29, 28):
        try:
            return date(y, m, d)
        except ValueError:
            continue
    raise AssertionError("unreachable")


def _ref(ids: list[str]) -> str:
    return hashlib.sha256("\n".join(ids).encode()).hexdigest()[:16]


@dataclass
class _Series:
    dataset_id: str
    product_key: str
    product_id: str
    price_type: str  # RANGE_PAIR or a single type
    market_type: str
    freq: str
    unit: str
    unit_label: str
    geography: Geography | None
    region: str | None = None
    district: str | None = None
    # entity -> period -> value (single) or (lo, hi) (range); ids per (entity, period)
    values: dict[str, dict[date, Any]] = field(default_factory=lambda: defaultdict(dict))
    ids: dict[tuple[str, date], list[str]] = field(default_factory=lambda: defaultdict(list))
    last_day: date | None = None
    # observation ids with an open (undecided) scale-step finding in the review queue (decision 69)
    suspect: frozenset[str] = frozenset()
    regions: set[str] = field(default_factory=set)  # the region ids the series' rows carry


def _trunc(day: date, freq: str) -> date:
    if freq == "week":
        return day - timedelta(days=day.weekday())
    if freq == "month":
        return day.replace(day=1)
    return day


# --------------------------------------------------------------------------------------------------- loading
def _datasets(con: duckdb.DuckDBPyConnection) -> dict[str, tuple[Any, ...]]:
    rows = con.execute(
        "SELECT dataset_id, source_id, label, provenance, coverage_start, coverage_end, notes, calendar_id "
        "FROM meta.datasets"
    ).fetchall()
    return {r[0]: r for r in rows}


def _demo_ids(con: duckdb.DuckDBPyConnection) -> set[str]:
    exists = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'meta' AND table_name = 'dataset_demo'"
    ).fetchone()[0]  # type: ignore[index]
    if not exists:
        return set()
    return {r[0] for r in con.execute("SELECT dataset_id FROM meta.dataset_demo").fetchall()}


def _soato_regions(con: duckdb.DuckDBPyConnection) -> dict[str, str]:
    """SOATO region code -> the snapshot's region id, from region-level rows whose source states the code."""
    rows = con.execute(
        """SELECT e.soato, any_value(o.region_id) FROM obs.price_observations o
           JOIN obs.observation_evidence e USING (dataset_id, observation_id)
           JOIN obs.entities n ON n.dataset_id = o.dataset_id AND n.entity_id = o.entity_id
           WHERE e.soato IS NOT NULL AND o.region_id IS NOT NULL AND n.entity_type = 'region_aggregate'
           GROUP BY 1 HAVING count(DISTINCT o.region_id) = 1"""
    ).fetchall()
    return {r[0]: r[1] for r in rows}


def _load(
    con: duckdb.DuckDBPyConnection,
    req: MarketWatchRequest,
    wanted: list[str],
    region_id: str | None,
    notes: list[str],
) -> dict[tuple[str, ...], _Series]:
    where, params = ["o.eligible", f"o.dataset_id IN ({', '.join('?' * len(wanted))})"], list(wanted)
    for col, value in (("o.product_id", req.product_id), ("o.product_key", req.product_key)):
        if value:
            where.append(f"{col} = ?")
            params.append(value)
    if req.market == "exchange":
        where.append("o.market_type IN ('exchange', 'wholesale')")
    elif req.market == "retail":
        where.append("o.market_type = 'retail'")
    # the primary price type of each (dataset, product_key): the series' own types, as GET /observations/datasets
    types: dict[tuple[str, str], set[str]] = {
        (r[0], r[1]): set(r[2])
        for r in con.execute(
            f"SELECT o.dataset_id, o.product_key, list(DISTINCT o.price_type) FROM obs.price_observations o "
            f"WHERE {' AND '.join(where)} GROUP BY 1, 2",
            params,
        ).fetchall()
    }
    primary = {k: _primary(_price_types(v)) for k, v in types.items()}
    shown = sorted({t for main in primary.values() for t in _members(main)})
    if not shown:
        return {}
    # Only the shown price types are read, one row per entity, day and place with its prices and ids (the organizer's
    # sample has ~470k deals in ~190k such groups): the same values as row by row, a fraction of the Python work.
    rows = con.execute(
        f"""SELECT o.dataset_id, o.product_key, o.product_id, o.price_type, o.market_type, o.freq, o.unit,
                   o.price_unit_label, o.entity_id, coalesce(n.entity_type, '') AS etype, o.region_id, e.soato,
                   o.obs_date, list(o.price ORDER BY o.observation_id), list(o.observation_id ORDER BY o.observation_id)
            FROM obs.price_observations o
            LEFT JOIN obs.entities n ON n.dataset_id = o.dataset_id AND n.entity_id = o.entity_id
            LEFT JOIN obs.observation_evidence e ON e.dataset_id = o.dataset_id AND e.observation_id = o.observation_id
            WHERE {" AND ".join(where)} AND o.price_type IN ({", ".join("?" * len(shown))})
            GROUP BY ALL
            ORDER BY o.dataset_id, o.product_key, o.price_type, o.entity_id, o.obs_date, min(o.observation_id)""",
        [*params, *shown],
    ).fetchall()
    raw: dict[tuple[str, ...], dict[tuple[str, date], dict[str, list[tuple[Decimal, str]]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(list))
    )
    series: dict[tuple[str, ...], _Series] = {}
    unplaced: set[tuple[str, str]] = set()
    pub = published_units(con, wanted)  # retail keys are shown in their source's own unit (directive 14 §4)
    for (
        ds,
        key,
        pid,
        ptype,
        market,
        freq,
        unit,
        unit_label,
        entity,
        etype,
        rid,
        soato,
        day,
        prices,
        oids,
    ) in rows:
        main = primary[(ds, key)]
        if ptype not in (("range_min", "range_max") if main == RANGE_PAIR else (main,)):
            continue
        level: Geography | None = ENTITY_GEOGRAPHY.get(etype) or GEOGRAPHY.get(ds)
        unit_id: tuple[str | None, str | None] = (None, None)
        if level is None and (req.region or req.district):
            unplaced.add((ds, key))  # the source states no geography: it cannot honour the key
            continue
        if level == "district":
            if not req.district:
                continue
            if soato != req.district:
                continue
            unit_id = (rid, soato)
        elif level in ("region", "city") and req.region:
            if region_id is None or rid != region_id:
                continue  # an unknown region shows the national rows only (said in the view's notes)
            unit_id = (rid, None)
        elif level in ("region", "city") and req.district:
            continue  # a district view shows the district's own rows and the national ones only
        sk = (ds, key, main, *(u or "" for u in unit_id))
        s = series.get(sk)
        if s is None:
            display = pub.get((ds, key))
            s = series[sk] = _Series(
                ds, key, pid, main, market, freq, display.unit if display else unit, display.label if display else unit_label,
                level, *unit_id,
            )  # fmt: skip
        if rid:
            s.regions.add(rid)
        factor = pub[(ds, key)].factor if (ds, key) in pub else None
        raw[sk][(entity, day)][ptype].extend(
            zip((p * factor for p in prices) if factor else prices, oids, strict=True)
        )
    for sk, cells in raw.items():
        s = series[sk]
        for (entity, day), by_type in cells.items():
            period = _trunc(day, s.freq)
            if s.price_type == RANGE_PAIR:
                if not (by_type.get("range_min") and by_type.get("range_max")):
                    continue  # only days that publish both bounds, as observations.series
                lo = min(p for p, _ in by_type["range_min"])
                hi = max(p for p, _ in by_type["range_max"])
                prev = s.values[entity].get(period)
                s.values[entity][period] = (min(prev[0], lo), max(prev[1], hi)) if prev else (lo, hi)
            else:
                prices = [p for p, _ in by_type[s.price_type]]
                s.values[entity].setdefault(period, [])
                s.values[entity][period].extend(prices)  # medians taken below, per entity and period
            s.ids[(entity, period)].extend(oid for pairs in by_type.values() for _, oid in pairs)
            s.last_day = max(s.last_day or day, day)  # the newest day actually shown
        if s.price_type != RANGE_PAIR:
            for by_period in s.values.values():
                for period, prices in list(by_period.items()):
                    by_period[period] = _median(prices)
    if unplaced:
        notes.append(
            f"{len(unplaced)} ta qatorning manbasi hududni ko‘rsatmaydi: tanlangan hudud uchun ular ko‘rsatilmadi."
        )
    suspect = _open_scale_steps(con, wanted)
    for s in series.values():
        s.suspect = frozenset(suspect.get(s.dataset_id, ()))
    return {k: v for k, v in series.items() if any(v.values.values())}


# Findings of a 10/100/1000-fold step between consecutive observations (audit20 at build, the surveillance guard):
# until a reviewer decides the record (decision 69), a change that large through it is not compared or ranked.
SCALE_STEP_RULES = ("audit20.power_of_ten", "price_data_guard.scale_break")
SCALE_STEP_MIN_RATIO = Decimal(5)
SCALE_STEP_REASON = (
    "Manba qiymatida 10–1000 barobar sakrash (birlik yoki kasr xatosi ehtimoli): sifat navbatida ko‘rib "
    "chiqilmaguncha solishtirilmaydi."
)


NATIONAL_PLACE = "Respublika"
ALL_REGIONS_PLACE = "Barcha hududlar"


def _place(s: _Series) -> str | None:
    if s.geography == "national":
        return NATIONAL_PLACE
    if s.geography not in ("region", "city"):
        return None
    rid = s.region or (next(iter(s.regions)) if len(s.regions) == 1 else None)
    if rid:
        region = regions.BY_ID.get(rid)
        return region.uz if region else None
    return ALL_REGIONS_PLACE if s.regions else None


def _open_scale_steps(con: duckdb.DuckDBPyConnection, datasets: list[str]) -> dict[str, set[str]]:
    has = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'meta' AND table_name = 'quality_findings'"
    ).fetchone()
    if not (has and has[0]) or not datasets:
        return {}
    out: dict[str, set[str]] = defaultdict(set)
    for dataset_id, record_id in con.execute(
        f"SELECT dataset_id, record_id FROM meta.quality_findings WHERE decision IS NULL "
        f"AND rule_id IN ({', '.join('?' * len(SCALE_STEP_RULES))}) "
        f"AND dataset_id IN ({', '.join('?' * len(datasets))})",
        [*SCALE_STEP_RULES, *datasets],
    ).fetchall():
        out[dataset_id].add(record_id)
    return out


# --------------------------------------------------------------------------------------------------- one row
def _bound_value(s: _Series, v: Any, bound: str) -> Decimal:
    if s.price_type != RANGE_PAIR:
        return v
    return v[0] if bound == "min" else v[1]


def _level(s: _Series, period: date) -> tuple[Decimal | None, Decimal | None, Decimal | None, int]:
    vals = [by_period[period] for by_period in s.values.values() if period in by_period]
    if s.price_type == RANGE_PAIR:
        return None, _median([v[0] for v in vals]), _median([v[1] for v in vals]), len(vals)
    return _median(vals), None, None, len(vals)


def _change(
    s: _Series,
    interval: MarketWatchInterval,
    to_p: date,
    from_p: date | None,
    basis: Basis,
    bound: str,
    why: str,
) -> MarketWatchChange:
    if from_p is None:
        return MarketWatchChange(interval=interval, basis=basis, to_period=to_p, from_period=None,
                                 comparable=False, reason=why)  # fmt: skip
    panel = [e for e, by_period in s.values.items() if from_p in by_period and to_p in by_period]
    if not panel:
        return MarketWatchChange(interval=interval, basis=basis, to_period=to_p, from_period=from_p,
                                 comparable=False, reason="Ikki davrda umumiy subyekt yo‘q: o‘zgarish hisoblanmaydi.")  # fmt: skip
    a = _q(_median([_bound_value(s, s.values[e][from_p], bound) for e in panel]))
    b = _q(_median([_bound_value(s, s.values[e][to_p], bound) for e in panel]))
    assert a is not None and b is not None
    if a == 0:
        return MarketWatchChange(interval=interval, basis=basis, to_period=to_p, from_period=from_p,
                                 comparable=False, entities=len(panel), reason="Boshlang‘ich qiymat nol.")  # fmt: skip
    if (
        s.suspect
        and (b == 0 or max(b / a, a / b) >= SCALE_STEP_MIN_RATIO)
        and any(i in s.suspect for e in panel for p in (from_p, to_p) for i in s.ids[(e, p)])
    ):
        return MarketWatchChange(interval=interval, basis=basis, to_period=to_p, from_period=from_p,
                                 comparable=False, from_value=a, to_value=b, entities=len(panel),
                                 reason=SCALE_STEP_REASON)  # fmt: skip
    return MarketWatchChange(
        interval=interval,
        basis=basis,
        to_period=to_p,
        from_period=from_p,
        comparable=True,
        from_value=a,
        to_value=b,
        abs_change=(b - a).normalize(),  # exactly the difference of the two values shown
        pct_change=round(float((b - a) / a * 100), 4),
        entities=len(panel),
    )


def _changes(
    s: _Series,
    periods: list[date],
    calendar: bool,
    bound: str,
    expected: Callable[[date, date], int] | None = None,
) -> list[MarketWatchChange]:
    """expected(a, b): the periods of the row's frequency from a to b inclusive (trading days on a calendar)."""
    out = _changes_core(s, periods, calendar, bound)
    if expected is not None:
        for c in out:
            if c.comparable and c.from_period is not None:
                recorded = sum(1 for p in periods if c.from_period < p < c.to_period)
                c.missing_periods = max(expected(c.from_period, c.to_period) - 2 - recorded, 0)
    return out


def _changes_core(s: _Series, periods: list[date], calendar: bool, bound: str) -> list[MarketWatchChange]:
    basis: Basis = (
        "week"
        if s.freq == "week"
        else "month"
        if s.freq == "month"
        else ("trading_day" if calendar else "calendar_day")
    )
    latest = periods[-1]
    out = []
    for interval in INTERVALS[s.freq]:
        if interval == "previous":
            from_p = periods[-2] if len(periods) > 1 else None
            out.append(_change(s, interval, latest, from_p, basis, bound, "Oldingi kuzatuv yo‘q."))
            continue
        target = latest - timedelta(days=7) if interval == "1W" else _months_back(latest)
        floor = target - timedelta(days=TOLERANCE_DAYS[interval])
        candidates = [p for p in periods if floor <= p <= target]
        why = f"{target.isoformat()} atrofida ({TOLERANCE_DAYS[interval]} kun ichida) kuzatuv yo‘q."
        out.append(_change(s, interval, latest, candidates[-1] if candidates else None, basis, bound, why))
    return out


def _window_periods(
    con: duckdb.DuckDBPyConnection, s: _Series, calendar_id: str | None, start: date, end: date
) -> int:
    if s.freq == "day":
        if calendar_id:
            return int(
                con.execute(
                    "SELECT count(*) FROM obs.trading_calendar WHERE calendar_id = ? AND is_trading_day "
                    "AND cal_date BETWEEN ? AND ?",
                    [calendar_id, start, end],
                ).fetchone()[0]  # type: ignore[index]
            )
        return (end - start).days + 1
    if s.freq == "week":
        return (end - start).days // 7 + 1
    return (end.year - start.year) * 12 + end.month - start.month + 1


def _row(
    con: duckdb.DuckDBPyConnection,
    s: _Series,
    meta: tuple[Any, ...],
    ctx: _Context,
    req: MarketWatchRequest,
) -> MarketWatchRow:
    periods = sorted({p for by_period in s.values.values() for p in by_period})
    latest = periods[-1]
    value, lo, hi, entities = _level(s, latest)
    ids = sorted(i for (e, p), group in s.ids.items() if p == latest for i in group)
    spark = periods[-req.sparkline_points :]
    points = []
    for p in spark:
        v, a, b, _ = _level(s, p)
        points.append(MarketWatchPoint(period=p, value=_q(v), value_min=_q(a), value_max=_q(b)))
    label = ctx.key_labels.get(s.product_key, (None, None, None, None, "[]"))
    key_notes = json.loads(label[4] or "[]")
    flags: list[str] = []
    unit_known = s.unit != UNKNOWN_UNIT
    if not unit_known:
        flags.append("Birlik ko‘rsatilmagan: narx manbadagicha, birlik taxmin qilinmagan.")
    flags += [n for n in key_notes if n.startswith(LOT_NOTE)]
    if entities > 1:
        what = {"region": "hududlar", "city": "shaharlar", "district": "tumanlar"}.get(
            s.geography or "", "subyektlar"
        )
        flags.append(f"Mahsulot darajasi: {what} bo‘yicha mediana ({entities} ta).")
    if s.price_type == "exchange_quote":
        flags.append(EXCHANGE_QUOTE_TEXT)
    calendar_id = meta[7]
    if s.freq == "day" and calendar_id:
        basis = ctx.calendar_basis.get(calendar_id)
        if basis in CALENDAR_TEXT:
            flags.append(CALENDAR_TEXT[basis])
    built = ctx.built_at.date() if ctx.built_at else None
    gap = (built - s.last_day).days if built and s.last_day else 0
    stale = gap > STALE_AFTER_DAYS.get(s.freq, 14)
    stale_note = (
        f"Qator {s.last_day.isoformat()} da tugaydi: snapshot sanasigacha {gap} kun yangi ma’lumot yo‘q."
        if stale and s.last_day
        else None
    )
    if stale_note:
        flags.append(stale_note)
    if meta[3] == Provenance.synthetic_evaluation.value:
        flags.append("Sintetik baholash — tashkilotchi namunasi: bozor yoki chakana narx emas.")
    excluded, open_reviews = ctx.exclusions.get((s.dataset_id, s.product_key), (0, 0))
    spec = catalog.SOURCES_BY_ID.get(meta[1])
    dispersion = None
    if s.geography in ("region", "city", "district") and s.region is None and entities >= 1:
        unit_values = [
            _bound_value(s, by_period[latest], req.range_bound)
            for by_period in s.values.values()
            if latest in by_period
        ]
        floats = [float(v) for v in unit_values]
        cv = (
            statistics.pstdev(floats) / statistics.fmean(floats)
            if len(floats) >= 3 and statistics.fmean(floats)
            else None
        )
        dispersion = MarketWatchDispersion(
            level=s.geography,
            period=latest,
            units=len(unit_values),
            cv=round(cv, 6) if cv is not None else None,
            min_value=_q(min(unit_values)),
            max_value=_q(max(unit_values)),
        )
    product = products.BY_ID.get(s.product_id)
    demo = s.dataset_id in ctx.demo
    group: MarketWatchGroupId = (
        "demo" if demo else ("synthetic" if meta[3] not in OBSERVED_FAMILY else "observed")
    )
    unit_part = f"|{s.region or ''}|{s.district or ''}" if (s.region or s.district) else ""
    return MarketWatchRow(
        row_id=f"{s.dataset_id}|{s.product_key}|{s.price_type}{unit_part}",
        group=group,
        provider_id="observations",
        product_id=s.product_id,
        product_label=_product_label(s.product_id),
        category=product.group if product else None,
        registry_entry_ids=ctx.registry.get(s.product_id, []),
        product_key=s.product_key,
        spec_label=label[0],
        source_label=label[1] if label[2] else label[3],
        label_basis=label[2] if label[2] in ("catalogue", "source", "transliteration") else None,
        dataset_id=s.dataset_id,
        dataset_label=meta[2],
        data_class=Provenance(meta[3]),
        demo=demo,
        market_type=s.market_type,  # type: ignore[arg-type]
        price_type=s.price_type,
        price_type_label=PRICE_TYPE_LABELS.get(s.price_type, s.price_type),
        bound=("min" if req.range_bound == "min" else "max") if s.price_type == RANGE_PAIR else "value",
        freq=s.freq,  # type: ignore[arg-type]
        geography=s.geography,
        region=s.region,
        place=_place(s),
        district=s.district,
        unit=s.unit if unit_known else None,
        price_unit_label=s.unit_label if unit_known else None,
        latest=MarketWatchValue(
            period=latest,
            value=_q(value),
            value_min=_q(lo),
            value_max=_q(hi),
            observations=len(ids),
            entities=entities,
            ref=_ref(ids),
            observation_ids=ids[:MAX_OBSERVATION_IDS],
        ),  # fmt: skip
        changes=_changes(
            s,
            periods,
            bool(calendar_id),
            req.range_bound,
            lambda a, b: _window_periods(con, s, calendar_id, a, b),
        ),
        sparkline=points,
        dispersion=dispersion,
        coverage=MarketWatchCoverage(
            first_period=periods[0],
            last_period=latest,
            periods_with_data=len(spark),
            periods_in_window=_window_periods(con, s, calendar_id, spark[0], latest),
            stale=stale,
            note=stale_note,
        ),
        source=MarketWatchSource(
            source_id=meta[1],
            label=spec.name if spec else meta[1],
            url=spec.homepage_url if spec else None,
            attribution=spec.attribution if spec else None,
            freshness=(
                "static" if spec and spec.expected_cadence == "static" else ("stale" if stale else "fresh")
            ),
            last_received_at=ctx.received.get(s.dataset_id),
        ),
        quality=MarketWatchQuality(excluded=excluded, open_reviews=open_reviews, flags=flags),
    )


@dataclass
class _Context:
    built_at: datetime | None
    demo: set[str]
    key_labels: dict[str, tuple[Any, ...]]
    registry: dict[str, list[str]]
    received: dict[str, datetime]
    calendar_basis: dict[str, str]
    exclusions: dict[tuple[str, str], tuple[int, int]]


def _context(con: duckdb.DuckDBPyConnection, demo: set[str]) -> _Context:
    built = con.execute("SELECT max(built_at) FROM meta.snapshot").fetchone()
    labels = {
        r[0]: r[1:]
        for r in con.execute(
            "SELECT product_key, label_uz, json_extract_string(spec, '$.source_label'), "
            "json_extract_string(spec, '$.label_basis'), json_extract_string(spec, '$.spec'), comparability_notes "
            "FROM norm.product_keys"
        ).fetchall()
    }
    registry: dict[str, list[str]] = defaultdict(list)
    for pid, entry in con.execute(
        "SELECT product_id, entry_id FROM obs.monitored_products WHERE entry_status NOT IN ('expired', 'superseded') "
        "ORDER BY registry_id, position, entry_id"
    ).fetchall():
        if entry not in registry[pid]:
            registry[pid].append(entry)
    received = dict(
        con.execute(
            "SELECT f.dataset_id, max(r.received_at) FROM meta.source_files f "
            "JOIN meta.source_file_receipts r USING (file_id) GROUP BY 1"
        ).fetchall()
    )
    calendars = dict(
        con.execute("SELECT calendar_id, any_value(basis) FROM obs.trading_calendar GROUP BY 1").fetchall()
    )
    exclusions = {
        (r[0], r[1]): (int(r[2]), int(r[3]))
        for r in con.execute(
            """SELECT o.dataset_id, o.product_key, count(*),
                      count(*) FILTER (WHERE f.record_id IS NOT NULL AND f.decision IS NULL)
               FROM obs.price_observations o
               LEFT JOIN (SELECT DISTINCT dataset_id, record_id, decision FROM meta.quality_findings) f
                 ON f.dataset_id = o.dataset_id AND f.record_id = o.observation_id
               WHERE NOT o.eligible GROUP BY 1, 2"""
        ).fetchall()
    }
    return _Context(
        built_at=built[0] if built else None,
        demo=demo,
        key_labels={k: (v[0], v[1], v[2], v[3], v[4]) for k, v in labels.items()},
        registry=dict(registry),
        received=received,
        calendar_basis=calendars,
        exclusions=exclusions,
    )


# --------------------------------------------------------------------------------------------------- the view
def market_watch(con: duckdb.DuckDBPyConnection, snapshot_id: str, req: MarketWatchRequest) -> MarketWatchOut:
    """The read model computed in full, every provider included. The build's audit, the fixture writer and the tests
    call it; the endpoint goes through cached_market_watch, which returns the same bytes."""
    return _market_watch(con, snapshot_id, req, PROVIDERS)[0]


def _market_watch(
    con: duckdb.DuckDBPyConnection, snapshot_id: str, req: MarketWatchRequest, registry: tuple[Provider, ...]
) -> tuple[MarketWatchOut, list[str]]:
    """market_watch() with the given providers, and the row ids in the order the providers received them."""
    metas = _datasets(con)
    demo = _demo_ids(con)
    notes: list[str] = []
    synthetic = (Provenance.synthetic_evaluation.value,)
    wanted = [
        d
        for d, m in metas.items()
        if (req.dataset_id is None or d == req.dataset_id)
        and (d in demo or (m[3] in OBSERVED_FAMILY if req.origin == "observed" else m[3] in synthetic))
    ]
    uploads = [d for d in wanted if metas[d][1] == UPLOAD_SOURCE and d != req.dataset_id]
    if uploads:
        wanted = [d for d in wanted if d not in uploads]
        notes.append(
            f"{len(uploads)} ta yuklangan fayl to‘plami ko‘rsatilmadi: yuklangan fayl faqat dataset_id bilan "
            "tanlanganda ko‘rsatiladi."
        )
    region_id = None
    if req.region:
        by_soato = _soato_regions(con)
        region_id = by_soato.get(req.region) or (req.region if req.region in by_soato.values() else None)
        if region_id is None:
            notes.append(
                f"Hudud {req.region} bu snapshotda topilmadi: faqat respublika qatorlari ko‘rsatildi."
            )
    ctx = _context(con, demo)
    series = _load(con, req, wanted, region_id, notes) if wanted else {}
    rows = [_row(con, s, metas[s.dataset_id], ctx, req) for _, s in sorted(series.items())]
    if req.registry:
        in_registry = {
            r[0]
            for r in con.execute(
                "SELECT DISTINCT product_id FROM obs.monitored_products WHERE registry_id = ? "
                "AND entry_status NOT IN ('expired', 'superseded')",
                [req.registry],
            ).fetchall()
        }
        rows = [r for r in rows if r.product_id in in_registry]
    for r in rows:
        r.primary = (
            r.dataset_id
            == (
                SYNTHETIC_PRIMARY
                if r.group == "synthetic"
                else PRIMARY_DATASETS.get("retail" if r.market_type == "retail" else "exchange")
            )
            and not r.demo
        )
    observed_products = {r.product_id for r in rows if r.group != "demo"}
    rows = [
        r for r in rows if r.group != "demo" or (req.include_demo and r.product_id not in observed_products)
    ]
    order = [r.row_id for r in rows]
    providers = _run_providers(con, req, rows, registry)
    groups = []
    for gid in ("observed", "synthetic", "demo"):
        members = [r for r in rows if r.group == gid]
        if not members:
            continue
        pcts = [c.pct_change for r in members for c in r.changes if c.interval == "previous" and c.comparable]
        groups.append(
            MarketWatchGroup(
                group=gid,
                label=GROUP_LABELS[gid],
                data_classes=sorted({r.data_class for r in members}, key=lambda c: list(Provenance).index(c)),
                demo=gid == "demo",
                rows=members,
                scale=MarketWatchScale(
                    min=min(p for p in pcts if p is not None) if pcts else None,
                    max=max(p for p in pcts if p is not None) if pcts else None,
                ),
            )
        )
    gaps = _gaps(con, req, rows)
    curated = req.dataset_id or (
        SYNTHETIC_PRIMARY if req.origin == "synthetic" else PRIMARY_DATASETS[req.market or "exchange"]
    )
    default = curated if any(r.dataset_id == curated for r in rows) else None
    used = sorted({r.dataset_id for r in rows})
    contexts = [
        DataContext(
            dataset_id=d,
            dataset_label=metas[d][2],
            provenance=Provenance(metas[d][3]),
            snapshot_id=snapshot_id,
            coverage_start=metas[d][4],
            coverage_end=metas[d][5],
            as_of=ctx.built_at,
            notes=list(json.loads(metas[d][6])),
            demo=d in demo,
        )
        for d in used
    ]
    return MarketWatchOut(
        snapshot_id=snapshot_id,
        built_at=ctx.built_at,
        request=req,
        groups=groups,
        unavailable=gaps,
        contexts=contexts,
        providers=providers,
        notes=notes,
        default_dataset_id=default,
        method=MethodInfo(
            method_id=MARKET_WATCH_METHOD,
            version=METHOD_VERSION,
            description_uz=(
                "Bozor ko‘rinishi: har bir qator bitta to‘plam, mahsulot kaliti va narx turi (observations.series "
                "bilan bir xil yig‘ish). O‘zgarishlar faqat solishtiriladigan kuzatuvlar orasida, ikki davrda ham "
                "qiymati bor subyektlar bo‘yicha; interval ko‘rsatilgan."
            ),
            parameters={
                "aggregation": "median_of_entity_medians",
                "range": "envelope_then_median",
                "change_panel": "entities_in_both_periods",
                "tolerance_days": dict(TOLERANCE_DAYS),
                "range_bound": req.range_bound,
            },
        ),
        computed_at=utcnow(),
    ), order


# ------------------------------------------------------------------------------------------- the endpoint's cache

CACHE_ENTRIES = 64
_Key = tuple[str, str, str, tuple[Provider, ...]]
_Entry = tuple[bytes, tuple[str, ...]]  # the response's JSON without live cells, and the providers' row order


class _SingleFlightLRU:
    """A per-process LRU with single-flight: concurrent callers of one key wait for one computation instead of each
    running it. A failed computation stores nothing and raises in its caller; the callers waiting on it then compute
    in turn."""

    def __init__(self, maxsize: int) -> None:
        self.maxsize = maxsize
        self._lock = threading.Lock()
        self._done: OrderedDict[_Key, _Entry] = OrderedDict()
        self._flights: dict[_Key, threading.Lock] = {}

    def _hit(self, key: _Key) -> _Entry | None:  # under self._lock
        entry = self._done.get(key)
        if entry is not None:
            self._done.move_to_end(key)
        return entry

    def get_or_compute(self, key: _Key, compute: Callable[[], _Entry]) -> _Entry:
        with self._lock:
            entry = self._hit(key)
            if entry is not None:
                return entry
            flight = self._flights.setdefault(key, threading.Lock())
        with flight:
            with self._lock:
                entry = self._hit(key)
            if entry is not None:
                return entry
            try:
                entry = compute()
                with self._lock:
                    self._done[key] = entry
                    while len(self._done) > self.maxsize:
                        self._done.popitem(last=False)
            finally:
                with self._lock:
                    if self._flights.get(key) is flight:
                        del self._flights[key]
            return entry

    def clear(self) -> None:
        with self._lock:
            self._done.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._done)


_CACHE = _SingleFlightLRU(CACHE_ENTRIES)


def _cacheable(registry: tuple[Provider, ...]) -> bool:
    """Live cells can be laid over a stored response only when no provider adds rows (they change the groups; none
    does today) and no live provider shares a field with a stored one (the registry's order decides who wins)."""
    stored = {f for p in registry if not p.live for f in p.fields}
    shared = any(f in stored for p in registry if p.live for f in p.fields)
    return not shared and not any(p.adds_rows for p in registry)


def cached_market_watch(
    con: duckdb.DuckDBPyConnection, snapshot_id: str, req: MarketWatchRequest, *, path: str
) -> MarketWatchOut:
    """GET /observations/market-watch: market_watch() with its snapshot part computed once per process and key.

    A snapshot file never changes, so the response without the live providers' cells is stored per (snapshot id,
    snapshot file, canonical request, provider registry), at most CACHE_ENTRIES of them. The entry is JSON, so no
    caller can change it; each request parses its own copy. The live providers (`Provider.live`: state in PostgreSQL)
    run on every request over that copy, with the rows in market_watch()'s order, and their status keeps its place:
    the bytes equal market_watch()'s at the same moment, computed_at aside (the stored computation's time)."""
    registry = PROVIDERS
    if not _cacheable(registry):
        return market_watch(con, snapshot_id, req)
    live = tuple(p for p in registry if p.live)
    key = (snapshot_id, path, json.dumps(req.model_dump(mode="json"), sort_keys=True), registry)

    def compute() -> _Entry:
        out, order = _market_watch(con, snapshot_id, req, tuple(p for p in registry if not p.live))
        return out.model_dump_json().encode(), tuple(order)

    body, order = _CACHE.get_or_compute(key, compute)
    out = MarketWatchOut.model_validate_json(body)
    if live:
        by_id = {r.row_id: r for g in out.groups for r in g.rows}
        fresh = iter(_run_providers(con, req, [by_id[i] for i in order], live))
        stored = iter(out.providers)
        out.providers = [next(fresh) if p.live else next(stored) for p in registry]
    return out


def _gaps(
    con: duckdb.DuckDBPyConnection, req: MarketWatchRequest, rows: list[MarketWatchRow]
) -> list[MarketWatchGap]:
    """Registry products in scope without a row: honestly unavailable."""
    if req.product_key or req.dataset_id:
        return []
    params: list[Any] = []
    where = ["entry_status NOT IN ('expired', 'superseded')"]
    if req.registry:
        where.append("registry_id = ?")
        params.append(req.registry)
    if req.product_id:
        where.append("product_id = ?")
        params.append(req.product_id)
    scope: dict[str, list[str]] = defaultdict(list)
    for pid, entry in con.execute(
        f"SELECT product_id, entry_id FROM obs.monitored_products WHERE {' AND '.join(where)} "
        "ORDER BY product_id, registry_id, position, entry_id",
        params,
    ).fetchall():
        if entry not in scope[pid]:
            scope[pid].append(entry)
    have = {r.product_id for r in rows}
    reason = "Joriy snapshotda bu mahsulot uchun tanlangan doirada kuzatilgan narx yo‘q."
    return [
        MarketWatchGap(product_id=p, product_label=_product_label(p), registry_entry_ids=e, reason=reason)
        for p, e in sorted(scope.items())
        if p not in have
    ]


def _same_class(row: MarketWatchRow, cell: MarketWatchCount | MarketWatchBenchmark) -> bool:
    """A benchmark joins only a row of its own class family: observed (or estimated from observed) with observed,
    synthetic with synthetic and demo. A cell of another class is dropped, never shown on the row."""
    if not isinstance(cell, MarketWatchBenchmark):
        return True
    if row.group == "observed":
        return cell.data_class.value in OBSERVED_FAMILY or cell.data_class == Provenance.estimated_parameters
    return cell.data_class == Provenance.synthetic_evaluation


def _run_providers(
    con: duckdb.DuckDBPyConnection,
    req: MarketWatchRequest,
    rows: list[MarketWatchRow],
    registry: tuple[Provider, ...],
) -> list[MarketWatchProvider]:
    out = []
    by_id = {r.row_id: r for r in rows}
    for p in registry:
        try:
            module, func = p.entry.split(":")
            fn: Callable[..., ProviderResult] = getattr(importlib.import_module(module), func)
        except (ImportError, AttributeError, ValueError) as exc:
            out.append(
                MarketWatchProvider(
                    provider_id=p.id, owner=p.owner, status="unavailable", note=str(exc)[:200]
                )
            )
            continue
        try:
            result = fn(con, req, rows)
            filled = 0
            for row_id, cells in result.cells.items():
                row = by_id.get(row_id)
                if row is None:
                    continue
                for name, cell in cells.items():
                    if name in p.fields and _same_class(row, cell):
                        setattr(row, name, cell)
                        filled += 1
            added = [r for r in result.rows if p.adds_rows and r.row_id not in by_id]
            for r in added:
                r.provider_id = p.id
            rows.extend(added)
            out.append(
                MarketWatchProvider(
                    provider_id=p.id,
                    owner=p.owner,
                    status="ok",
                    rows_added=len(added),
                    cells_filled=filled,
                    note=result.note,
                )  # fmt: skip
            )
        except Exception as exc:  # a provider's failure never takes the view down; it is reported
            log.exception("market-watch provider %s failed", p.id)
            out.append(
                MarketWatchProvider(provider_id=p.id, owner=p.owner, status="failed", note=str(exc)[:200])
            )
    return out
