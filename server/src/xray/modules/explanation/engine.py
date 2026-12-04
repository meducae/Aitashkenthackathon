"""Price explanation (directive 04 stage D): observed change = expected movement + residual, in log space.

Workflow: event → series → interval → valid drivers → benchmark → expected movement → residual → alternatives →
uncertainty → explanation. Methodology: docs/methodology/DNA_AND_EXPLANATION.md.

  * Series: one dataset × product_key × price type, for one entity or the market median; frequency from the data.
  * Interval: from the last observed period before event_start (base) to the last observed period inside the event
    (end); the observed change is log(P_end / P_base) over k grid steps.
  * Model, estimated on pre-event data only (training ends at the base period):
        Δlog P_t = α + Σ_l β_l Δlog FX_(t−l) + Σ_l δ_l Δlog W_(t−l) (+ CPI, fuel when a source exists) + ε_t
    lag length by rolling-origin validation with the paired one-SE rule; HAC (Newey-West) covariance.
  * Correlated drivers are never double counted. The macro drivers are estimated jointly (partial effects). The
    seasonal profile is estimated on the macro residuals. The common market shock is the benchmark's residual after
    the same macro model and its own seasonal profile; the candidate's loading γ on it is estimated from the
    candidate's residuals. Each log point is attributed once; retail benchmarks are not added again as a driver.
  * Decomposition: log observed = Σ contributions (trend, drivers, seasonality, common shock) + log residual. Percent
    values are exp-transforms of each term and do not add up.
  * The residual is the part the available data do not explain. It is never called cartel activity: missing
    variables, data errors and chance are always alternatives."""

from __future__ import annotations

import math
import warnings
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

import duckdb
import numpy as np

from xray.contracts.analytics import AnalyticsContext, Freq
from xray.contracts.dna import (
    EVIDENCE_STATE_LABELS_UZ,
    ExplanationOut,
    ExplanationPathStep,
    ExplanationRequest,
    FactorOut,
    ModelScore,
    PathContribution,
    Uncertainty,
)
from xray.core.errors import UnprocessableData
from xray.core.ids import uuid7
from xray.modules.market_dna.estimate import Peers, independent_units, wholesale_levels
from xray.modules.screening.stats import drivers as dl
from xray.modules.screening.stats.context import seasonality_test
from xray.modules.screening.stats.obs_series import (
    DatasetInfo,
    EntityInfo,
    ObsSeries,
    SeriesKey,
    changes_on_grid,
    choose_freq,
    entities,
    factor_levels,
    factor_scope,
    load_entity_series,
    load_market_series,
    output_class,
    output_context,
    period_of,
    position_dates,
    price_types,
    require_dataset,
)

MODEL_VERSION = "price_explanation/1.1.0"
MATERIAL = 0.01  # |log change| below this is not a material move
NEGLIGIBLE_SHARE = 0.1  # below this share of the move a factor is not "supported": a minor contribution
MIN_TRAIN_ROWS = dl.MIN_ROWS
# Directive 14 §12: what a run displays adds up. Its log contributions plus the residual reproduce the observed change
# within this tolerance (log points); otherwise the run is not decomposed.
DECOMPOSITION_TOL = 1e-6
MIN_BENCHMARK_UNITS = 2
_EPOCH_MONDAY = date(2000, 1, 3)  # the grid epoch of stats.obs_series

MACRO: dict[str, tuple[str, str, str]] = {
    # driver -> (factor_id or prefix in obs.factor_observations, label, the exact source that is missing)
    "usd_uzs": (
        "usd_uzs",
        "USD/UZS rasmiy kursi",
        "CBU USD/UZS kursi (obs.factor_observations, factor_id usd_uzs) bu ma’lumotlar sinfiga mos holda yo‘q",
    ),
    "inflation": (
        "cpi",
        "Inflyatsiya (iste’mol narxlari indeksi)",
        "Iste’mol narxlari indeksi (stat.uz / SIAT) obs.factor_observations ga yuklanmagan (factor_id cpi_*)",
    ),
    "fuel": (
        "fuel",
        "Yoqilg‘i narxi",
        "Yoqilg‘i (AI-80, dizel, suyultirilgan gaz) narxlari manbasi ulanmagan (factor_id fuel_*)",
    ),
}
LABELS: dict[str, str] = {
    "trend": "Hodisagacha o‘rtacha o‘zgarish (drift)",
    "usd_uzs": MACRO["usd_uzs"][1],
    "inflation": MACRO["inflation"][1],
    "fuel": MACRO["fuel"][1],
    "wholesale_price": "Ulgurji (birja) narx",
    "seasonality": "Mavsumiylik",
    "common_market_shock": "Umumiy bozor shoki",
    "retail_benchmark": "Chakana benchmark",
    "procurement_costs": "Xarid (tannarx) xarajatlari",
    "inventory": "Ombor qoldiqlari",
    "operating_costs": "Faoliyat xarajatlari (ish haqi, ijara, energiya)",
    "distribution_costs": "Logistika va tarqatish xarajatlari",
    "promotions": "Aksiya va chegirmalar",
    "chain_pricing": "Tarmoq ichki narx siyosati",
    "supply_change": "Taklif hajmining o‘zgarishi",
    "residual_synchronization": "Raqobatchilar qoldiqlarining sinxronligi",
    "market_structure_change": "Bozor tuzilmasining o‘zgarishi",
}
INTERNAL: tuple[tuple[str, str], ...] = (
    ("procurement_costs", "Korxonaning xarid shartnomalari va hisob-fakturalari (tannarx) — manba ulanmagan"),
    ("inventory", "Korxona ombor qoldiqlari hisobi — manba ulanmagan"),
    ("operating_costs", "Korxona moliyaviy hisoboti (ish haqi, ijara, energiya) — manba ulanmagan"),
    ("distribution_costs", "Transport va logistika xarajatlari — manba ulanmagan"),
    ("chain_pricing", "Tarmoqning ichki narx siyosati hujjatlari — manba ulanmagan"),
)


# ------------------------------------------------------------------------------------------------ helpers


def pct(log_value: float | None) -> float | None:
    return None if log_value is None else round(100.0 * math.expm1(log_value), 6) + 0.0


def _r(value: float | None, digits: int = 8) -> float | None:
    return None if value is None or not math.isfinite(value) else round(float(value), digits) + 0.0  # no -0.0


def reconcile(observed: float, shown: Sequence[float], residual: float) -> float:
    """observed − (Σ displayed log contributions + residual): zero when what the run shows adds up."""
    return observed - (math.fsum(shown) + residual)


def evidence_state(contribution: float, se: float, observed: float) -> str:
    """Evidence state of one evaluated factor from its contribution interval (log points, 95 %) and the observed move.

    Signs are aligned with the observed move: a factor pushing the price the way it moved has a positive aligned
    contribution c with interval [lo, hi].
      contradicted   hi < 0: the factor pushed against the move
      supported      lo > 0 and c explains ≥ 10 % of the move
      consistent     lo > 0 with c below 10 % of the move (a minor contribution, see `minor_contribution`), or the
                     interval includes zero and c > 0
      insufficient   otherwise (the interval includes zero and c ≤ 0)
    For an immaterial move (|log| < 0.01): contradicted when the factor alone predicts a material move that did not
    happen, else consistent."""
    low, high = contribution - dl.Z95 * se, contribution + dl.Z95 * se
    if abs(observed) < MATERIAL:
        return (
            "contradicted_by_available_data"
            if low > MATERIAL or high < -MATERIAL
            else "consistent_with_available_data"
        )
    sign = 1.0 if observed > 0 else -1.0
    c = sign * contribution
    lo, hi = (low, high) if sign > 0 else (-high, -low)
    if hi < 0:
        return "contradicted_by_available_data"
    if lo > 0 and c >= NEGLIGIBLE_SHARE * abs(observed):
        return "supported_by_available_data"
    if c > 0:
        return "consistent_with_available_data"
    return "insufficient_evidence"


def minor_contribution(contribution: float, se: float, observed: float) -> float | None:
    """Share of a material move explained by a consistent factor whose point explains less than 10 % of it (shown as
    "kichik hissa" under the consistent state); None for every other case."""
    if abs(observed) < MATERIAL:
        return None
    if evidence_state(contribution, se, observed) != "consistent_with_available_data":
        return None
    share = (1.0 if observed > 0 else -1.0) * contribution / abs(observed)
    return share if share < NEGLIGIBLE_SHARE else None


@dataclass
class Fit:
    """A linear model on the grid arrays: columns 'const' and '<driver>_l<lag>'."""

    columns: list[str]
    coef: np.ndarray
    cov: np.ndarray
    lags: int
    n: int
    sigma: float
    oos_rmse: float | None
    null_oos_rmse: float | None
    diagnostics: dict[str, Any]

    def terms(self, arrays: dict[str, np.ndarray], t: int) -> np.ndarray | None:
        out = np.empty(len(self.columns))
        for j, col in enumerate(self.columns):
            if col == "const":
                out[j] = 1.0
                continue
            name, lag = col.rsplit("_l", 1)
            i = t - int(lag)
            if i < 0 or not math.isfinite(arrays[name][i]):
                return None
            out[j] = arrays[name][i]
        return out

    def indices(self, driver: str) -> list[int]:
        return [j for j, c in enumerate(self.columns) if c.rsplit("_l", 1)[0] == driver and c != "const"]


def _fit_on_design(columns: list[str], x: np.ndarray, y: np.ndarray, lags: int) -> Fit:
    coef, *_ = np.linalg.lstsq(x, y, rcond=None)
    resid = y - x @ coef
    cov = dl.hac_cov(x, resid)
    sigma = float(math.sqrt(np.sum(resid**2) / max(y.size - x.shape[1], 1)))
    oos = dl.rolling_origin_errors(x, y, dl.MIN_TRAIN)
    return Fit(
        columns, coef, cov, lags, int(y.size), sigma, dl.rmse(oos), dl.rmse(oos), {"lags": lags, "n": y.size}
    )


def fit_macro(y_train: np.ndarray, drivers: dict[str, np.ndarray], max_lag: int) -> Fit | str:
    n = int(np.isfinite(y_train).sum())
    if n < MIN_TRAIN_ROWS:
        return f"hodisagacha {n} ta yaroqli o‘zgarish; model uchun kamida {MIN_TRAIN_ROWS} ta kerak"
    if not drivers:
        design = dl.lagged_design(y_train, {}, 0)
        return _fit_on_design(design.columns, design.x, design.y, 0)
    model = dl.fit_lag_model(y_train, drivers, max_lag)
    if isinstance(model, str):
        return model
    validation = model.validation()
    return Fit(
        list(model.columns),
        model.coef,
        model.cov,
        model.lags,
        model.n,
        model.sigma,
        model.oos_rmse,
        model.null_oos_rmse,
        validation,
    )


SEASON_LENGTH = {"week": 52, "month": 12}  # a daily series has no annual naive on its trading grid
COMPARED_LABELS = {
    "drivers": "Omillar modeli (taqsimlangan lag, HAC)",
    "drivers_robust": "Omillar modeli, Huber (chetga chiquvchilarga chidamli)",
    "drift": "Faqat drift (o‘rtacha o‘zgarish)",
    "zero_change": "O‘zgarishsiz (tasodifiy sayr)",
    "seasonal_naive": "Mavsumiy naive (bir yil oldingi o‘zgarish)",
    "control_median": "Nazorat guruhi medianasi (shu davrdagi mustaqil birliklar)",
}
COMPARED_NOTES = {
    # The peers' change of the same period is known only with it: a nowcast, not a forecast like the others.
    "control_median": "shu davrdagi maʼlumotdan (nowcast), prognoz emas",
    "drivers": "lag soni shu tekshiruv nuqtalarida tanlangan: bahosi biroz optimistik",
}
TREND_LABEL = "Trend modeli (faqat drift; omil yo‘q)"
NOT_DEFENSIBLE_UZ = (
    "Omillar modeli namunadan tashqari prognozda faqat drift modelidan bir standart xatodan ortiq aniqroq emas (lag "
    "soni shu nuqtalarda tanlangani uchun bu solishtirish omillar foydasiga biroz optimistik): o‘zgarishni omillarga "
    "taqsimlash (waterfall) asoslanmagan, kutilgan yo‘l va uning oralig‘i qoladi."
)


HUBER_C = 1.345  # 95 % efficiency at the normal
HUBER_ITERATIONS = 50


def _huber_fit(x: np.ndarray, y: np.ndarray, start: np.ndarray) -> np.ndarray | None:
    """Huber's M-estimator by iteratively reweighted least squares, scale by the residuals' MAD (re-estimated each
    step), warm-started; None when the weighted system is singular."""
    coef = start
    for _ in range(HUBER_ITERATIONS):
        resid = y - x @ coef
        scale = float(np.median(np.abs(resid - np.median(resid)))) / 0.6745
        if scale <= 0:
            return coef  # an exact fit: every weight is one
        u = np.abs(resid) / (HUBER_C * scale)
        w = np.where(u <= 1.0, 1.0, 1.0 / np.maximum(u, 1e-12))
        sw = np.sqrt(w)
        try:
            new, *_ = np.linalg.lstsq(x * sw[:, None], y * sw, rcond=None)
        except np.linalg.LinAlgError:
            return None
        if np.max(np.abs(new - coef)) < 1e-10 * (1.0 + np.max(np.abs(coef))):
            return np.asarray(new, dtype=float)
        coef = np.asarray(new, dtype=float)
    return coef


def _huber_errors(x: np.ndarray, y: np.ndarray) -> np.ndarray | None:
    """Rolling-origin errors of the same design fitted with Huber's M-estimator: each origin warm-starts from the
    previous fit, so a long daily series costs milliseconds, not one full estimation per origin."""
    coef, *_ = np.linalg.lstsq(x[: dl.MIN_TRAIN], y[: dl.MIN_TRAIN], rcond=None)
    errors = []
    for i in range(dl.MIN_TRAIN, y.size):
        fitted = _huber_fit(x[:i], y[:i], np.asarray(coef, dtype=float))
        if fitted is None:
            return None
        coef = fitted
        errors.append(float(y[i] - x[i] @ coef))
    return np.array(errors, dtype=float)


def _sig(value: float | None, digits: int = 8) -> float | None:
    """Significant-digit rounding: a squared-error difference of 1e-11 keeps its size (the rule reads it)."""
    return None if value is None or not math.isfinite(value) else float(f"{value:.{digits}g}")


def model_comparison(
    fit: Fit,
    y: np.ndarray,
    arrays: dict[str, np.ndarray],
    train: np.ndarray,
    bench: np.ndarray | None,
    freq: str,
) -> list[ModelScore]:
    """Directive 09 §10: the driver model against simple baselines, chronologically. Every model is scored on the
    training rows the driver model uses, with the same rolling origins (expanding window from dl.MIN_TRAIN), so the
    errors pair. A baseline whose inputs are missing at some origin is listed with the reason and no score."""
    rows = [
        t for t in np.flatnonzero(train).tolist() if math.isfinite(y[t]) and fit.terms(arrays, t) is not None
    ]
    if len(rows) <= dl.MIN_TRAIN + 2:
        return []
    x = np.array([fit.terms(arrays, t) for t in rows], dtype=float)
    yy = np.array([y[t] for t in rows], dtype=float)
    origins = rows[dl.MIN_TRAIN :]
    const = fit.columns.index("const")
    errors: dict[str, np.ndarray | None] = {"drivers": dl.rolling_origin_errors(x, yy, dl.MIN_TRAIN)}
    notes: dict[str, str] = {}
    if x.shape[1] > 1:
        errors["drivers_robust"] = _huber_errors(x, yy)
        if errors["drivers_robust"] is None:
            notes["drivers_robust"] = "Huber bahosi yaqinlashmadi"
    if x.shape[1] > 1:  # with no driver columns the model is drift itself: no second, identical row
        errors["drift"] = dl.rolling_origin_errors(x[:, [const]], yy, dl.MIN_TRAIN)
    errors["zero_change"] = yy[dl.MIN_TRAIN :]
    season = SEASON_LENGTH.get(freq)
    if season is not None:
        prior = np.array([y[t - season] if t >= season else np.nan for t in origins], dtype=float)
        if np.isfinite(prior).all():
            errors["seasonal_naive"] = yy[dl.MIN_TRAIN :] - prior
        else:
            errors["seasonal_naive"] = None
            notes["seasonal_naive"] = (
                f"{season} davr oldingi o‘zgarish hamma tekshiruv nuqtasida kuzatilmagan"
            )
    if bench is not None:
        b = np.array([bench[t] for t in rows], dtype=float)
        if np.isfinite(b).all():
            errors["control_median"] = dl.rolling_origin_errors(
                np.column_stack([np.ones(b.size), b]), yy, dl.MIN_TRAIN
            )
        else:
            errors["control_median"] = None
            notes["control_median"] = "nazorat guruhi hamma o‘qitish davrida kuzatilmagan"
    base = errors["drivers"]
    assert base is not None
    scores = []
    for name, err in errors.items():
        label = TREND_LABEL if name == "drivers" and x.shape[1] == 1 else COMPARED_LABELS[name]
        note = notes.get(name) or (
            COMPARED_NOTES.get(name) if not (name == "drivers" and x.shape[1] == 1) else None
        )
        if err is None:
            scores.append(ModelScore(model=name, label_uz=label, oos_rmse=None, n=0,  # type: ignore[arg-type]
                                     mse_diff=None, mse_diff_se=None, note_uz=note))  # fmt: skip
            continue
        diff = err**2 - base**2
        se = float(np.std(diff, ddof=1) / math.sqrt(diff.size)) if diff.size > 1 else None
        scores.append(
            ModelScore(
                model=name,  # type: ignore[arg-type]
                label_uz=label,
                oos_rmse=_sig(dl.rmse(err)),
                n=int(err.size),
                mse_diff=_sig(float(np.mean(diff))),
                mse_diff_se=_sig(se),
                note_uz=note,
            )
        )
    return scores


def attribution_rule(scores: Sequence[ModelScore], has_drivers: bool) -> tuple[bool, str | None]:
    """Driver attribution is defensible when the drivers forecast better than drift on the same origins by more than
    one standard error of the paired mean squared-error difference: the one-SE rule the lag choice uses, so a noise
    driver's chance gain does not count. A trend-only model attributes nothing to drivers; the rule does not apply."""
    drift = next((s for s in scores if s.model == "drift"), None)
    if not has_drivers or drift is None or drift.mse_diff is None:
        return True, None
    margin = drift.mse_diff_se if drift.mse_diff_se is not None else 0.0
    return (True, None) if drift.mse_diff > margin else (False, NOT_DEFENSIBLE_UZ)


def refit(
    fit: Fit, y: np.ndarray, arrays: dict[str, np.ndarray], rows: Sequence[int]
) -> tuple[Fit, dict[int, float]] | None:
    """The same specification (columns, lags) estimated on another series; residuals by row."""
    used, xs, ys = [], [], []
    for t in rows:
        if not math.isfinite(y[t]):
            continue
        z = fit.terms(arrays, t)
        if z is None:
            continue
        used.append(t)
        xs.append(z)
        ys.append(y[t])
    if len(ys) < MIN_TRAIN_ROWS:
        return None
    x, yy = np.array(xs), np.array(ys)
    other = _fit_on_design(fit.columns, x, yy, fit.lags)
    resid = yy - x @ other.coef
    return other, dict(zip(used, resid.tolist(), strict=True))


@dataclass
class Seasonal:
    effects: dict[int, float]  # month -> centered mean residual
    counts: dict[int, int]
    sigma: float
    f_stat: float
    p_value: float
    n: int

    def contribution(self, months: Sequence[int]) -> tuple[float, float]:
        value = sum(self.effects[m] for m in months)
        occurrences: dict[int, int] = {}
        for m in months:
            occurrences[m] = occurrences.get(m, 0) + 1
        var = sum(c * c * self.sigma**2 / self.counts[m] for m, c in occurrences.items())
        return float(value), math.sqrt(var)


def seasonal_profile(residuals: dict[int, float], dates: dict[int, date], freq: str) -> Seasonal | str:
    rows = sorted(residuals)
    periods = [dates[t] for t in rows]
    values = np.array([residuals[t] for t in rows])
    test = seasonality_test(periods, values, Freq(freq))
    if isinstance(test, str):
        return test
    months = np.array([p.month for p in periods])
    mean = float(values.mean())
    effects = {m: float(values[months == m].mean()) - mean for m in range(1, 13)}
    counts = {m: int((months == m).sum()) for m in range(1, 13)}
    sigma = float(np.std(values, ddof=12))
    return Seasonal(effects, counts, sigma, test[0], test[1], test[2])


@dataclass(frozen=True)
class ShockSteps:
    gamma: float
    se_gamma: float
    steps: dict[int, float]  # event row -> benchmark residual shock (log)


@dataclass(frozen=True)
class PathModel:
    """What the end-point decomposition used, kept per event row for the cumulative path."""

    fit: Fit
    z_rows: dict[int, np.ndarray]
    drivers: list[str]
    seasonal: Seasonal | None
    shock: ShockSteps | None
    innovation: float


def expected_path(
    series: ObsSeries,
    positions: np.ndarray,
    base_i: int,
    event_rows: list[int],
    dates: dict[int, date],
    model: PathModel | None,
) -> list[ExplanationPathStep]:
    """Every grid period from the base to the end, cumulative from the base. Each step applies the end point's own
    formulas to the steps so far: expected = trend + drivers + seasonality + common shock, variance = k·σ² + the
    parameters' variance of each term, so the last step reproduces the end-point decomposition exactly."""
    base_price = float(series.price[base_i])
    level = dict(zip(series.index.tolist(), series.price.tolist(), strict=True))
    n_obs = dict(zip(series.index.tolist(), series.n_obs.tolist(), strict=True))
    base_t = int(series.index[base_i]) - int(positions[0])
    z_cum = np.zeros(len(model.fit.columns)) if model else None
    months: list[int] = []
    shock_cum = 0.0
    path: list[ExplanationPathStep] = []
    for k, t in enumerate([base_t, *event_rows]):
        pos = int(positions[t])
        price = level.get(pos)
        observed = math.log(price / base_price) if price is not None else None
        contributions: list[PathContribution] = []
        expected = low = high = None
        if model is not None and z_cum is not None:
            if k > 0:
                z_cum = z_cum + model.z_rows[t]
                months.append(dates[t].month)
                if model.shock is not None:
                    shock_cum += model.shock.steps[t]
            fit = model.fit
            const = fit.columns.index("const")
            trend = float(z_cum[const] * fit.coef[const])
            trend_se = abs(float(z_cum[const])) * math.sqrt(max(float(fit.cov[const, const]), 0.0))
            contributions.append(PathContribution(factor="trend", log=_r(trend) or 0.0, se=_r(trend_se)))
            for name in model.drivers:
                idx = fit.indices(name)
                zi = z_cum[idx]
                value = float(zi @ fit.coef[idx])
                se = math.sqrt(max(float(zi @ fit.cov[np.ix_(idx, idx)] @ zi), 0.0))
                contributions.append(PathContribution(factor=name, log=_r(value) or 0.0, se=_r(se)))
            total = float(z_cum @ fit.coef)
            var = k * model.innovation**2 + max(float(z_cum @ fit.cov @ z_cum), 0.0)
            if model.seasonal is not None:
                value, se = model.seasonal.contribution(months)
                contributions.append(PathContribution(factor="seasonality", log=_r(value) or 0.0, se=_r(se)))
                total += value
                var += se * se
            if model.shock is not None:
                value = model.shock.gamma * shock_cum
                se = abs(shock_cum) * model.shock.se_gamma
                contributions.append(
                    PathContribution(factor="common_market_shock", log=_r(value) or 0.0, se=_r(se))
                )
                total += value
                var += se * se
            sd = math.sqrt(var)
            expected, low, high = total, total - dl.Z95 * sd, total + dl.Z95 * sd
        path.append(
            ExplanationPathStep(
                period=dates[t],
                observed_log=_r(observed),
                expected_log=_r(expected),
                expected_low_log=_r(low),
                expected_high_log=_r(high),
                contributions=contributions,
                residual_log=_r(observed - expected)
                if observed is not None and expected is not None
                else None,
                n_obs=int(n_obs.get(pos, 0)),
            )
        )
    return path


# ------------------------------------------------------------------------------------------------ result


@dataclass
class Explanation:
    out: ExplanationOut
    event: dict[str, Any]
    scope: dict[str, Any]
    model_spec: dict[str, Any]
    benchmark: dict[str, Any]
    input_datasets: list[dict[str, Any]]
    status: str


@dataclass
class _Factor:
    factor: str
    factor_class: str
    state: str
    contribution: float | None = None
    se: float | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def out(self, observed: float) -> FactorOut:
        interval = None
        minor = None
        if self.contribution is not None and self.se is not None:
            minor = minor_contribution(self.contribution, self.se, observed)
            interval = Uncertainty(
                se=_r(self.se),
                ci_low=_r(self.contribution - dl.Z95 * self.se),
                ci_high=_r(self.contribution + dl.Z95 * self.se),
                level=0.95,
                method="log punkt; HAC / delta usuli",
            )
        details: dict[str, float | str | int | None] = {
            "label_uz": LABELS.get(self.factor, self.factor),
            "state_uz": EVIDENCE_STATE_LABELS_UZ[self.state],
        }
        details.update({k: (_r(v) if isinstance(v, float) else v) for k, v in self.details.items()})
        if minor is not None and self.state == "consistent_with_available_data":
            details["minor_contribution"] = _r(
                minor
            )  # the UI shows "kichik hissa" under the consistent state
        return FactorOut(
            factor=self.factor,
            factor_class=self.factor_class,  # type: ignore[arg-type]
            evidence_state=self.state,  # type: ignore[arg-type]
            contribution_log=_r(self.contribution),
            contribution_pct=pct(self.contribution),
            interval=interval,
            details=details,
        )


def _not_evaluated(factor: str, factor_class: str, reason: str, **details: Any) -> _Factor:
    return _Factor(factor, factor_class, "not_evaluated", details={"reason": reason, **details})


# ------------------------------------------------------------------------------------------------ engine


class Explainer:
    def __init__(self, ctx: AnalyticsContext, req: ExplanationRequest) -> None:
        self.ctx = ctx
        self.req = req
        self.con: duckdb.DuckDBPyConnection = ctx.duck()
        self.info: DatasetInfo = require_dataset(self.con, req.dataset_id)
        self.known = entities(self.con, req.dataset_id)
        self.factors: dict[str, _Factor] = {}
        self.unavailable: list[dict[str, str]] = []
        self.inputs: list[dict[str, Any]] = []
        self.limitations: list[str] = []

    # -------------------------------------------------------------------------------------- series and interval

    def _resolve(self) -> tuple[EntityInfo | None, str]:
        req = self.req
        if req.event_start > req.event_end:
            raise UnprocessableData(
                "event_start event_end dan keyin bo‘lmasligi kerak.", code="invalid_event_window"
            )
        types = price_types(self.con, req.dataset_id, req.product_key)
        if not types:
            raise UnprocessableData(
                f"«{req.product_key}» mahsulot kaliti «{req.dataset_id}» ma’lumotlar to‘plamida kuzatilmagan.",
                code="unknown_product_key",
                extra={"product_key": req.product_key},
            )
        entity = None
        if req.entity_id is not None:
            entity = self.known.get(req.entity_id)
            if entity is None:
                raise UnprocessableData(
                    f"«{req.entity_id}» birligi «{req.dataset_id}» ma’lumotlar to‘plamida yo‘q.",
                    code="unknown_entity",
                    extra={"entity_id": req.entity_id},
                )
            rows = self.con.execute(
                "SELECT DISTINCT price_type FROM obs.price_observations WHERE dataset_id = ? AND product_key = ?"
                " AND entity_id = ? AND eligible ORDER BY 1",
                [req.dataset_id, req.product_key, req.entity_id],
            ).fetchall()
            types = [str(r[0]) for r in rows]
            if not types:
                raise UnprocessableData(
                    f"«{req.entity_id}» uchun «{req.product_key}» narxi kuzatilmagan.", code="unknown_entity"
                )
        if req.price_type is not None:
            if req.price_type not in types:
                raise UnprocessableData(
                    f"«{req.price_type}» narx turi bu qatorda yo‘q.",
                    code="unknown_price_type",
                    extra={"price_types": ", ".join(types)},
                )
            return entity, req.price_type
        if len(types) > 1:
            raise UnprocessableData(
                "Qatorda bir nechta narx turi bor; price_type ni tanlang (turlar hech qachon aralashtirilmaydi).",
                code="price_type_required",
                extra={"price_types": ", ".join(types)},
            )
        return entity, types[0]

    def _series(self, entity: EntityInfo | None, key: SeriesKey) -> ObsSeries:
        ids = [entity.entity_id] if entity else None
        choice = choose_freq(self.con, self.info, key, ids, None, self.req.event_end)
        if choice is None:
            raise UnprocessableData("Hodisa oxirigacha bu qatorda kuzatuv yo‘q.", code="no_observations")
        if entity is not None:
            found = load_entity_series(self.con, self.info, key, choice.freq, ids, None, self.req.event_end)
            series = found.get(entity.entity_id)
            if series is None or not len(series):
                raise UnprocessableData("Hodisa oxirigacha bu qatorda kuzatuv yo‘q.", code="no_observations")
            return series
        return load_market_series(self.con, self.info, key, choice.freq, None, self.req.event_end)

    # -------------------------------------------------------------------------------------- main

    def run(self) -> Explanation:
        req = self.req
        entity, price_type = self._resolve()
        key = SeriesKey(req.dataset_id, req.product_key, price_type)
        series = self._series(entity, key)
        freq = series.freq
        first_event_period = period_of(req.event_start, freq)
        before = [i for i, p in enumerate(series.periods) if p < first_event_period]
        inside = [i for i, p in enumerate(series.periods) if first_event_period <= p <= req.event_end]
        if not before:
            raise UnprocessableData(
                "Hodisadan oldin kuzatuv yo‘q: o‘zgarishning boshlang‘ich nuqtasi aniqlanmaydi.",
                code="no_pre_event_observation",
            )
        if not inside:
            raise UnprocessableData("Hodisa oralig‘ida kuzatuv yo‘q.", code="no_event_observation")
        base_i, end_i = before[-1], inside[-1]
        base_pos, end_pos = int(series.index[base_i]), int(series.index[end_i])
        observed = math.log(series.price[end_i] / series.price[base_i])
        market_type = self._market_type(key, entity)
        self.inputs.append(
            {
                "role": "prices",
                "dataset_id": self.info.dataset_id,
                "data_class": self.info.provenance,
                "price_type": price_type,
                "snapshot_id": self.ctx.snapshot_id,
            }
        )

        positions = np.arange(int(series.index[0]), end_pos + 1, dtype=np.int64)
        level_map = dict(zip(series.index.tolist(), series.price.tolist(), strict=True))
        y = changes_on_grid(level_map, positions)
        train = positions <= base_pos
        y_train = np.where(train, y, np.nan)
        event_rows = [int(t) for t in np.flatnonzero((positions > base_pos) & (positions <= end_pos))]
        dates = dict(enumerate(position_dates(series.grid, positions.tolist())))
        requested = {str(d) for d in req.drivers}

        arrays = self._macro_drivers(series, positions, train, requested, market_type)
        # Every check inside the fit (identification, unit roots) sees training periods only; lagged rows up to the
        # base never read a later driver value, so masking changes nothing else.
        train_arrays = {name: np.where(train, x, np.nan) for name, x in arrays.items()}
        fit = fit_macro(y_train, train_arrays, dl.DEFAULT_MAX_LAG[freq])
        valid = not isinstance(fit, str)
        reason = fit if isinstance(fit, str) else None
        components: list[tuple[float, float]] = []  # (log value, se) of every term in the expected movement
        z_event: np.ndarray | None = None
        z_rows: dict[int, np.ndarray] = {}  # each event row's model terms, for the per-step path
        residuals: dict[int, float] = {}
        if isinstance(fit, Fit):
            z_event = np.zeros(len(fit.columns))
            for t in event_rows:
                z = fit.terms(arrays, t)
                if z is None:
                    valid, reason = False, "omil qiymati hodisa davrlarining birida yo‘q"
                    break
                z_rows[t] = z
                z_event += z
            for row in np.flatnonzero(train).tolist():
                z = fit.terms(arrays, row)
                if z is not None and math.isfinite(y[row]):
                    residuals[row] = float(y[row] - z @ fit.coef)

        trend_and_drivers: list[str] = []
        if isinstance(fit, Fit) and valid and z_event is not None:
            const = fit.columns.index("const")
            trend = float(z_event[const] * fit.coef[const])
            trend_se = abs(float(z_event[const])) * math.sqrt(max(float(fit.cov[const, const]), 0.0))
            self.factors["trend"] = _Factor(
                "trend",
                "external",
                evidence_state(trend, trend_se, observed),
                trend,
                trend_se,
                {
                    "steps": len(event_rows),
                    "per_step_log": float(fit.coef[const]),
                    "note": "Doimiy omillar (inflyatsiya ham) yig‘indisi; alohida sababi aniqlanmaydi.",
                },
            )
            trend_and_drivers.append("trend")
            for name in arrays:
                idx = fit.indices(name)
                zi = z_event[idx]
                value = float(zi @ fit.coef[idx])
                se = math.sqrt(max(float(zi @ fit.cov[np.ix_(idx, idx)] @ zi), 0.0))
                factor = self.factors[name]
                factor.contribution, factor.se = value, se
                factor.state = evidence_state(value, se, observed)
                factor.details["lag_profile"] = "; ".join(
                    f"l{c.rsplit('_l', 1)[1]}: {fit.coef[j]:.4f}"
                    for j, c in zip(idx, [fit.columns[j] for j in idx], strict=True)
                )
                trend_and_drivers.append(name)
            macro = float(z_event @ fit.coef)
            macro_se = math.sqrt(max(float(z_event @ fit.cov @ z_event), 0.0))
            components.append((macro, macro_se))
        elif reason:
            for name in arrays:
                self.factors[name].state = "insufficient_evidence"
                self.factors[name].details["reason"] = f"model baholanmadi: {reason}"

        # Seasonality on the macro residuals.
        seasonal: Seasonal | None = None
        if "seasonality" not in requested:
            self.factors["seasonality"] = _not_evaluated("seasonality", "external", "so‘ralmagan")
        elif not (isinstance(fit, Fit) and valid):
            self.factors["seasonality"] = _Factor(
                "seasonality",
                "external",
                "insufficient_evidence",
                details={"reason": f"model baholanmadi: {reason}"},
            )
        else:
            profile = seasonal_profile(residuals, dates, freq)
            if isinstance(profile, str):
                self.factors["seasonality"] = _Factor(
                    "seasonality", "external", "insufficient_evidence", details={"reason": profile}
                )
            else:
                seasonal = profile
                value, se = profile.contribution([dates[t].month for t in event_rows])
                self.factors["seasonality"] = _Factor(
                    "seasonality",
                    "external",
                    evidence_state(value, se, observed),
                    value,
                    se,
                    {
                        "f_stat": profile.f_stat,
                        "p_value": profile.p_value,
                        "n": profile.n,
                        "method": "makro qoldiqlarida kalendar oy o‘rtachalari (markazlashtirilgan), F-test",
                    },
                )
                components.append((value, se))
                residuals = {t: e - profile.effects[dates[t].month] for t, e in residuals.items()}

        # Common market shock: the benchmark's residual after the same macro model and its own seasonal profile.
        benchmark: dict[str, Any] = {"rule": "—", "members": [], "excluded": []}
        bench: np.ndarray | None = None
        shock_steps: ShockSteps | None = None
        if "common_market_shock" not in requested:
            self.factors["common_market_shock"] = _not_evaluated(
                "common_market_shock", "competition", "so‘ralmagan"
            )
        elif entity is None:
            self.factors["common_market_shock"] = _not_evaluated(
                "common_market_shock", "competition", "bozor qatori: umumiy shok qatorning o‘zi"
            )
            benchmark["rule"] = "Bozor qatori (birliklar medianasi): benchmark talab qilinmaydi."
        else:
            peers = independent_units(self.con, self.info, self.known, key, freq, entity, None, req.event_end)
            bench, counts = self._benchmark_changes(peers, positions)
            benchmark = self._benchmark_description(entity, peers, counts, event_rows, bench, observed)
            shock = self._common_shock(
                fit if isinstance(fit, Fit) and valid else None,
                y,
                bench,
                arrays,
                train,
                event_rows,
                residuals,
                dates,
                freq,
                seasonal is not None,
                observed,
                benchmark,
            )
            if shock is not None:
                components.append(shock[0])
                residuals = shock[1]
                shock_steps = shock[2]

        self.factors["retail_benchmark"] = _not_evaluated(
            "retail_benchmark",
            "external",
            "bir darajadagi benchmark umumiy bozor shoki orqali, ulgurji daraja ulgurji narx omili orqali hisobga "
            "olinadi: alohida qo‘shilsa ikki marta hisoblanadi",
        )
        self._internal_and_competition(key, entity, event_rows, positions, series)

        expected = sum(c for c, _ in components) if valid and components else None
        diagnostics: dict[str, float | str | None] = {
            "freq": freq,
            "base_period": series.periods[base_i].isoformat(),
            "end_period": series.periods[end_i].isoformat(),
            "event_steps": len(event_rows),
            "training_rows": len(residuals) if valid else int(np.isfinite(y_train).sum()),
            "transformation": "Δlog",
            "orthogonalization": "makro omillar → mavsumiylik (makro qoldiqlarida) → umumiy shok (benchmark qoldig‘i)",
        }
        prediction_interval = None
        residual = None
        reconciled = True
        innovation: float | None = None
        if isinstance(fit, Fit) and valid and expected is not None:
            dof = max(len(residuals) - len(fit.columns) - (11 if seasonal else 0) - 1, 1)
            in_sample = math.sqrt(sum(e * e for e in residuals.values()) / dof)
            inflation = max(1.0, (fit.oos_rmse or fit.sigma) / fit.sigma) if fit.sigma > 0 else 1.0
            innovation = in_sample * inflation
            var = len(event_rows) * innovation**2 + sum(se * se for _, se in components)
            sd = math.sqrt(var)
            residual = observed - expected
            # The contributions as displayed (rounded), every factor that shows one: they must make up the expected
            # change, so a contribution shown but not in the model total, or the reverse, is caught here.
            shown = [c for f in self.factors.values() if (c := _r(f.contribution)) is not None]
            check = reconcile(observed, shown, residual)
            reconciled = abs(check) <= DECOMPOSITION_TOL
            if not reconciled:
                self.limitations.append(
                    "Narx o‘zgarishi tarkibiy qismlarga ajratilmadi: ko‘rsatilgan hissalar va qoldiq kuzatilgan "
                    f"o‘zgarishga teng emas (farq {abs(check):.1e} log punkt, chegara {DECOMPOSITION_TOL:.0e})."
                )
            prediction_interval = Uncertainty(
                se=_r(sd),
                ci_low=pct(expected - dl.Z95 * sd),
                ci_high=pct(expected + dl.Z95 * sd),
                level=0.95,
                method="se log birlikda, chegaralar foizda; dispersiya: k·σ² (namunadan tashqari RMSE nisbati bilan) + parametrlar",
            )
            diagnostics.update(
                {
                    "lags": fit.lags,
                    "oos_rmse": _r(fit.oos_rmse),
                    "null_oos_rmse": _r(fit.null_oos_rmse),
                    "oos_skill": _r(1 - fit.oos_rmse / fit.null_oos_rmse)
                    if fit.oos_rmse and fit.null_oos_rmse
                    else None,
                    "ljung_box_p": _r(fit.diagnostics.get("ljung_box_p")),
                    "adf_p": _r(fit.diagnostics.get("adf_p")),
                    "stability": str(fit.diagnostics.get("stability", "not_evaluated")),
                    "innovation_sd": _r(innovation),
                    "prediction_sd": _r(sd),
                    "residual_z": _r(residual / sd) if sd > 0 else None,
                    "drivers_in_model": ", ".join(trend_and_drivers),
                    "decomposition_check": _r(check, 12),
                    "decomposition_tolerance": DECOMPOSITION_TOL,
                }
            )
        else:
            diagnostics["reason"] = reason
            # Lead decision: a run that cannot be decomposed is a 200 with decomposition_valid=false and the reason
            # stated first among the limitations.
            self.limitations.append(f"Narx o‘zgarishi tarkibiy qismlarga ajratilmadi: {reason}.")

        self.limitations.extend(
            [
                "Qoldiq — mavjud ma’lumot izohlamagan qism. U kartel faoliyati yoki kelishuv isboti emas: modelda "
                "yo‘q omillar (ichki xarajatlar, zaxiralar, aksiyalar), ma’lumot xatolari yoki tasodif ham sabab "
                "bo‘lishi mumkin.",
                "Log hissalar qo‘shiladi; foizdagi hissalar alohida o‘tkaziladi va qo‘shilmaydi.",
                "Model faqat hodisagacha bo‘lgan ma’lumotda baholangan; sababiyat emas, statistik bog‘liqlik.",
            ]
        )
        if entity is not None and entity.is_aggregate:
            self.limitations.append("Agregat (o‘rtacha) qator: izoh alohida sotuvchiga tegishli emas.")
        if not self.info.observed_family:
            self.limitations.append(
                "Sintetik baholash ma’lumoti: natija faqat usulni sinash uchun, bozor narxlari haqida emas."
            )

        model = (
            PathModel(fit, z_rows, list(arrays), seasonal, shock_steps, innovation)
            if isinstance(fit, Fit) and valid and expected is not None and innovation is not None
            else None
        )
        path = expected_path(series, positions, base_i, event_rows, dates, model)
        comparison = (
            model_comparison(fit, y, arrays, train, bench, freq) if isinstance(fit, Fit) and valid else []
        )
        has_drivers = isinstance(fit, Fit) and len(fit.columns) > 1
        defensible, attribution_note = attribution_rule(comparison, has_drivers)
        if not defensible and attribution_note:
            self.limitations.append(attribution_note)
        classes = [str(d["data_class"]) for d in self.inputs]
        context = output_context(self.con, self.info, self.ctx.snapshot_id, classes)
        context = context.model_copy(update={"provenance": output_class(classes)})
        order = [
            "trend",
            "usd_uzs",
            "wholesale_price",
            "inflation",
            "fuel",
            "seasonality",
            "common_market_shock",
            "retail_benchmark",
        ]
        ordered = [self.factors[f] for f in order if f in self.factors]
        ordered += [f for name, f in self.factors.items() if name not in order]
        run_id = uuid7()
        out = ExplanationOut(
            id=str(run_id),
            context=context,
            product_key=req.product_key,
            entity_label=entity.display_label if entity else None,
            event_start=req.event_start,
            event_end=req.event_end,
            observed_change_pct=pct(observed) or 0.0,
            expected_change_pct=pct(expected) if valid else None,
            residual_change_pct=pct(residual),
            prediction_interval=prediction_interval,
            decomposition_valid=bool(valid and expected is not None and reconciled),
            factors=[f.out(observed) for f in ordered],
            unavailable_variables=self.unavailable,
            benchmark=benchmark,
            diagnostics=diagnostics,
            model_version=MODEL_VERSION,
            limitations=self.limitations,
            path=path,
            base_price=float(series.price[base_i]),
            unit_label=self._unit_label(key, entity),
            model_comparison=comparison,
            attribution_defensible=defensible,
            attribution_note_uz=attribution_note,
        )
        event = {
            "dataset_id": req.dataset_id,
            "event_start": req.event_start.isoformat(),
            "event_end": req.event_end.isoformat(),
            "signal_id": req.signal_id,
            "episode_id": req.episode_id,
            "observed_log": observed,
        }
        scope = {
            "entity_id": req.entity_id,
            "price_type": price_type,
            "market_type": market_type,
            "freq": freq,
            "geography": {"region_id": entity.region_id, "district": entity.district} if entity else None,
        }
        model_spec = {
            "drivers_requested": list(req.drivers),
            "drivers_in_model": trend_and_drivers,
            "lags": fit.lags if isinstance(fit, Fit) else None,
            "max_lag": dl.DEFAULT_MAX_LAG[freq],
            "lag_selection": "siljuvchi boshlang‘ich nuqta, juftlangan bir SE qoidasi",
            "transformation": "Δlog",
            "training_end": series.periods[base_i].isoformat(),
            "seasonality": seasonal is not None,
        }
        status = "completed" if out.decomposition_valid else "insufficient_data"
        return Explanation(out, event, scope, model_spec, benchmark, self.inputs, status)

    # -------------------------------------------------------------------------------------- pieces

    def _unit_label(self, key: SeriesKey, entity: EntityInfo | None) -> str | None:
        """The series' price unit, from the rows the series is built from (obs_series._load's predicates up to the
        event end): stated only when they all carry one label, never picked from several."""
        clauses = [
            "dataset_id = ?",
            "product_key = ?",
            "price_type = ?",
            "eligible",
            "price_value > 0",
            "obs_date <= ?",
        ]
        params: list[Any] = [key.dataset_id, key.product_key, key.price_type, self.req.event_end]
        if entity is not None:
            clauses.append("entity_id = ?")
            params.append(entity.entity_id)
        units = self.con.execute(
            f"SELECT DISTINCT price_unit_label FROM obs.price_observations WHERE {' AND '.join(clauses)}",
            params,
        ).fetchall()
        return str(units[0][0]) if len(units) == 1 else None

    def _market_type(self, key: SeriesKey, entity: EntityInfo | None) -> str:
        sql = (
            "SELECT market_type, count(*) FROM obs.price_observations WHERE dataset_id = ? AND product_key = ?"
            " AND price_type = ?"
        )
        params: list[Any] = [key.dataset_id, key.product_key, key.price_type]
        if entity:
            sql += " AND entity_id = ?"
            params.append(entity.entity_id)
        row = self.con.execute(sql + " GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 1", params).fetchone()
        return str(row[0]) if row else "exchange"

    def _grid_changes(
        self, series: ObsSeries, levels: dict[date, float], positions: np.ndarray
    ) -> np.ndarray:
        idx = series.grid.index(list(levels))
        mapped = {int(i): v for i, v in zip(idx.tolist(), levels.values(), strict=True) if i >= 0}
        return changes_on_grid(mapped, positions)

    def _macro_drivers(
        self,
        series: ObsSeries,
        positions: np.ndarray,
        train: np.ndarray,
        requested: set[str],
        market_type: str,
    ) -> dict[str, np.ndarray]:
        arrays: dict[str, np.ndarray] = {}
        for driver, (factor_id, _label, missing) in MACRO.items():
            if driver not in requested:
                self.factors[driver] = _not_evaluated(driver, "external", "so‘ralmagan")
                continue
            resolved = self._factor_id(factor_id)
            if resolved is None:
                self.factors[driver] = _not_evaluated(driver, "external", missing)
                self.unavailable.append(
                    {"factor": driver, "label_uz": LABELS[driver], "missing_source": missing}
                )
                continue
            levels = factor_levels(self.con, self.info, resolved, series.freq)
            x = self._grid_changes(series, levels.levels, positions)
            for dataset_id, data_class in levels.datasets:
                self.inputs.append(
                    {
                        "role": driver,
                        "dataset_id": dataset_id,
                        "data_class": data_class,
                        "factor_id": resolved,
                        "snapshot_id": self.ctx.snapshot_id,
                    }
                )
            self._add_driver(
                driver,
                x,
                train,
                {"factor_id": resolved, "source": ", ".join(d for d, _ in levels.datasets)},
                arrays,
            )
        if "wholesale_price" not in requested:
            self.factors["wholesale_price"] = _not_evaluated("wholesale_price", "external", "so‘ralmagan")
        elif market_type != "retail":
            self.factors["wholesale_price"] = _not_evaluated(
                "wholesale_price",
                "external",
                "qator o‘zi birja yoki ulgurji narx: ulgurji omil chakana qatorlar uchun",
            )
        else:
            found = wholesale_levels(self.con, self.info, series.product_key, series.freq)
            if isinstance(found, str):
                self.factors["wholesale_price"] = _not_evaluated("wholesale_price", "external", found)
                self.unavailable.append(
                    {
                        "factor": "wholesale_price",
                        "label_uz": LABELS["wholesale_price"],
                        "missing_source": found,
                    }
                )
            else:
                ws_levels, chosen, datasets = found
                for dataset_id, data_class in datasets:
                    self.inputs.append(
                        {
                            "role": "wholesale_price",
                            "dataset_id": dataset_id,
                            "data_class": data_class,
                            "price_type": chosen,
                            "snapshot_id": self.ctx.snapshot_id,
                        }
                    )
                x = self._grid_changes(series, ws_levels, positions)
                self._add_driver(
                    "wholesale_price",
                    x,
                    train,
                    {"price_type": chosen, "source": ", ".join(d for d, _ in datasets)},
                    arrays,
                )
        return arrays

    def _factor_id(self, prefix: str) -> str | None:
        where, params = factor_scope(self.info)
        row = self.con.execute(
            f"SELECT factor_id FROM obs.factor_observations WHERE {where} AND (factor_id = ? OR factor_id LIKE ?)"
            " GROUP BY 1 ORDER BY count(*) DESC, 1 LIMIT 1",
            [*params, prefix, f"{prefix}\\_%"],
        ).fetchone()
        return str(row[0]) if row else None

    def _add_driver(
        self,
        name: str,
        x: np.ndarray,
        train: np.ndarray,
        details: dict[str, Any],
        arrays: dict[str, np.ndarray],
    ) -> None:
        reason = dl.driver_identifiable(np.where(train, x, np.nan))
        event_change = float(np.nansum(np.where(~train, x, 0.0)))
        details = {**details, "driver_event_change_pct": pct(event_change)}
        if reason:
            self.factors[name] = _Factor(
                name, "external", "insufficient_evidence", details={"reason": reason, **details}
            )
            return
        arrays[name] = x
        self.factors[name] = _Factor(name, "external", "insufficient_evidence", details=details)

    def _benchmark_changes(self, peers: Peers, positions: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        levels = peers.unit_levels()
        per_unit = [changes_on_grid(lv, positions) for lv in levels.values()]
        if not per_unit:
            return np.full(positions.size, np.nan), np.zeros(positions.size, dtype=int)
        stack = np.vstack(per_unit)
        counts = np.isfinite(stack).sum(axis=0)
        with warnings.catch_warnings(), np.errstate(all="ignore"):
            warnings.simplefilter("ignore", RuntimeWarning)
            median = np.nanmedian(stack, axis=0)
        return np.where(counts >= MIN_BENCHMARK_UNITS, median, np.nan), counts

    def _benchmark_description(
        self,
        entity: EntityInfo,
        peers: Peers,
        counts: np.ndarray,
        event_rows: list[int],
        bench: np.ndarray,
        observed: float,
    ) -> dict[str, Any]:
        members = []
        for unit, series_list in sorted(peers.units.items()):
            labels = [
                self.known[str(s.entity_id)].display_label
                for s in series_list
                if str(s.entity_id) in self.known
            ]
            members.append({"unit": unit, "entities": ", ".join(labels)})
        excluded = [{"entity": entity.display_label, "reason": "izohlanayotgan birlik"}]
        excluded += [
            {
                "entity": self.known[str(s.entity_id)].display_label,
                "reason": "bir egaga tegishli (tasdiqlangan)",
            }
            for s in peers.siblings
        ]
        event_values = bench[event_rows] if event_rows else np.array([])
        change = float(event_values.sum()) if event_values.size and np.isfinite(event_values).all() else None
        return {
            "rule": (
                "Shu ma’lumotlar to‘plami, mahsulot kaliti va narx turidagi boshqa mustaqil birliklar medianasi "
                "(Δlog); izohlanayotgan birlik va uning tasdiqlangan egasiga tegishli birliklar kirmaydi; agregatlar "
                f"faqat agregatlar bilan. Davr uchun kamida {MIN_BENCHMARK_UNITS} birlik kerak."
            ),
            "members": members,
            "excluded": excluded,
            "members_in_event_min": int(counts[event_rows].min()) if event_rows else 0,
            "observed_change_pct": pct(change),
            "candidate_change_pct": pct(observed),
            "comparability": "bir xil mahsulot kaliti, narx turi va chastota",
        }

    def _common_shock(
        self,
        fit: Fit | None,
        y: np.ndarray,
        bench: np.ndarray,
        arrays: dict[str, np.ndarray],
        train: np.ndarray,
        event_rows: list[int],
        residuals: dict[int, float],
        dates: dict[int, date],
        freq: str,
        deseasonalize: bool,
        observed: float,
        benchmark: dict[str, Any],
    ) -> tuple[tuple[float, float], dict[int, float], ShockSteps] | None:
        name = "common_market_shock"
        event_bench = bench[event_rows] if event_rows else np.array([])
        if not event_rows or not np.isfinite(event_bench).all():
            self.factors[name] = _Factor(
                name,
                "competition",
                "insufficient_evidence",
                details={
                    "reason": f"benchmark hodisaning har bir davrida kamida {MIN_BENCHMARK_UNITS} mustaqil birlik bilan "
                    "kuzatilmagan"
                },
            )
            return None
        bench_change = float(event_bench.sum())

        def cross_check(reason: str) -> None:
            """Without an estimable loading: compare the benchmark's own move with the candidate's (no contribution).
            A benchmark that moved with the candidate is consistent with a common shock; one that stayed flat or moved
            the other way contradicts it."""
            if abs(observed) < MATERIAL or (
                bench_change * observed > 0 and abs(bench_change) >= 0.5 * abs(observed)
            ):
                state = "consistent_with_available_data"
            elif abs(bench_change) < NEGLIGIBLE_SHARE * abs(observed) or bench_change * observed < 0:
                state = "contradicted_by_available_data"
            else:
                state = "insufficient_evidence"
            self.factors[name] = _Factor(
                name,
                "competition",
                state,
                details={
                    "benchmark_change_pct": pct(bench_change),
                    "reason": reason,
                    "cross_check": "faqat benchmark va nomzod o‘zgarishining yo‘nalishi va hajmi taqqoslandi",
                },
            )

        if fit is None:
            cross_check("model baholanmadi: yuklama (γ) hisoblanmaydi")
            return None
        train_rows = [int(t) for t in np.flatnonzero(train)]
        refitted = refit(fit, bench, arrays, train_rows)
        if refitted is None:
            cross_check(
                f"benchmark hodisagacha {MIN_TRAIN_ROWS} tadan kam davrda kuzatilgan: yuklama (γ) hisoblanmaydi"
            )
            return None
        bench_fit, bench_resid = refitted
        bench_steps: dict[int, float] = {}  # each event row's benchmark residual shock
        for t in event_rows:
            z = bench_fit.terms(arrays, t)
            if z is None:
                cross_check("benchmark modeli uchun omil qiymati hodisa davrida yo‘q")
                return None
            bench_steps[t] = float(bench[t] - z @ bench_fit.coef)
        if deseasonalize:
            profile = seasonal_profile(bench_resid, dates, freq)
            if not isinstance(profile, str):
                bench_resid = {t: e - profile.effects[dates[t].month] for t, e in bench_resid.items()}
                bench_steps = {t: e - profile.effects[dates[t].month] for t, e in bench_steps.items()}
        bench_event = sum(bench_steps[t] for t in event_rows)
        common = sorted(set(residuals) & set(bench_resid))
        if len(common) < MIN_TRAIN_ROWS:
            cross_check(
                f"nomzod va benchmark qoldiqlari {len(common)} davrda ustma-ust; kamida {MIN_TRAIN_ROWS} kerak"
            )
            return None
        e_c = np.array([residuals[t] for t in common])
        e_b = np.array([bench_resid[t] for t in common])
        if float(np.std(e_b)) < 1e-12:
            cross_check("benchmark qoldiqlari hodisagacha o‘zgarmagan: yuklama (γ) hisoblanmaydi")
            return None
        x = e_b[:, None]
        gamma = float(np.linalg.lstsq(x, e_c, rcond=None)[0][0])
        se_gamma = math.sqrt(max(float(dl.hac_cov(x, e_c - gamma * e_b)[0, 0]), 0.0))
        value = gamma * bench_event
        se = abs(bench_event) * se_gamma
        self.factors[name] = _Factor(
            name,
            "competition",
            evidence_state(value, se, observed),
            value,
            se,
            {
                "loading_gamma": gamma,
                "loading_se": se_gamma,
                "benchmark_residual_shock_log": bench_event,
                "benchmark_change_pct": pct(bench_change),
                "n": len(common),
                "method": "nomzod qoldig‘i = γ · benchmark qoldig‘i (makro va mavsumiylikdan keyin), HAC",
            },
        )
        benchmark["residual_shock_pct"] = pct(bench_event)
        benchmark["loading_gamma"] = _r(gamma)
        updated = dict(residuals)
        for t, eb in zip(common, e_b.tolist(), strict=True):
            updated[t] = residuals[t] - gamma * eb
        return (value, se), updated, ShockSteps(gamma, se_gamma, bench_steps)

    def _internal_and_competition(
        self,
        key: SeriesKey,
        entity: EntityInfo | None,
        event_rows: list[int],
        positions: np.ndarray,
        series: ObsSeries,
    ) -> None:
        for factor, missing in INTERNAL:
            self.factors[factor] = _not_evaluated(factor, "internal", missing)
            self.unavailable.append({"factor": factor, "label_uz": LABELS[factor], "missing_source": missing})
        promo_sql = (
            "SELECT count(*) FROM obs.price_observations WHERE dataset_id = ? AND product_key = ? AND price_type = ?"
            " AND promo IS NOT NULL AND obs_date BETWEEN ? AND ?"
        )
        params: list[Any] = [
            key.dataset_id,
            key.product_key,
            key.price_type,
            self.req.event_start,
            self.req.event_end,
        ]
        if entity:
            promo_sql += " AND entity_id = ?"
            params.append(entity.entity_id)
        promo = int(self.con.execute(promo_sql, params).fetchone()[0])  # type: ignore[index]
        if promo:
            self.factors["promotions"] = _not_evaluated(
                "promotions",
                "internal",
                "aksiya belgisi bor, lekin modelga kiritilmagan",
                promo_observations=promo,
            )
        else:
            missing = "Narx kuzatuvlaridagi aksiya belgisi: hodisa davrida kuzatilmagan (manba bermaydi)"
            self.factors["promotions"] = _not_evaluated("promotions", "internal", missing)
            self.unavailable.append(
                {"factor": "promotions", "label_uz": LABELS["promotions"], "missing_source": missing}
            )
        self._supply(key, entity, series)
        self.factors["residual_synchronization"] = _not_evaluated(
            "residual_synchronization",
            "competition",
            "raqobatchilar qoldiqlarining sinxronligi narx sinxronligi skrining signallarida tekshiriladi",
        )
        missing = (
            "bozorga kirish-chiqish va ulushlar uchun to‘liq sotuvchilar ro‘yxati va savdo hajmlari kerak"
        )
        self.factors["market_structure_change"] = _not_evaluated(
            "market_structure_change", "competition", missing
        )
        self.unavailable.append(
            {
                "factor": "market_structure_change",
                "label_uz": LABELS["market_structure_change"],
                "missing_source": missing,
            }
        )

    def _supply(self, key: SeriesKey, entity: EntityInfo | None, series: ObsSeries) -> None:
        sql = (
            "SELECT sum(offered_qty) FILTER (WHERE obs_date BETWEEN ? AND ?),"
            " sum(offered_qty) FILTER (WHERE obs_date BETWEEN ? AND ?), count(*)"
            " FROM obs.supply_observations WHERE dataset_id = ? AND product_key = ?"
        )
        span = (self.req.event_end - self.req.event_start).days + 1
        pre_start = self.req.event_start - timedelta(days=span)
        pre_end = self.req.event_start - timedelta(days=1)
        params: list[Any] = [
            self.req.event_start,
            self.req.event_end,
            pre_start,
            pre_end,
            key.dataset_id,
            key.product_key,
        ]
        if entity:
            sql += " AND entity_id = ?"
            params.append(entity.entity_id)
        during, before, n = self.con.execute(sql, params).fetchone()  # type: ignore[misc]
        if not n:
            missing = "Taklif hajmi kuzatuvlari: bu qator uchun kuzatilmagan"
            self.factors["supply_change"] = _not_evaluated("supply_change", "competition", missing)
            self.unavailable.append(
                {"factor": "supply_change", "label_uz": LABELS["supply_change"], "missing_source": missing}
            )
            return
        change = None
        if during and before and float(before) > 0:
            change = pct(math.log(float(during) / float(before)))
        self.factors["supply_change"] = _Factor(
            "supply_change",
            "competition",
            "insufficient_evidence",
            details={
                "offered_before": float(before) if before is not None else None,
                "offered_during": float(during) if during is not None else None,
                "offered_change_pct": change,
                "window_days": span,
                "reason": "taklif hajmi tavsifiy: modelga kiritilmagan, ta’sir hajmi baholanmaydi",
            },
        )


def explain(ctx: AnalyticsContext, req: ExplanationRequest) -> Explanation:
    return Explainer(ctx, req).run()


__all__ = ["MODEL_VERSION", "Explanation", "evidence_state", "explain"]
