"""economic_context: which economic drivers the available data can test for one product's price series.

  usd_uzs      distributed-lag model of Δlog price on Δlog USD/UZS (lags chosen out of sample, HAC errors), using
               only factors of a compatible data class (the organizer registry uses its own fictional rates)
  seasonality  F-test of calendar-month effects on Δlog price (at least two full years)
  common_shock share of periods whose moves were market-wide (shock breadth across sellers)
  reference    correlation of changes with compatible public reference series (context, never a control)

Association is not causation: the result says which relations the data support, with their uncertainty."""

from __future__ import annotations

import math
from datetime import date
from typing import Any

import numpy as np

from xray.contracts.analytics import (
    AnalyticsContext,
    BenchmarkRequest,
    EconomicContextRequest,
    Freq,
    PriceMeasure,
    ShockIndicatorsRequest,
)
from xray.contracts.results import AnalyticResult, QualityReport
from xray.contracts.results import ColumnRole as Role
from xray.contracts.results import ColumnType as Type
from xray.core.schemas import Eligibility
from xray.modules.screening.stats import drivers as dl
from xray.modules.screening.stats.benchmarks import market_benchmarks
from xray.modules.screening.stats.common import (
    FREQ_LABEL,
    column,
    data_context,
    duck,
    exchange_limitations,
    fact,
    now_utc,
    num,
    period_index,
    product_info,
    scope_filters,
    single_product,
    source_ref,
    table,
)
from xray.modules.screening.stats.methods import ECONOMIC_CONTEXT
from xray.modules.screening.stats.obs_series import changes_on_grid, factor_levels, require_dataset
from xray.modules.screening.stats.series import load_series
from xray.modules.screening.stats.shocks import market_shock_indicators

KIND = "screening.economic_context"
TITLE = "Iqtisodiy omillar sinovi"
STATUS_LABEL_UZ = {
    "associated": "Bog‘liqlik topildi",
    "no_association_found": "Bog‘liqlik topilmadi",
    "not_identifiable": "Ma’lumot baholashga yetmaydi",
    "not_available": "Ma’lumot yo‘q",
    "observed": "Kuzatildi",
}
MAX_LAG = {Freq.day: 5, Freq.week: 4, Freq.month: 3, Freq.quarter: 2}
SEASON_SPAN = {Freq.day: 520, Freq.week: 104, Freq.month: 24, Freq.quarter: 8}


def seasonality_test(periods: list[date], changes: np.ndarray, freq: Freq) -> tuple[float, float, int] | str:
    """(F statistic, p-value, n) of calendar-month dummies on Δlog price, or the reason it cannot run."""
    valid = [(p, c) for p, c in zip(periods, changes.tolist(), strict=True) if math.isfinite(c)]
    if freq == Freq.quarter:
        return "choraklik qatorda oy ta’siri baholanmaydi"
    if len(periods) < SEASON_SPAN[freq]:
        return f"{len(periods)} {FREQ_LABEL[freq]}; mavsumiylik uchun kamida ikki to‘liq yil ({SEASON_SPAN[freq]}) kerak"
    months = np.array([p.month for p, _ in valid])
    counts = np.bincount(months, minlength=13)[1:]
    if (counts < 2).any():
        return "har bir kalendar oyi kamida ikki marta kuzatilmagan"
    import statsmodels.api as sm

    y = np.array([c for _, c in valid])
    x = np.column_stack([np.ones(y.size)] + [(months == m).astype(float) for m in range(2, 13)])
    fit = sm.OLS(y, x).fit()
    restriction = np.zeros((11, 12))
    restriction[:, 1:] = np.eye(11)
    test = fit.f_test(restriction)
    return float(np.squeeze(test.fvalue)), float(np.squeeze(test.pvalue)), int(y.size)


def economic_context(ctx: AnalyticsContext, req: EconomicContextRequest) -> AnalyticResult:
    product_key = single_product(req)
    context = data_context(ctx, req.dataset_id)
    info = product_info(ctx, req.dataset_id, product_key)
    limitations = exchange_limitations(context)
    limitations.append("Bog‘liqlik sababiyat isboti emas: model narx va omil birga o‘zgarganini ko‘rsatadi.")
    parameters: dict[str, Any] = {"freq": req.freq.value, "max_lag": MAX_LAG[req.freq]}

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
                eligible=eligible, reasons=reasons, requirements=dict(ECONOMIC_CONTEXT.prerequisites)
            ),
            tables=tables,
            facts=facts,
            quality=quality,
            method=ECONOMIC_CONTEXT.info(parameters),
            source_refs=refs,
            computed_at=now_utc(),
        )

    if info is None:
        reason = f"«{product_key}» mahsulot kaliti «{req.dataset_id}» ma’lumotlar to‘plamida yo‘q."
        return result(False, [reason], [], [], QualityReport(limitations=limitations), [])

    con = duck(ctx)
    dataset = require_dataset(con, req.dataset_id)
    series_list, dropped = load_series(
        ctx, req, product_key, req.freq, PriceMeasure.unit_price, req.seller_inn
    )
    series = series_list[0]
    rows: list[list[Any]] = []
    lag_rows: list[list[Any]] = []
    refs = [
        source_ref(
            context,
            filters=scope_filters(req),
            observation_ids=[],
            observation_count=series.observations,
            period_start=series.periods[0] if len(series) else None,
            period_end=series.periods[-1] if len(series) else None,
            method_id=ECONOMIC_CONTEXT.method_id,
            method_version=ECONOMIC_CONTEXT.version,
        )
    ]
    if len(series) >= 2:
        positions = np.arange(int(series.index.min()), int(series.index.max()) + 1)
        price_levels = dict(zip(series.index.tolist(), series.price.tolist(), strict=True))
        y = changes_on_grid(price_levels, positions)
    else:
        positions = np.zeros(0, dtype=np.int64)
        y = np.zeros(0)

    # --- usd_uzs
    fx = factor_levels(con, dataset, "usd_uzs", req.freq.value)
    if not fx.levels:
        rows.append(
            [
                "usd_uzs",
                "USD/UZS kursi",
                "not_available",
                None,
                None,
                None,
                None,
                0,
                None,
                "Bu ma’lumotlar to‘plami sinfiga mos USD/UZS kursi snapshotda yo‘q.",
            ]
        )
    else:
        fx_positions = period_index(list(fx.levels), req.freq)
        fx_map = dict(zip(fx_positions.tolist(), fx.levels.values(), strict=True))
        x = changes_on_grid(fx_map, positions)
        model = dl.fit_lag_model(y, {"usd_uzs": x}, MAX_LAG[req.freq])
        if isinstance(model, str):
            rows.append(
                [
                    "usd_uzs",
                    "USD/UZS kursi",
                    "not_identifiable",
                    None,
                    None,
                    None,
                    None,
                    int(np.isfinite(y).sum()),
                    None,
                    model,
                ]
            )
        else:
            value, se = model.long_run("usd_uzs")
            low, high = value - dl.Z95 * se, value + dl.Z95 * se
            associated = (low > 0 or high < 0) and (model.skill or 0.0) > 0
            status = "associated" if associated else "no_association_found"
            detail = (
                f"Uzoq muddatli elastiklik Σγ = {value:.3f} (95 %: {low:.3f}…{high:.3f}), lag {model.lags}, "
                f"vaqt bo‘yicha sinovda driftga nisbatan aniqlik {100 * (model.skill or 0):.1f} %."
            )
            rows.append(
                [
                    "usd_uzs",
                    "USD/UZS kursi",
                    status,
                    num(value, 6),
                    num(se, 6),
                    num(low, 6),
                    num(high, 6),
                    model.n,
                    num(model.skill, 4),
                    detail,
                ]
            )
            for lag, coef, lag_se in model.lag_profile("usd_uzs"):
                lag_rows.append([lag, num(coef, 6), num(lag_se, 6)])
            parameters["fx_model"] = model.validation()
        parameters["fx_datasets"] = [list(d) for d in fx.datasets]

    # --- seasonality
    changes_by_period = series.log_returns() if len(series) else np.zeros(0)
    season = seasonality_test(series.periods, changes_by_period, req.freq)
    if isinstance(season, str):
        rows.append(
            [
                "seasonality",
                "Mavsumiylik (kalendar oylari)",
                "not_identifiable",
                None,
                None,
                None,
                None,
                int(np.isfinite(changes_by_period).sum()),
                None,
                season,
            ]
        )
    else:
        f_value, p_value, n = season
        status = "associated" if p_value < 0.05 else "no_association_found"
        rows.append(
            [
                "seasonality",
                "Mavsumiylik (kalendar oylari)",
                status,
                num(f_value, 4),
                None,
                None,
                None,
                n,
                None,
                f"Oy effektlari F-testi: F = {f_value:.2f}, p = {p_value:.3f}.",
            ]
        )

    # --- common shocks (breadth across sellers)
    shock = market_shock_indicators(ctx, ShockIndicatorsRequest(**req.model_dump()))
    if shock.eligibility.eligible:
        evaluated = int(shock.fact("periods_evaluated").value or 0)
        wide = int(shock.fact("market_wide_periods").value or 0)
        share = wide / evaluated if evaluated else None
        rows.append(
            [
                "common_market_shock",
                "Umumiy bozor shoklari",
                "observed",
                num(share, 4),
                None,
                None,
                None,
                evaluated,
                None,
                f"{evaluated} ta baholangan davrdan {wide} tasida siljish bozor bo‘yicha "
                "(faol sotuvchilarning ≥ 60 %).",
            ]
        )
    else:
        rows.append(
            [
                "common_market_shock",
                "Umumiy bozor shoklari",
                "not_identifiable",
                None,
                None,
                None,
                None,
                0,
                None,
                "; ".join(shock.eligibility.reasons),
            ]
        )

    # --- reference prices
    bench = market_benchmarks(ctx, BenchmarkRequest(**req.model_dump()))
    references = bench.table("references").rows if bench.tables else []
    if not references:
        rows.append(
            [
                "reference_prices",
                "Tashqi narx qatorlari",
                "not_available",
                None,
                None,
                None,
                None,
                0,
                None,
                "; ".join(bench.eligibility.reasons) or "Mos tashqi qator yo‘q.",
            ]
        )
    for ref in references:
        series_id, label, n_changes, corr = ref[0], ref[1], int(ref[9]), ref[10]
        if corr is None:
            rows.append(
                [
                    f"reference:{series_id}",
                    str(label),
                    "not_identifiable",
                    None,
                    None,
                    None,
                    None,
                    n_changes,
                    None,
                    "Umumiy ketma-ket o‘zgarishlar yetarli emas.",
                ]
            )
            continue
        z = math.atanh(max(min(corr, 0.999999), -0.999999)) * math.sqrt(max(n_changes - 3, 1))
        low = math.tanh(math.atanh(corr) - dl.Z95 / math.sqrt(max(n_changes - 3, 1)))
        high = math.tanh(math.atanh(corr) + dl.Z95 / math.sqrt(max(n_changes - 3, 1)))
        status = "associated" if abs(z) > dl.Z95 else "no_association_found"
        rows.append(
            [
                f"reference:{series_id}",
                str(label),
                status,
                num(corr, 4),
                None,
                num(low, 4),
                num(high, 4),
                n_changes,
                None,
                "O‘zgarishlar korrelyatsiyasi (Fisher z oralig‘i); kontekst, nazorat emas.",
            ]
        )

    cols = [
        column("driver", Type.string, Role.identifier, "Omil"),
        column("label", Type.string, Role.dimension, "Nomi"),
        column(
            "status",
            Type.string,
            Role.annotation,
            "Natija",
            description="; ".join(f"{k} — {v}" for k, v in STATUS_LABEL_UZ.items()),
        ),
        column(
            "estimate",
            Type.number,
            Role.measure,
            "Baho",
            description="usd_uzs: uzoq muddatli elastiklik; seasonality: F; common_market_shock: ulush; "
            "reference: korrelyatsiya.",
        ),
        column("se", Type.number, Role.measure, "Standart xato (HAC)"),
        column("ci_low", Type.number, Role.measure, "95 % quyi chegara"),
        column("ci_high", Type.number, Role.measure, "95 % yuqori chegara"),
        column("n", Type.integer, Role.measure, "Kuzatuvlar", "ta"),
        column("oos_skill", Type.number, Role.measure, "Vaqt bo‘yicha sinovda driftdan ustunlik", "ulush"),
        column("detail", Type.string, Role.annotation, "Izoh"),
    ]
    lag_cols = [
        column("lag", Type.integer, Role.dimension, "Lag", FREQ_LABEL[req.freq]),
        column("coefficient", Type.number, Role.measure, "Koeffitsient γ_l"),
        column("se", Type.number, Role.measure, "Standart xato (HAC)"),
    ]
    tested = sum(1 for r in rows if r[2] in ("associated", "no_association_found", "observed"))
    facts = [
        fact("drivers_tested", "Sinalgan omillar", tested, "ta"),
        fact(
            "drivers_associated",
            "Bog‘liqlik topilgan omillar",
            sum(1 for r in rows if r[2] == "associated"),
            "ta",
        ),
        fact("periods", "Davrlar", len(series), FREQ_LABEL[req.freq]),
    ]
    quality = QualityReport(
        eligible_observations=series.observations,
        excluded_observations=dropped,
        coverage={"periods": len(series)},
        limitations=limitations,
    )
    tables = [
        table("drivers", "Omillar", cols, rows),
        table("fx_lags", "USD/UZS lag koeffitsientlari", lag_cols, lag_rows),
    ]
    reasons = [] if tested else ["Birorta omilni sinash uchun ma’lumot yetarli emas."]
    return result(tested > 0, reasons, tables, facts, quality, refs)
