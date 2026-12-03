"""Residual co-movement of seller pairs (method residual_correlation, version 2: complete input weeks only).

Input: the weekly frame of a WeeklySeriesSource (FRAME_COLUMNS), sellers merged into units by verified ownership.

  1. Valid moves only: consecutive weeks with a finite log return (no change is computed across a gap).
  2. Unit return per product and week: the median of its sellers' log returns (one vote per unit).
  3. Market move m(p, w): the median of every unit's return in that product-week (the full weekly cross-section, the
     pair included). Weeks with fewer than MIN_MARKET_UNITS units are dropped (no market move to remove).
  4. Residual e(u, p, w) = return - m(p, w).
  5. For every unit pair with at least `min_overlap` weeks where both residuals exist: Pearson correlation rho of the
     residuals on the common weeks.
  6. Circular-shift test: the second series is rotated by k = 1..n-1 positions on the common weeks (each series keeps
     its own distribution and most of its autocorrelation; the alignment is destroyed). When n-1 exceeds
     `permutations`, that many distinct shifts are drawn with a seed fixed per product. Two one-sided p-values
     (positive co-movement):
       p_exact  = (1 + #{rho_k >= rho}) / (1 + shifts): the rank among all shifts; it cannot go below 1 / n;
       p_value  = 1 - Phi((rho - mean(rho_k)) / sd(rho_k)): the shift null summarised by its mean and standard
                  deviation (normal approximation), so that many pairs can be compared at all; with n weeks and m
                  pairs the exact rank alone could pass Benjamini-Hochberg only when n >= m / fdr.
  Diagnostic (not part of the test): rho without the INFLUENTIAL_WEEKS weeks with the largest product of centred
     residuals, and those weeks. A high rho that collapses without two weeks comes from a few shared moves, not from
     persistent co-movement; the analyst sees both.
  7. Benjamini-Hochberg on p_value within each product over its tested pairs. Flagged when q <= fdr, rho > 0 and
     p_exact <= fdr (the observed alignment beats all but an fdr share of the shifts).

A flagged pair is a statistical similarity of residual moves for an analyst to review. It never shows a relationship
or an agreement between the sellers."""

from __future__ import annotations

import math
import zlib
from dataclasses import dataclass
from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd

from xray.modules.screening.signals.exchange_sync import valid_moves
from xray.modules.screening.signals.ownership import OwnershipView

METHOD_ID = "residual_correlation"
METHOD_VERSION = "2"  # 2: the weekly input counts complete weeks only up to date_to (exchange_sync v2)
SEED_TAG = f"{METHOD_ID}:1"  # the shift draws are unchanged since version 1
MIN_MARKET_UNITS = 3
INFLUENTIAL_WEEKS = 2  # diagnostic: rho without the weeks that contribute most to the co-movement
MAX_UNITS_PER_PRODUCT = 120  # by observed weeks; units beyond the cap are reported, never silently dropped


@dataclass(frozen=True)
class PairResult:
    product_key: str
    unit_a: str
    unit_b: str
    overlap: int
    rho: float
    p_exact: float
    p_value: float
    q_value: float
    flagged: bool
    shifts: int
    first_week: object
    last_week: object
    influential_weeks: tuple[object, ...]
    rho_without_influential: float | None


@dataclass
class ResidualOutput:
    pairs: list[PairResult]
    residuals: pd.DataFrame  # product_key, unit, week, lr, market, resid, market_units
    dropped_weeks: int  # product-weeks with too few units for a market move
    capped_units: dict[str, int]  # product -> units left out by MAX_UNITS_PER_PRODUCT
    short_pairs: int  # pairs below min_overlap
    constant_pairs: int  # pairs with a constant residual series (correlation undefined)


def market_residuals(frame: pd.DataFrame, ownership: OwnershipView) -> tuple[pd.DataFrame, int]:
    if frame.empty:
        return pd.DataFrame(
            columns=["product_key", "unit", "week", "lr", "market", "resid", "market_units"]
        ), 0
    valid = valid_moves(frame.assign(unit=frame["seller_inn"].map(ownership.unit)))
    if valid.empty:
        return pd.DataFrame(
            columns=["product_key", "unit", "week", "lr", "market", "resid", "market_units"]
        ), 0
    units = valid.groupby(["product_key", "unit", "week"], as_index=False)["lr"].median()
    market = (
        units.groupby(["product_key", "week"])["lr"].agg(market="median", market_units="size").reset_index()
    )
    dropped = int((market["market_units"] < MIN_MARKET_UNITS).sum())
    market = market[market["market_units"] >= MIN_MARKET_UNITS]
    out = units.merge(market, on=["product_key", "week"], how="inner")
    out["resid"] = out["lr"] - out["market"]
    return out.sort_values(["product_key", "unit", "week"]).reset_index(drop=True), dropped


def _normal_sf(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2.0))


def circular_shift_test(
    x: np.ndarray, y: np.ndarray, permutations: int, rng: np.random.Generator
) -> tuple[float, float, float, int]:
    """(rho, p_exact, p_value, number of shifts). x and y are aligned on the common weeks."""
    n = len(x)
    xs = x - x.mean()
    ys = y - y.mean()
    denom = float(np.sqrt((xs * xs).sum() * (ys * ys).sum()))
    if denom <= 0.0:
        return float("nan"), float("nan"), float("nan"), 0
    rho = float((xs * ys).sum() / denom)
    shifts = np.arange(1, n)
    if len(shifts) > permutations:
        shifts = np.sort(rng.choice(shifts, size=permutations, replace=False))
    index = (np.arange(n)[None, :] - shifts[:, None]) % n
    rolled = ys[index]  # (shifts, n); centring is unchanged by rotation
    rho_k = (rolled @ xs) / denom
    p_exact = (1.0 + float((rho_k >= rho - 1e-12).sum())) / (1.0 + len(shifts))
    sd = float(rho_k.std(ddof=1)) if len(rho_k) > 1 else 0.0
    p_value = _normal_sf((rho - float(rho_k.mean())) / sd) if sd > 0 else p_exact
    return rho, p_exact, max(p_value, 1e-300), int(len(shifts))


def influence(x: np.ndarray, y: np.ndarray, drop: int = INFLUENTIAL_WEEKS) -> tuple[list[int], float | None]:
    """Positions of the `drop` weeks with the largest co-movement contribution, and rho without them."""
    xs, ys = x - x.mean(), y - y.mean()
    top = sorted(np.argsort(-(xs * ys), kind="stable")[:drop].tolist())
    keep = np.ones(len(x), dtype=bool)
    keep[top] = False
    if keep.sum() < 3:
        return top, None
    a, b = x[keep] - x[keep].mean(), y[keep] - y[keep].mean()
    denom = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return top, (float((a * b).sum() / denom) if denom > 0 else None)


def benjamini_hochberg(p: np.ndarray) -> np.ndarray:
    m = len(p)
    if m == 0:
        return p
    order = np.argsort(p, kind="stable")
    ranked = p[order] * m / np.arange(1, m + 1)
    q = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(m)
    out[order] = np.minimum(q, 1.0)
    return out


def residual_pairs(
    frame: pd.DataFrame,
    ownership: OwnershipView,
    *,
    min_overlap: int,
    permutations: int,
    fdr: float,
) -> ResidualOutput:
    residuals, dropped = market_residuals(frame, ownership)
    pairs: list[PairResult] = []
    capped: dict[str, int] = {}
    short = constant = 0
    for product, part in residuals.groupby("product_key", sort=True):
        wide = part.pivot(index="week", columns="unit", values="resid").sort_index()
        counts = wide.notna().sum().sort_values(ascending=False, kind="stable")
        eligible = sorted(counts[counts >= min_overlap].index)
        if len(eligible) > MAX_UNITS_PER_PRODUCT:
            keep = set(counts[counts >= min_overlap].index[:MAX_UNITS_PER_PRODUCT])
            capped[str(product)] = len(eligible) - len(keep)
            eligible = sorted(keep)
        rng = np.random.default_rng(zlib.crc32(f"{SEED_TAG}:{product}".encode()))
        weeks = wide.index.to_numpy()
        values = wide[eligible].to_numpy(float) if eligible else np.empty((len(wide), 0))
        present = ~np.isnan(values)
        tested: list[dict[str, Any]] = []
        for i, j in combinations(range(len(eligible)), 2):
            both = present[:, i] & present[:, j]
            n = int(both.sum())
            if n < min_overlap:
                short += 1
                continue
            rho, p_exact, p_value, k = circular_shift_test(
                values[both, i], values[both, j], permutations, rng
            )
            if not np.isfinite(rho):
                constant += 1
                continue
            common = weeks[both]
            top, rho_trimmed = influence(values[both, i], values[both, j])
            tested.append(
                {
                    "product_key": str(product),
                    "unit_a": eligible[i],
                    "unit_b": eligible[j],
                    "overlap": n,
                    "rho": rho,
                    "p_exact": p_exact,
                    "p_value": p_value,
                    "shifts": k,
                    "first_week": common[0],
                    "last_week": common[-1],
                    "influential_weeks": tuple(common[t] for t in top),
                    "rho_without_influential": rho_trimmed,
                }
            )
        if not tested:
            continue
        q = benjamini_hochberg(np.array([t["p_value"] for t in tested]))
        for t, qv in zip(tested, q, strict=True):
            flagged = bool(qv <= fdr and t["rho"] > 0 and t["p_exact"] <= fdr)
            pairs.append(PairResult(**t, q_value=float(qv), flagged=flagged))
    pairs.sort(key=lambda r: (not r.flagged, r.q_value, -r.rho, r.product_key, r.unit_a, r.unit_b))
    return ResidualOutput(pairs, residuals, dropped, capped, short, constant)
