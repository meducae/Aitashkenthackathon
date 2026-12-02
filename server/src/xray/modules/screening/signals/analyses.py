"""Contract services residual_correlation and repeated_parallel_movements (exchange registry, weekly).

Both read the same weekly seller series as price_synchronization (RegistryWeeklySource over ana.seller_week_returns)
and the same verified ownership view; both return AnalyticResult with the dataset's DataContext."""

from __future__ import annotations

from typing import Any

import pandas as pd

from xray.contracts.analytics import AnalyticsContext, ParallelMovementsRequest, ResidualCorrelationRequest
from xray.contracts.results import (
    AnalyticResult,
    ColumnRole,
    ColumnType,
    Fact,
    MethodInfo,
    QualityReport,
    ResultTable,
    SourceRef,
)
from xray.core.schemas import Eligibility
from xray.core.timeutil import utcnow
from xray.modules.screening.signals import parallel, residual
from xray.modules.screening.signals.common import DatasetInfo, col, data_context, require_dataset, table
from xray.modules.screening.signals.exchange_sync import detect_weekly_sync
from xray.modules.screening.signals.grouping import Thresholds
from xray.modules.screening.signals.methods import METHODS_BY_ID
from xray.modules.screening.signals.ownership import NOT_VERIFIED, OwnershipView, build_view, fetch_links
from xray.modules.screening.signals.series import RegistryWeeklySource

LIMITATION_SCREEN = (
    "Natija — tahlilchi uchun skrining yo‘nalishi. U til biriktirish yoki kelishuv isboti emas; ustuvorlik ehtimol "
    "emas."
)
LIMITATION_SIMILARITY = (
    "Qoldiq harakatlar o‘xshashligi statistik ko‘rsatkich: u sotuvchilar o‘rtasidagi aloqa yoki kelishuvni "
    "ko‘rsatmaydi."
)
LIMITATION_NOT_VERIFIED = (
    "Sotuvchilar mustaqilligi tasdiqlanmagan: tasdiqlangan egalik aloqalari topilmadi. Nomlar o‘xshashligi bo‘yicha "
    "birlashtirilmaydi."
)
LIMITATION_MERGED = "Tasdiqlangan egalik aloqasi bo‘lgan sotuvchilar bitta birlik sifatida hisoblandi."
LIMITATION_WEEKLY = "Haftalik ma’lumot: bir haftadagi bir yo‘nalishdagi siljish, bir vaqtdagi harakat emas."


def _ineligible(
    ctx: AnalyticsContext,
    info: DatasetInfo,
    kind: str,
    title: str,
    params: dict[str, Any],
    method: MethodInfo,
    reasons: list[str],
    tables: list[ResultTable],
) -> AnalyticResult:
    return AnalyticResult(
        kind=kind,
        title_uz=title,
        context=data_context(info, ctx.snapshot_id),
        params=params,
        eligibility=Eligibility(eligible=False, reasons=reasons, requirements=method.requirements),
        tables=tables,
        quality=QualityReport(limitations=[LIMITATION_SCREEN]),
        method=method,
        source_refs=[
            SourceRef(
                dataset_id=info.dataset_id,
                provenance=info.provenance,
                snapshot_id=ctx.snapshot_id,
                method_id=method.method_id,
                method_version=method.version,
            )
        ],
        computed_at=utcnow(),
    )


def _weekly(
    ctx: AnalyticsContext, req: ResidualCorrelationRequest | ParallelMovementsRequest
) -> tuple[DatasetInfo, pd.DataFrame, OwnershipView, list[str], list[str]]:
    con = ctx.duck()
    info = require_dataset(con, req.dataset_id)
    known: list[str] = []
    if req.product_key:
        rows = con.execute(
            f"SELECT product_key FROM norm.product_keys WHERE dataset_id = ? AND product_key IN "
            f"({', '.join('?' * len(req.product_key))}) ORDER BY product_key",
            [info.dataset_id, *req.product_key],
        ).fetchall()
        known = [str(r[0]) for r in rows]
    unknown = sorted(set(req.product_key) - set(known))
    if info.observation_kind != "executed_transactions" or (req.product_key and not known):
        return info, pd.DataFrame(), build_view([], [], None), known, unknown
    frame = RegistryWeeklySource(con, info.dataset_id, req.measure.value, req.region_id).weekly_moves(
        known, req.date_from, req.date_to
    )
    sellers = sorted(frame["seller_inn"].unique()) if not frame.empty else []
    links, warning = fetch_links(ctx, req.date_from, req.date_to)
    return info, frame, build_view(sellers, links, warning), known, unknown


def _labels(ctx: AnalyticsContext, dataset_id: str) -> dict[str, str]:
    rows = ctx.duck().execute(
        "SELECT product_key, label_uz FROM norm.product_keys WHERE dataset_id = ?", [dataset_id]
    )
    return {str(k): str(v) for k, v in rows.fetchall()}


def _seller_filter(units: tuple[str, ...] | list[str], wanted: set[str], ownership: OwnershipView) -> bool:
    return not wanted or bool(wanted & {s for u in units for s in ownership.members(u)})


# --------------------------------------------------------------------------------------------- residual correlation

PAIR_COLUMNS = [
    col("product_key", ColumnType.string, ColumnRole.identifier, "Mahsulot kaliti"),
    col("product_label", ColumnType.string, ColumnRole.annotation, "Mahsulot"),
    col("unit_a", ColumnType.string, ColumnRole.identifier, "Birlik A"),
    col("unit_b", ColumnType.string, ColumnRole.identifier, "Birlik B"),
    col("sellers_a", ColumnType.string, ColumnRole.identifier, "A sotuvchilari (INN)"),
    col("sellers_b", ColumnType.string, ColumnRole.identifier, "B sotuvchilari (INN)"),
    col("overlap_weeks", ColumnType.integer, ColumnRole.measure, "Umumiy haftalar", "hafta"),
    col("first_week", ColumnType.date, ColumnRole.dimension, "Birinchi umumiy hafta"),
    col("last_week", ColumnType.date, ColumnRole.dimension, "Oxirgi umumiy hafta"),
    col("rho", ColumnType.number, ColumnRole.measure, "Qoldiqlar korrelyatsiyasi ρ", None, "Pearson"),
    col("p_exact", ColumnType.number, ColumnRole.measure, "p (siljishlar orasidagi aniq o‘rin)", None),
    col(
        "p_value",
        ColumnType.number,
        ColumnRole.measure,
        "p (siljish nolli taqsimoti, normal yaqinlashuv)",
        None,
    ),
    col("q_value", ColumnType.number, ColumnRole.measure, "q (BH, mahsulot ichida)", None),
    col("rho_without_influential", ColumnType.number, ColumnRole.measure, "ρ eng ta’sirli 2 haftasiz", None),
    col("influential_weeks", ColumnType.string, ColumnRole.annotation, "Eng ta’sirli haftalar"),
    col("shifts", ColumnType.integer, ColumnRole.annotation, "Siljishlar soni"),
    col("flagged", ColumnType.boolean, ColumnRole.annotation, "Belgilangan (q ≤ fdr, ρ > 0, aniq p ≤ fdr)"),
]


def residual_correlation(ctx: AnalyticsContext, req: ResidualCorrelationRequest) -> AnalyticResult:
    """Seller-pair co-movement after removing the weekly market move; circular-shift test with FDR per product."""
    base = METHODS_BY_ID[residual.METHOD_ID]
    method = base.model_copy(
        update={
            "parameters": {
                **base.parameters,
                "min_overlap": req.min_overlap,
                "permutations": req.permutations,
                "fdr": req.fdr,
                "measure": req.measure.value,
            }
        }
    )
    params = req.model_dump(mode="json")
    kind, title = "screening.residual_correlation", "Qoldiq harakatlar o‘xshashligi (birja, haftalik)"
    info, frame, ownership, known, unknown = _weekly(ctx, req)
    if info.observation_kind != "executed_transactions":
        reason = "Bu usul birja bitimlarining haftalik qatoriga mo‘ljallangan."
        return _ineligible(
            ctx, info, kind, title, params, method, [reason], [table("pairs", "Juftlar", PAIR_COLUMNS, [])]
        )
    if req.product_key and not known:
        reason = f"Mahsulot kaliti topilmadi: {', '.join(unknown)}"
        return _ineligible(
            ctx, info, kind, title, params, method, [reason], [table("pairs", "Juftlar", PAIR_COLUMNS, [])]
        )
    if req.date_from is not None and not frame.empty:
        frame = frame[frame["week"] >= req.date_from]
    out = residual.residual_pairs(
        frame, ownership, min_overlap=req.min_overlap, permutations=req.permutations, fdr=req.fdr
    )
    wanted = set(req.seller_inn)
    pairs = [p for p in out.pairs if _seller_filter((p.unit_a, p.unit_b), wanted, ownership)]
    labels = _labels(ctx, info.dataset_id)
    rows = [
        [
            p.product_key,
            labels.get(p.product_key, p.product_key),
            p.unit_a,
            p.unit_b,
            ",".join(ownership.members(p.unit_a)),
            ",".join(ownership.members(p.unit_b)),
            p.overlap,
            p.first_week,
            p.last_week,
            p.rho,
            p.p_exact,
            p.p_value,
            p.q_value,
            p.rho_without_influential,
            ",".join(str(w) for w in p.influential_weeks),
            p.shifts,
            p.flagged,
        ]
        for p in pairs
    ]
    flagged = sum(1 for p in pairs if p.flagged)
    min_p = min((1.0 / (p.shifts + 1) for p in pairs), default=None)
    reasons = [f"Mahsulot kaliti topilmadi: {', '.join(unknown)}"] if unknown else []
    if not pairs:
        reasons.append(f"Kamida {req.min_overlap} umumiy haftasi bo‘lgan birliklar jufti topilmadi.")
    limitations = [
        LIMITATION_SIMILARITY,
        LIMITATION_SCREEN,
        LIMITATION_WEEKLY,
        LIMITATION_MERGED if ownership.status != NOT_VERIFIED else LIMITATION_NOT_VERIFIED,
        "Bozor harakati — o‘sha haftadagi barcha birliklar o‘zgarishlarining medianasi (juftlik ham kiradi); "
        f"{residual.MIN_MARKET_UNITS} tadan kam birlikli haftalar chiqarildi.",
        "Aniq p (siljishlar orasidagi o‘rin) 1 / (siljishlar + 1) dan kichik bo‘lmaydi; ko‘p juftni solishtirish "
        "uchun BH siljish nolli taqsimotining normal yaqinlashuvidagi p ga qo‘llanadi, belgilash uchun aniq p ham "
        "fdr dan oshmasligi kerak.",
    ]
    if out.capped_units:
        limitations.append(
            "Mahsulotdagi birliklar chegaradan oshdi; eng ko‘p haftali "
            f"{residual.MAX_UNITS_PER_PRODUCT} tasi tekshirildi: "
            + ", ".join(f"{k}: {v} ta chiqarildi" for k, v in sorted(out.capped_units.items()))
        )
    weeks = list(out.residuals["week"]) if not out.residuals.empty else []
    return AnalyticResult(
        kind=kind,
        title_uz=title,
        context=data_context(info, ctx.snapshot_id),
        params=params,
        eligibility=Eligibility(eligible=bool(pairs), reasons=reasons, requirements=method.requirements),
        tables=[table("pairs", "Birlik juftlari: qoldiqlar korrelyatsiyasi", PAIR_COLUMNS, rows)],
        facts=[
            Fact(name="pairs_tested", label_uz="Tekshirilgan juftlar", value=len(pairs), unit="juft"),
            Fact(name="pairs_flagged", label_uz="Belgilangan juftlar", value=flagged, unit="juft"),
            Fact(
                name="products_screened",
                label_uz="Tekshirilgan mahsulotlar",
                value=int(out.residuals["product_key"].nunique()) if not out.residuals.empty else 0,
                unit="mahsulot",
            ),
            Fact(name="min_attainable_p", label_uz="Eng kichik erishiladigan p", value=min_p),
            Fact(name="independence_status", label_uz="Sotuvchilar mustaqilligi", value=ownership.status),
        ],
        quality=QualityReport(
            eligible_observations=len(out.residuals),
            excluded_observations=out.dropped_weeks,
            exclusion_reasons={
                k: v
                for k, v in {
                    "weeks_without_market_move": out.dropped_weeks,
                    "pairs_below_min_overlap": out.short_pairs,
                    "pairs_constant_residual": out.constant_pairs,
                }.items()
                if v
            },
            limitations=limitations,
            warnings=[ownership.warning] if ownership.warning else [],
        ),
        method=method,
        source_refs=[
            SourceRef(
                dataset_id=info.dataset_id,
                provenance=info.provenance,
                snapshot_id=ctx.snapshot_id,
                table="ana.seller_week_returns",
                observation_count=len(out.residuals),
                period_start=req.date_from or (min(weeks) if weeks else None),
                period_end=req.date_to or (max(weeks) if weeks else None),
                filters={
                    k: params[k] for k in ("product_key", "region_id", "seller_inn", "date_from", "date_to")
                },
                method_id=residual.METHOD_ID,
                method_version=residual.METHOD_VERSION,
            )
        ],
        computed_at=utcnow(),
    )


# ------------------------------------------------------------------------------------- repeated parallel movements

EPISODE_COLUMNS = [
    col("episode_id", ColumnType.integer, ColumnRole.identifier, "Epizod"),
    col("product_key", ColumnType.string, ColumnRole.identifier, "Mahsulot kaliti"),
    col("product_label", ColumnType.string, ColumnRole.annotation, "Mahsulot"),
    col("direction", ColumnType.string, ColumnRole.dimension, "Yo‘nalish"),
    col("start_week", ColumnType.date, ColumnRole.dimension, "Boshlanish haftasi"),
    col("end_week", ColumnType.date, ColumnRole.dimension, "Tugash haftasi"),
    col("weeks", ColumnType.integer, ColumnRole.measure, "Haftalar", "hafta"),
    col("units", ColumnType.string, ColumnRole.identifier, "Birliklar"),
    col("selected_week", ColumnType.date, ColumnRole.dimension, "Tanlangan hafta (eng katta |d|)"),
    col("d_pp", ColumnType.number, ColumnRole.measure, "Farq d (tanlangan hafta)", "foiz punkti"),
    col("repeats_episode", ColumnType.integer, ColumnRole.annotation, "Takrorlangan epizod"),
    col("chain_position", ColumnType.integer, ColumnRole.measure, "Zanjirdagi o‘rni"),
    col("shared_units", ColumnType.string, ColumnRole.identifier, "Umumiy birliklar"),
    col("quiet_weeks", ColumnType.string, ColumnRole.annotation, "Kuzatilgan signalsiz haftalar"),
]


def repeated_parallel_movements(ctx: AnalyticsContext, req: ParallelMovementsRequest) -> AnalyticResult:
    """Episodes of group-specific moves and their repetition with an observed non-signal week between."""
    base = METHODS_BY_ID[parallel.METHOD_ID]
    thresholds = Thresholds(
        min_move=req.min_move_pct,
        max_spread=req.max_spread_pp,
        min_group=req.min_group,
        min_control=req.min_control,
        min_gap=req.min_gap_pp,
    )
    method = base.model_copy(
        update={
            "parameters": {
                **base.parameters,
                "min_move_pct": thresholds.min_move,
                "max_spread_pp": thresholds.max_spread,
                "min_group": thresholds.min_group,
                "min_control": thresholds.min_control,
                "min_gap_pp": thresholds.min_gap,
                "repeat_window_weeks": req.repeat_window_weeks,
                "measure": req.measure.value,
            }
        }
    )
    params = req.model_dump(mode="json")
    kind, title = "screening.parallel_movements", "Takroriy parallel siljishlar (birja, haftalik)"
    empty = [table("episodes", "Epizodlar", EPISODE_COLUMNS, [])]
    info, frame, ownership, known, unknown = _weekly(ctx, req)
    if info.observation_kind != "executed_transactions":
        reason = "Bu usul birja bitimlarining haftalik qatoriga mo‘ljallangan."
        return _ineligible(ctx, info, kind, title, params, method, [reason], empty)
    if req.product_key and not known:
        return _ineligible(
            ctx,
            info,
            kind,
            title,
            params,
            method,
            [f"Mahsulot kaliti topilmadi: {', '.join(unknown)}"],
            empty,
        )
    events = detect_weekly_sync(frame, thresholds, ownership, date_from=req.date_from)
    episodes = parallel.build_episodes(events, thresholds)
    parallel.link_repetitions(episodes, events, frame, ownership, thresholds, req.repeat_window_weeks)
    wanted = set(req.seller_inn)
    episodes = [e for e in episodes if _seller_filter(e.units, wanted, ownership)]
    labels = _labels(ctx, info.dataset_id)
    rows = [
        [
            e.episode_id,
            e.product_key,
            labels.get(e.product_key, e.product_key),
            e.direction,
            e.start,
            e.end,
            len(e.events),
            ",".join(e.units),
            e.selected.week,
            e.selected.assessment.d_pp,
            e.repeats,
            e.chain_position,
            ",".join(e.shared_units) or None,
            ",".join(w.isoformat() for w in e.quiet_weeks) or None,
        ]
        for e in episodes
    ]
    repeated = sum(1 for e in episodes if e.repeated)
    reasons = [f"Mahsulot kaliti topilmadi: {', '.join(unknown)}"] if unknown else []
    if not episodes:
        reasons.append("Guruhga xos siljish epizodi topilmadi.")
    weeks = [e.start for e in episodes] + [e.end for e in episodes]
    return AnalyticResult(
        kind=kind,
        title_uz=title,
        context=data_context(info, ctx.snapshot_id),
        params=params,
        eligibility=Eligibility(eligible=bool(episodes), reasons=reasons, requirements=method.requirements),
        tables=[table("episodes", "Guruhga xos siljish epizodlari va takrorlanishi", EPISODE_COLUMNS, rows)],
        facts=[
            Fact(name="episodes_total", label_uz="Epizodlar", value=len(episodes), unit="epizod"),
            Fact(name="repeated_episodes", label_uz="Takrorlangan epizodlar", value=repeated, unit="epizod"),
            Fact(
                name="events_screened",
                label_uz="Haftalik guruhlar (barcha turdagi)",
                value=len(events),
                unit="hodisa",
            ),
            Fact(name="independence_status", label_uz="Sotuvchilar mustaqilligi", value=ownership.status),
        ],
        quality=QualityReport(
            eligible_observations=len(frame),
            limitations=[
                LIMITATION_SCREEN,
                LIMITATION_WEEKLY,
                LIMITATION_MERGED if ownership.status != NOT_VERIFIED else LIMITATION_NOT_VERIFIED,
                "Takrorlanish uchun epizodlar orasida kamida bitta kuzatilgan signalsiz hafta kerak; faqat "
                "ma’lumot yo‘q haftalar takrorlanish hisoblanmaydi.",
            ],
            warnings=[ownership.warning] if ownership.warning else [],
        ),
        method=method,
        source_refs=[
            SourceRef(
                dataset_id=info.dataset_id,
                provenance=info.provenance,
                snapshot_id=ctx.snapshot_id,
                table="ana.seller_week_returns",
                observation_count=len(frame),
                period_start=req.date_from or (min(weeks) if weeks else None),
                period_end=req.date_to or (max(weeks) if weeks else None),
                filters={
                    k: params[k] for k in ("product_key", "region_id", "seller_inn", "date_from", "date_to")
                },
                method_id=parallel.METHOD_ID,
                method_version=parallel.METHOD_VERSION,
            )
        ],
        computed_at=utcnow(),
    )
