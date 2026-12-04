"""Monitoring signals (directive 04). Every signal is a lead for an analyst, never a finding of a violation.

Each signal carries the observed values, start and end dates, the supporting observation ids, the specification and
seller label, the method, the threshold with its rule version, the comparison baseline, a data-quality record,
alternative explanations with an honest status (tested | supported | unavailable | unresolved) and an Uzbek
recommendation. One signal per event: a sudden change, an episode, a run of 716 sharp-swing days, a level break, a
supply window, an auction week, or a group of series with too little data."""

from __future__ import annotations

import bisect
import statistics
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal
from typing import Any

from xray.core.ids import stable_key
from xray.modules.surveillance.changepoint import METHOD_REF, detect_breaks
from xray.modules.surveillance.engine import (
    Change,
    DayPoint,
    EpisodeSpan,
    Series,
    SeriesKey,
    SwingPoint,
    TradingCalendar,
    pct_change,
)
from xray.modules.surveillance.rules import (
    APPLICATION_716_UZ,
    LEGAL_BASIS_716,
    MODE_LABEL_UZ,
    RuleSet,
    persistent_condition,
    uz_decimal,
)

MAX_EVIDENCE = 500
LEAD_NOTE_UZ = "Signal — tahlil uchun yo‘nalish, qoidabuzarlik isboti emas."
TIER_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}

PRICE_TYPE_LABELS_UZ = {
    "range_min": "minimal narx",
    "range_max": "maksimal narx",
    "executed": "bitim narxi",
    "initial_offered": "boshlang‘ich (taklif) narx",
    "listed": "e’lon qilingan narx",
    "avg_transaction": "o‘rtacha bitim narxi",
    "weighted_avg": "hajm bo‘yicha o‘rtacha bitim narxi",
    "average_market": "o‘rtacha bozor narxi",
    "district_average": "tuman o‘rtacha narxi",
    "retail_shelf": "do‘kon peshtaxta narxi",
    "receipt_line": "chek qatori narxi",
    "simulated": "simulyatsiya narxi",
}


def price_type_label(price_type: str) -> str:
    return PRICE_TYPE_LABELS_UZ.get(price_type, price_type)


@dataclass
class SignalDraft:
    kind: str
    rule_id: str
    rule_version: str
    dataset_id: str
    data_class: str
    title: str
    start_date: date
    end_date: date
    observed: dict[str, float | str | None]
    threshold: dict[str, float | str | None]
    baseline: dict[str, float | str | None]
    method: str
    data_quality: dict[str, float | str | int | None]
    alternatives: list[dict[str, str]]
    recommendation_uz: str
    evidence_ids: list[str]
    priority_tier: str
    magnitude: float
    entity_id: str | None = None
    entity_label: str | None = None
    series_key: str | None = None
    price_type: str | None = None
    product_key: str | None = None
    direction: str | None = None
    extra_entities: list[dict[str, str]] = field(default_factory=list)
    subject_key: str | None = (
        None  # what the signal is about when it is not one price series (supply, premium)
    )

    @property
    def signal_key(self) -> str:
        """Stable across runs and unique within one: kind + dataset + subject + start date. The subject is the
        series, the builder's own subject (entity x product x unit x market for supply, entity x product x ISO week for
        the premium), or the product group with its entity."""
        subject = (
            self.subject_key
            or self.series_key
            or f"{self.product_key}|{self.price_type}|{self.entity_id or '-'}"
        )
        return stable_key("surveillance", self.kind, self.dataset_id, subject, self.start_date.isoformat())


def rank_signals(signals: list[SignalDraft]) -> list[SignalDraft]:
    """Order by tier, then magnitude (a rank, not a probability), then a stable key."""
    return sorted(signals, key=lambda s: (TIER_ORDER[s.priority_tier], -abs(s.magnitude), s.signal_key))


def _r(x: float | None, digits: int = 4) -> float | None:
    return None if x is None else round(x, digits)


def _ids(points: list[DayPoint], start: int, end: int) -> list[str]:
    ids: list[str] = []
    for p in points[max(0, start) : end + 1]:
        ids.extend(p.observation_ids)
    return ids[:MAX_EVIDENCE]


def _money(value: Decimal) -> str:
    return format(value, "f")


@dataclass(frozen=True)
class BenchmarkResult:
    members: int
    median_pct: float | None
    member_keys: tuple[str, ...]
    required: int


def _group(k: SeriesKey) -> tuple[str, str, str, str, str | None, str | None]:
    region = None if k.market_type == "exchange" else k.region_id
    return (k.product_key, k.price_type, k.unit, k.market_type, k.contract_type, region)


class Benchmark:
    """Comparable series of one dataset: same product_key, price type, unit, market and contract type; outside the
    exchange also the same region (a regional retail price is compared with its own region, while the exchange is one
    national market whose region field is the seller's location). The subject entity is excluded, and so is every
    series of the same owner when both owners are verified."""

    def __init__(
        self,
        series: list[Series],
        calendar: TradingCalendar,
        max_gap: int,
        required: int,
        max_ratio: float | None = None,
    ) -> None:
        self.calendar = calendar
        self.max_gap = max_gap
        self.required = required
        # price_data_guard: the dates on which a peer's price broke scale; a peer is no benchmark across one
        limit = Decimal(str(max_ratio)) if max_ratio else None
        self.breaks: dict[str, list[date]] = {
            s.key.key: [
                b.obs_date
                for a, b in zip(s.points, s.points[1:], strict=False)
                if limit is not None
                and not b.reviewed_extreme
                and (b.price >= a.price * limit or b.price * limit <= a.price)
            ]
            for s in series
        }
        self.groups: dict[tuple[str, str, str, str, str | None, str | None], list[Series]] = defaultdict(list)
        for s in series:
            k = s.key
            self.groups[_group(k)].append(s)
        self.dates = {s.key.key: [p.obs_date for p in s.points] for s in series}

    def _price_at(self, s: Series, d: date) -> Decimal | None:
        dates = self.dates[s.key.key]
        j = bisect.bisect_right(dates, d) - 1
        if j < 0:
            return None
        if self.calendar.trading_after(dates[j], d) > self.max_gap:
            return None  # stale: too many missing trading days since its last observation
        return s.points[j].price

    def change(self, subject: Series, start: date, end: date) -> BenchmarkResult:
        k = subject.key
        peers = self.groups.get(_group(k), [])
        values: list[float] = []
        keys: list[str] = []
        for s in peers:
            if s.key.entity_id == k.entity_id:
                continue
            if subject.owner_verified and s.owner_verified and s.owner_id and s.owner_id == subject.owner_id:
                continue
            a, b = self._price_at(s, start), self._price_at(s, end)
            if a is None or b is None or any(start < d <= end for d in self.breaks.get(s.key.key, ())):
                continue
            values.append(pct_change(b, a))
            keys.append(s.key.key)
        median = statistics.median(values) if len(values) >= self.required else None
        return BenchmarkResult(len(values), median, tuple(keys), self.required)


def _common_market_alt(
    bench: BenchmarkResult | None, subject_pct: float, deviation_pp: float
) -> dict[str, str]:
    name = "Umumiy bozor harakati (taqqoslanadigan sotuvchilar ham o‘zgargan)"
    if bench is None:
        return {
            "explanation": name,
            "status": "unavailable",
            "detail": "Taqqoslash guruhi hisoblanmadi (bitta qator yoki taqqoslanadigan qatorlar yo‘q).",
        }
    if bench.median_pct is None:
        return {
            "explanation": name,
            "status": "unavailable",
            "detail": f"Taqqoslash guruhi yetarli emas: {bench.members} ta qator (kamida {bench.required} ta kerak).",
        }
    moved = subject_pct - bench.median_pct < deviation_pp
    return {
        "explanation": name,
        "status": "supported" if moved else "tested",
        "detail": (
            f"{bench.members} ta taqqoslanadigan qator medianasi shu sanalarda {uz_decimal(bench.median_pct)}% o‘zgargan; "
            + (
                "farq og‘ish chegarasidan kichik — umumiy harakat bilan mos."
                if moved
                else "korxona o‘zgarishi bozordan sezilarli farq qiladi."
            )
        ),
    }


def _price_alternatives(
    series: Series, bench: BenchmarkResult | None, subject_pct: float, dev_pp: float
) -> list[dict[str, str]]:
    alts = [
        _common_market_alt(bench, subject_pct, dev_pp),
        {
            "explanation": "Xarajat yoki valyuta kursi (USD/UZS) o‘zgarishi",
            "status": "unavailable",
            "detail": "Bu usul xarajat va kurs ta’sirini baholamaydi; «Narx izohi» bo‘limida tekshiriladi.",
        },
        {
            "explanation": "Mavsumiy o‘zgarish",
            "status": "unavailable",
            "detail": "Mavsumiylikni ajratish uchun bir necha yillik qator kerak; bu usulda baholanmaydi.",
        },
        {
            "explanation": "Ma’lumot xatosi",
            "status": "unresolved",
            "detail": "Dalil qatorlari sifat tekshiruvidan o‘tgan (eligible), lekin bu xatoni istisno qilmaydi; xom "
            "qatorni manbada solishtiring.",
        },
        {
            "explanation": "Mahsulot spetsifikatsiyasi yoki sifati o‘zgargan",
            "status": "unavailable",
            "detail": f"Qator bitta spetsifikatsiya bo‘yicha («{series.spec_label}»); manba sifat o‘zgarishini "
            "ko‘rsatmaydi.",
        },
    ]
    if series.key.price_type in ("range_min", "range_max"):
        alts.append(
            {
                "explanation": "Oraliq chegarasining ma’nosi",
                "status": "unresolved",
                "detail": "Manba minimal/maksimal narx bitim yoki taklif chegarasi ekanini aytmaydi.",
            }
        )
    return alts


def _quality(
    series: Series, calendar: TradingCalendar, start: date, end: date, **extra: Any
) -> dict[str, float | str | int | None]:
    observed = sum(1 for p in series.points if start <= p.obs_date <= end)
    trading = len(calendar.trading_in(start, end))
    return {
        "observed_days": observed,
        "trading_days": trading,
        "missing_trading_days": max(
            0,
            trading
            - sum(1 for p in series.points if start <= p.obs_date <= end and calendar.is_trading(p.obs_date)),
        ),
        "calendar_basis": calendar.basis,
        "excluded_rows_in_series": series.excluded_rows,
        **extra,
    }


def _subject(series: Series) -> dict[str, Any]:
    k = series.key
    return {
        "entity_id": k.entity_id,
        "entity_label": series.entity_label,
        "series_key": k.key,
        "price_type": k.price_type,
        "product_key": k.product_key,
        "dataset_id": k.dataset_id,
        "data_class": series.data_class,
    }


def _title_suffix(series: Series) -> str:
    return f"{series.entity_label} · {series.spec_label} · {price_type_label(series.key.price_type)}"


# --------------------------------------------------------------------------------------------------- per series


def sudden_signals(
    series: Series,
    changes: list[Change],
    calendar: TradingCalendar,
    rules: RuleSet,
    benchmark: Benchmark | None,
) -> list[SignalDraft]:
    rid = "sudden_price_increase"
    dev_pp = rules.f("abnormal_market_deviation", "min_deviation_pp")
    threshold = rules.f(rid, "min_change_pct")
    max_gap = rules.i(rid, "max_gap_trading_days")
    out: list[SignalDraft] = []
    for n, c in enumerate(changes):
        if c.kind == "scale_break" or not (c.pct > 0 and c.pct >= threshold and c.missing_between <= max_gap):
            continue
        # a scale break (price_data_guard) is a data issue, never part of the series' typical move
        prior = [abs(x.pct) for x in changes[max(0, n - 20) : n] if x.kind != "scale_break"]
        typical = statistics.median(prior) if prior else None
        bench = benchmark.change(series, c.prev_date, c.obs_date) if benchmark else None
        out.append(
            SignalDraft(
                kind="sudden_price_increase",
                rule_id=rid,
                rule_version=rules.version(rid),
                **_subject(series),
                title=f"Keskin narx o‘sishi {uz_decimal(c.pct)}% — {_title_suffix(series)}",
                start_date=c.obs_date,
                end_date=c.obs_date,
                direction="up",
                observed={
                    "change_pct": _r(c.pct),
                    "change_abs": _money(c.abs_change),
                    "price": _money(c.price),
                    "previous_price": _money(c.prev_price),
                    "previous_date": c.prev_date.isoformat(),
                    "price_unit": series.price_unit_label,
                },
                threshold={
                    "min_change_pct": threshold,
                    "max_gap_trading_days": max_gap,
                    "rule": rules.tag(rid),
                },
                baseline={
                    "previous_observed_price": _money(c.prev_price),
                    "previous_observed_date": c.prev_date.isoformat(),
                    "median_abs_change_pct_prior_20": _r(typical),
                    "prior_changes": len(prior),
                    "benchmark_median_pct": _r(bench.median_pct) if bench else None,
                    "benchmark_series": bench.members if bench else 0,
                },
                method="r = 100 × (P_t / P_oldingi − 1), ketma-ket kuzatilgan ikki savdo kuni orasida; "
                f"oraliqdagi kuzatilmagan savdo kunlari: {c.missing_between}. Qiymatlar to‘ldirilmaydi.",
                data_quality=_quality(
                    series, calendar, c.prev_date, c.obs_date, missing_between=c.missing_between
                ),
                alternatives=_price_alternatives(series, bench, c.pct, dev_pp),
                recommendation_uz="Manba qatorlarini tekshiring: shu kuni narx haqiqatan o‘zgarganmi, boshqa "
                "sotuvchilar narxi qanday o‘zgargan va o‘zgarish e’lon qilinganmi. " + LEAD_NOTE_UZ,
                evidence_ids=_ids(series.points, c.index - 1, c.index),
                priority_tier="medium",
                magnitude=c.pct,
            )
        )
    return out


def episode_benchmarks(
    series: Series, episodes: list[EpisodeSpan], benchmark: Benchmark | None
) -> list[BenchmarkResult | None]:
    return [
        None if benchmark is None else benchmark.change(series, e.before_date, e.end_date) for e in episodes
    ]


def persistent_signals(
    series: Series,
    episodes: list[EpisodeSpan],
    benches: list[BenchmarkResult | None],
    calendar: TradingCalendar,
    rules: RuleSet,
    mode: str,
) -> list[SignalDraft]:
    rid = "persistent_price_increase"
    min_inc = rules.i(rid, "min_increases")
    min_cum = rules.f(rid, "min_cumulative_pct")
    dev_pp = rules.f("abnormal_market_deviation", "min_deviation_pp")
    qualifying = [
        (e, b)
        for e, b in zip(episodes, benches, strict=True)
        if persistent_condition(rules, e.increases, e.cumulative_pct)
    ]
    out: list[SignalDraft] = []
    for number, (e, bench) in enumerate(qualifying, start=1):
        out.append(
            SignalDraft(
                kind="persistent_price_increase",
                rule_id=rid,
                rule_version=rules.version(rid),
                **_subject(series),
                title=f"Barqaror narx o‘sishi: {e.increases} marta, jami {uz_decimal(e.cumulative_pct)}% — {_title_suffix(series)}",
                start_date=e.start_date,
                end_date=e.end_date,
                direction="up",
                observed={
                    "cumulative_pct": _r(e.cumulative_pct),
                    "increases": e.increases,
                    "before_date": e.before_date.isoformat(),
                    "before_price": _money(e.before_price),
                    "end_price": _money(e.end_price),
                    "status": e.status,
                    "observed_days": e.observed_days,
                    "calendar_days": e.calendar_days,
                    "repeated_episodes_in_series": len(qualifying),
                    "episode_number": number,
                    "episode_mode": mode,
                    "price_unit": series.price_unit_label,
                },
                threshold={
                    "min_increases": min_inc,
                    "min_cumulative_pct": min_cum,
                    "rule": rules.tag(rid),
                    "episode_rule": rules.tag("price_episode"),
                },
                baseline={
                    "before_price": _money(e.before_price),
                    "before_date": e.before_date.isoformat(),
                    "benchmark_median_pct": _r(bench.median_pct) if bench else None,
                    "benchmark_series": bench.members if bench else 0,
                },
                method="Epizod: oxirgi o‘smagan kundan keyingi birinchi o‘sishdan oxirgi o‘sishgacha "
                f"(rejim {MODE_LABEL_UZ.get(mode, mode)}); R = 100 × (P_oxirgi / P_oldin − 1), kunlik foizlar yig‘indisi emas. Uzun "
                "bo‘shliqdan o‘tgan o‘zgarish epizodga kirmaydi: epizod bo‘shliqdan keyingi birinchi kuzatuvdan "
                "boshlanadi.",
                data_quality=_quality(
                    series,
                    calendar,
                    e.before_date,
                    e.end_date,
                    missing_trading_days_in_episode=e.missing_trading_days,
                    largest_gap_in_episode=e.largest_gap_trading_days,
                ),
                alternatives=_price_alternatives(series, bench, e.cumulative_pct, dev_pp),
                recommendation_uz="Epizoddagi har bir o‘sishni manba qatorlari bilan solishtiring, shu davrda boshqa "
                "sotuvchilar va xom ashyo narxini, valyuta kursini «Narx izohi»da tekshiring. "
                + LEAD_NOTE_UZ,
                evidence_ids=list(e.observation_ids[:MAX_EVIDENCE]),
                priority_tier="medium",
                magnitude=e.cumulative_pct,
            )
        )
    return out


def deviation_signals(
    series: Series,
    episodes: list[EpisodeSpan],
    benches: list[BenchmarkResult | None],
    calendar: TradingCalendar,
    rules: RuleSet,
) -> list[SignalDraft]:
    rid = "abnormal_market_deviation"
    dev_pp = rules.f(rid, "min_deviation_pp")
    out: list[SignalDraft] = []
    for e, bench in zip(episodes, benches, strict=True):
        if bench is None or bench.median_pct is None:
            continue
        deviation = e.cumulative_pct - bench.median_pct
        if deviation < dev_pp:
            continue
        out.append(
            SignalDraft(
                kind="abnormal_market_deviation",
                rule_id=rid,
                rule_version=rules.version(rid),
                **_subject(series),
                title=f"Bozordan og‘ish {uz_decimal(deviation, signed=True)} foiz punkti — {_title_suffix(series)}",
                start_date=e.start_date,
                end_date=e.end_date,
                direction="up",
                observed={
                    "episode_cumulative_pct": _r(e.cumulative_pct),
                    "deviation_pp": _r(deviation),
                    "before_date": e.before_date.isoformat(),
                    "end_date": e.end_date.isoformat(),
                },
                threshold={
                    "min_deviation_pp": dev_pp,
                    "min_benchmark_series": bench.required,
                    "rule": rules.tag(rid),
                },
                baseline={
                    "benchmark": "taqqoslanadigan qatorlar medianasi (korxonaning o‘zi chiqarilgan)",
                    "benchmark_median_pct": _r(bench.median_pct),
                    "benchmark_series": bench.members,
                    "benchmark_series_keys": ";".join(bench.member_keys[:50]),
                },
                method="Og‘ish = epizod R − taqqoslanadigan qatorlarning shu sanalardagi (oldingi va oxirgi kun, "
                "har biri o‘zining oxirgi kuzatuvi bo‘yicha) o‘zgarishi medianasi. Guruh bitta ma’lumotlar "
                "to‘plami va bitta ma’lumot sinfidan.",
                data_quality=_quality(series, calendar, e.before_date, e.end_date),
                alternatives=[
                    {
                        "explanation": "Korxonaga xos xarajat yoki ta’minot omili",
                        "status": "unavailable",
                        "detail": "Korxona xarajatlari ma’lumoti yo‘q; «Narx izohi» bo‘limida tekshiriladi.",
                    },
                    {
                        "explanation": "Taqqoslash guruhi kichik yoki farqli",
                        "status": "tested",
                        "detail": f"{bench.members} ta qator (kamida {bench.required} ta talab qilinadi); bir xil "
                        "mahsulot kaliti, narx turi, birlik va bozor.",
                    },
                    *_price_alternatives(series, bench, e.cumulative_pct, dev_pp)[1:],
                ],
                recommendation_uz="Korxona narxi bozordan ajralgan: taqqoslash guruhidagi qatorlar va dalil "
                "qatorlarini ko‘rib chiqing, korxonaning shu davrdagi ta’minot va e’lonlarini so‘rang. "
                + LEAD_NOTE_UZ,
                evidence_ids=list(e.observation_ids[:MAX_EVIDENCE]),
                priority_tier="medium",
                magnitude=deviation,
            )
        )
    return out


def swing_signals(
    series: Series,
    swings: list[SwingPoint],
    calendar: TradingCalendar,
    rules: RuleSet,
    benchmark: Benchmark | None,
) -> list[SignalDraft]:
    """One signal per run of consecutive flagged points of a series."""
    rid = "sharp_price_swing"
    dev_pp = rules.f("abnormal_market_deviation", "min_deviation_pp")
    window = rules.i(rid, "window_days")
    basis = rules.legal_basis(rid) or LEGAL_BASIS_716
    runs: list[list[SwingPoint]] = []
    for s in swings:
        if not s.flagged:
            continue
        if runs and runs[-1][-1].index == s.index - 1:
            runs[-1].append(s)
        else:
            runs.append([s])
    out: list[SignalDraft] = []
    for run in runs:
        peak = max(run, key=lambda s: s.rise_pct)
        first, last = run[0], run[-1]
        bench = benchmark.change(series, peak.ref_date, peak.obs_date) if benchmark else None
        # every row the decision used: each flagged day and its own reference observation, in date order
        used = sorted({i for s in run for i in (s.ref_index, s.index)})
        ids = [oid for i in used for oid in series.points[i].observation_ids]
        out.append(
            SignalDraft(
                kind="sharp_price_swing",
                rule_id=rid,
                rule_version=rules.version(rid),
                **_subject(series),
                title=f"Narxlarning keskin o‘zgarishi: {window} kunda {uz_decimal(peak.rise_pct, signed=True)}% "
                f"(asosiy stavka {f'{peak.base_rate:g}'.replace('.', ',')}%) — {_title_suffix(series)}",
                start_date=first.ref_date,
                end_date=last.obs_date,
                direction="up",
                observed={
                    "max_rise_pct": _r(peak.rise_pct),
                    "max_rise_date": peak.obs_date.isoformat(),
                    "reference_date": peak.ref_date.isoformat(),
                    "reference_price": _money(series.points[peak.ref_index].price),
                    "price_at_max": _money(series.points[peak.index].price),
                    "first_flagged_date": first.obs_date.isoformat(),
                    "flagged_days": len(run),
                },
                threshold={
                    "base_rate_pct": peak.base_rate,
                    "base_rate_effective_from": peak.rate_effective_from.isoformat()
                    if peak.rate_effective_from
                    else None,
                    "window_days": window,
                    "legal_basis": basis,
                    "rule": rules.tag(rid),
                },
                baseline={
                    "reference": f"t − {window} kundagi yoki undan oldingi eng yaqin kuzatuv "
                    f"(ko‘pi bilan {rules.i(rid, 'max_reference_lag_days')} kun eski)",
                    "reference_price": _money(series.points[peak.ref_index].price),
                    "reference_date": peak.ref_date.isoformat(),
                    "benchmark_median_pct": _r(bench.median_pct) if bench else None,
                    "benchmark_series": bench.members if bench else 0,
                },
                method=f"{window} kunlik o‘sish = 100 × (P_t / P_(t−{window} kun) − 1) ≥ shu kuni amalda bo‘lgan "
                f"Markaziy bank asosiy stavkasi ({basis}). {APPLICATION_716_UZ} Ma’lum cheklov: oyna uzunligi "
                "reg.monitoring_requirements dan olinadi va u o‘zgarganda qoida versiyasi o‘zgarmaydi; har bir hisob "
                "qo‘llangan parametrlarni saqlaydi.",
                data_quality=_quality(series, calendar, first.ref_date, last.obs_date),
                alternatives=_price_alternatives(series, bench, peak.rise_pct, dev_pp),
                recommendation_uz=f"{window} kunlik o‘sish asosiy stavkadan oshgan: vakolatli organ tahlili uchun manba "
                "qatorlari, boshqa sotuvchilar dinamikasi va ta’minot ma’lumotlarini tayyorlang. Bu mezonni tahliliy "
                "qo‘llash; qoidabuzarlik xulosasi emas.",
                evidence_ids=list(dict.fromkeys(ids))[:MAX_EVIDENCE],
                priority_tier="high",
                magnitude=peak.rise_pct,
            )
        )
    return out


def structural_signals(
    series: Series, calendar: TradingCalendar, rules: RuleSet, benchmark: Benchmark | None
) -> list[SignalDraft]:
    rid = "structural_price_change"
    dev_pp = rules.f("abnormal_market_deviation", "min_deviation_pp")
    breaks, info = detect_breaks(
        [p.obs_date for p in series.points],
        [float(p.price) for p in series.points],
        series.key.entity_id,
        series.key.product_key,
        min_segment_obs=rules.i(rid, "min_segment_obs"),
        min_observations=rules.i(rid, "min_observations"),
        min_shift_pct=rules.f(rid, "min_shift_pct"),
    )
    out: list[SignalDraft] = []
    for b in breaks:
        at = series.points[b.index]
        up = b.shift_pct > 0
        bench = (
            benchmark.change(series, series.points[b.index - 1].obs_date, at.obs_date) if benchmark else None
        )
        out.append(
            SignalDraft(
                kind="structural_price_change",
                rule_id=rid,
                rule_version=rules.version(rid),
                **_subject(series),
                title=f"Tuzilmaviy narx o‘zgarishi {uz_decimal(b.shift_pct, signed=True)}% — {_title_suffix(series)}",
                start_date=at.obs_date,
                end_date=at.obs_date,
                direction="up" if up else "down",
                observed={
                    "shift_pct": _r(b.shift_pct),
                    "break_date": at.obs_date.isoformat(),
                    "level_before": _r(b.level_before, 2),
                    "level_after": _r(b.level_after, 2),
                    "segment_before_start": series.points[b.before_start].obs_date.isoformat(),
                    "segment_after_end": series.points[b.after_end].obs_date.isoformat(),
                },
                threshold={
                    "min_shift_pct": rules.f(rid, "min_shift_pct"),
                    "penalty": _r(info.get("penalty"), 8),
                    "sigma": _r(info.get("sigma"), 6),
                    "min_segment_obs": rules.i(rid, "min_segment_obs"),
                    "rule": rules.tag(rid),
                },
                baseline={
                    "level_before": _r(b.level_before, 2),
                    "segment_before_start": series.points[b.before_start].obs_date.isoformat(),
                    "benchmark_median_pct": _r(bench.median_pct) if bench else None,
                    "benchmark_series": bench.members if bench else 0,
                },
                method=f"Umumiy tuzilmaviy o‘zgarish usuli ({METHOD_REF}, screening/stats): log narxda bo‘lakli "
                "chiziqli PELT, Hampel filtri, BIC jarimasi 3·σ̂²·ln n, ahamiyatsiz uzilishlar olib tashlanadi. "
                "Siljish = yangi segment chizig‘i − eski segment chizig‘i uzilish nuqtasida; faqat kuzatilgan kunlar.",
                data_quality=_quality(
                    series,
                    calendar,
                    series.points[b.before_start].obs_date,
                    series.points[b.after_end].obs_date,
                    series_observations=int(info.get("n", 0)),
                ),
                alternatives=_price_alternatives(series, bench, b.shift_pct, dev_pp),
                recommendation_uz="Uzilish sanasi atrofidagi voqealarni tekshiring: narx e’lonlari, ta’minot, "
                "valyuta kursi va me’yoriy o‘zgarishlar. " + LEAD_NOTE_UZ,
                evidence_ids=_ids(series.points, b.before_start, b.after_end),
                priority_tier="low" if up else "info",
                magnitude=b.shift_pct,
            )
        )
    return out


# ------------------------------------------------------------------------------------------- dataset level


def guard_signals(
    series: Series, changes: list[Change], calendar: TradingCalendar, rules: RuleSet
) -> list[SignalDraft]:
    """price_data_guard: each scale break and the series' same-day conflicts, as data issues for review (tier info),
    never as price moves. Kind insufficient_data (a data-quality signal); the subject key keeps the two apart."""
    rid = "price_data_guard"
    k = rules.f(rid, "max_ratio")
    out: list[SignalDraft] = []
    for c in changes:
        if c.kind != "scale_break":
            continue
        ratio = float(c.price / c.prev_price)
        out.append(
            SignalDraft(
                kind="insufficient_data",
                rule_id=rid,
                rule_version=rules.version(rid),
                **_subject(series),
                subject_key=f"{series.key.key}|scale_break",
                title=f"Ma’lumot muammosi: narx miqyosi uzilishi (×{f'{ratio:.4g}'.replace('.', ',')}) — {_title_suffix(series)}",
                start_date=c.prev_date,
                end_date=c.obs_date,
                observed={
                    "ratio": _r(ratio),
                    "prev_price": _money(c.prev_price),
                    "price": _money(c.price),
                    "prev_date": c.prev_date.isoformat(),
                    "price_unit": series.price_unit_label,
                },
                threshold={"max_ratio": k, "rule": rules.tag(rid)},
                baseline={},
                method=f"Ketma-ket ikki kuzatuv narxlari nisbati ≥ {k:g} yoki ≤ 1/{k:g}: bu narx harakati emas, "
                "ma’lumot miqyosi uzilishi. O‘zgarish epizodga, keskin o‘sishga va 30 kunlik mezonga kirmaydi; "
                "taqqoslashda bu qator uzilish oralig‘ida ishlatilmaydi; tarkibiy o‘zgarish mezoni bu qatorda "
                "baholanmadi.",
                data_quality=_quality(series, calendar, c.prev_date, c.obs_date),
                alternatives=[],
                recommendation_uz="Ikki kuzatuvning manba qatorlarini solishtiring: birlik (kg yoki t), shartnoma "
                "yoki tovar xususiyati aralashgan bo‘lishi mumkin. Ma’lumot sifati navbatida qaror qiling: artefakt "
                "yoki haqiqiy keskin o‘zgarish (keyingi snapshotdan narx harakati sifatida hisoblanadi).",
                evidence_ids=_ids(series.points, c.index - 1, c.index),
                priority_tier="info",
                magnitude=ratio,
            )
        )
    if series.conflict_days:
        days = series.conflict_days
        out.append(
            SignalDraft(
                kind="insufficient_data",
                rule_id=rid,
                rule_version=rules.version(rid),
                **_subject(series),
                subject_key=f"{series.key.key}|data_conflict",
                title=f"Ma’lumot ziddiyati: {len(days)} kunda bir nechta narx — {_title_suffix(series)}",
                start_date=days[0][0],
                end_date=days[-1][0],
                observed={
                    "conflict_days": len(days),
                    "dates": ";".join(d.isoformat() for d, _, _ in days[:50]),
                    "first_day_prices": ";".join(_money(p) for p in days[0][1]),
                    "price_unit": series.price_unit_label,
                },
                threshold={"rule": rules.tag(rid)},
                baseline={},
                method="Kuniga bitta narx e’lon qilinadigan manbada shu qator uchun bir kunda bir nechta har xil narx: "
                "kun narxi olinmaydi (o‘rtachasi ham, eng kichigi ham tanlanmaydi), epizod va signal hisoblanmaydi.",
                data_quality={"calendar_basis": calendar.basis, "conflict_days": len(days)},
                alternatives=[],
                recommendation_uz="Manba qatorlarini solishtiring: shartnoma, birlik yoki tovar xususiyati aralashgan "
                "bo‘lishi mumkin.",
                evidence_ids=[i for _, _, ids in days for i in ids][:MAX_EVIDENCE],
                priority_tier="info",
                magnitude=float(len(days)),
            )
        )
    return out


def series_insufficiency(s: Series, calendar: TradingCalendar, rules: RuleSet) -> tuple[int, float] | None:
    """(observed days, share of missing trading days between the first and last point) when the series fails the
    insufficient_data rule, else None. The one test both the dataset signal and the tier cap use."""
    rid = "insufficient_data"
    if not s.points:
        return None
    first, last = s.points[0].obs_date, s.points[-1].obs_date
    trading = len(calendar.trading_in(first, last))
    observed_trading = sum(1 for p in s.points if calendar.is_trading(p.obs_date))
    share = (trading - observed_trading) / trading if trading else 0.0
    if len(s.points) < rules.i(rid, "min_observations") or share > rules.f(rid, "max_missing_share"):
        return len(s.points), share
    return None


CAPPED_TIER = "low"


def cap_tier(d: SignalDraft, weak: tuple[int, float]) -> SignalDraft:
    """Review B-1: a signal on a series that fails insufficient_data (v2) ranks at most low; its data quality says
    why and keeps the tier it would have had. A rank, so the cap never hides the signal."""
    observed, share = weak
    quality: dict[str, Any] = {
        **d.data_quality,
        "series_status": "insufficient_data",
        "series_observed_days": observed,
        "series_missing_share": _r(share),
    }
    if TIER_ORDER[d.priority_tier] >= TIER_ORDER[CAPPED_TIER]:
        return replace(d, data_quality=quality)
    quality["tier_before_cap"] = d.priority_tier
    return replace(
        d,
        priority_tier=CAPPED_TIER,
        data_quality=quality,
        recommendation_uz=f"Qatorda ma’lumot yetarli emas ({observed} ta kuzatuv kuni, kuzatilmagan savdo kunlari "
        f"{share:.0%}): ustuvorlik «past» bilan cheklandi. Avval manba qatorlarini tekshiring. "
        + d.recommendation_uz,
    )


def insufficient_series_signals(
    series_list: list[Series], calendar: TradingCalendar, rules: RuleSet, as_of: date | None
) -> list[SignalDraft]:
    """One signal per product_key x price_type that has series with too little data."""
    rid = "insufficient_data"
    min_obs = rules.i(rid, "min_observations")
    max_share = rules.f(rid, "max_missing_share")
    groups: dict[tuple[str, str], list[tuple[Series, int, float]]] = defaultdict(list)
    totals: dict[tuple[str, str], int] = defaultdict(int)
    for s in series_list:
        if not s.points:
            continue
        k = (s.key.product_key, s.key.price_type)
        totals[k] += 1
        weak = series_insufficiency(s, calendar, rules)
        if weak is not None:
            groups[k].append((s, *weak))
    out: list[SignalDraft] = []
    for (product_key, price_type), items in sorted(groups.items()):
        sample = items[0][0]
        start = min(s.points[0].obs_date for s, _, _ in items)
        end = max(s.points[-1].obs_date for s, _, _ in items)
        ids: list[str] = []
        for s, _, _ in items:
            ids.extend(_ids(s.points, 0, len(s.points) - 1))
        out.append(
            SignalDraft(
                kind="insufficient_data",
                rule_id=rid,
                rule_version=rules.version(rid),
                dataset_id=sample.key.dataset_id,
                data_class=sample.data_class,
                product_key=product_key,
                price_type=price_type,
                title=f"Ma’lumot yetarli emas: {len(items)} ta qator — {sample.spec_label} · {price_type_label(price_type)}",
                start_date=start,
                end_date=end,
                observed={
                    "series_insufficient": len(items),
                    "series_total": totals[(product_key, price_type)],
                    "entities": ";".join(s.entity_label for s, _, _ in items[:50]),
                    "min_observed_days": min(n for _, n, _ in items),
                    "max_missing_share": _r(max(sh for _, _, sh in items)),
                },
                threshold={
                    "min_observations": min_obs,
                    "max_missing_share": max_share,
                    "rule": rules.tag(rid),
                },
                baseline={"calendar": calendar.calendar_id or calendar.basis},
                method="Qator kuzatuv kunlari soni va birinchi-oxirgi kuzatuv oralig‘idagi kuzatilmagan savdo kunlari "
                "ulushi bo‘yicha tekshiriladi. Bunday qatorlarda signal xulosasi ishonchsiz.",
                data_quality={
                    "calendar_basis": calendar.basis,
                    "as_of": as_of.isoformat() if as_of else None,
                },
                alternatives=[],
                recommendation_uz="Ma’lumot yetarli emas: manbani to‘ldiring yoki davrni kengaytiring; bu "
                "qatorlar bo‘yicha xulosa chiqarmang.",
                evidence_ids=ids[:MAX_EVIDENCE],
                priority_tier="info",
                magnitude=float(len(items)),
            )
        )
    return out


def missing_rate_signal(
    dataset_id: str,
    data_class: str,
    missing: list[tuple[Series, SwingPoint]],
    rates_empty: bool,
    rules: RuleSet,
) -> SignalDraft | None:
    """The 716 sharp-swing rule cannot be evaluated where no CBU base rate is stored: say so, never guess a rate."""
    if not missing:
        return None
    rid = "sharp_price_swing"
    start = min(sp.obs_date for _, sp in missing)
    end = max(sp.obs_date for _, sp in missing)
    series_keys = sorted({s.key.key for s, _ in missing})
    return SignalDraft(
        kind="insufficient_data",
        rule_id=rid,
        rule_version=rules.version(rid),
        dataset_id=dataset_id,
        data_class=data_class,
        title="716-son qaror Nizomi mezoni hisoblanmadi: Markaziy bank asosiy stavkasi saqlanmagan",
        start_date=start,
        end_date=end,
        observed={
            "points_without_rate": len(missing),
            "series_affected": len(series_keys),
            "max_rise_pct_unchecked": _r(max(sp.rise_pct for _, sp in missing)),
        },
        threshold={
            "required": "cbu_base_rate",
            "legal_basis": rules.legal_basis(rid) or LEGAL_BASIS_716,
            "rule": rules.tag(rid),
        },
        baseline={"stored_rates": "yo‘q" if rates_empty else "bu sanalarni qamramaydi"},
        method="Mezon shu kuni amalda bo‘lgan asosiy stavkani talab qiladi (reg.reference_rates, cbu_base_rate). "
        "Stavka taxmin qilinmaydi.",
        data_quality={"series_affected": len(series_keys)},
        alternatives=[],
        recommendation_uz="Markaziy bank asosiy stavkasi tarixini manbasi va sanasi bilan saqlang, so‘ng hisobni "
        "qayta ishga tushiring.",
        evidence_ids=[],
        priority_tier="info",
        magnitude=float(len(missing)),
    )


@dataclass(frozen=True)
class SupplyPoint:
    obs_date: date
    offered: float
    observation_ids: tuple[str, ...]


def supply_signals(
    dataset_id: str,
    data_class: str,
    supply: dict[tuple[str, str, str, str], list[SupplyPoint]],
    labels: dict[str, str],
    rules: RuleSet,
) -> list[SignalDraft]:
    """Offered quantity of the last `window_days` against the previous window, per entity x product x unit x market.
    A day without a supply row is not a zero offer: both windows need min_active_days days with rows."""
    from datetime import timedelta

    rid = "offered_supply_reduction"
    window = rules.i(rid, "window_days")
    min_red = rules.f(rid, "min_reduction_pct")
    min_active = rules.i(rid, "min_active_days")
    out: list[SignalDraft] = []
    for (entity_id, product_key, unit, market), points in sorted(supply.items()):
        dates = [p.obs_date for p in points]
        flagged: list[tuple[date, float, float, float, int, int]] = []
        for e in dates:
            a = bisect.bisect_right(dates, e - timedelta(days=2 * window))
            m = bisect.bisect_right(dates, e - timedelta(days=window))
            z = bisect.bisect_right(dates, e)
            prior, recent = points[a:m], points[m:z]
            if len(prior) < min_active or len(recent) < min_active:
                continue
            q_prior = sum(p.offered for p in prior)
            q_recent = sum(p.offered for p in recent)
            if q_prior <= 0:
                continue
            change = 100.0 * (q_recent / q_prior - 1.0)
            if change <= -min_red:
                flagged.append((e, change, q_prior, q_recent, len(prior), len(recent)))
        runs: list[list[tuple[date, float, float, float, int, int]]] = []
        for f in flagged:
            if runs and (f[0] - runs[-1][-1][0]).days <= window:
                runs[-1].append(f)
            else:
                runs.append([f])
        for run in runs:
            worst = min(run, key=lambda f: f[1])
            e = worst[0]
            window_points = [p for p in points if e - timedelta(days=2 * window) < p.obs_date <= e]
            ids = [i for p in window_points for i in p.observation_ids][:MAX_EVIDENCE]
            label = labels.get(entity_id, entity_id)
            out.append(
                SignalDraft(
                    kind="offered_supply_reduction",
                    rule_id=rid,
                    rule_version=rules.version(rid),
                    dataset_id=dataset_id,
                    data_class=data_class,
                    subject_key=f"{entity_id}|{product_key}|{unit}|{market}",
                    entity_id=entity_id,
                    entity_label=label,
                    product_key=product_key,
                    title=f"Taklif hajmi qisqardi {uz_decimal(worst[1], 1)}% — {label} · {product_key}",
                    start_date=run[0][0] - timedelta(days=window - 1),
                    end_date=run[-1][0],
                    direction="down",
                    observed={
                        "reduction_pct": _r(worst[1]),
                        "recent_offered": _r(worst[3], 3),
                        "prior_offered": _r(worst[2], 3),
                        "evaluated_on": e.isoformat(),
                        "unit": unit,
                        "market_type": market,
                    },
                    threshold={
                        "min_reduction_pct": min_red,
                        "window_days": window,
                        "min_active_days": min_active,
                        "rule": rules.tag(rid),
                    },
                    baseline={
                        "prior_window_offered": _r(worst[2], 3),
                        "prior_window_days_with_rows": worst[4],
                    },
                    method=f"Taklif = oynadagi taklif qilingan hajmlar yig‘indisi; oxirgi {window} kun oldingi {window} "
                    "kun bilan solishtiriladi. Qatori yo‘q kun nol taklif deb olinmaydi.",
                    data_quality={
                        "recent_window_days_with_rows": worst[5],
                        "prior_window_days_with_rows": worst[4],
                    },
                    alternatives=[
                        {
                            "explanation": "Mavsumiy ishlab chiqarish yoki ta’mirlash",
                            "status": "unavailable",
                            "detail": "Ishlab chiqarish jadvali ma’lumoti yo‘q.",
                        },
                        {
                            "explanation": "Talab kamaygani uchun kamroq lot qo‘yilgan",
                            "status": "unresolved",
                            "detail": "Sotilgan hajm alohida tekshirilishi kerak.",
                        },
                        {
                            "explanation": "Kuzatuvlar to‘liq emas",
                            "status": "tested",
                            "detail": f"Ikkala oynada kamida {min_active} kunlik qator bor.",
                        },
                    ],
                    recommendation_uz="Taklif qilingan hajm qisqargan: lotlar jadvali, ishlab chiqarish va ta’mirlash "
                    "ma’lumotlarini so‘rang, shu davrdagi narx dinamikasi bilan solishtiring. "
                    + LEAD_NOTE_UZ,
                    evidence_ids=ids,
                    priority_tier="medium",
                    magnitude=-worst[1],
                )
            )
    return out


@dataclass(frozen=True)
class AuctionDeal:
    entity_id: str
    product_key: str
    obs_date: date
    start_price: float
    final_price: float
    observation_ids: tuple[str, ...]


def premium_signals(
    dataset_id: str, data_class: str, deals: list[AuctionDeal], labels: dict[str, str], rules: RuleSet
) -> list[SignalDraft]:
    """Final over start price per deal; flagged when >= min_premium_pct and >= robust_z robust standard deviations
    (1.4826 x MAD) above the product's median premium. One signal per entity x product x ISO week."""
    rid = "unusual_auction_premium"
    min_premium = rules.f(rid, "min_premium_pct")
    zmin = rules.f(rid, "robust_z")
    min_deals = rules.i(rid, "min_deals")
    by_product: dict[str, list[tuple[AuctionDeal, float]]] = defaultdict(list)
    for d in deals:
        if d.start_price > 0:
            by_product[d.product_key].append((d, 100.0 * (d.final_price / d.start_price - 1.0)))
    out: list[SignalDraft] = []
    for product_key, items in sorted(by_product.items()):
        if len(items) < min_deals:
            continue
        premiums = [p for _, p in items]
        med = statistics.median(premiums)
        mad = statistics.median([abs(p - med) for p in premiums])
        scale = max(
            1.4826 * mad, 0.5
        )  # floor: 0.5 percentage points, so identical premiums do not divide by zero
        groups: dict[tuple[str, int, int], list[tuple[AuctionDeal, float, float]]] = defaultdict(list)
        for d, p in items:
            z = (p - med) / scale
            if p >= min_premium and z >= zmin:
                iso = d.obs_date.isocalendar()
                groups[(d.entity_id, iso.year, iso.week)].append((d, p, z))
        for (entity_id, iso_year, iso_week), flagged in sorted(groups.items()):
            top = max(flagged, key=lambda x: x[1])
            label = labels.get(entity_id, entity_id)
            dates = [d.obs_date for d, _, _ in flagged]
            out.append(
                SignalDraft(
                    kind="unusual_auction_premium",
                    rule_id=rid,
                    rule_version=rules.version(rid),
                    dataset_id=dataset_id,
                    data_class=data_class,
                    subject_key=f"{entity_id}|{product_key}|{iso_year}-W{iso_week:02d}",
                    entity_id=entity_id,
                    entity_label=label,
                    product_key=product_key,
                    title=f"G‘ayrioddiy auksion ustamasi {uz_decimal(top[1], 1)}% — {label} · {product_key}",
                    start_date=min(dates),
                    end_date=max(dates),
                    direction="up",
                    observed={
                        "max_premium_pct": _r(top[1]),
                        "max_robust_z": _r(top[2]),
                        "deals_flagged": len(flagged),
                    },
                    threshold={
                        "min_premium_pct": min_premium,
                        "robust_z": zmin,
                        "min_deals": min_deals,
                        "rule": rules.tag(rid),
                    },
                    baseline={
                        "product_median_premium_pct": _r(med),
                        "product_robust_scale_pp": _r(scale),
                        "product_deals": len(items),
                    },
                    method="Ustama = 100 × (bitim narxi / boshlang‘ich narx − 1), bir manba qatoridagi bitim bo‘yicha; "
                    "robust z = (ustama − mahsulot medianasi) / (1,4826 × MAD).",
                    data_quality={"product_deals": len(items)},
                    alternatives=[
                        {
                            "explanation": "Raqobatli savdo (talab yuqori)",
                            "status": "unresolved",
                            "detail": "Ishtirokchilar soni va narx bosqichlari bu ma’lumotda yo‘q.",
                        },
                        {
                            "explanation": "Lot sifati yoki hajmi farqi",
                            "status": "unavailable",
                            "detail": "Lot tafsilotlari solishtirilmagan.",
                        },
                    ],
                    recommendation_uz="Auksion ustamasi g‘ayrioddiy: savdo ishtirokchilari, narx bosqichlari va "
                    "lot shartlarini tekshiring. " + LEAD_NOTE_UZ,
                    evidence_ids=[i for d, _, _ in flagged for i in d.observation_ids][:MAX_EVIDENCE],
                    priority_tier="low",
                    magnitude=top[1],
                )
            )
    return out
