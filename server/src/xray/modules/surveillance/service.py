"""Surveillance services over one snapshot: the full computation (runs and uploads), the matrix, datasets and the
enterprise series. Every number comes from obs.* rows of the snapshot or of an uploaded file."""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from typing import Any

from xray.contracts.surveillance import (
    CellStatus,
    DatasetEntityOut,
    DatasetProductOut,
    EnterpriseSeries,
    Episode,
    EpisodeMode,
    EpisodeSummary,
    MatrixCell,
    MatrixRequest,
    MatrixResponse,
    MatrixRow,
    PriceTypeOut,
    SurveillanceDataset,
    SurveillanceSignal,
)
from xray.core.errors import UnprocessableData
from xray.core.ids import stable_key
from xray.core.schemas import DataContext
from xray.core.timeutil import tashkent_today, utcnow
from xray.modules.surveillance import data
from xray.modules.surveillance.data import DatasetMeta, SeriesFilter
from xray.modules.surveillance.detectors import (
    Benchmark,
    SignalDraft,
    cap_tier,
    deviation_signals,
    episode_benchmarks,
    guard_signals,
    insufficient_series_signals,
    missing_rate_signal,
    persistent_signals,
    premium_signals,
    price_type_label,
    rank_signals,
    series_insufficiency,
    structural_signals,
    sudden_signals,
    supply_signals,
    swing_signals,
)
from xray.modules.surveillance.engine import (
    WEEKDAY_RULE,
    Change,
    EpisodeParams,
    EpisodeSpan,
    RateTable,
    Series,
    SwingPoint,
    TradingCalendar,
    compute_changes,
    find_episodes,
    resets_episodes,
    sharp_swings,
)
from xray.modules.surveillance.freshness import NEVER_STALE, Freshness, dataset_freshness
from xray.modules.surveillance.rules import RuleSet, legend, persistent_condition

METHOD_VERSION = "1"
DEFAULT_WINDOW_DAYS = 92
EXPORT_MAX_ROWS = 2000

LIMIT_LEAD = (
    "Belgilar va signallar — tahlil uchun yo‘nalish, qoidabuzarlik isboti emas; ustuvorlik ehtimol emas."
)
LIMIT_MISSING = (
    "Kuzatilmagan savdo kuni «kuzatilmagan» deb ko‘rsatiladi, «o‘zgarmagan» emas; dam olish va bayram kunlari "
    "barqaror narx kuni hisoblanmaydi; qiymatlar oldinga to‘ldirilmaydi."
)
LIMIT_RANGE = (
    "Minimal va maksimal narx alohida qatorlar; ularning o‘rtachasi bitim narxi sifatida hisoblanmaydi. Manba ular "
    "bitim yoki taklif chegarasi ekanini aytmaydi."
)
LIMIT_NO_RATE = (
    "Markaziy bank asosiy stavkasi saqlanmagan: 716-son qaror bilan tasdiqlangan Nizomning 3-bandi mezoni "
    "hisoblanmadi (stavka taxmin qilinmaydi)."
)
LIMIT_SUPPLY_NO_QTY = "Taklif hajmi qisqarishi mezoni baholanmadi: bu to‘plamda taklif qilingan hajm (offered_qty) e’lon qilinmagan."
LIMIT_SYNTHETIC = (
    "Sintetik ma’lumot: narxlar bozor yoki chakana narx emas; sotuvchilar kod bilan ko‘rsatiladi."
)
LIMIT_MULTI = (
    "Bir kunda bir nechta kuzatuv bo‘lsa, kun qiymati: range_min uchun eng kichigi, range_max uchun eng kattasi, "
    "boshqa turlar uchun mediana (hajm bo‘yicha o‘rtacha emas). Barcha kuzatuv identifikatorlari saqlanadi."
)


def calendar_limitation(calendar: TradingCalendar) -> str:
    """The calendar basis in words (contract 2.3.0): official_schedule, weekday_rule or observed_activity."""
    source = f"{calendar.calendar_id}" if calendar.calendar_id else "biriktirilmagan, zaxira qoida"
    if calendar.basis == WEEKDAY_RULE:
        return (
            f"Savdo kalendari ({source}, asos: weekday_rule): rasmiy jadval saqlanmagan, dushanba–juma va kuzatuv "
            "bo‘lgan har bir kun savdo kuni. Qatorsiz ish kuni «kuzatilmagan» hisoblanadi; bayramlar belgilanmagan, "
            "shuning uchun bayram ham kuzatilmagan deb sanaladi (ehtiyotkor o‘qish)."
        )
    if calendar.basis == "observed_activity":
        return (
            f"Savdo kalendari ({source}, asos: observed_activity): manbada biror yozuv bo‘lgan kun savdo kuni; faqat "
            "bozorning barcha bitimlari yozilgan to‘liq manba uchun qo‘llanadi."
        )
    return f"Savdo kalendari: {source} (asos: {calendar.basis})."


@dataclass(frozen=True)
class SwingScope:
    """Where the 716 sharp-swing rule is evaluated: observed-family data of Registry B products (essential_goods,
    verified from the legal source) on dates their entry is in force. Elsewhere it is not evaluated at all: the real
    CBU base rate is never applied to synthetic or simulated prices, and the Nizom is never cited for other goods."""

    observed: bool
    periods: dict[str, list[tuple[date | None, date | None]]]

    def for_product(self, product_key: str) -> Callable[[date], bool] | None:
        spans = self.periods.get(product_key) if self.observed else None
        if not spans:
            return None
        return lambda d: any((a is None or a <= d) and (b is None or d <= b) for a, b in spans)

    def limitation(self, series: list[Series]) -> str | None:
        skipped = sum(1 for s in series if self.for_product(s.key.product_key) is None)
        if not skipped:
            return None
        reason = (
            "ma’lumot sinfi kuzatilgan emas (sintetik yoki modellashtirilgan narxga haqiqiy stavka qo‘llanmaydi)"
            if not self.observed
            else "tovar B reyestrida (716-son qaror, 1-ilova, manbadan tasdiqlangan) emas yoki tegishliligi aniqlanmagan"
        )
        return (
            "Keskin narx tebranishi mezoni (716) faqat B reyestri tovarlari va kuzatilgan ma’lumotlar uchun "
            f"baholanadi; {skipped} ta qatorda baholanmadi: {reason}."
        )


def swing_scope(con: Any, meta: DatasetMeta) -> SwingScope:
    observed = meta.provenance in data.OBSERVED_FAMILY
    return SwingScope(observed, data.load_essential_periods(con, meta.dataset_id) if observed else {})


def series_limitations(
    meta: DatasetMeta, calendar: TradingCalendar, series: list[Series], rates: RateTable, scope: SwingScope
) -> list[str]:
    out = [LIMIT_LEAD, LIMIT_MISSING, calendar_limitation(calendar)]
    if any(s.key.price_type in ("range_min", "range_max") for s in series):
        out.append(LIMIT_RANGE)
    if data.multi_observation_days(series):
        out.append(LIMIT_MULTI)
    if (note := scope.limitation(series)) is not None:
        out.append(note)
    if rates.empty and any(scope.for_product(s.key.product_key) for s in series):
        out.append(LIMIT_NO_RATE)
    if meta.provenance in data.NON_OBSERVED:
        out.append(LIMIT_SYNTHETIC)
    return out


def data_context(meta: DatasetMeta, snapshot_id: str | None) -> DataContext:
    notes: list[str] = []
    if meta.provenance in data.NON_OBSERVED:
        notes.append(LIMIT_SYNTHETIC)
    if meta.source_url:
        notes.append(f"Manba: {meta.source_url}")
    return DataContext(
        dataset_id=meta.dataset_id,
        dataset_label=meta.display_label,
        provenance=meta.provenance,
        snapshot_id=snapshot_id,
        coverage_start=meta.coverage_start,
        coverage_end=meta.coverage_end,
        as_of=utcnow(),
        notes=notes,
        demo=meta.demo,
    )


def episode_params(
    rules: RuleSet, mode: EpisodeMode | None = None, min_move_pct: float | None = None
) -> EpisodeParams:
    return EpisodeParams(
        mode=mode or rules.mode(),
        min_move_pct=rules.f("price_episode", "min_move_pct") if min_move_pct is None else min_move_pct,
        max_gap_trading_days=rules.i("price_episode", "max_gap_trading_days"),
        max_flat_run=rules.i("price_episode", "max_flat_run"),
    )


@dataclass
class SeriesResult:
    series: Series
    changes: list[Change]
    episodes: list[EpisodeSpan]
    swings: list[SwingPoint]


def analyse(
    series: Series,
    calendar: TradingCalendar,
    params: EpisodeParams,
    rules: RuleSet,
    rates: RateTable,
    as_of: date | None,
    swing_on: Callable[[date], bool] | None = None,
) -> SeriesResult:
    """Changes and episodes of a series; the 716 swing only where swing_on (from SwingScope) says it applies."""
    changes = compute_changes(
        series.points, calendar, params.min_move_pct, rules.f("price_data_guard", "max_ratio")
    )
    episodes = find_episodes(series.points, changes, calendar, params, as_of)
    breaks = tuple(c.index for c in changes if c.kind == "scale_break")
    swings = []
    if swing_on is not None:
        swings = [
            sp
            for sp in sharp_swings(
                series.points,
                rates,
                rules.i("sharp_price_swing", "window_days"),
                rules.i("sharp_price_swing", "max_reference_lag_days"),
                breaks,
            )
            if swing_on(sp.obs_date)
        ]
    return SeriesResult(series, changes, episodes, swings)


def applied_min_move(req: MatrixRequest, rules: RuleSet) -> float:
    """The floor a matrix request applies: its own value, or the active price_episode rule's (None in the request)."""
    return rules.f("price_episode", "min_move_pct") if req.min_move_pct is None else req.min_move_pct


def episode_key(series_key: str, start: date, params: EpisodeParams, rules: RuleSet) -> str:
    return stable_key(
        "episode", series_key, start.isoformat(), rules.tag("price_episode"), params.mode, params.min_move_pct
    )


def episode_model(
    r: SeriesResult,
    span: EpisodeSpan,
    params: EpisodeParams,
    rules: RuleSet,
    id_: str | None = None,
    *,
    freshness: Freshness = NEVER_STALE,
) -> Episode:
    """An episode of a whole-history series; its last observation is the series' newest point."""
    s = r.series
    key = episode_key(s.key.key, span.start_date, params, rules)
    last_seen = s.points[-1].obs_date if s.points else None
    return Episode(
        id=id_ or key,
        episode_key=key,
        dataset_id=s.key.dataset_id,
        data_class=s.data_class,
        series_key=s.key.key,
        entity_id=s.key.entity_id,
        entity_label=s.entity_label,
        product_key=s.key.product_key,
        price_type=s.key.price_type,
        mode=params.mode,
        before_date=span.before_date,
        start_date=span.start_date,
        end_date=span.end_date,
        before_price=span.before_price,
        end_price=span.end_price,
        cumulative_pct=round(span.cumulative_pct, 6),
        increases=span.increases,
        observed_days=span.observed_days,
        calendar_days=span.calendar_days,
        missing_trading_days=span.missing_trading_days,
        status=span.status,
        rule_version=rules.version("price_episode"),
        observation_ids=list(span.observation_ids),
        last_observation_date=last_seen,
        stale=freshness.stale(last_seen),
    )


def episode_signal_ids(
    drafts: Iterable[SignalDraft], ids: Mapping[str, str]
) -> Callable[[Episode], list[str]]:
    """For an episode, the stored ids (ids: signal_key -> id) of the signals on its series whose period lies inside
    the episode's [start_date, end_date]. Market-wide signals have no series and belong to no episode."""
    by_series: dict[str, list[tuple[date, date, str]]] = {}
    for d in drafts:
        stored = ids.get(d.signal_key)
        if d.series_key and stored:
            by_series.setdefault(d.series_key, []).append((d.start_date, d.end_date, stored))

    def of(e: Episode) -> list[str]:
        return [
            i
            for start, end, i in by_series.get(e.series_key, ())
            if e.start_date <= start and end <= e.end_date
        ]

    return of


def signal_model(d: SignalDraft, id_: str | None = None) -> SurveillanceSignal:
    return SurveillanceSignal(
        id=id_ or d.signal_key,
        signal_key=d.signal_key,
        kind=d.kind,
        data_class=d.data_class,
        title=d.title,
        entity_id=d.entity_id,
        entity_label=d.entity_label,
        series_key=d.series_key,
        price_type=d.price_type,
        product_key=d.product_key,
        start_date=d.start_date,
        end_date=d.end_date,
        observed=d.observed,
        threshold=d.threshold,
        baseline=d.baseline,
        method=d.method,
        rule_version=f"{d.rule_id} v{d.rule_version}",
        data_quality=d.data_quality,
        alternatives=d.alternatives,
        recommendation_uz=d.recommendation_uz,
        evidence_observation_ids=d.evidence_ids,
        priority_tier=d.priority_tier,  # type: ignore[arg-type]
    )


def series_signals(
    r: SeriesResult,
    calendar: TradingCalendar,
    rules: RuleSet,
    params: EpisodeParams,
    benchmark: Benchmark | None,
) -> list[SignalDraft]:
    s = r.series
    benches = episode_benchmarks(s, r.episodes, benchmark)
    drafts = [
        *sudden_signals(s, r.changes, calendar, rules, benchmark),
        *persistent_signals(s, r.episodes, benches, calendar, rules, params.mode),
        *deviation_signals(s, r.episodes, benches, calendar, rules),
        *swing_signals(s, r.swings, calendar, rules, benchmark),
        # price_data_guard: a change-point fit across a scale break would find the data issue, not a market change
        *(
            []
            if any(c.kind == "scale_break" for c in r.changes)
            else structural_signals(s, calendar, rules, benchmark)
        ),
        *guard_signals(s, r.changes, calendar, rules),
    ]
    weak = series_insufficiency(s, calendar, rules)  # review B-1: such a series ranks its signals at most low
    return drafts if weak is None else [cap_tier(d, weak) for d in drafts]


@dataclass
class Computation:
    meta: DatasetMeta
    calendar: TradingCalendar
    params: EpisodeParams
    rules: RuleSet
    results: list[SeriesResult]
    signals: list[SignalDraft]
    limitations: list[str]
    as_of: date | None
    stats: dict[str, int] = field(default_factory=dict)
    freshness: Freshness = NEVER_STALE

    def episodes(self) -> list[Episode]:
        return [
            episode_model(r, e, self.params, self.rules, freshness=self.freshness)
            for r in self.results
            for e in r.episodes
        ]

    def counts(self) -> dict[str, int]:
        counts = {"series": len(self.results), "episodes": sum(len(r.episodes) for r in self.results)}
        counts["signals"] = len(self.signals)
        for s in self.signals:
            counts[f"signals.{s.kind}"] = counts.get(f"signals.{s.kind}", 0) + 1
        return counts


def compute_dataset(
    con: Any,
    meta: DatasetMeta,
    rules: RuleSet,
    rates: RateTable,
    *,
    market_signals: bool = True,
    progress: Callable[[str], None] | None = None,
) -> Computation:
    """Episodes and every signal of a dataset (all price types), as a run or an upload verification stores them."""
    calendar = data.load_calendar(con, meta)
    loaded = data.load_series(con, meta, SeriesFilter())
    series = [s for s in loaded if s.points]
    as_of = max((s.points[-1].obs_date for s in series), default=None)
    scope = swing_scope(con, meta)
    params = episode_params(rules)
    benchmark = Benchmark(
        series,
        calendar,
        rules.i("price_episode", "max_gap_trading_days"),
        rules.i("abnormal_market_deviation", "min_benchmark_series"),
        rules.f("price_data_guard", "max_ratio"),
    )
    results: list[SeriesResult] = []
    drafts: list[SignalDraft] = []
    missing_rate: list[tuple[Series, SwingPoint]] = []
    for n, s in enumerate(series):
        r = analyse(s, calendar, params, rules, rates, as_of, scope.for_product(s.key.product_key))
        results.append(r)
        drafts.extend(series_signals(r, calendar, rules, params, benchmark))
        missing_rate.extend((s, sp) for sp in r.swings if sp.base_rate is None)
        if progress and n % 200 == 0:
            progress(f"{n}/{len(series)}")
    drafts.extend(insufficient_series_signals(series, calendar, rules, as_of))
    for s in loaded:  # a series whose every day is a conflict has no points but still has its data issue
        if not s.points and s.conflict_days:
            drafts.extend(guard_signals(s, [], calendar, rules))
    rate_signal = missing_rate_signal(
        meta.dataset_id, meta.provenance.value, missing_rate, rates.empty, rules
    )
    if rate_signal is not None:
        drafts.append(rate_signal)
    supply_unpublished = False
    if market_signals:
        labels = {k: v[0] for k, v in data.load_entities(con, meta.dataset_id).items()}
        supply = data.load_supply(con, meta.dataset_id)
        supply_unpublished = not supply and data.supply_rows_without_quantity(con, meta.dataset_id) > 0
        drafts.extend(supply_signals(meta.dataset_id, meta.provenance.value, supply, labels, rules))
        drafts.extend(
            premium_signals(
                meta.dataset_id,
                meta.provenance.value,
                data.load_auction_deals(con, meta.dataset_id),
                labels,
                rules,
            )
        )
    limitations = series_limitations(meta, calendar, series, rates, scope)
    if supply_unpublished:
        limitations.append(LIMIT_SUPPLY_NO_QTY)
    return Computation(
        meta,
        calendar,
        params,
        rules,
        results,
        rank_signals(drafts),
        limitations,
        as_of,
        freshness=dataset_freshness(con, meta),
    )


# ------------------------------------------------------------------------------------------------------ matrix

_CACHE_LOCK = threading.Lock()
_CACHE: OrderedDict[tuple[Any, ...], _MatrixData] = OrderedDict()
_CACHE_SIZE = 16


@dataclass
class _MatrixData:
    """One filter's analysed series and their row summaries (without cells); cells are built per page."""

    meta: DatasetMeta
    price_type: str
    calendar: TradingCalendar
    dates: list[date]
    rows: list[MatrixRow]
    results: dict[str, SeriesResult]
    limitations: list[str]
    date_from: date
    date_to: date
    min_move_pct: float


def clear_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


def _resolve_price_type(con: Any, meta: DatasetMeta, requested: str | None) -> str | None:
    types = data.daily_price_types(con, meta.dataset_id)
    if requested is not None:
        if requested not in types:
            raise UnprocessableData(
                f"Bu ma’lumotlar to‘plamida «{requested}» narx turi yo‘q. Mavjud: {', '.join(types) or '—'}",
                code="unknown_price_type",
            )
        return requested
    return types[0] if types else None


def _window(
    meta: DatasetMeta,
    calendar: TradingCalendar,
    req_from: date | None,
    req_to: date | None,
    max_days: int,
) -> tuple[date, date, bool]:
    date_to = req_to or meta.coverage_end or calendar.end or tashkent_today()
    defaulted = req_from is None
    date_from = req_from or date_to - timedelta(days=DEFAULT_WINDOW_DAYS - 1)
    if date_from > date_to:
        raise UnprocessableData("date_from date_to dan keyin bo‘lishi mumkin emas.", code="invalid_window")
    if (date_to - date_from).days + 1 > max_days:
        raise UnprocessableData(
            f"Sana oralig‘i {max_days} kundan oshmasligi kerak (matrix_view qoidasi); oraliqni qisqartiring.",
            code="window_too_long",
            extra={"max_window_days": max_days},
        )
    return date_from, date_to, defaulted


def applied_window(con: Any, req: MatrixRequest, rules: RuleSet) -> tuple[date, date]:
    """The date window a matrix request applies (its own dates, or the default window ending at the coverage end)."""
    meta = data.require_dataset(con, req.dataset_id)
    date_from, date_to, _ = _window(
        meta,
        data.load_calendar(con, meta),
        req.date_from,
        req.date_to,
        rules.i("matrix_view", "max_window_days"),
    )
    return date_from, date_to


def _as_of(meta: DatasetMeta, calendar: TradingCalendar, date_to: date) -> date:
    """Episode status is judged at the end of the data, never past it (an episode is not 'ongoing' in a future with
    no observations)."""
    coverage_end = meta.coverage_end or calendar.end or date_to
    return min(date_to, coverage_end)


def _window_dates(
    calendar: TradingCalendar, results: list[SeriesResult], date_from: date, date_to: date
) -> list[date]:
    shown: set[date] = set()
    d = date_from
    while d <= date_to:
        trading = calendar.is_trading(d)
        if trading or (trading is False and d.weekday() < 5):
            shown.add(
                d
            )  # trading days, and holidays on weekdays (shown as non-trading, never as stable days)
        d += timedelta(days=1)
    for r in results:
        shown.update(p.obs_date for p in r.series.points if date_from <= p.obs_date <= date_to)
    return sorted(shown)


KIND_FLAG = {
    "up": "increase",
    "down": "decrease",
    "unchanged": "unchanged",
    "below_min": "below_min_move",
    "scale_break": "scale_break",  # a data issue: the cell shows no change (price_data_guard)
}


def series_cells(
    r: SeriesResult, calendar: TradingCalendar, dates: list[date], rules: RuleSet
) -> list[MatrixCell]:
    points = r.series.points
    by_date = {p.obs_date: i for i, p in enumerate(points)}
    episode_at: dict[int, EpisodeSpan] = {}
    for e in r.episodes:
        for i in range(e.start_index, e.end_index + 1):
            episode_at[i] = e
    swing_flag = {s.index for s in r.swings if s.flagged}
    sudden_pct = rules.f("sudden_price_increase", "min_change_pct")
    sudden_gap = rules.i("sudden_price_increase", "max_gap_trading_days")
    cells: list[MatrixCell] = []
    conflicts = {day: ids for day, _, ids in r.series.conflict_days}
    for d in dates:
        found = by_date.get(d)
        if found is None:
            status: CellStatus = "non_trading" if calendar.is_trading(d) is False else "missing"
            conflict = conflicts.get(d)
            cells.append(
                MatrixCell(
                    date=d,
                    status=status,
                    flags=["data_conflict"] if conflict else [],
                    observation_ids=list(conflict or ()),
                )
            )
            continue
        i = found
        flags: list[str] = []
        change = r.changes[i - 1] if i >= 1 else None
        if change is not None:
            flags.append(KIND_FLAG[change.kind])
        ep = episode_at.get(i)
        if ep is not None:
            if i == ep.start_index:
                flags.append("episode_start")
            flags.append("episode")
            if (
                change is not None
                and change.kind == "up"
                and persistent_condition(rules, ep.increases, ep.cumulative_pct)
            ):
                flags.append("consecutive_increase")
        if (
            change is not None
            and change.kind != "scale_break"
            and change.pct > 0
            and change.pct >= sudden_pct
            and change.missing_between <= sudden_gap
        ):
            flags.append("sudden_increase")
        if i in swing_flag:
            flags.append("sharp_price_swing")
        cells.append(
            MatrixCell(
                date=d,
                status="observed",
                price=points[i].price,
                # 6 decimals: a 1-so‘m step stays non-zero; a scale break is no price change (price_data_guard)
                change_pct=round(change.pct, 6) if change and change.kind != "scale_break" else None,
                change_abs=change.abs_change if change and change.kind != "scale_break" else None,
                flags=flags,  # type: ignore[arg-type]
                observation_ids=list(points[i].observation_ids),
            )
        )
    return cells


def _summary(r: SeriesResult, e: EpisodeSpan, params: EpisodeParams, rules: RuleSet) -> EpisodeSummary:
    return EpisodeSummary(
        episode_key=episode_key(r.series.key.key, e.start_date, params, rules),
        start_date=e.start_date,
        end_date=e.end_date,
        before_price=e.before_price,
        end_price=e.end_price,
        cumulative_pct=round(e.cumulative_pct, 6),
        increases=e.increases,
        status=e.status,
    )


def matrix_row(
    r: SeriesResult,
    rules: RuleSet,
    params: EpisodeParams,
    date_from: date,
    last_seen: date | None = None,
    freshness: Freshness = NEVER_STALE,
) -> MatrixRow:
    """The row summary used for sorting and paging; cells are added for the rows of a page only. `last_seen` is the
    series' newest observation over its whole history (the matrix may load only a window of it)."""
    s = r.series
    in_window = [i for i, p in enumerate(s.points) if date_from <= p.obs_date]
    last = in_window[-1] if in_window else None
    first = in_window[0] if in_window else None
    ongoing = [e for e in r.episodes if e.status == "ongoing"]
    current = ongoing[-1] if ongoing else None
    return MatrixRow(
        series_key=s.key.key,
        entity_id=s.key.entity_id,
        entity_label=s.entity_label,
        owner_id=s.owner_id,
        owner_verified=s.owner_verified,
        product_key=s.key.product_key,
        spec_label=s.spec_label,
        price_type=s.key.price_type,
        price_unit_label=s.price_unit_label,
        frequency=s.frequency,
        region_id=s.key.region_id,
        region_label=s.region_label,
        cells=[],
        last_price=s.points[last].price if last is not None else None,
        last_change_pct=round(r.changes[last - 1].pct, 6) if last else None,
        consecutive_increases=current.increases if current else 0,
        period_change_pct=(
            round(float((s.points[last].price / s.points[first].price - 1) * 100), 4)
            if first is not None and last is not None
            else None
        ),
        current_episode=_summary(r, current, params, rules) if current else None,
        episodes_in_window=sum(1 for e in r.episodes if e.end_date >= date_from),
        last_observation_date=last_seen,
        stale=freshness.stale(last_seen),
    )


def _matrix_data(
    con: Any, snapshot_id: str, req: MatrixRequest, rules: RuleSet, rates: RateTable
) -> _MatrixData | None:
    meta = data.require_dataset(con, req.dataset_id)
    price_type = _resolve_price_type(con, meta, req.price_type)
    calendar = data.load_calendar(con, meta)
    date_from, date_to, defaulted = _window(
        meta, calendar, req.date_from, req.date_to, rules.i("matrix_view", "max_window_days")
    )
    if price_type is None:
        return None
    min_move = applied_min_move(req, rules)
    key = (
        snapshot_id,
        meta.dataset_id,
        price_type,
        tuple(req.product_key),
        tuple(req.entity_id),
        req.registry_id,
        date_from,
        date_to,
        req.mode,
        min_move,
        tuple(sorted((r.rule_id, r.version, str(sorted(r.params.items()))) for r in rules.as_list())),
        rates.rows,
    )
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit is not None:
            _CACHE.move_to_end(key)
            return hit
    params = episode_params(rules, req.mode, min_move)
    scope = swing_scope(con, meta)
    as_of = _as_of(meta, calendar, date_to)
    results, bounds = _window_results(
        con, meta, req, price_type, calendar, params, rules, rates, as_of, scope, date_from, date_to
    )
    series = [r.series for r in results]
    dates = _window_dates(calendar, results, date_from, date_to)
    freshness = dataset_freshness(con, meta)
    rows = [
        matrix_row(r, rules, params, date_from, bounds.get(r.series.key.key, (None, None))[1], freshness)
        for r in results
    ]
    limitations = series_limitations(meta, calendar, series, rates, scope)
    limitations.append(f"Epizod holati (davom etmoqda / yopilgan) {as_of.isoformat()} holatiga ko‘ra.")
    limitations.append(LIMIT_WINDOW_ROWS)
    if defaulted:
        limitations.append(
            f"Sana oralig‘i berilmagan: {date_from.isoformat()} — {date_to.isoformat()} ko‘rsatildi."
        )
    md = _MatrixData(
        meta,
        price_type,
        calendar,
        dates,
        rows,
        {r.series.key.key: r for r in results},
        limitations,
        date_from,
        date_to,
        min_move,
    )
    with _CACHE_LOCK:
        _CACHE[key] = md
        while len(_CACHE) > _CACHE_SIZE:
            _CACHE.popitem(last=False)
    return md


MATRIX_SYNC_DAYS = (
    31  # history loaded before the swing reference span, so that most series contain a reset change
)
LIMIT_WINDOW_ROWS = "Matritsada oynada kamida bitta kuzatuvi bo‘lgan qatorlar ko‘rsatiladi."


def _history_is_enough(
    r: SeriesResult, first_date: date | None, date_from: date, params: EpisodeParams
) -> bool:
    """True when the bounded load gives this series the same window cells, episodes and row summary as its whole
    history: either the whole history was loaded, or a reset change (engine.resets_episodes) lies before date_from,
    so every episode that ends in the window or is ongoing starts after it, and the point before the window is
    loaded."""
    if first_date is None or r.series.points[0].obs_date <= first_date:
        return True
    return any(c.prev_date < date_from and resets_episodes(c, params) for c in r.changes)


def _window_results(
    con: Any,
    meta: DatasetMeta,
    req: MatrixRequest,
    price_type: str,
    calendar: TradingCalendar,
    params: EpisodeParams,
    rules: RuleSet,
    rates: RateTable,
    as_of: date,
    scope: SwingScope,
    date_from: date,
    date_to: date,
) -> tuple[list[SeriesResult], dict[str, tuple[date, date]]]:
    """The analysed series observed in [date_from, date_to], with every series' (first, last) observation date. Loads only a bounded history (the swing reference span
    plus MATRIX_SYNC_DAYS before date_from) and reloads the whole history of any series for which that is not
    provably enough, so the result equals a whole-history analysis (review M5: a page costs the window, not the
    dataset)."""
    swing = "sharp_price_swing"
    lookback = rules.i(swing, "window_days") + rules.i(swing, "max_reference_lag_days") + MATRIX_SYNC_DAYS
    f = SeriesFilter(
        price_types=(price_type,),
        product_keys=tuple(req.product_key),
        entity_ids=tuple(req.entity_id),
        registry_id=req.registry_id,
        date_to=date_to,
    )

    def run(series: list[Series]) -> list[SeriesResult]:
        return [
            analyse(s, calendar, params, rules, rates, as_of, scope.for_product(s.key.product_key))
            for s in series
            if any(date_from <= p.obs_date <= date_to for p in s.points)
        ]

    bounded = run(data.load_series(con, meta, replace(f, date_from=date_from - timedelta(days=lookback))))
    bounds = data.series_bounds(con, meta, f)
    redo = {
        r.series.key.key
        for r in bounded
        if not _history_is_enough(r, bounds.get(r.series.key.key, (None, None))[0], date_from, params)
    }
    if not redo:
        return bounded, bounds
    entities = tuple(sorted({r.series.key.entity_id for r in bounded if r.series.key.key in redo}))
    whole = {
        r.series.key.key: r
        for r in run(
            [s for s in data.load_series(con, meta, replace(f, entity_ids=entities)) if s.key.key in redo]
        )
    }
    return [whole.get(r.series.key.key, r) for r in bounded], bounds


def _sort_key(sort: str) -> Callable[[MatrixRow], tuple[Any, ...]]:
    neg_inf = float("-inf")
    if sort == "cumulative_desc":
        return lambda r: (
            -(r.current_episode.cumulative_pct if r.current_episode else neg_inf),
            -(r.period_change_pct if r.period_change_pct is not None else neg_inf),
            r.series_key,
        )
    if sort == "last_change_desc":
        return lambda r: (-(r.last_change_pct if r.last_change_pct is not None else neg_inf), r.series_key)
    if sort == "entity":
        return lambda r: (r.entity_label, r.spec_label, r.price_type, r.series_key)
    return lambda r: (
        -r.consecutive_increases,
        -(r.current_episode.cumulative_pct if r.current_episode else neg_inf),
        r.series_key,
    )


def matrix(
    con: Any,
    snapshot_id: str,
    req: MatrixRequest,
    rules: RuleSet,
    rates: RateTable,
    *,
    all_rows: bool = False,
) -> MatrixResponse:
    md = _matrix_data(con, snapshot_id, req, rules, rates)
    if md is None:
        meta = data.require_dataset(con, req.dataset_id)
        min_move = applied_min_move(req, rules)
        return MatrixResponse(
            context=data_context(meta, snapshot_id),
            dates=[],
            calendar={},
            rows=[],
            total_rows=0,
            limit=req.limit,
            offset=req.offset,
            mode=req.mode,
            min_move_pct=min_move,
            rules=rules.as_list(),
            legend=legend(rules, req.mode, min_move, not rates.empty),
            limitations=[LIMIT_LEAD, "Bu ma’lumotlar to‘plamida kunlik narx qatorlari yo‘q."],
        )
    rows = sorted(md.rows, key=_sort_key(req.sort))
    page = [
        row.model_copy(
            update={"cells": series_cells(md.results[row.series_key], md.calendar, md.dates, rules)}
        )
        for row in (rows[:EXPORT_MAX_ROWS] if all_rows else rows[req.offset : req.offset + req.limit])
    ]
    calendar = {
        d.isoformat(): bool(t)
        for d, t in sorted(md.calendar.days.items())
        if md.date_from <= d <= md.date_to and t is not None
    }
    return MatrixResponse(
        context=data_context(md.meta, snapshot_id),
        dates=md.dates,
        calendar=calendar,
        rows=page,
        total_rows=len(rows),
        limit=req.limit,
        offset=req.offset,
        mode=req.mode,
        min_move_pct=md.min_move_pct,
        rules=rules.as_list(),
        legend=legend(rules, req.mode, md.min_move_pct, not rates.empty),
        limitations=[*md.limitations, f"Narx turi: {md.price_type} ({price_type_label(md.price_type)})."],
    )


# ---------------------------------------------------------------------------------------------------- datasets


def datasets(con: Any) -> list[SurveillanceDataset]:
    out: list[SurveillanceDataset] = []
    for dataset_id in data.daily_datasets(con):
        meta = data.dataset_meta(con, dataset_id)
        if meta is None:
            continue
        types = data.daily_price_types(con, dataset_id)
        entities = data.load_entities(con, dataset_id)
        used = {
            str(r[0])
            for r in con.execute(
                "SELECT DISTINCT entity_id FROM obs.price_observations WHERE dataset_id = ? AND freq = 'day' AND eligible",
                [dataset_id],
            ).fetchall()
        }
        out.append(
            SurveillanceDataset(
                dataset_id=dataset_id,
                label=meta.display_label,
                data_class=meta.provenance,
                price_types=[
                    PriceTypeOut(price_type=t, label_uz=price_type_label(t), primary=(i == 0))
                    for i, t in enumerate(types)
                ],
                products=[
                    DatasetProductOut(product_key=k, label=label, registry_ids=regs)  # type: ignore[arg-type]
                    for k, label, regs in data.load_products(con, dataset_id)
                ],
                entities=sorted(
                    (
                        DatasetEntityOut(entity_id=e, entity_label=entities.get(e, (e, None, False))[0])
                        for e in used
                    ),
                    key=lambda x: (x.entity_label, x.entity_id),
                ),
                coverage_start=meta.coverage_start,
                coverage_end=meta.coverage_end,
                series_count=data.series_count(con, dataset_id),
                source_url=meta.source_url,
            )
        )
    return out


# ------------------------------------------------------------------------------------------- enterprise series


@dataclass
class SeriesView:
    """One seller's series computed as the matrix computes it (the same calendar, rules, peers and benchmark): the
    shared base of GET /surveillance/uzex/enterprises/{id} and the episode context."""

    meta: DatasetMeta
    price_type: str
    calendar: TradingCalendar
    series: Series
    result: SeriesResult
    benchmark: Benchmark
    drafts: list[SignalDraft]
    episodes: list[Episode]  # in result.episodes order, with stored ids and signal_ids resolved
    signals: list[SurveillanceSignal]  # with stored ids where the latest run holds them
    points: list[MatrixCell]


def series_view(
    con: Any,
    dataset_id: str,
    entity_id: str,
    product_key: str | None,
    price_type: str | None,
    rules: RuleSet,
    rates: RateTable,
    resolve_ids: Callable[[list[str], list[str]], tuple[dict[str, str], dict[str, str]]] | None = None,
    series_key: str | None = None,
) -> SeriesView:
    """series_key narrows a seller with several series (regions, units) to one, as the matrix row names it."""
    meta = data.require_dataset(con, dataset_id)
    pt = _resolve_price_type(con, meta, price_type)
    if pt is None:
        raise UnprocessableData(
            "Bu ma’lumotlar to‘plamida kunlik narx qatorlari yo‘q.", code="no_daily_series"
        )
    calendar = data.load_calendar(con, meta)
    peers = [
        s
        for s in data.load_series(
            con, meta, SeriesFilter(price_types=(pt,), product_keys=(product_key,) if product_key else ())
        )
        if s.points
    ]
    own = [
        s for s in peers if s.key.entity_id == entity_id and (series_key is None or s.key.key == series_key)
    ]
    if not own:
        raise UnprocessableData(
            "Bu korxona uchun tanlangan narx turi bo‘yicha qator topilmadi.", code="unknown_series"
        )
    products = sorted({s.key.product_key for s in own})
    if len(products) > 1:
        raise UnprocessableData(
            f"Korxonada bir nechta mahsulot bor; product_key ni tanlang: {', '.join(products)}",
            code="product_required",
        )
    if len(own) > 1:
        raise UnprocessableData(
            "Bir nechta qator (birlik yoki bozor turi bo‘yicha) mos keldi; ma’lumot tuzilmasini tekshiring.",
            code="ambiguous_series",
        )
    series = own[0]
    peers = [s for s in peers if s.key.product_key == series.key.product_key]
    as_of = max(s.points[-1].obs_date for s in peers)
    params = episode_params(rules)
    r = analyse(
        series,
        calendar,
        params,
        rules,
        rates,
        as_of,
        swing_scope(con, meta).for_product(series.key.product_key),
    )
    benchmark = Benchmark(
        peers,
        calendar,
        rules.i("price_episode", "max_gap_trading_days"),
        rules.i("abnormal_market_deviation", "min_benchmark_series"),
        rules.f("price_data_guard", "max_ratio"),
    )
    drafts = rank_signals(series_signals(r, calendar, rules, params, benchmark))
    freshness = dataset_freshness(con, meta)
    episodes = [episode_model(r, e, params, rules, freshness=freshness) for e in r.episodes]
    ep_ids, sig_ids = (
        resolve_ids([e.episode_key for e in episodes], [d.signal_key for d in drafts])
        if resolve_ids
        else ({}, {})
    )
    span_dates = _window_dates(calendar, [r], series.points[0].obs_date, as_of)
    signal_ids_of = episode_signal_ids(drafts, sig_ids)
    return SeriesView(
        meta=meta,
        price_type=pt,
        calendar=calendar,
        series=series,
        result=r,
        benchmark=benchmark,
        drafts=drafts,
        episodes=[
            e.model_copy(update={"id": ep_ids.get(e.episode_key, e.id), "signal_ids": signal_ids_of(e)})
            for e in episodes
        ],
        signals=[signal_model(d, sig_ids.get(d.signal_key)) for d in drafts],
        points=series_cells(r, calendar, span_dates, rules),
    )


def enterprise_series(
    con: Any,
    snapshot_id: str,
    dataset_id: str,
    entity_id: str,
    product_key: str | None,
    price_type: str | None,
    rules: RuleSet,
    rates: RateTable,
    resolve_ids: Callable[[list[str], list[str]], tuple[dict[str, str], dict[str, str]]] | None = None,
) -> EnterpriseSeries:
    v = series_view(con, dataset_id, entity_id, product_key, price_type, rules, rates, resolve_ids)
    return EnterpriseSeries(
        context=data_context(v.meta, snapshot_id),
        entity_id=entity_id,
        entity_label=v.series.entity_label,
        series_key=v.series.key.key,
        owner_id=v.series.owner_id,
        owner_verified=v.series.owner_verified,
        product_key=v.series.key.product_key,
        spec_label=v.series.spec_label,
        price_type=v.price_type,
        price_unit_label=v.series.price_unit_label,
        frequency=v.series.frequency,
        points=v.points,
        episodes=v.episodes,
        signals=v.signals,
    )
