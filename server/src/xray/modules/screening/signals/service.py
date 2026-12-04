"""Service functions of this sub-package: fn(ctx: AnalyticsContext, req: <Request>) -> AnalyticResult.
Export every implemented service name in __all__ (see xray.contracts.analytics.SERVICES)."""

from __future__ import annotations

import math
import threading
from collections import OrderedDict
from datetime import timedelta
from typing import Any

import pandas as pd

from xray.contracts.analytics import AnalyticsContext, SynchronizationRequest
from xray.contracts.results import (
    MAX_OBSERVATION_IDS,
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
from xray.modules.screening.signals.analyses import repeated_parallel_movements, residual_correlation
from xray.modules.screening.signals.common import DatasetInfo, col, data_context, require_dataset, table
from xray.modules.screening.signals.exchange_sync import (
    EXPECTED_WINDOW_WEEKS,
    METHOD_ID,
    METHOD_VERSION,
    SyncEvent,
    detect_weekly_sync,
    exclusion_counts,
    valid_moves,
)
from xray.modules.screening.signals.grouping import (
    CLASSIFICATION_LABELS_UZ,
    CLASSIFICATIONS,
    GROUP_SPECIFIC,
    REASON_LABELS_UZ,
    Thresholds,
)
from xray.modules.screening.signals.methods import METHODS_BY_ID
from xray.modules.screening.signals.ownership import (
    NOT_VERIFIED,
    OwnershipView,
    build_view,
    fetch_links,
    links_fingerprint,
)
from xray.modules.screening.signals.series import RegistryWeeklySource

__all__ = ["price_synchronization", "repeated_parallel_movements", "residual_correlation"]

LIMITATION_WEEKLY = (
    "Haftalik ma’lumot bir haftada bir xil yo‘nalishda bo‘lgan siljishlarni ko‘rsatadi, bir vaqtda qilingan "
    "harakatlarni emas."
)
LIMITATION_SCREEN = (
    "Natija — tahlilchi uchun skrining yo‘nalishi. U til biriktirish yoki kelishuv isboti emas; ustuvorlik ehtimol "
    "emas."
)
LIMITATION_NOT_VERIFIED = (
    "Sotuvchilar mustaqilligi tasdiqlanmagan: tasdiqlangan egalik aloqalari (ref.ownership_links) topilmadi. "
    "Sotuvchilar nomlari o‘xshashligi bo‘yicha birlashtirilmaydi."
)
LIMITATION_MERGED = (
    "Tasdiqlangan egalik aloqasi bo‘lgan sotuvchilar bitta birlik sifatida hisoblandi (bitta ovoz). Qolgan "
    "sotuvchilar mustaqilligi tasdiqlanmagan."
)
LIMITATION_ONE_GROUP = (
    "Har mahsulot, hafta va yo‘nalish uchun bitta guruh chiqadi: ikkinchi, kichikroq guruh o‘tkazib yuborilishi "
    "mumkin (1-versiya cheklovi)."
)
LIMITATION_START = "O‘lchov — sotuvchi e’lon qilgan auksion boshlang‘ich narxi (start_price); bitim narxi uchun measure=unit_price."
LIMITATION_UNIT = "O‘lchov — amalga oshgan bitim narxi (unit_price), birlik normallashtirilgan."


def _thresholds(req: SynchronizationRequest) -> Thresholds:
    return Thresholds(
        min_move=req.min_move_pct,
        max_spread=req.max_spread_pp,
        min_group=req.min_group,
        min_control=req.min_control,
        min_gap=req.min_gap_pp,
    )


SYNC_CACHE_SIZE = 16
_sync_cache: OrderedDict[tuple[Any, ...], AnalyticResult] = OrderedDict()
_sync_lock = threading.Lock()


def clear_sync_cache() -> None:
    with _sync_lock:
        _sync_cache.clear()


def price_synchronization(ctx: AnalyticsContext, req: SynchronizationRequest) -> AnalyticResult:
    """The result of _compute_price_synchronization, cached (review R6: 24 s on uzex_registry_sample, reached by the
    route, the AI analyst and the hypotheses). It reads the snapshot, the request and the verified ownership links; the
    key holds the snapshot (id and file), the request and the links' fingerprint, so a repeat is the same result and
    a new or retracted link computes afresh. computed_at keeps the first computation's time. Each caller gets its own
    copy. Without a snapshot id, or when the links cannot be read, nothing is cached."""
    links = links_fingerprint(ctx)
    if not ctx.snapshot_id or links is None:
        return _compute_price_synchronization(ctx, req)
    key = (ctx.snapshot_id, str(getattr(ctx, "path", "")), req.model_dump_json(), links)
    with _sync_lock:
        hit = _sync_cache.get(key)
        if hit is not None:
            _sync_cache.move_to_end(key)
            return hit.model_copy(deep=True)
    out = _compute_price_synchronization(ctx, req)
    with _sync_lock:
        _sync_cache[key] = out.model_copy(deep=True)
        while len(_sync_cache) > SYNC_CACHE_SIZE:
            _sync_cache.popitem(last=False)
    return out


def _compute_price_synchronization(ctx: AnalyticsContext, req: SynchronizationRequest) -> AnalyticResult:
    """Same-week, same-direction moves by groups of sellers against an independent control (exchange registry)."""
    con = ctx.duck()
    info = require_dataset(con, req.dataset_id)
    thresholds = _thresholds(req)
    method = METHODS_BY_ID[METHOD_ID].model_copy(
        update={
            "parameters": {
                **METHODS_BY_ID[METHOD_ID].parameters,
                "min_move_pct": thresholds.min_move,
                "max_spread_pp": thresholds.max_spread,
                "min_group": thresholds.min_group,
                "min_control": thresholds.min_control,
                "min_gap_pp": thresholds.min_gap,
                "measure": req.measure.value,
            }
        }
    )
    params = req.model_dump(mode="json")
    if info.observation_kind != "executed_transactions":
        return _ineligible(
            ctx,
            info,
            params,
            method,
            [
                "Bu usul birja bitimlarining haftalik qatoriga mo‘ljallangan; chakana kuzatuvlar uchun "
                "retail_daily_sync usuli ishlatiladi."
            ],
        )
    known = _known_products(con, info.dataset_id, req.product_key)
    unknown = sorted(set(req.product_key) - set(known))
    if req.product_key and not known:
        return _ineligible(ctx, info, params, method, [f"Mahsulot kaliti topilmadi: {', '.join(unknown)}"])

    source = RegistryWeeklySource(con, info.dataset_id, req.measure.value, req.region_id)
    frame = source.weekly_moves(known if req.product_key else [], req.date_from, req.date_to)
    sellers = sorted(frame["seller_inn"].unique()) if not frame.empty else []
    links, warning = fetch_links(ctx, req.date_from, req.date_to)
    ownership = build_view(sellers, links, warning)
    events = detect_weekly_sync(frame, thresholds, ownership, date_from=req.date_from)
    if req.seller_inn:
        wanted = set(req.seller_inn)
        events = [e for e in events if wanted & {s for u in e.group.members for s in ownership.members(u)}]

    window = frame if req.date_from is None or frame.empty else frame[frame["week"] >= req.date_from]
    valid = (
        valid_moves(window.assign(unit=window["seller_inn"].map(ownership.unit)))
        if not window.empty
        else window
    )
    reasons = [f"Mahsulot kaliti topilmadi: {', '.join(unknown)}"] if unknown else []
    max_units = int(valid.groupby(["product_key", "week"])["unit"].nunique().max()) if not valid.empty else 0
    eligible = max_units >= thresholds.min_group
    if not eligible:
        reasons.append(
            f"Hech bir mahsulot va haftada {thresholds.min_group} ta sotuvchining ketma-ket haftalik o‘zgarishi yo‘q."
        )
    labels = _product_labels(con, info.dataset_id)
    evidence, evidence_count = _evidence_deal_ids(con, info.dataset_id, events, ownership)
    counts = {c: sum(1 for e in events if e.classification == c) for c in CLASSIFICATIONS}
    limitations = [
        LIMITATION_WEEKLY,
        LIMITATION_SCREEN,
        LIMITATION_MERGED if ownership.status != NOT_VERIFIED else LIMITATION_NOT_VERIFIED,
        LIMITATION_ONE_GROUP,
        LIMITATION_START if req.measure.value == "start_price" else LIMITATION_UNIT,
    ]
    coverages = [e.coverage for e in events]
    weeks = [e.week for e in events]
    return AnalyticResult(
        kind="screening.sync_events",
        title_uz="Sinxron narx o‘zgarishlari (birja, haftalik)",
        context=data_context(info, ctx.snapshot_id),
        params=params,
        eligibility=Eligibility(eligible=eligible, reasons=reasons, requirements=method.requirements),
        tables=[
            _events_table(events, labels, ownership),
            _members_table(events, valid, ownership),
            _ownership_table(ownership),
        ],
        facts=[
            Fact(name="events_total", label_uz="Topilgan guruhlar", value=len(events), unit="hodisa"),
            *[
                Fact(name=f"{c}_events", label_uz=CLASSIFICATION_LABELS_UZ[c], value=counts[c], unit="hodisa")
                for c in CLASSIFICATIONS
            ],
            Fact(
                name="products_screened",
                label_uz="Tekshirilgan mahsulotlar",
                value=int(valid["product_key"].nunique()) if not valid.empty else 0,
                unit="mahsulot",
            ),
            Fact(
                name="independence_status",
                label_uz="Sotuvchilar mustaqilligi",
                value=ownership.status,
                note="not_verified: tasdiqlangan egalik aloqasi topilmadi; related_merged: bog‘liq sotuvchilar "
                "bitta birlik sifatida hisoblandi.",
            ),
        ],
        quality=QualityReport(
            eligible_observations=len(valid),
            excluded_observations=len(window) - len(valid),
            exclusion_reasons=exclusion_counts(window) if not window.empty else {},
            coverage={
                "events_low_coverage": sum(1 for c in coverages if c < thresholds.min_coverage),
                "min_event_coverage": round(min(coverages), 4) if coverages else None,
                "min_coverage_required": thresholds.min_coverage,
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
                observation_ids=evidence[:MAX_OBSERVATION_IDS],
                observation_count=evidence_count,
                period_start=req.date_from or (min(weeks) if weeks else None),
                period_end=req.date_to or (max(weeks) if weeks else None),
                filters={
                    k: params[k] for k in ("product_key", "region_id", "seller_inn", "date_from", "date_to")
                },
                method_id=METHOD_ID,
                method_version=METHOD_VERSION,
            )
        ],
        computed_at=utcnow(),
    )


def _ineligible(
    ctx: AnalyticsContext, info: DatasetInfo, params: dict[str, Any], method: MethodInfo, reasons: list[str]
) -> AnalyticResult:
    return AnalyticResult(
        kind="screening.sync_events",
        title_uz="Sinxron narx o‘zgarishlari (birja, haftalik)",
        context=data_context(info, ctx.snapshot_id),
        params=params,
        eligibility=Eligibility(eligible=False, reasons=reasons, requirements=method.requirements),
        tables=[_events_table([], {}, build_view([], [], None)), _members_table([], pd.DataFrame(), None)],
        quality=QualityReport(limitations=[LIMITATION_WEEKLY, LIMITATION_SCREEN]),
        method=method,
        source_refs=[
            SourceRef(
                dataset_id=info.dataset_id,
                provenance=info.provenance,
                snapshot_id=ctx.snapshot_id,
                method_id=METHOD_ID,
                method_version=METHOD_VERSION,
            )
        ],
        computed_at=utcnow(),
    )


def _known_products(con: Any, dataset_id: str, product_keys: list[str]) -> list[str]:
    if not product_keys:
        return []
    rows = con.execute(
        f"SELECT product_key FROM norm.product_keys WHERE dataset_id = ? AND product_key IN "
        f"({', '.join('?' * len(product_keys))}) ORDER BY product_key",
        [dataset_id, *product_keys],
    ).fetchall()
    return [str(r[0]) for r in rows]


def _product_labels(con: Any, dataset_id: str) -> dict[str, str]:
    rows = con.execute(
        "SELECT product_key, label_uz FROM norm.product_keys WHERE dataset_id = ?", [dataset_id]
    )
    return {str(k): str(v) for k, v in rows.fetchall()}


def _evidence_deal_ids(
    con: Any, dataset_id: str, events: list[SyncEvent], ownership: OwnershipView
) -> tuple[list[str], int]:
    """Deal ids behind the group members' prices (both weeks of each move) for group-specific events."""
    ids: list[str] = []
    for event in events:
        if event.classification != GROUP_SPECIFIC:
            continue
        sellers = sorted({s for u in event.group.members for s in ownership.members(u)})
        rows = con.execute(
            f"SELECT deal_ids FROM ana.seller_week WHERE dataset_id = ? AND product_key = ? "
            f"AND week IN (?, ?) AND seller_inn IN ({', '.join('?' * len(sellers))}) ORDER BY seller_inn, week",
            [dataset_id, event.product_key, event.week, event.week - timedelta(weeks=1), *sellers],
        ).fetchall()
        for (deal_ids,) in rows:
            ids.extend(str(d) for d in deal_ids)
    unique = sorted(set(ids))
    return unique, len(unique)


def _fmt_reasons(reasons: tuple[str, ...]) -> str | None:
    return "; ".join(REASON_LABELS_UZ.get(r, r) for r in reasons) or None


def _events_table(events: list[SyncEvent], labels: dict[str, str], ownership: OwnershipView) -> ResultTable:
    columns = [
        col("product_key", ColumnType.string, ColumnRole.identifier, "Mahsulot kaliti"),
        col("product_label", ColumnType.string, ColumnRole.annotation, "Mahsulot"),
        col("week", ColumnType.date, ColumnRole.dimension, "Hafta (dushanba)"),
        col("direction", ColumnType.string, ColumnRole.dimension, "Yo‘nalish"),
        col("classification", ColumnType.string, ColumnRole.dimension, "Natija turi"),
        col("classification_uz", ColumnType.string, ColumnRole.annotation, "Natija"),
        col("reasons_uz", ColumnType.string, ColumnRole.annotation, "Sabab"),
        col("group_size", ColumnType.integer, ColumnRole.measure, "Guruhdagi birliklar", "birlik"),
        col("group_members", ColumnType.string, ColumnRole.identifier, "Guruh (INN)"),
        col("group_median_pct", ColumnType.number, ColumnRole.measure, "Guruh medianasi", "%"),
        col("group_spread_pp", ColumnType.number, ColumnRole.measure, "Guruh ichidagi farq", "foiz punkti"),
        col("control_size", ColumnType.integer, ColumnRole.measure, "Nazoratdagi birliklar", "birlik"),
        col("control_median_pct", ColumnType.number, ColumnRole.measure, "Nazorat medianasi", "%"),
        col(
            "d_pp",
            ColumnType.number,
            ColumnRole.measure,
            "Farq d",
            "foiz punkti",
            "Guruh medianasi − nazorat medianasi",
        ),
        col("coverage", ColumnType.number, ColumnRole.measure, "Qamrov", "ulush"),
        col("control_coverage", ColumnType.number, ColumnRole.measure, "Nazorat qamrovi", "ulush"),
        col("units_valid", ColumnType.integer, ColumnRole.measure, "Yaroqli juftli birliklar", "birlik"),
        col(
            "units_expected",
            ColumnType.integer,
            ColumnRole.measure,
            f"Kutilgan birliklar ({EXPECTED_WINDOW_WEEKS} hafta)",
            "birlik",
        ),
        col("market_wide", ColumnType.boolean, ColumnRole.annotation, "Bozor bo‘ylab siljish"),
        col("control_moved", ColumnType.boolean, ColumnRole.annotation, "Nazorat ham siljigan"),
        col("independence", ColumnType.string, ColumnRole.annotation, "Mustaqillik"),
    ]
    rows = [
        [
            e.product_key,
            labels.get(e.product_key, e.product_key),
            e.week,
            e.direction,
            e.classification,
            CLASSIFICATION_LABELS_UZ[e.classification],
            _fmt_reasons(e.assessment.reasons),
            len(e.group.members),
            ",".join(e.group.members),
            e.assessment.group_median,
            e.group.spread,
            len(e.control),
            e.assessment.control_median,
            e.assessment.d_pp,
            e.coverage,
            e.control_coverage,
            e.n_valid,
            e.n_expected,
            e.assessment.market_wide,
            e.assessment.control_moved,
            ownership.status,
        ]
        for e in events
    ]
    return table("events", "Guruhlar va ularning nazorat bilan farqi", columns, rows)


def _members_table(
    events: list[SyncEvent], valid: pd.DataFrame, ownership: OwnershipView | None
) -> ResultTable:
    columns = [
        col("product_key", ColumnType.string, ColumnRole.identifier, "Mahsulot kaliti"),
        col("week", ColumnType.date, ColumnRole.dimension, "Hafta (dushanba)"),
        col("direction", ColumnType.string, ColumnRole.dimension, "Yo‘nalish"),
        col("role", ColumnType.string, ColumnRole.dimension, "Roli (guruh yoki nazorat)"),
        col("unit_id", ColumnType.string, ColumnRole.identifier, "Birlik"),
        col("seller_inn", ColumnType.string, ColumnRole.identifier, "Sotuvchi INN"),
        col("r_pct", ColumnType.number, ColumnRole.measure, "Haftalik o‘zgarish r", "%"),
        col("price_before", ColumnType.number, ColumnRole.measure, "Oldingi hafta narxi", "so‘m/birlik"),
        col("price_after", ColumnType.number, ColumnRole.measure, "Shu hafta narxi", "so‘m/birlik"),
        col("deals", ColumnType.integer, ColumnRole.measure, "Shu hafta bitimlari", "bitim"),
    ]
    rows: list[list[Any]] = []
    if events and ownership is not None and not valid.empty:
        indexed = valid.set_index(["product_key", "week", "seller_inn"]).sort_index()
        for e in events:
            for role, units in (("group", e.group.members), ("control", e.control)):
                for unit in units:
                    for inn in ownership.members(unit):
                        key = (e.product_key, e.week, inn)
                        if key not in indexed.index:
                            continue
                        row = indexed.loc[key]
                        rows.append(
                            [
                                e.product_key,
                                e.week,
                                e.direction,
                                role,
                                unit,
                                inn,
                                float(row["r"]),
                                _num(row["price_before"]),
                                _num(row["price_after"]),
                                int(row["deals"]),
                            ]
                        )
    return table("members", "Guruh va nazorat a’zolarining o‘zgarishlari", columns, rows)


def _ownership_table(ownership: OwnershipView) -> ResultTable:
    columns = [
        col("parent_inn", ColumnType.string, ColumnRole.identifier, "Ega (INN)"),
        col("child_inn", ColumnType.string, ColumnRole.identifier, "Bog‘liq korxona (INN)"),
        col("kind", ColumnType.string, ColumnRole.annotation, "Aloqa turi"),
    ]
    return table(
        "ownership_links",
        "Hisobga olingan tasdiqlangan egalik aloqalari",
        columns,
        [list(r) for r in ownership.links],
    )


def _num(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None
