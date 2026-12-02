"""market_shock_indicators: how broad each period's price moves are across sellers.

Per seller, the period median of the seller-posted start price (start_lr in ana.seller_week_returns, recomputed from
norm.deals so every scope filter applies). A seller is active in a period when it was observed in that period and the
one before. A period is market-wide when at least 60 % of at least 3 active sellers moved by min_move_pct or more in
the same direction; partial when at least 2 moved but fewer than 60 %; single when one seller moved."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from xray.contracts.analytics import AnalyticsContext, PriceMeasure, ShockIndicatorsRequest
from xray.contracts.results import AnalyticResult, QualityReport
from xray.contracts.results import ColumnRole as Role
from xray.contracts.results import ColumnType as Type
from xray.core.schemas import Eligibility
from xray.modules.screening.stats.common import (
    FREQ_LABEL,
    column,
    data_context,
    exchange_limitations,
    fact,
    now_utc,
    num,
    pct,
    product_info,
    scope_filters,
    single_product,
    source_ref,
    table,
)
from xray.modules.screening.stats.methods import SHOCK_BREADTH
from xray.modules.screening.stats.series import PeriodSeries, load_series

KIND = "screening.shock_indicators"
TITLE = "Narx siljishlari kengligi"
MARKET_WIDE_SHARE = 0.6
MIN_ACTIVE = 3
MIN_GROUP = 2


def classify(active: int, up: int, down: int) -> str:
    """market_wide_up | market_wide_down | partial_up | partial_down | single_up | single_down | none | insufficient"""
    if active < MIN_ACTIVE:
        return "insufficient"
    for count, direction in ((up, "up"), (down, "down")):
        if count / active >= MARKET_WIDE_SHARE:
            return f"market_wide_{direction}"
    if max(up, down) >= MIN_GROUP:
        return f"partial_{'up' if up >= down else 'down'}"
    if up == 1 and down == 0:
        return "single_up"
    if down == 1 and up == 0:
        return "single_down"
    if up or down:
        return "mixed"
    return "none"


CLASS_LABEL_UZ = {
    "market_wide_up": "Bozor bo‘yicha o‘sish",
    "market_wide_down": "Bozor bo‘yicha pasayish",
    "partial_up": "Qisman (guruhga xos) o‘sish",
    "partial_down": "Qisman (guruhga xos) pasayish",
    "single_up": "Yakka sotuvchi o‘sishi",
    "single_down": "Yakka sotuvchi pasayishi",
    "mixed": "Har xil yo‘nalishdagi yakka siljishlar",
    "none": "Sezilarli siljish yo‘q",
    "insufficient": "Faol sotuvchilar 3 tadan kam",
}


def seller_returns(series_list: list[PeriodSeries]) -> dict[Any, dict[str, float]]:
    """period -> {seller: log return} over adjacent periods only."""
    out: dict[Any, dict[str, float]] = {}
    for s in series_list:
        returns = s.log_returns()
        for i, period in enumerate(s.periods):
            if math.isfinite(returns[i]):
                out.setdefault(period, {})[str(s.seller_inn)] = float(returns[i])
    return out


def market_shock_indicators(ctx: AnalyticsContext, req: ShockIndicatorsRequest) -> AnalyticResult:
    product_key = single_product(req)
    context = data_context(ctx, req.dataset_id)
    info = product_info(ctx, req.dataset_id, product_key)
    limitations = exchange_limitations(context)
    limitations.append(
        "Mustaqillik tasdiqlanmagan: har STIR alohida sotuvchi sifatida sanaladi (bir egaga tegishli korxonalar "
        "kenglikni oshirib ko‘rsatishi mumkin)."
    )
    parameters = {
        "freq": req.freq.value,
        "measure": PriceMeasure.start_price.value,
        "min_move_pct": req.min_move_pct,
        "market_wide_share": MARKET_WIDE_SHARE,
        "min_active": MIN_ACTIVE,
    }

    def result(
        eligible: bool,
        reasons: list[str],
        tables: list[Any],
        facts: list[Any],
        quality: QualityReport,
        refs: list[Any],
    ) -> AnalyticResult:
        return AnalyticResult(
            kind=KIND,
            title_uz=TITLE + (f": {info.label_uz}" if info else ""),
            context=context,
            params=req.model_dump(mode="json"),
            eligibility=Eligibility(
                eligible=eligible, reasons=reasons, requirements=dict(SHOCK_BREADTH.prerequisites)
            ),
            tables=tables,
            facts=facts,
            quality=quality,
            method=SHOCK_BREADTH.info(parameters),
            source_refs=refs,
            computed_at=now_utc(),
        )

    if info is None:
        reason = f"«{product_key}» mahsulot kaliti «{req.dataset_id}» ma’lumotlar to‘plamida yo‘q."
        return result(False, [reason], [], [], QualityReport(limitations=limitations), [])

    series_list, dropped = load_series(
        ctx, req, product_key, req.freq, PriceMeasure.start_price, req.seller_inn, per_seller=True
    )
    by_period = seller_returns(series_list)
    threshold_up = math.log1p(req.min_move_pct / 100.0)
    threshold_down = math.log1p(-req.min_move_pct / 100.0)
    rows: list[list[Any]] = []
    counts: dict[str, int] = {}
    for period in sorted(by_period):
        moves = by_period[period]
        values = np.array(list(moves.values()))
        up_sellers = sorted(s for s, r in moves.items() if r >= threshold_up)
        down_sellers = sorted(s for s, r in moves.items() if r <= threshold_down)
        active = len(moves)
        label = classify(active, len(up_sellers), len(down_sellers))
        counts[label] = counts.get(label, 0) + 1
        movers = np.array([moves[s] for s in up_sellers + down_sellers])
        rows.append(
            [
                period,
                active,
                len(up_sellers),
                len(down_sellers),
                num(len(up_sellers) / active, 4) if active else None,
                num(len(down_sellers) / active, 4) if active else None,
                pct(float(np.median(values))) if values.size else None,
                pct(float(np.median(movers))) if movers.size else None,
                label,
                ", ".join(up_sellers + down_sellers),
            ]
        )
    evaluated = sum(1 for r in rows if r[8] != "insufficient")
    reasons = (
        []
        if evaluated
        else [
            f"Birorta davrda kamida {MIN_ACTIVE} ta faol sotuvchi (ketma-ket ikki {FREQ_LABEL[req.freq]}da kuzatilgan) yo‘q."
        ]
    )
    price_unit = info.price_unit_label
    cols = [
        column("period", Type.date, Role.dimension, "Davr boshlanishi"),
        column(
            "active_sellers",
            Type.integer,
            Role.measure,
            "Faol sotuvchilar",
            "ta",
            description="Shu va oldingi davrda boshlang‘ich narxi kuzatilgan sotuvchilar.",
        ),
        column("sellers_up", Type.integer, Role.measure, "O‘sgan sotuvchilar", "ta"),
        column("sellers_down", Type.integer, Role.measure, "Pasaygan sotuvchilar", "ta"),
        column("share_up", Type.number, Role.measure, "O‘sganlar ulushi", "ulush"),
        column("share_down", Type.number, Role.measure, "Pasayganlar ulushi", "ulush"),
        column("median_change_pct", Type.number, Role.measure, "Faol sotuvchilar o‘zgarishi medianasi", "%"),
        column("movers_median_pct", Type.number, Role.measure, "Siljiganlar o‘zgarishi medianasi", "%"),
        column(
            "classification",
            Type.string,
            Role.annotation,
            "Tasnif",
            description="; ".join(f"{k} — {v}" for k, v in CLASS_LABEL_UZ.items()),
        ),
        column("moving_sellers", Type.string, Role.identifier, "Siljigan sotuvchilar (STIR)"),
    ]
    observations = sum(s.observations for s in series_list)
    periods = sorted(by_period)
    facts = [
        fact("periods_evaluated", "Baholangan davrlar", evaluated, FREQ_LABEL[req.freq]),
        fact(
            "market_wide_periods",
            "Bozor bo‘yicha siljish davrlari",
            counts.get("market_wide_up", 0) + counts.get("market_wide_down", 0),
            "ta",
        ),
        fact(
            "partial_periods",
            "Qisman (guruhga xos) siljish davrlari",
            counts.get("partial_up", 0) + counts.get("partial_down", 0),
            "ta",
        ),
        fact(
            "single_periods",
            "Yakka sotuvchi siljishi davrlari",
            counts.get("single_up", 0) + counts.get("single_down", 0),
            "ta",
        ),
        fact("sellers", "Sotuvchilar", len(series_list), "ta"),
        fact("min_move_pct", "Siljish chegarasi", req.min_move_pct, "%"),
    ]
    quality = QualityReport(
        eligible_observations=observations,
        excluded_observations=dropped,
        exclusion_reasons={"non_positive_price": dropped} if dropped else {},
        coverage={"sellers": len(series_list), "periods": len(periods), "periods_evaluated": evaluated},
        limitations=limitations,
        warnings=[f"Narx birligi: {price_unit}."] if price_unit else [],
    )
    refs = [
        source_ref(
            context,
            filters=scope_filters(req),
            observation_ids=[],
            observation_count=observations,
            period_start=periods[0] if periods else None,
            period_end=periods[-1] if periods else None,
            method_id=SHOCK_BREADTH.method_id,
            method_version=SHOCK_BREADTH.version,
        )
    ]
    tables = [table("periods", "Davrlar bo‘yicha siljish kengligi", cols, rows)]
    return result(evaluated > 0, reasons, tables, facts, quality, refs)
