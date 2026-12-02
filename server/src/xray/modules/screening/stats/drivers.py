"""Distributed-lag driver models for price changes, validated out of sample.

Model (directive 04, pass-through):

    Δlog P_t = α + Σ_{l=0..L} β_l Δlog W_{t−l} + Σ_{l=0..L} γ_l Δlog FX_{t−l} + ε_t

All variables are log changes between adjacent grid periods; a row enters only when every term is a valid adjacent
change (a gap is missing, never zero). Lag length L is chosen by rolling-origin evaluation: for every origin after
`min_train` rows the model is fitted on the rows before it and predicts the next row (expanding window, time order kept).
The candidate with the lowest out-of-sample RMSE wins; ties go to the shorter lag. Every candidate and the null model
(α only: drift) are scored on the same rows. Coefficients of the final fit carry Newey-West (HAC) standard errors.

Identification guards (a coefficient is estimated only when the data support it):
  * at least MIN_ROWS usable rows and MIN_TRAIN rows before the first forecast origin;
  * every driver varies: its changes are not a constant drift (std / (|mean| + std) ≥ 0.1) and at least
    MIN_INFORMATIVE periods deviate from its median change by more than half a standard deviation, so one step in
    the driver cannot identify a slope on its own;
  * the design is well conditioned (condition number below 1e6).

Diagnostics: Ljung-Box (residual autocorrelation), ADF (stationarity of each log-change series), a split-sample
stability check of the long-run effects and the out-of-sample skill versus the null model."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

MIN_ROWS = 24
MIN_TRAIN = 16
MIN_INFORMATIVE = 5
MAX_CONDITION = 1e6
DEFAULT_MAX_LAG = {"day": 5, "week": 4, "month": 3}
Z95 = 1.959963984540054


@dataclass
class Design:
    y: np.ndarray
    x: np.ndarray  # with the constant in column 0
    columns: list[str]
    rows: np.ndarray  # positions (row numbers in the aligned input) of the usable rows


def lagged_design(y: np.ndarray, drivers: Mapping[str, np.ndarray], lags: int) -> Design:
    """Rows t where y_t and every driver at t, t−1, …, t−lags are finite. Inputs are aligned on one grid."""
    n = y.size
    names = ["const"]
    for name in drivers:
        names.extend(f"{name}_l{lag}" for lag in range(lags + 1))
    first = lags
    rows: list[int] = []
    data: list[list[float]] = []
    for t in range(first, n):
        if not math.isfinite(y[t]):
            continue
        row = [1.0]
        ok = True
        for series in drivers.values():
            for lag in range(lags + 1):
                value = series[t - lag]
                if not math.isfinite(value):
                    ok = False
                    break
                row.append(float(value))
            if not ok:
                break
        if ok:
            rows.append(t)
            data.append(row)
    x = np.array(data, dtype=float).reshape(len(data), len(names))
    return Design(np.array([y[t] for t in rows], dtype=float), x, names, np.array(rows, dtype=np.int64))


def _ols(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    coef, *_ = np.linalg.lstsq(x, y, rcond=None)
    return np.asarray(coef, dtype=float)


def rolling_origin_errors(x: np.ndarray, y: np.ndarray, min_train: int) -> np.ndarray:
    """One-step-ahead errors with an expanding window: fit on rows [0, i), predict row i."""
    errors = []
    for i in range(min_train, y.size):
        coef = _ols(x[:i], y[:i])
        errors.append(y[i] - float(x[i] @ coef))
    return np.array(errors, dtype=float)


def select_lag(errors_by_lag: dict[int, np.ndarray]) -> int:
    """One-standard-error rule, paired: the shortest lag whose out-of-sample squared errors exceed those of the
    lowest-MSE lag by no more than one standard error of the mean paired difference (same rolling origins, so an
    outlier common to both models cancels). Extra lags must earn their place; a marginal out-of-sample gain from
    noise does not lengthen the model."""
    sq = {lag: e**2 for lag, e in errors_by_lag.items() if e.size}
    best = min(sq, key=lambda lag: (float(np.mean(sq[lag])), lag))
    accepted = []
    for lag, values in sq.items():
        diff = values - sq[best]
        se = float(np.std(diff, ddof=1) / math.sqrt(diff.size)) if diff.size > 1 else 0.0
        if float(np.mean(diff)) <= se:
            accepted.append(lag)
    return min(accepted)


def rmse(errors: np.ndarray) -> float | None:
    return float(math.sqrt(np.mean(errors**2))) if errors.size else None


def hac_cov(x: np.ndarray, resid: np.ndarray, max_lags: int | None = None) -> np.ndarray:
    """Newey-West covariance with Bartlett weights; lag truncation floor(4 (n/100)^(2/9))."""
    n, k = x.shape
    if max_lags is None:
        max_lags = int(math.floor(4 * (n / 100.0) ** (2.0 / 9.0)))
    xtx_inv = np.linalg.pinv(x.T @ x)
    u = x * resid[:, None]
    s = u.T @ u
    for lag in range(1, max_lags + 1):
        weight = 1.0 - lag / (max_lags + 1.0)
        gamma = u[lag:].T @ u[:-lag]
        s += weight * (gamma + gamma.T)
    dof = n / max(n - k, 1)
    return np.asarray(dof * xtx_inv @ s @ xtx_inv, dtype=float)


def driver_identifiable(values: np.ndarray) -> str | None:
    """None when a driver's changes can identify a slope, else the reason (Uzbek)."""
    v = values[np.isfinite(values)]
    if v.size < MIN_ROWS:
        return f"omil o‘zgarishlari {v.size} ta; kamida {MIN_ROWS} ta kerak"
    sd = float(np.std(v))
    if sd < 1e-9 or sd / (abs(float(np.mean(v))) + sd) < 0.1:
        return "omil deyarli bir xil sur’atda o‘zgaradi (doimiy drift): ta’sirini kesishma (α) dan ajratib bo‘lmaydi"
    informative = int(np.sum(np.abs(v - np.median(v)) > 0.5 * sd))
    if informative < MIN_INFORMATIVE:
        return (
            f"omil o‘zgarishi faqat {informative} ta davrda mujassam; kamida {MIN_INFORMATIVE} ta mustaqil o‘zgarish "
            "kerak (bitta sakrash qiyalikni aniqlamaydi)"
        )
    return None


@dataclass
class LagModel:
    drivers: list[str]
    lags: int
    columns: list[str]
    coef: np.ndarray
    cov: np.ndarray
    n: int
    sigma: float  # in-sample residual standard deviation
    oos_rmse: float | None
    null_oos_rmse: float | None
    oos_n: int
    oos_sigma: float  # out-of-sample error standard deviation (prediction intervals)
    lag_scores: dict[int, float | None]
    residuals: np.ndarray
    rows: np.ndarray
    diagnostics: dict[str, float | str | None] = field(default_factory=dict)

    def term_indices(self, driver: str) -> list[int]:
        return [i for i, c in enumerate(self.columns) if c.startswith(f"{driver}_l")]

    def long_run(self, driver: str) -> tuple[float, float]:
        """Σ_l coefficient and its HAC standard error."""
        idx = self.term_indices(driver)
        value = float(self.coef[idx].sum())
        var = float(self.cov[np.ix_(idx, idx)].sum())
        return value, math.sqrt(max(var, 0.0))

    def lag_profile(self, driver: str) -> list[tuple[int, float, float]]:
        out = []
        for i in self.term_indices(driver):
            lag = int(self.columns[i].rsplit("_l", 1)[1])
            out.append((lag, float(self.coef[i]), math.sqrt(max(float(self.cov[i, i]), 0.0))))
        return out

    def response_lag(self, driver: str) -> int | None:
        """The first lag whose coefficient is significant at 95 %, else None."""
        for lag, value, se in self.lag_profile(driver):
            if se > 0 and abs(value / se) >= Z95:
                return lag
        return None

    @property
    def skill(self) -> float | None:
        """1 − RMSE_model / RMSE_null out of sample: > 0 means the drivers beat the drift-only forecast."""
        if self.oos_rmse is None or not self.null_oos_rmse:
            return None
        return 1.0 - self.oos_rmse / self.null_oos_rmse

    def validation(self) -> dict[str, float | str | None]:
        out: dict[str, float | str | None] = {
            "lags": float(self.lags),
            "n": float(self.n),
            "oos_n": float(self.oos_n),
            "oos_rmse": self.oos_rmse,
            "null_oos_rmse": self.null_oos_rmse,
            "oos_skill": self.skill,
            "residual_sd": self.sigma,
            "split": "rolling_origin_expanding",
        }
        out.update(self.diagnostics)
        # Strict JSON downstream (JSONB, API): a non-finite diagnostic is "not evaluable", never NaN.
        return {k: None if isinstance(v, float) and not math.isfinite(v) else v for k, v in out.items()}


def _ljung_box_p(resid: np.ndarray, lags: int) -> float | None:
    try:
        from statsmodels.stats.diagnostic import acorr_ljungbox

        table = acorr_ljungbox(resid, lags=[max(1, lags)], return_df=True)
        value = float(table["lb_pvalue"].iloc[0])
        return value if math.isfinite(value) else None  # constant residuals give NaN: not evaluable
    except Exception:  # noqa: BLE001 - a diagnostic never breaks an estimate
        return None


def adf_p(values: np.ndarray) -> float | None:
    v = values[np.isfinite(values)]
    if v.size < 12 or float(np.std(v)) < 1e-12:
        return None
    try:
        import warnings

        from statsmodels.tsa.stattools import adfuller

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            return float(adfuller(v, autolag="AIC")[1])
    except Exception:  # noqa: BLE001
        return None


def fit_lag_model(
    y: np.ndarray,
    drivers: Mapping[str, np.ndarray],
    max_lag: int,
    min_train: int = MIN_TRAIN,
    min_rows: int = MIN_ROWS,
) -> LagModel | str:
    """Select the lag length out of sample, fit on every usable row and run the diagnostics. Returns the reason
    (Uzbek) when the data do not support an estimate."""
    if not drivers:
        return "omil yo‘q"
    for name, values in drivers.items():
        reason = driver_identifiable(values)
        if reason:
            return f"{name}: {reason}"
    common = lagged_design(y, drivers, max_lag)
    if common.y.size < min_rows or common.y.size <= min_train + 2:
        return (
            f"yaroqli qatorlar {common.y.size} ta (barcha lag va omillar bo‘yicha); kamida {max(min_rows, min_train + 3)} "
            "ta kerak"
        )
    scores: dict[int, float | None] = {}
    errors_by_lag: dict[int, np.ndarray] = {}
    for lags in range(max_lag + 1):
        design = lagged_design(y, drivers, lags)
        same = np.isin(design.rows, common.rows)  # every candidate is scored on the same rows
        errors = rolling_origin_errors(design.x[same], design.y[same], min_train)
        errors_by_lag[lags] = errors
        scores[lags] = rmse(errors)
    null_errors = rolling_origin_errors(common.x[:, :1], common.y, min_train)
    best = select_lag(errors_by_lag)
    final = lagged_design(y, drivers, best)
    if np.linalg.cond(final.x) > MAX_CONDITION:
        return "omillar orasida kuchli multikollinearlik (shart soni > 1e6): ta’sirlarni ajratib bo‘lmaydi"
    coef = _ols(final.x, final.y)
    resid = final.y - final.x @ coef
    cov = hac_cov(final.x, resid)
    k = final.x.shape[1]
    sigma = float(math.sqrt(np.sum(resid**2) / max(final.y.size - k, 1)))
    oos = errors_by_lag[best]
    model = LagModel(
        drivers=list(drivers),
        lags=best,
        columns=final.columns,
        coef=coef,
        cov=cov,
        n=int(final.y.size),
        sigma=sigma,
        oos_rmse=rmse(oos),
        null_oos_rmse=rmse(null_errors),
        oos_n=int(oos.size),
        oos_sigma=float(np.std(oos, ddof=1)) if oos.size > 1 else sigma,
        lag_scores=scores,
        residuals=resid,
        rows=final.rows,
    )
    model.diagnostics = _diagnostics(model, final, y, drivers)
    return model


def _diagnostics(
    model: LagModel, design: Design, y: np.ndarray, drivers: Mapping[str, np.ndarray]
) -> dict[str, float | str | None]:
    out: dict[str, float | str | None] = {
        "ljung_box_p": _ljung_box_p(model.residuals, min(10, max(1, model.n // 5))),
        "adf_p_price": adf_p(y),
        "condition_number": float(np.linalg.cond(design.x)),
    }
    for name, values in drivers.items():
        out[f"adf_p_{name}"] = adf_p(values)
    # Stability: long-run effects on the first and second half of the rows (z of the difference).
    half = design.y.size // 2
    if half >= design.x.shape[1] + 3:
        worst = 0.0
        for name in drivers:
            idx = model.term_indices(name)
            parts = []
            for sl in (slice(0, half), slice(half, None)):
                xs, ys = design.x[sl], design.y[sl]
                coef = _ols(xs, ys)
                resid = ys - xs @ coef
                cov = hac_cov(xs, resid)
                parts.append((float(coef[idx].sum()), float(cov[np.ix_(idx, idx)].sum())))
            (a, va), (b, vb) = parts
            se = math.sqrt(max(va + vb, 0.0))
            if se > 0:
                worst = max(worst, abs(a - b) / se)
        out["stability_max_z"] = worst
        out["stability"] = "stable" if worst < Z95 else "unstable"
    else:
        out["stability"] = "not_evaluated"
    return out


def asymmetry(
    y: np.ndarray, driver: np.ndarray, lags: int, min_each: int = 8
) -> tuple[float, float, float, float, int, int] | str:
    """Positive versus negative driver changes as separate regressors (sum over lags each).

    Returns (positive response, its se, negative response, its se, n_positive, n_negative) or the reason."""
    v = driver[np.isfinite(driver)]
    n_pos = int(np.sum(v > 1e-9))
    n_neg = int(np.sum(v < -1e-9))
    if n_pos < min_each or n_neg < min_each:
        return f"musbat {n_pos} ta va manfiy {n_neg} ta omil o‘zgarishi bor; har biridan kamida {min_each} ta kerak"
    pos = np.where(np.isfinite(driver), np.maximum(driver, 0.0), np.nan)
    neg = np.where(np.isfinite(driver), np.minimum(driver, 0.0), np.nan)
    design = lagged_design(y, {"pos": pos, "neg": neg}, lags)
    if design.y.size < MIN_ROWS:
        return f"yaroqli qatorlar {design.y.size} ta; kamida {MIN_ROWS} ta kerak"
    coef = _ols(design.x, design.y)
    resid = design.y - design.x @ coef
    cov = hac_cov(design.x, resid)
    out = []
    for prefix in ("pos", "neg"):
        idx = [i for i, c in enumerate(design.columns) if c.startswith(f"{prefix}_l")]
        out.append((float(coef[idx].sum()), math.sqrt(max(float(cov[np.ix_(idx, idx)].sum()), 0.0))))
    return out[0][0], out[0][1], out[1][0], out[1][1], n_pos, n_neg


def cumulative_contribution(
    model: LagModel, driver: str, values: np.ndarray, event_rows: Sequence[int]
) -> tuple[float, float] | None:
    """Σ over event rows t of Σ_l coef_l · x_{t−l}, and its standard error from the coefficient covariance.

    None when a lagged driver value inside the event is missing."""
    idx = model.term_indices(driver)
    total = np.zeros(len(idx))
    for t in event_rows:
        for j, i in enumerate(idx):
            lag = int(model.columns[i].rsplit("_l", 1)[1])
            if t - lag < 0 or not math.isfinite(values[t - lag]):
                return None
            total[j] += values[t - lag]
    value = float(total @ model.coef[idx])
    var = float(total @ model.cov[np.ix_(idx, idx)] @ total)
    return value, math.sqrt(max(var, 0.0))
