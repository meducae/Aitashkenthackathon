"""forecast_prices: point forecasts with 95 % intervals from simple models, chosen by a rolling-origin backtest.

Only the trailing gap-free run of the period median series is used. Below `min_history` periods no forecast is
produced (eligible=false), because a backtest on a shorter history says nothing about accuracy."""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any

import numpy as np

from xray.contracts.analytics import AnalyticsContext, ForecastRequest, Freq, PriceMeasure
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
    product_info,
    scope_filters,
    single_product,
    source_ref,
    table,
)
from xray.modules.screening.stats.drivers import Z95
from xray.modules.screening.stats.methods import FORECAST
from xray.modules.screening.stats.series import PeriodSeries, load_series

KIND = "screening.forecast"
TITLE = "Narx prognozi"
SEASON = {Freq.day: 0, Freq.week: 52, Freq.month: 12, Freq.quarter: 4}
MODEL_LABEL = {
    "naive": "Tasodifiy sayr (oxirgi qiymat)",
    "drift": "Drift (o‘rtacha o‘zgarish bilan)",
    "seasonal_naive": "Mavsumiy naive",
}


def trailing_run(series: PeriodSeries) -> tuple[int, int]:
    """[start, end) of the last gap-free run of periods."""
    n = len(series)
    if n == 0:
        return 0, 0
    start = n - 1
    while start > 0 and series.index[start] - series.index[start - 1] == 1:
        start -= 1
    return start, n


def predict(model: str, y: np.ndarray, h: int, season: int) -> float:
    """Forecast of log price h steps after the last element of y."""
    if model == "naive":
        return float(y[-1])
    if model == "drift":
        slope = (y[-1] - y[0]) / (y.size - 1) if y.size > 1 else 0.0
        return float(y[-1] + h * slope)
    k = (h - 1) // season + 1
    return float(y[y.size - k * season + (h - 1) % season])


def next_periods(last: date, freq: Freq, h: int) -> list[date]:
    out = []
    current = last
    for _ in range(h):
        if freq == Freq.day:
            current = current + timedelta(days=3 if current.weekday() == 4 else 1)
        elif freq == Freq.week:
            current = current + timedelta(weeks=1)
        else:
            step = 1 if freq == Freq.month else 3
            month = current.month - 1 + step
            current = date(current.year + month // 12, month % 12 + 1, 1)
        out.append(current)
    return out


def backtest(
    y: np.ndarray, models: list[str], horizon: int, season: int, first_origin: int
) -> dict[str, np.ndarray]:
    """errors[model][origin, h-1] (log scale), NaN where the horizon passes the end of the history."""
    origins = range(first_origin, y.size)
    out: dict[str, np.ndarray] = {}
    for model in models:
        errs = np.full((len(origins), horizon), np.nan)
        for row, origin in enumerate(origins):
            history = y[:origin]
            for h in range(1, horizon + 1):
                target = origin + h - 1
                if target < y.size:
                    errs[row, h - 1] = y[target] - predict(model, history, h, season)
        out[model] = errs
    return out


def forecast_prices(ctx: AnalyticsContext, req: ForecastRequest) -> AnalyticResult:
    product_key = single_product(req)
    context = data_context(ctx, req.dataset_id)
    info = product_info(ctx, req.dataset_id, product_key)
    limitations = exchange_limitations(context)
    limitations.append(
        "Prognoz o‘tmish dinamikasining statistik davomi: siyosat, shok yoki taklif o‘zgarishini bilmaydi."
    )
    parameters: dict[str, Any] = {
        "freq": req.freq.value,
        "horizon": req.horizon,
        "min_history": req.min_history,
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
                eligible=eligible, reasons=reasons, requirements=dict(FORECAST.prerequisites)
            ),
            tables=tables,
            facts=facts,
            quality=quality,
            method=FORECAST.info(parameters),
            source_refs=refs,
            computed_at=now_utc(),
        )

    if info is None:
        reason = f"«{product_key}» mahsulot kaliti «{req.dataset_id}» ma’lumotlar to‘plamida yo‘q."
        return result(False, [reason], [], [], QualityReport(limitations=limitations), [])
    series_list, dropped = load_series(
        ctx, req, product_key, req.freq, PriceMeasure.unit_price, req.seller_inn
    )
    series = series_list[0]
    start, end = trailing_run(series)
    n = end - start
    unit = info.price_unit_label
    history_cols = [
        column("period", Type.date, Role.dimension, "Davr boshlanishi"),
        column("price", Type.number, Role.measure, "Davr medianasi narxi", unit, "UZS"),
        column("deals", Type.integer, Role.measure, "Bitimlar", "bitim"),
        column("used", Type.boolean, Role.annotation, "Prognozda ishlatilgan (oxirgi uzilishsiz qism)"),
    ]
    history_rows = [
        [p, num(series.price[i], 2), int(series.deals[i]), i >= start] for i, p in enumerate(series.periods)
    ]
    quality = QualityReport(
        eligible_observations=series.observations,
        excluded_observations=dropped,
        coverage={"periods": len(series), "trailing_run": n},
        limitations=limitations,
    )
    refs = [
        source_ref(
            context,
            filters=scope_filters(req),
            observation_ids=[],
            observation_count=series.observations,
            period_start=series.periods[0] if len(series) else None,
            period_end=series.periods[-1] if len(series) else None,
            method_id=FORECAST.method_id,
            method_version=FORECAST.version,
        )
    ]
    history_table = table("history", "Tarix", history_cols, history_rows)
    if n < req.min_history:
        gap = len(series) - n
        reason = (
            f"Oxirgi uzilishsiz qismda {n} {FREQ_LABEL[req.freq]} bor; prognoz uchun kamida {req.min_history} kerak"
            + (f" (oldingi {gap} davr uzilish bilan ajratilgan)." if gap else ".")
        )
        facts = [fact("history_periods", "Uzilishsiz tarix", n, FREQ_LABEL[req.freq])]
        return result(False, [reason], [history_table], facts, quality, refs)

    y = np.log(series.price[start:end])
    season = SEASON[req.freq]
    models = ["naive", "drift"] + (["seasonal_naive"] if season and n >= 2 * season + req.horizon else [])
    first_origin = max(req.min_history // 2, 2 * season if "seasonal_naive" in models else 0, 3)
    errors = backtest(y, models, req.horizon, season, first_origin)
    scores: dict[str, float] = {}
    backtest_rows: list[list[Any]] = []
    for model in models:
        errs = errors[model]
        scores[model] = float(np.nanmean(np.abs(errs)))
        for h in range(req.horizon):
            col = errs[:, h][np.isfinite(errs[:, h])]
            backtest_rows.append(
                [
                    model,
                    h + 1,
                    int(col.size),
                    num(np.mean(np.abs(col)), 6) if col.size else None,
                    num(math.sqrt(np.mean(col**2)), 6) if col.size else None,
                    num(100 * np.mean(np.abs(np.expm1(col))), 4) if col.size else None,
                ]
            )
    order = {"naive": 0, "drift": 1, "seasonal_naive": 2}
    chosen = min(models, key=lambda m: (round(scores[m], 12), order[m]))
    future = next_periods(series.periods[end - 1], req.freq, req.horizon)
    forecast_rows: list[list[Any]] = []
    for h, period in enumerate(future, start=1):
        point = predict(chosen, y, h, season)
        col = errors[chosen][:, h - 1]
        col = col[np.isfinite(col)]
        spread = math.sqrt(float(np.mean(col**2))) if col.size >= 2 else None
        lower = num(math.exp(point - Z95 * spread), 2) if spread is not None else None
        upper = num(math.exp(point + Z95 * spread), 2) if spread is not None else None
        forecast_rows.append([period, h, num(math.exp(point), 2), lower, upper, chosen, int(col.size)])
    parameters.update({"chosen_model": chosen, "models": models, "first_origin": first_origin})
    forecast_cols = [
        column("period", Type.date, Role.dimension, "Davr boshlanishi"),
        column("horizon", Type.integer, Role.dimension, "Gorizont", FREQ_LABEL[req.freq]),
        column("forecast", Type.number, Role.measure, "Prognoz", unit, "UZS"),
        column("lower_95", Type.number, Role.measure, "Quyi chegara (95 %)", unit, "UZS"),
        column("upper_95", Type.number, Role.measure, "Yuqori chegara (95 %)", unit, "UZS"),
        column("model", Type.string, Role.annotation, "Model"),
        column("backtest_n", Type.integer, Role.measure, "Shu gorizontdagi sinovlar", "ta"),
    ]
    backtest_cols = [
        column("model", Type.string, Role.dimension, "Model"),
        column("horizon", Type.integer, Role.dimension, "Gorizont", FREQ_LABEL[req.freq]),
        column("n", Type.integer, Role.measure, "Sinovlar", "ta"),
        column("mae_log", Type.number, Role.measure, "O‘rtacha mutlaq xato (log)", "log birlik"),
        column("rmse_log", Type.number, Role.measure, "O‘rtacha kvadratik xato (log)", "log birlik"),
        column("mape_pct", Type.number, Role.measure, "O‘rtacha mutlaq foiz xato", "%"),
    ]
    h1 = next((r for r in backtest_rows if r[0] == chosen and r[1] == 1), None)
    facts = [
        fact("history_periods", "Uzilishsiz tarix", n, FREQ_LABEL[req.freq]),
        fact("chosen_model", "Tanlangan model", MODEL_LABEL[chosen]),
        fact("backtest_mape_h1", "1 davr oldinga o‘rtacha foiz xato", h1[5] if h1 else None, "%"),
        fact("horizon", "Gorizont", req.horizon, FREQ_LABEL[req.freq]),
    ]
    tables = [
        table("forecast", "Prognoz va 95 % oraliq", forecast_cols, forecast_rows),
        history_table,
        table("backtest", "Siljuvchi boshlang‘ich nuqtali sinov", backtest_cols, backtest_rows),
    ]
    return result(True, [], tables, facts, quality, refs)
