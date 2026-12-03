"""detect_anomalies: robust outliers in the log returns of a market or seller price series.

The series is the period median price of one product_key (the market), or of each requested seller separately. All
three methods work on log returns between adjacent calendar periods, never on the trending price level."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from xray.contracts.analytics import AnalyticsContext, AnomalyRequest
from xray.contracts.results import AnalyticResult, QualityReport, ResultColumn
from xray.contracts.results import ColumnRole as Role
from xray.contracts.results import ColumnType as Type
from xray.core.schemas import Eligibility
from xray.modules.screening.stats import robust
from xray.modules.screening.stats.common import (
    FREQ_LABEL,
    MEASURE_LABEL,
    RELIABILITY_LABEL,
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
    thin_period_warning,
)
from xray.modules.screening.stats.methods import IQR, ROBUST_Z, ROLLING_MAD, MethodSpec
from xray.modules.screening.stats.series import PeriodSeries, load_series

KIND = "screening.anomalies"
TITLE = "Narx qatoridagi g‘ayrioddiy o‘zgarishlar"
SPECS: dict[str, MethodSpec] = {"robust_z": ROBUST_Z, "iqr": IQR, "rolling_mad": ROLLING_MAD}
DEAL_IDS_PER_FLAG = 20


def _evaluate(series: PeriodSeries, req: AnomalyRequest) -> tuple[np.ndarray, robust.ReturnFlags]:
    returns = series.log_returns()
    if req.method == "robust_z":
        return returns, robust.robust_z_flags(returns, req.threshold)
    if req.method == "iqr":
        return returns, robust.iqr_flags(returns, req.threshold)
    return returns, robust.rolling_mad_flags(returns, series.index, req.window, req.threshold)


def _name(series: PeriodSeries) -> str:
    return f"sotuvchi {series.seller_inn}" if series.seller_inn else "bozor qatori"


def _not_evaluable_reason(series: PeriodSeries, returns: np.ndarray, req: AnomalyRequest) -> str:
    if len(series) == 0:
        return f"{_name(series)}: tanlangan doirada narxi musbat bitim yo‘q."
    valid = int(np.isfinite(returns).sum())
    if req.method == "rolling_mad":
        needed = robust.min_window_returns(req.window)
        return (
            f"{_name(series)}: {len(series)} davr, {valid} ta ketma-ket o‘zgarish; birorta davrning oldingi "
            f"{req.window} {FREQ_LABEL[req.freq]}lik oynasida kamida {needed} ta yaroqli o‘zgarish yo‘q."
        )
    return (
        f"{_name(series)}: {valid} ta ketma-ket o‘zgarish bor; mediana va MAD uchun kamida "
        f"{robust.MIN_GLOBAL_RETURNS} ta kerak."
    )


def _columns(price_unit: str) -> tuple[list[ResultColumn], list[ResultColumn]]:
    period = column("period", Type.date, Role.dimension, "Davr boshlanishi")
    seller = column("seller_inn", Type.string, Role.identifier, "Sotuvchi STIR (bozor qatori uchun bo‘sh)")
    price = column("price", Type.number, Role.measure, "Davr medianasi narxi", price_unit, "UZS")
    change = column("change_pct", Type.number, Role.measure, "Oldingi davrga nisbatan o‘zgarish", "%")
    lower = column("lower_pct", Type.number, Role.measure, "Pastki chegara (o‘zgarish)", "%")
    upper = column("upper_pct", Type.number, Role.measure, "Yuqori chegara (o‘zgarish)", "%")
    score = column(
        "score",
        Type.number,
        Role.measure,
        "Robust z-baho",
        None,
        None,
        "(r − m) / (1,4826·MAD); iqr usulida (r − mediana) / (IQR / 1,349).",
    )
    direction = column("direction", Type.string, Role.annotation, "Yo‘nalish (up — o‘sish, down — pasayish)")
    reverses = column(
        "reverses_previous",
        Type.boolean,
        Role.annotation,
        "Oldingi belgini qaytaradi",
        None,
        None,
        "Oldingi davr qarama-qarshi yo‘nalishda belgilangan: bir davrlik sakrash va qaytish.",
    )
    series_cols = [
        period,
        seller,
        price,
        column("deals", Type.integer, Role.measure, "Bitimlar", "bitim"),
        column("log_return", Type.number, Role.measure, "Log o‘zgarish", "log birlik"),
        change,
        lower,
        upper,
        score,
        column("window_n", Type.integer, Role.measure, "Taqqoslash namunasidagi o‘zgarishlar", "ta"),
        column(
            "status",
            Type.string,
            Role.annotation,
            "Holat",
            None,
            None,
            "evaluated — baholandi; first — birinchi davr; gap — oldingi davr kuzatilmagan; "
            "insufficient_window — taqqoslash namunasi yetarli emas.",
        ),
        column("is_anomaly", Type.boolean, Role.annotation, "G‘ayrioddiy"),
        direction,
        reverses,
    ]
    flag_cols = [
        period,
        seller,
        price,
        change,
        lower,
        upper,
        score,
        direction,
        reverses,
        column("deal_ids", Type.string, Role.identifier, "Davr bitimlari (birinchi 20 tasi)"),
    ]
    return series_cols, flag_cols


def detect_anomalies(ctx: AnalyticsContext, req: AnomalyRequest) -> AnalyticResult:
    product_key = single_product(req)
    context = data_context(ctx, req.dataset_id)
    spec = SPECS[req.method]
    parameters: dict[str, Any] = {
        "method": req.method,
        "threshold_k": req.threshold,
        "floor_log": robust.MATERIAL_LOG_CHANGE,
        "freq": req.freq.value,
        "measure": req.measure.value,
        "reliability": req.reliability.value,
        "transform": "log o‘zgarish ln(p_t / p_{t−1}), faqat qo‘shni kalendar davrlar",
        "series": "sotuvchi bo‘yicha alohida" if req.seller_inn else "bozor (barcha sotuvchilar)",
    }
    if req.method == "rolling_mad":
        parameters.update(window=req.window, min_window_returns=robust.min_window_returns(req.window))
    elif req.method == "iqr":
        parameters["fence_multiplier"] = num(robust.iqr_multiplier(req.threshold))
    else:
        parameters["min_returns"] = robust.MIN_GLOBAL_RETURNS
    limitations = [
        *exchange_limitations(context),
        f"Qator: {MEASURE_LABEL[req.measure]}ning har {FREQ_LABEL[req.freq]}lik medianasi; "
        f"{RELIABILITY_LABEL[req.reliability]}.",
        "Kuzatuvsiz davrdan keyingi o‘zgarish baholanmaydi: bo‘shliq ustidagi o‘zgarish bir necha davrni qamraydi.",
    ]
    if req.seller_inn:
        limitations.append(
            "Sotuvchi STIR bo‘yicha yuridik shaxs; egalik aloqalari va mustaqilligi tekshirilmagan."
        )
    info = product_info(ctx, req.dataset_id, product_key)
    price_unit = info.price_unit_label if info else "so‘m/birlik"
    series_cols, flag_cols = _columns(price_unit)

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
                eligible=eligible, reasons=reasons, requirements=dict(spec.prerequisites)
            ),
            tables=tables,
            facts=facts,
            quality=quality,
            method=spec.info(parameters),
            source_refs=refs,
            computed_at=now_utc(),
        )

    if info is None:
        reason = f"«{product_key}» mahsulot kaliti «{req.dataset_id}» ma’lumotlar to‘plamida yo‘q."
        return result(False, [reason], [], [], QualityReport(limitations=limitations), [])

    series_list, dropped = load_series(
        ctx, req, product_key, req.freq, req.measure, req.seller_inn, per_seller=bool(req.seller_inn)
    )
    series_rows: list[list[Any]] = []
    flag_rows: list[list[Any]] = []
    reasons: list[str] = []
    flagged_ids: list[str] = []
    evaluated = up = down = reversals = series_evaluated = 0
    latest: Any = None
    for series in series_list:
        returns, flags = _evaluate(series, req)
        if flags.evaluated.any():
            series_evaluated += 1
        else:
            reasons.append(_not_evaluable_reason(series, returns, req))
        deviation = returns - flags.center
        ids = series.deal_ids(ctx, [series.periods[i] for i in np.flatnonzero(flags.flag)])
        for i, period in enumerate(series.periods):
            if i == 0:
                status = "first"
            elif not math.isfinite(returns[i]):
                status = "gap"
            elif not flags.evaluated[i]:
                status = "insufficient_window"
            else:
                status = "evaluated"
            is_flag = bool(flags.flag[i])
            direction = ("up" if deviation[i] > 0 else "down") if is_flag else None
            reverses = bool(
                is_flag
                and i > 0
                and flags.flag[i - 1]
                and series.index[i] - series.index[i - 1] <= 1
                and np.sign(deviation[i]) != np.sign(deviation[i - 1])
            )
            change = pct(float(returns[i])) if math.isfinite(returns[i]) else None
            lower = pct(float(flags.lower[i])) if flags.evaluated[i] else None
            upper = pct(float(flags.upper[i])) if flags.evaluated[i] else None
            score = num(flags.score[i], 4)
            series_rows.append(
                [
                    period,
                    series.seller_inn,
                    num(series.price[i], 2),
                    int(series.deals[i]),
                    num(returns[i], 6),
                    change,
                    lower,
                    upper,
                    score,
                    int(flags.window_n[i]),
                    status,
                    is_flag,
                    direction,
                    reverses,
                ]
            )
            evaluated += int(flags.evaluated[i])
            if is_flag:
                up += direction == "up"
                down += direction == "down"
                reversals += reverses
                latest = period if latest is None or period > latest else latest
                period_ids = ids.get(period, [])
                flagged_ids.extend(period_ids)
                flag_rows.append(
                    [
                        period,
                        series.seller_inn,
                        num(series.price[i], 2),
                        change,
                        lower,
                        upper,
                        score,
                        direction,
                        reverses,
                        ", ".join(period_ids[:DEAL_IDS_PER_FLAG]),
                    ]
                )
    flag_rows.sort(key=lambda row: -abs(row[6]) if row[6] is not None else 0.0)
    eligible = evaluated > 0
    if not series_list:
        reasons.append("Tanlangan doirada narxi musbat bitim yo‘q.")
    all_periods = [p for s in series_list for p in s.periods]
    observations = sum(s.observations for s in series_list)
    warnings = [w for w in [thin_period_warning(int(n) for s in series_list for n in s.deals)] if w]
    if dropped:
        warnings.append(f"Narxi nol yoki manfiy {dropped} ta bitim log o‘zgarish uchun chiqarib tashlandi.")
    tables = [
        table("series", "Davr medianasi narxi va baholash", series_cols, series_rows),
        table("flags", "Belgilangan davrlar (|z| bo‘yicha kamayish tartibida)", flag_cols, flag_rows),
    ]
    facts = [
        fact("series_count", "Tahlil qilingan qatorlar", len(series_list), "ta"),
        fact("periods", "Davrlar", len(all_periods), FREQ_LABEL[req.freq]),
        fact("evaluated", "Baholangan o‘zgarishlar", evaluated, "ta"),
        fact("anomalies", "G‘ayrioddiy o‘zgarishlar", len(flag_rows), "ta"),
        fact("anomalies_up", "Shundan o‘sish", up, "ta"),
        fact("anomalies_down", "Shundan pasayish", down, "ta"),
        fact("reversals", "Qaytishlar (bir davrlik sakrash)", reversals, "ta"),
        fact("threshold_k", "Chegara koeffitsienti k", req.threshold),
        fact("floor_pct", "Minimal ahamiyatli o‘zgarish", pct(robust.MATERIAL_LOG_CHANGE, 2), "%"),
        fact("latest_anomaly", "Oxirgi belgilangan davr", latest),
    ]
    quality = QualityReport(
        eligible_observations=observations,
        excluded_observations=dropped,
        exclusion_reasons={"non_positive_price": dropped} if dropped else {},
        coverage={
            "series": len(series_list),
            "series_evaluated": series_evaluated,
            "periods": len(all_periods),
        },
        limitations=limitations,
        warnings=warnings,
    )
    refs = [
        source_ref(
            context,
            filters=scope_filters(req),
            observation_ids=flagged_ids,
            observation_count=observations,
            period_start=min(all_periods) if all_periods else None,
            period_end=max(all_periods) if all_periods else None,
            method_id=spec.method_id,
            method_version=spec.version,
        )
    ]
    return result(eligible, reasons, tables, facts, quality, refs)
