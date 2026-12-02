"""Single-series and market-structure screens of the exchange registry (weekly), used by the screening.run job.

Every rule below is an initial engineering hypothesis (TEXNIK-TOPSHIRIQ §3): versioned, documented, never tuned on a
sealed test set. A hit is a lead for an analyst, never a finding.

  single_jump          one seller's consecutive-week log return r is far outside its own recent distribution
                       (the history may contain earlier jumps; median and MAD keep them from dominating):
                       at least JUMP_HISTORY_MIN of its previous JUMP_HISTORY valid returns, |r| >= JUMP_MIN_PCT and
                       |r - median| / max(1.4826 * MAD, JUMP_SCALE_FLOOR) >= JUMP_Z. One signal per jump. A reversal
                       is noted when the next consecutive week moves the other way by at least half the jump. The
                       reversal week is never a second signal. The same-week mean move of the other sellers is recorded (a common shock is an alternative).
  dispersion_drop      the cross-seller coefficient of variation of weekly median start prices (ana.market_week
                       seller_cv, >= 3 sellers) falls to at most DISPERSION_RATIO of its median over the previous
                       DISPERSION_WINDOW weeks (at least DISPERSION_HISTORY_MIN weeks with a value). Consecutive hit
                       weeks form one signal.
  concentration        monthly Herfindahl-Hirschman index of seller value shares (0..10000) at least HHI_LEVEL and at
                       least HHI_RISE points above its median over the previous HHI_WINDOW months (all present).
                       Consecutive hit months form one signal.
  auction_competition  a seller-product over AUCTION_WEEKS consecutive observed weeks with at least AUCTION_MIN_DEALS
                       deals, a deal-weighted share of deals closed at the start price of at least AUCTION_CLOSED_SHARE
                       and on average at most AUCTION_MAX_BUYERS distinct buyers a week. Overlapping windows of one
                       seller form one signal."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

from xray.modules.screening.signals.exchange_sync import valid_moves
from xray.modules.screening.signals.grouping import pct_from_log

VERSION = "1"
JUMP_HISTORY = 12
JUMP_HISTORY_MIN = 8
JUMP_MIN_PCT = 10.0
JUMP_Z = 4.0
JUMP_SCALE_FLOOR = 0.005  # log units: a flat history never makes every small move a jump
REVERSAL_SHARE = 0.5
DISPERSION_WINDOW = 26
DISPERSION_HISTORY_MIN = 12
DISPERSION_RATIO = 0.5
HHI_LEVEL = 2500.0
HHI_RISE = 200.0
HHI_WINDOW = 6
AUCTION_WEEKS = 4
AUCTION_MIN_DEALS = 6
AUCTION_CLOSED_SHARE = 0.9
AUCTION_MAX_BUYERS = 1.5

PARAMETERS: dict[str, dict[str, Any]] = {
    "single_jump": {
        "history_weeks": JUMP_HISTORY,
        "history_min": JUMP_HISTORY_MIN,
        "min_move_pct": JUMP_MIN_PCT,
        "robust_z": JUMP_Z,
        "scale_floor_log": JUMP_SCALE_FLOOR,
        "reversal_share": REVERSAL_SHARE,
    },
    "dispersion_drop": {
        "window_weeks": DISPERSION_WINDOW,
        "history_min": DISPERSION_HISTORY_MIN,
        "ratio": DISPERSION_RATIO,
    },
    "concentration": {"hhi_level": HHI_LEVEL, "hhi_rise": HHI_RISE, "window_months": HHI_WINDOW},
    "auction_competition": {
        "weeks": AUCTION_WEEKS,
        "min_deals": AUCTION_MIN_DEALS,
        "closed_at_start_share": AUCTION_CLOSED_SHARE,
        "max_buyers_per_week": AUCTION_MAX_BUYERS,
    },
}


@dataclass
class Hit:
    kind: str
    product_key: str
    period_start: date
    period_end: date
    selected_date: date
    direction: str | None
    entities: list[dict[str, Any]]
    metrics: dict[str, Any]
    magnitude: float  # rank key within the kind (larger first)
    alternatives: list[dict[str, str]] = field(default_factory=list)
    evidence_weeks: list[date] = field(default_factory=list)


def _runs(dates: list[date], step: timedelta) -> list[list[date]]:
    """Consecutive runs (by `step`) of sorted dates."""
    runs: list[list[date]] = []
    for d in sorted(dates):
        if runs and d - runs[-1][-1] == step:
            runs[-1].append(d)
        else:
            runs.append([d])
    return runs


def single_jumps(frame: pd.DataFrame) -> list[Hit]:
    valid = valid_moves(frame)
    if valid.empty:
        return []
    market = valid.groupby(["product_key", "week"])["lr"].agg(["sum", "size"])
    hits: list[Hit] = []
    for (product, seller), part in valid.sort_values("week").groupby(
        ["product_key", "seller_inn"], sort=True
    ):
        weeks = list(part["week"])
        lr = part["lr"].to_numpy(float)
        prev_week = list(part["prev_week"])
        reversal_of_previous = -1  # index of a week already noted as the reversal of a flagged jump
        for i in range(JUMP_HISTORY_MIN, len(lr)):
            if i == reversal_of_previous:
                continue  # one signal per jump: its reversal is noted on it, never a second signal
            history = lr[max(0, i - JUMP_HISTORY) : i]
            if len(history) < JUMP_HISTORY_MIN:
                continue
            r = lr[i]
            if abs(pct_from_log(r)) < JUMP_MIN_PCT:
                continue
            med = float(np.median(history))
            scale = max(1.4826 * float(np.median(np.abs(history - med))), JUMP_SCALE_FLOOR)
            z = (r - med) / scale
            if abs(z) < JUMP_Z:
                continue
            week = weeks[i]
            reversal = None
            if i + 1 < len(lr) and prev_week[i + 1] == week:
                nxt = lr[i + 1]
                if np.sign(nxt) == -np.sign(r) and abs(nxt) >= REVERSAL_SHARE * abs(r):
                    reversal = {"week": weeks[i + 1], "r_pct": pct_from_log(nxt)}
                    reversal_of_previous = i + 1
            total, n = market.loc[(product, week)]
            others = (float(total) - r) / (int(n) - 1) if int(n) > 1 else None
            direction = "up" if r > 0 else "down"
            alternatives = [
                {
                    "explanation": "common_shock",
                    "status": "tested",
                    "note_uz": (
                        f"Boshqa sotuvchilarning o‘rtacha o‘zgarishi {pct_from_log(others):.1f}%"
                        if others is not None
                        else "Shu haftada boshqa sotuvchi yo‘q"
                    ),
                },
                {
                    "explanation": "data_error",
                    "status": "supported" if reversal is not None else "unresolved",
                    "note_uz": "Keyingi haftada qaytish bor: vaqtinchalik sakrash yoki kiritish xatosi bo‘lishi mumkin"
                    if reversal is not None
                    else "Keyingi haftada qaytish yo‘q",
                },
            ]
            hits.append(
                Hit(
                    kind="single_jump",
                    product_key=str(product),
                    period_start=week,
                    period_end=reversal["week"] if reversal else week,
                    selected_date=week,
                    direction=direction,
                    entities=[{"entity_id": str(seller), "role": "subject"}],
                    metrics={
                        "r_pct": pct_from_log(r),
                        "robust_z": float(z),
                        "history_median_pct": pct_from_log(med),
                        "history_scale_log": scale,
                        "history_weeks": int(len(history)),
                        "others_mean_pct": pct_from_log(others) if others is not None else None,
                        "reversal": {"week": reversal["week"].isoformat(), "r_pct": reversal["r_pct"]}
                        if reversal
                        else None,
                    },
                    magnitude=abs(float(z)),
                    alternatives=alternatives,
                    evidence_weeks=[week - timedelta(weeks=1), week]
                    + ([reversal["week"]] if reversal else []),
                )
            )
    return hits


def dispersion_drops(market_week: pd.DataFrame) -> list[Hit]:
    hits: list[Hit] = []
    for product, part in market_week.sort_values("week").groupby("product_key", sort=True):
        cv = part[["week", "seller_cv", "sellers"]].dropna(subset=["seller_cv"]).reset_index(drop=True)
        flagged: dict[date, dict[str, Any]] = {}
        for i in range(len(cv)):
            week = cv.at[i, "week"]
            window = cv[(cv["week"] < week) & (cv["week"] >= week - timedelta(weeks=DISPERSION_WINDOW))]
            if len(window) < DISPERSION_HISTORY_MIN:
                continue
            ref = float(window["seller_cv"].median())
            value = float(cv.at[i, "seller_cv"])
            if ref > 0 and value <= DISPERSION_RATIO * ref:
                flagged[week] = {
                    "cv": value,
                    "reference_cv": ref,
                    "ratio": value / ref,
                    "sellers": int(cv.at[i, "sellers"]),
                }
        for run in _runs(list(flagged), timedelta(weeks=1)):
            low = min(run, key=lambda w: (flagged[w]["ratio"], w))
            hits.append(
                Hit(
                    kind="dispersion_drop",
                    product_key=str(product),
                    period_start=run[0],
                    period_end=run[-1],
                    selected_date=low,
                    direction=None,
                    entities=[],
                    metrics={
                        "weeks": len(run),
                        "lowest": flagged[low],
                        "by_week": {w.isoformat(): flagged[w] for w in run},
                    },
                    magnitude=1.0 - flagged[low]["ratio"],
                    alternatives=[
                        {
                            "explanation": "fewer_sellers",
                            "status": "tested",
                            "note_uz": f"Shu haftada {flagged[low]['sellers']} sotuvchi",
                        },
                        {
                            "explanation": "standardised_product",
                            "status": "unresolved",
                            "note_uz": "Tekshirilmagan",
                        },
                    ],
                    evidence_weeks=list(run),
                )
            )
    return hits


def concentration(seller_week: pd.DataFrame) -> list[Hit]:
    if seller_week.empty:
        return []
    frame = seller_week.assign(month=[date(w.year, w.month, 1) for w in seller_week["week"]])
    value = (
        frame.groupby(["product_key", "month", "seller_inn"])["value_uzs"].sum().astype(float).reset_index()
    )
    hits: list[Hit] = []
    for product, part in value.groupby("product_key", sort=True):
        months = sorted(part["month"].unique())
        hhi: dict[date, tuple[float, int, str, float]] = {}
        for m in months:
            rows = part[part["month"] == m]
            total = float(rows["value_uzs"].sum())
            if total <= 0:
                continue
            shares = rows["value_uzs"].to_numpy(float) / total
            top = rows.iloc[int(np.argmax(shares))]
            hhi[m] = (
                float(((100 * shares) ** 2).sum()),
                len(rows),
                str(top["seller_inn"]),
                float(shares.max()),
            )
        flagged: dict[date, dict[str, Any]] = {}
        ordered = sorted(hhi)
        for i, m in enumerate(ordered):
            prev = ordered[max(0, i - HHI_WINDOW) : i]
            if len(prev) < HHI_WINDOW or _months_between(prev[0], m) != HHI_WINDOW:
                continue  # the previous HHI_WINDOW calendar months must all be present
            ref = float(np.median([hhi[p][0] for p in prev]))
            level, sellers, top_seller, top_share = hhi[m]
            if level >= HHI_LEVEL and level - ref >= HHI_RISE:
                flagged[m] = {
                    "hhi": level,
                    "reference_hhi": ref,
                    "sellers": sellers,
                    "top_seller": top_seller,
                    "top_share": top_share,
                }
        for run in _month_runs(list(flagged)):
            peak = max(run, key=lambda m: (flagged[m]["hhi"], m))
            last_day = _month_end(run[-1])
            hits.append(
                Hit(
                    kind="concentration",
                    product_key=str(product),
                    period_start=run[0],
                    period_end=last_day,
                    selected_date=peak,
                    direction="up",
                    entities=[{"entity_id": flagged[peak]["top_seller"], "role": "largest_seller"}],
                    metrics={
                        "months": len(run),
                        "peak": flagged[peak],
                        "by_month": {m.isoformat(): flagged[m] for m in run},
                    },
                    magnitude=flagged[peak]["hhi"] - flagged[peak]["reference_hhi"],
                    alternatives=[
                        {
                            "explanation": "few_trading_sellers",
                            "status": "tested",
                            "note_uz": f"{flagged[peak]['sellers']} sotuvchi",
                        },
                        {
                            "explanation": "seasonal_supply",
                            "status": "unresolved",
                            "note_uz": "Tekshirilmagan",
                        },
                    ],
                )
            )
    return hits


def auction_competition(seller_week: pd.DataFrame) -> list[Hit]:
    hits: list[Hit] = []
    if seller_week.empty:
        return hits
    for (product, seller), raw in seller_week.sort_values("week").groupby(
        ["product_key", "seller_inn"], sort=True
    ):
        rows = raw.dropna(subset=["closed_at_start_share"]).reset_index(drop=True)
        windows: list[tuple[date, date, dict[str, Any]]] = []
        for i in range(len(rows) - AUCTION_WEEKS + 1):
            win = rows.iloc[i : i + AUCTION_WEEKS]
            weeks = list(win["week"])
            if weeks[-1] - weeks[0] != timedelta(weeks=AUCTION_WEEKS - 1):
                continue  # consecutive observed weeks only
            deals = int(win["deals"].sum())
            if deals < AUCTION_MIN_DEALS:
                continue
            closed = float((win["closed_at_start_share"] * win["deals"]).sum() / deals)
            buyers = float(win["buyers"].mean())
            if closed >= AUCTION_CLOSED_SHARE and buyers <= AUCTION_MAX_BUYERS:
                windows.append(
                    (
                        weeks[0],
                        weeks[-1],
                        {"deals": deals, "closed_at_start_share": closed, "buyers_per_week": buyers},
                    )
                )
        merged: list[list[tuple[date, date, dict[str, Any]]]] = []
        for w in windows:
            if merged and w[0] <= merged[-1][-1][1]:
                merged[-1].append(w)
            else:
                merged.append([w])
        for group in merged:
            worst = max(group, key=lambda w: (w[2]["closed_at_start_share"], -w[2]["buyers_per_week"], w[0]))
            hits.append(
                Hit(
                    kind="auction_competition",
                    product_key=str(product),
                    period_start=group[0][0],
                    period_end=group[-1][1],
                    selected_date=worst[0],
                    direction=None,
                    entities=[{"entity_id": str(seller), "role": "subject"}],
                    metrics={
                        "windows": len(group),
                        "selected_window": {
                            "start": worst[0].isoformat(),
                            "end": worst[1].isoformat(),
                            **worst[2],
                        },
                    },
                    magnitude=worst[2]["closed_at_start_share"] - worst[2]["buyers_per_week"] / 10,
                    alternatives=[
                        {
                            "explanation": "thin_market",
                            "status": "unresolved",
                            "note_uz": "Xaridorlar soni kam bozor bo‘lishi mumkin",
                        },
                        {
                            "explanation": "specialised_product",
                            "status": "unresolved",
                            "note_uz": "Tekshirilmagan",
                        },
                    ],
                    evidence_weeks=sorted({w for g in group for w in (g[0], g[1])}),
                )
            )
    return hits


def _months_between(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + b.month - a.month


def _month_runs(months: list[date]) -> list[list[date]]:
    runs: list[list[date]] = []
    for m in sorted(months):
        if runs and _months_between(runs[-1][-1], m) == 1:
            runs[-1].append(m)
        else:
            runs.append([m])
    return runs


def _month_end(m: date) -> date:
    nxt = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
    return nxt - timedelta(days=1)
