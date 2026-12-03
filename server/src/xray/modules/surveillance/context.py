"""GET /surveillance/episode-context (directive 09 §7): a suspicious price episode with its investigation context already
resolved, so the matrix opens a case without the analyst rebuilding it.

Everything comes from the computation the matrix and the enterprise series use (service.series_view): the episode,
the benchmark the engine compared it with (detectors.Benchmark.change over before_date..end_date, the same call the
persistent and deviation rules make), the matrix cells of the period (missing trading days stay missing, nothing is
filled in), the stored source file and line of every observation, and the signals on the series inside the episode's
period. A case that already holds one of those signals is named only if the user may see it (the caller decides);
otherwise the response carries a CaseCreate draft scoped to the seller, product, dataset, period and data class."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from xray.contracts.investigations import CaseCreate
from xray.contracts.surveillance import (
    CaseRef,
    EpisodeBenchmark,
    EpisodeContext,
    EpisodeContextQuery,
    ObservationSource,
)
from xray.core.errors import NotFound
from xray.core.schemas import OBSERVED_FAMILY
from xray.modules.surveillance import service
from xray.modules.surveillance.engine import RateTable
from xray.modules.surveillance.rules import RuleSet, uz_decimal

BENCHMARK_METHOD_UZ = (
    "Shu ma’lumotlar to‘plamidagi taqqoslanadigan qatorlar (bir xil mahsulot kaliti, narx turi, birlik, bozor va "
    "shartnoma turi; birjadan tashqarida bir xil hudud) narxining epizod boshidan oldingi kundan oxirigacha "
    "o‘zgarishi medianasi. Sub’ektning o‘zi va tasdiqlangan bir egadagi qatorlari kiritilmaydi."
)
LIMIT_LEAD = "Signal va epizod — tahlilchi uchun yo‘llanma; qoidabuzarlik xulosasi emas."
LIMIT_NOT_STORED = (
    "Bu epizod oxirgi saqlangan kuzatuv hisobida yo‘q: signallar identifikatorsiz, tekshiruvga bog‘lanmaydi. "
    "Signallar bilan tekshiruv ochish uchun avval kuzatuv hisobini ishga tushiring."
)
DRAFT_SIGNALS = 50  # CaseCreate.signal_ids holds at most this many


def _limit_draft(total: int) -> str:
    return (
        f"Epizodda {total} ta saqlangan signal bor; tekshiruv qoralamasiga birinchi {DRAFT_SIGNALS} tasi kiritildi. "
        "Qolganini tekshiruv ochilgandan keyin bog‘lang."
    )


LIMIT_NOT_OBSERVED = (
    "Ma’lumot kuzatilgan sinfga kirmaydi: natijalar haqiqiy korxonalar yoki bozor haqida dalil emas."
)


def _benchmark(v: service.SeriesView, before: Any, end: Any, subject_pct: float) -> EpisodeBenchmark:
    b = v.benchmark.change(v.series, before, end)
    return EpisodeBenchmark(
        members=b.members,
        required=b.required,
        median_pct=b.median_pct,
        subject_pct=subject_pct,
        deviation_pp=None if b.median_pct is None else subject_pct - b.median_pct,
        series_keys=list(b.member_keys),
        method_uz=BENCHMARK_METHOD_UZ,
    )


def _sources(con: Any, dataset_id: str, observation_ids: list[str]) -> list[ObservationSource]:
    if not observation_ids:
        return []
    rows = con.execute(
        "SELECT o.observation_id, f.name, f.sha256, o._line FROM obs.price_observations o "
        "LEFT JOIN meta.source_files f ON f.file_id = o._file_id "
        "WHERE o.dataset_id = ? AND o.observation_id IN (SELECT unnest(?::VARCHAR[]))",
        [dataset_id, observation_ids],
    ).fetchall()
    found = {str(r[0]): r for r in rows}
    return [
        ObservationSource(
            observation_id=i,
            file_name=found[i][1] if i in found else None,
            file_sha256=found[i][2] if i in found else None,
            line=int(found[i][3]) if i in found and found[i][3] is not None else None,
        )
        for i in observation_ids
    ]


def _title(label: str, spec: str, start: Any, end: Any) -> str:
    what = f"{label} — {spec}" if spec else label
    return f"{what}: narx o‘sishi {start:%d.%m.%Y}–{end:%d.%m.%Y}"[:200]


def episode_context(
    con: Any,
    snapshot_id: str,
    q: EpisodeContextQuery,
    rules: RuleSet,
    rates: RateTable,
    *,
    resolve_ids: Callable[[list[str], list[str]], tuple[dict[str, str], dict[str, str]]] | None,
    find_case: Callable[[list[str]], CaseRef | None],
) -> EpisodeContext:
    v = service.series_view(
        con, q.dataset_id, q.entity_id, q.product_key, q.price_type, rules, rates, resolve_ids, q.series_key
    )
    found = [
        (span, e)
        for span, e in zip(v.result.episodes, v.episodes, strict=True)
        if e.episode_key == q.episode_key
    ]
    if not found:
        raise NotFound(
            "Epizod bu qatorning joriy hisobida topilmadi (qoidalar yoki ma’lumot o‘zgargan bo‘lishi mumkin).",
            code="episode_not_found",
        )
    span, episode = found[0]  # the key hashes the series key and the start date, so at most one matches
    cells = [c for c in v.points if span.before_date <= c.date <= span.end_date]
    observation_ids = list(dict.fromkeys(i for c in cells for i in c.observation_ids))
    signals = [
        s
        for s in v.signals
        if s.series_key == episode.series_key
        and episode.start_date <= s.start_date
        and s.end_date <= episode.end_date
    ]
    stored = (
        episode.signal_ids
    )  # the latest run's ids of these signals (service.episode_signal_ids); none if not stored
    benchmark = _benchmark(v, span.before_date, span.end_date, episode.cumulative_pct)
    data_class = v.meta.provenance
    median = (
        f"taqqoslash medianasi {uz_decimal(benchmark.median_pct)}% ({benchmark.members} ta qator)"
        if benchmark.median_pct is not None
        else f"taqqoslash guruhi yetarli emas ({benchmark.members} ta qator, kamida {benchmark.required} ta kerak)"
    )
    summary = (
        f"Kuzatuv epizodi {episode.episode_key}: {episode.start_date:%d.%m.%Y}–{episode.end_date:%d.%m.%Y}, "
        f"{episode.increases} marta o‘sish, jami {uz_decimal(episode.cumulative_pct)}% "
        f"({episode.before_price} → {episode.end_price} {v.series.price_unit_label}); {median}. "
        f"Ma’lumotlar to‘plami {v.meta.dataset_id}, snapshot {snapshot_id}."
    )
    limitations = [LIMIT_LEAD]
    if signals and not stored:
        limitations.append(LIMIT_NOT_STORED)
    if len(stored) > DRAFT_SIGNALS:
        limitations.append(_limit_draft(len(stored)))
    if data_class.value not in OBSERVED_FAMILY:
        limitations.append(LIMIT_NOT_OBSERVED)
    return EpisodeContext(
        context=service.data_context(v.meta, snapshot_id),
        episode=episode,
        entity_label=v.series.entity_label,
        owner_id=v.series.owner_id,
        owner_verified=v.series.owner_verified,
        spec_label=v.series.spec_label,
        price_unit_label=v.series.price_unit_label,
        frequency=v.series.frequency,
        region_id=v.series.key.region_id,
        benchmark=benchmark,
        cells=cells,
        sources=_sources(con, v.meta.dataset_id, observation_ids),
        signals=signals,
        open_case=find_case([s.signal_key for s in signals]) if signals else None,
        case_draft=CaseCreate(
            title=_title(v.series.entity_label, v.series.spec_label, episode.start_date, episode.end_date),
            summary=summary,
            signal_ids=stored[:DRAFT_SIGNALS],
            dataset_id=v.meta.dataset_id,
            product_key=v.series.key.product_key,
            region_id=v.series.key.region_id,
            period_start=episode.start_date,
            period_end=episode.end_date,
            data_class=data_class,
            entity_ids=[q.entity_id],
        ),
        limitations=limitations,
    )
