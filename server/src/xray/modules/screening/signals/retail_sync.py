"""AI-11 retail detector (method `retail_daily_sync`, version 1): from daily shelf-price observations to an
investigation queue (~/Desktop/hackathonuzdec2/TEXNIK-TOPSHIRIQ.md §2-§5). Pure functions over a normalized frame;
the service (service.py) and the simulation evaluation feed it from the snapshot or from a run artefact.

Input frame (one row per observed price): obs_date, region_id, entity_id (branch), owner_id (verified economic owner
or None = unknown), product_key (exact SKU and pack), price, promo (yes | no | unknown), data_class, row_id,
source_file_id, source_line; optional sku (the SKU without its pack, to report pack changes).

Steps (thresholds are versioned engineering hypotheses, never tuned on a sealed test set):
  0 quality      one data class only (others are excluded, never mixed into a group or control); exact duplicate
                 rows keep one row linked to every source line; conflicting prices for one key are all excluded;
                 non-positive prices are invalid; rows of an unknown owner stay as evidence but get no group vote;
                 a pack change starts a new series (900 ml and 1 l never pair). Every excluded or flagged row and
                 every excluded pair is listed in the quality table with its reason and source line.
  1 change       per branch, consecutive calendar days only: r = 100 (new / old - 1). Pairs touching a promotion
                 (start, ongoing, end) or with an unknown promotion state are excluded from the group computation;
                 a missing day breaks the pair. One value per owner, region and day: the median of its valid branch
                 changes (the card shows how many branches).
  2 group        per SKU, date and search set: grouping.find_group (|r| >= 3 %, spread <= 2 pp, >= 3 owners; ties by
                 median |r| then ids), up and down separately, one group each (v1 limitation).
  3 control      the pre-defined comparison set (control regions, or the rest of the search set), candidates
                 removed, never chosen by outcome; expected owners = owners observed in the 28 preceding days;
                 coverage >= 60 % in both sets; grouping.assess classifies.
  4 queue        d = group median - control median (pp). Consecutive signal days of one SKU, region set, direction
                 and owner set form an episode; it is repeated when an earlier episode ended within 28 days before
                 it (same SKU, region set, direction and owner set) and at least one day separates them on which
                 at least min_group of the owners had valid changes and no signal was raised (an empty day is no
                 evidence).
                 The selected day has the largest |d| (earliest on ties). Queue order: repeated, |d|, owners,
                 then start date, SKU, region and owner ids ascending. A score is a rank, never a probability.
  5 single jump  an owner's r against at least 14 valid r of the 28 preceding days: |r - m| >= max(5 pp,
                 3 x 1.4826 x MAD). Jumps inside a group card are attached to it; the rest are listed separately.
A result for a date uses only observations up to that date."""

from __future__ import annotations

import math
import warnings
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

from xray.modules.screening.signals.grouping import (
    DIRECTIONS,
    EPS,
    GROUP_SPECIFIC,
    SIGN,
    Assessment,
    Group,
    Thresholds,
    assess,
    find_group,
)

METHOD_ID = "retail_daily_sync"
METHOD_VERSION = "1"
INPUT_COLUMNS = (
    "obs_date",
    "region_id",
    "entity_id",
    "owner_id",
    "product_key",
    "price",
    "promo",
    "data_class",
    "row_id",
    "source_file_id",
    "source_line",
)
QUALITY_REASONS_UZ = {
    "other_data_class": "Boshqa ma’lumot sinfi: tahlilda aralashtirilmaydi",
    "duplicate": "Aynan takror yozuv: bittasi qoldi, asl satrlar bog‘landi",
    "conflict": "Bir kalit uchun zid narxlar: barcha satrlar ajratildi",
    "invalid_price": "Narx musbat emas yoki yo‘q",
    "unknown_owner": "Egasi noma’lum: guruh ovozi olinmaydi",
    "promo": "Aksiya boshlangan, davom etayotgan yoki tugagan juftlik",
    "promo_unknown": "Aksiya holati noma’lum: dalil sifatida ko‘rinadi, guruh hisobida qatnashmaydi",
    "missing_day": "Ikki kuzatuv orasida kun yo‘q: juftlik tuzilmaydi",
    "pack_changed": "Qadoq o‘zgargan: yangi qator, oldingi qadoq bilan juftlanmaydi",
}


@dataclass(frozen=True)
class RetailParams:
    thresholds: Thresholds = field(default_factory=Thresholds)
    expected_window_days: int = 28
    repeat_window_days: int = 28
    jump_window_days: int = 28
    jump_min_history: int = 14
    jump_min_pp: float = 5.0
    jump_mad_k: float = 3.0


@dataclass(frozen=True)
class GroupDay:
    product_key: str
    region: str  # search set label
    day: date
    direction: str
    group: Group
    control: tuple[str, ...]
    control_moves: tuple[float, ...]
    assessment: Assessment
    coverage: float
    control_coverage: float | None
    n_valid: int
    n_expected: int

    @property
    def classification(self) -> str:
        return self.assessment.classification


@dataclass
class Episode:
    product_key: str
    region: str
    direction: str
    members: tuple[str, ...]
    days: list[GroupDay]
    repeated: bool = False
    jumps: list[dict[str, Any]] = field(default_factory=list)

    @property
    def start(self) -> date:
        return self.days[0].day

    @property
    def end(self) -> date:
        return self.days[-1].day

    @property
    def selected(self) -> GroupDay:
        return max(self.days, key=lambda g: (abs(g.assessment.d_pp or 0.0), -g.day.toordinal()))

    @property
    def abs_d(self) -> float:
        return abs(self.selected.assessment.d_pp or 0.0)


@dataclass
class RetailResult:
    data_class: str | None
    episodes: list[Episode]  # queue order
    group_days: list[GroupDay]
    jumps: list[dict[str, Any]]
    jump_reasons: list[dict[str, Any]]
    quality: list[dict[str, Any]]
    pairs: pd.DataFrame  # every branch pair with its status
    owner_moves: pd.DataFrame  # owner-region-day values
    search_sets: dict[
        str, tuple[frozenset[str], frozenset[str]]
    ]  # label -> (search regions, control regions)


def resolve_data_class(frame: pd.DataFrame, data_class: str | None) -> str | None:
    if data_class is not None:
        return data_class
    classes = sorted(str(c) for c in frame["data_class"].dropna().unique())
    if len(classes) > 1:
        raise ValueError(f"several data classes {classes}: choose one, they are never mixed")
    return classes[0] if classes else None


def prepare(frame: pd.DataFrame, data_class: str | None) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """Quality step: returns the accepted rows and the quality table (rows excluded or flagged, with reasons)."""
    quality: list[dict[str, Any]] = []
    columns = [*INPUT_COLUMNS, *(["sku"] if "sku" in frame.columns else [])]
    df = frame.loc[:, columns].copy()
    if "sku" not in df.columns:
        df["sku"] = df["product_key"]
    df["obs_date"] = pd.to_datetime(df["obs_date"]).dt.date
    df["promo"] = df["promo"].fillna("unknown").astype(str).str.lower()
    df["owner_id"] = df["owner_id"].astype(object).where(df["owner_id"].notna(), None)
    data_class = resolve_data_class(df, data_class)

    def flag(rows: pd.DataFrame, reason: str) -> None:
        for r in rows.itertuples(index=False):
            quality.append(
                {
                    "row_id": r.row_id,
                    "reason": reason,
                    "reason_uz": QUALITY_REASONS_UZ[reason],
                    "entity_id": r.entity_id,
                    "product_key": r.product_key,
                    "obs_date": r.obs_date,
                    "source_file_id": r.source_file_id,
                    "source_line": r.source_line,
                }
            )

    other = df["data_class"] != data_class
    flag(df[other], "other_data_class")
    df = df[~other]
    bad = ~(pd.to_numeric(df["price"], errors="coerce") > 0)
    flag(df[bad], "invalid_price")
    df = df[~bad].assign(price=lambda d: d["price"].astype(float))
    df["source_refs"] = [
        f"{f}:{line}" for f, line in zip(df["source_file_id"], df["source_line"], strict=True)
    ]
    key = ["entity_id", "product_key", "obs_date"]
    identity = [*key, "price", "promo", "region_id", "owner_id"]
    dup_any = df.duplicated(identity, keep=False)
    dup_mask = df.duplicated(identity, keep="first")
    # A re-imported identical file repeats the same source line: no quality row for that, just one record.
    same_line = df.duplicated([*identity, "source_refs"], keep="first")
    flag(df[dup_mask & ~same_line], "duplicate")
    refs = pd.Series([[r] for r in df["source_refs"]], index=df.index, dtype=object)
    if dup_any.any():
        dups = df[dup_any]
        record = dups.groupby(identity, dropna=False, sort=False).ngroup()
        merged = dups.groupby(record, sort=False)["source_refs"].agg(lambda v: sorted(set(v)))
        refs.loc[dups.index] = [merged[g] for g in record]
    df = df.assign(source_refs=refs)[~dup_mask].copy()
    conflict = df.duplicated(key, keep=False)
    flag(df[conflict], "conflict")
    df = df[~conflict]
    flag(df[df["owner_id"].isna()], "unknown_owner")
    df = df.sort_values(key).reset_index(drop=True)
    by_sku = df.sort_values(["entity_id", "sku", "obs_date"])
    prev_key = by_sku.groupby(["entity_id", "sku"], sort=False)["product_key"].shift(1)
    flag(by_sku[prev_key.notna() & (prev_key != by_sku["product_key"])], "pack_changed")
    return df, quality


def branch_pairs(df: pd.DataFrame) -> pd.DataFrame:
    """Pairs of successive observations per branch with r and a status: valid | promo | promo_unknown |
    unknown_owner | missing_day (the earlier observation is not the previous calendar day; never used)."""
    if df.empty:
        return pd.DataFrame(
            columns=[
                "entity_id",
                "owner_id",
                "region_id",
                "product_key",
                "obs_date",
                "prev_date",
                "price_before",
                "price_after",
                "r",
                "status",
                "row_id",
                "prev_row_id",
                "source_file_id",
                "source_line",
            ]
        )
    g = df.groupby(["entity_id", "product_key"], sort=False)
    prev_date = g["obs_date"].shift(1)
    out = df.assign(
        prev_date=prev_date,
        price_before=g["price"].shift(1),
        prev_promo=g["promo"].shift(1),
        prev_row_id=g["row_id"].shift(1),
    )
    out = out[out["prev_date"].notna()].copy()
    gap = np.array([(d - p).days for d, p in zip(out["obs_date"], out["prev_date"], strict=True)], dtype=int)
    out["price_after"] = out["price"]
    out["r"] = 100.0 * (out["price_after"] / out["price_before"] - 1.0)
    status = np.full(len(out), "valid", dtype=object)
    promo_any = (out["promo"] == "yes") | (out["prev_promo"] == "yes")
    promo_unknown = (out["promo"] == "unknown") | (out["prev_promo"] == "unknown")
    status[promo_unknown.to_numpy()] = "promo_unknown"
    status[promo_any.to_numpy()] = "promo"
    status[out["owner_id"].isna().to_numpy()] = "unknown_owner"
    status[gap != 1] = "missing_day"
    out["status"] = status
    return out[
        [
            "entity_id",
            "owner_id",
            "region_id",
            "product_key",
            "obs_date",
            "prev_date",
            "price_before",
            "price_after",
            "r",
            "status",
            "row_id",
            "prev_row_id",
            "source_file_id",
            "source_line",
        ]
    ].reset_index(drop=True)


def owner_moves(pairs: pd.DataFrame) -> pd.DataFrame:
    valid = pairs[pairs["status"] == "valid"]
    if valid.empty:
        return pd.DataFrame(columns=["owner_id", "region_id", "product_key", "obs_date", "r", "branches"])
    return (
        valid.groupby(["owner_id", "region_id", "product_key", "obs_date"], sort=True)
        .agg(r=("r", "median"), branches=("entity_id", "nunique"))
        .reset_index()
    )


def detect(
    frame: pd.DataFrame,
    *,
    data_class: str | None = None,
    search_regions: Sequence[str] = (),
    control_regions: Sequence[str] = (),
    product_keys: Sequence[str] = (),
    date_from: date | None = None,
    date_to: date | None = None,
    params: RetailParams | None = None,
) -> RetailResult:
    params = params or RetailParams()
    t = params.thresholds
    resolved_class = resolve_data_class(frame, data_class)
    df, quality = prepare(frame, resolved_class)
    if product_keys:
        df = df[df["product_key"].isin(list(product_keys))]
    if date_to is not None:
        df = df[df["obs_date"] <= date_to]
    pairs = branch_pairs(df)
    for row in pairs[pairs["status"].isin(["promo", "promo_unknown", "missing_day"])].itertuples(index=False):
        quality.append(
            {
                "row_id": row.row_id,
                "reason": row.status,
                "reason_uz": QUALITY_REASONS_UZ[row.status],
                "entity_id": row.entity_id,
                "product_key": row.product_key,
                "obs_date": row.obs_date,
                "source_file_id": row.source_file_id,
                "source_line": row.source_line,
                "prev_row_id": row.prev_row_id,
            }
        )
    moves = owner_moves(pairs)
    known = df[df["owner_id"].notna()]

    # Search sets: the requested regions as one set, or every region on its own (control = the rest of the set).
    if search_regions:
        sets = [("+".join(sorted(search_regions)), set(search_regions), set(control_regions))]
    else:
        sets = [(str(r), {r}, set(control_regions) - {r}) for r in sorted(df["region_id"].dropna().unique())]

    group_days: list[GroupDay] = []
    owner_days: dict[tuple[str, str], dict[date, set[str]]] = {}
    for label, search, control_set in sets:
        separate = bool(control_set)
        for product in sorted(df["product_key"].unique()):
            prod_moves = moves[moves["product_key"] == product]
            prod_obs = known[known["product_key"] == product]
            in_search = prod_moves[prod_moves["region_id"].isin(search)]
            in_control = prod_moves[prod_moves["region_id"].isin(control_set)] if separate else None
            activity_s = _activity(prod_obs[prod_obs["region_id"].isin(search)])
            activity_c = _activity(prod_obs[prod_obs["region_id"].isin(control_set)]) if separate else None
            owner_days[(product, label)] = {
                d: set(map(str, g["owner_id"])) for d, g in in_search.groupby("obs_date", sort=False)
            }
            search_by_day = _owner_values_by_day(in_search)
            control_by_day = _owner_values_by_day(in_control) if in_control is not None else None
            for day in sorted(search_by_day):
                if date_from is not None and day < date_from:
                    continue
                search_moves = search_by_day[day]
                control_pool = control_by_day.get(day, {}) if control_by_day is not None else None
                for direction in DIRECTIONS:
                    group = find_group(
                        search_moves,
                        direction,
                        min_move=t.min_move,
                        max_spread=t.max_spread,
                        min_group=t.min_group,
                    )
                    if group is None:
                        continue
                    gd = _assess(
                        product, label, day, group, search_moves, control_pool, activity_s, activity_c, params
                    )
                    group_days.append(gd)

    episodes = _episodes(group_days, owner_days, params)
    jumps, reasons = _single_jumps(moves, params, date_from)
    by_card: dict[tuple[str, str, date, str], Episode] = {}
    for ep in episodes:
        for gd in ep.days:
            for owner in ep.members:
                by_card[(ep.product_key, owner, gd.day, ep.direction)] = ep
    loose: list[dict[str, Any]] = []
    for jump in jumps:
        card = by_card.get((jump["product_key"], jump["owner_id"], jump["obs_date"], jump["direction"]))
        if card is not None:
            card.jumps.append(jump)
            jump["card"] = f"{card.product_key}|{card.region}|{card.start}|{card.direction}"
        else:
            loose.append(jump)
    return RetailResult(
        data_class=resolved_class,
        episodes=episodes,
        group_days=group_days,
        jumps=loose,
        jump_reasons=reasons,
        quality=quality,
        pairs=pairs,
        owner_moves=moves,
        search_sets={label: (frozenset(a), frozenset(b)) for label, a, b in sets},
    )


def _owner_values_by_day(rows: pd.DataFrame) -> dict[date, dict[str, float]]:
    # An owner present in several regions of the set gives one value per day: the median of its region values.
    out: dict[date, dict[str, float]] = {}
    if rows.empty:
        return out
    values = rows.groupby(["obs_date", "owner_id"], sort=True)["r"].median()
    for (day, owner), r in values.items():
        out.setdefault(day, {})[str(owner)] = float(r)
    return out


def _activity(obs: pd.DataFrame) -> dict[str, list[date]]:
    return {str(o): sorted(set(g["obs_date"])) for o, g in obs.groupby("owner_id")}


def _expected(activity: dict[str, list[date]], day: date, window: int) -> set[str]:
    start, end = day - timedelta(days=window), day - timedelta(days=1)
    return {o for o, days in activity.items() if any(start <= d <= end for d in days)}


def _assess(
    product: str,
    label: str,
    day: date,
    group: Group,
    search_moves: dict[str, float],
    control_pool: dict[str, float] | None,
    activity_s: dict[str, list[date]],
    activity_c: dict[str, list[date]] | None,
    params: RetailParams,
) -> GroupDay:
    t = params.thresholds
    members = set(group.members)
    expected_s = _expected(activity_s, day, params.expected_window_days)
    coverage = len([o for o in search_moves if o in expected_s]) / len(expected_s) if expected_s else 0.0
    if control_pool is None:  # control = the rest of the search set
        control_moves_map = {o: r for o, r in search_moves.items() if o not in members}
        expected_c = expected_s - members
    else:
        assert activity_c is not None
        control_moves_map = {o: r for o, r in control_pool.items() if o not in members}
        expected_c = _expected(activity_c, day, params.expected_window_days) - members
    control = tuple(sorted(control_moves_map))
    control_moves = tuple(control_moves_map[o] for o in control)
    control_coverage = len([o for o in control if o in expected_c]) / len(expected_c) if expected_c else None
    sign = SIGN[group.direction]
    everyone = {**search_moves, **(control_pool or {})}
    all_moved = all(sign * r >= t.min_move - EPS for r in everyone.values())
    assessment = assess(
        group,
        control_moves,
        coverage=coverage,
        control_coverage=control_coverage if control_pool is None or expected_c else 0.0,
        all_valid_moved=all_moved,
        n_valid=len(everyone),
        thresholds=t,
    )
    return GroupDay(
        product_key=product,
        region=label,
        day=day,
        direction=group.direction,
        group=group,
        control=control,
        control_moves=control_moves,
        assessment=assessment,
        coverage=coverage,
        control_coverage=control_coverage,
        n_valid=len(search_moves),
        n_expected=len(expected_s),
    )


def _episodes(
    group_days: list[GroupDay], owner_days: dict[tuple[str, str], dict[date, set[str]]], params: RetailParams
) -> list[Episode]:
    signals = sorted(
        (g for g in group_days if g.classification == GROUP_SPECIFIC),
        key=lambda g: (g.product_key, g.region, g.direction, g.group.members, g.day),
    )
    episodes: list[Episode] = []
    for g in signals:
        last = episodes[-1] if episodes else None
        if (
            last is not None
            and (last.product_key, last.region, last.direction, last.members)
            == (g.product_key, g.region, g.direction, g.group.members)
            and g.day == last.end + timedelta(days=1)
        ):
            last.days.append(g)
        else:
            episodes.append(Episode(g.product_key, g.region, g.direction, g.group.members, [g]))
    # Repetition: an earlier episode of the same SKU, region set, direction and owner set ended within the window,
    # and a day lies between them on which at least min_group of the owners had valid changes and no signal of this
    # SKU, region set and direction was raised.
    signal_dates: dict[tuple[str, str, str], set[date]] = {}
    for g in signals:
        signal_dates.setdefault((g.product_key, g.region, g.direction), set()).add(g.day)
    need = params.thresholds.min_group
    for ep in episodes:
        key = (ep.product_key, ep.region, ep.direction)
        observed = owner_days.get((ep.product_key, ep.region), {})
        members = set(ep.members)
        for prior in episodes:
            if (prior.product_key, prior.region, prior.direction, prior.members) != (*key, ep.members):
                continue
            if prior.end >= ep.start or (ep.start - prior.end).days > params.repeat_window_days:
                continue
            quiet = [
                d
                for d, owners in observed.items()
                if prior.end < d < ep.start and len(owners & members) >= need and d not in signal_dates[key]
            ]
            if quiet:
                ep.repeated = True
                break
    episodes.sort(
        key=lambda e: (
            0 if e.repeated else 1,
            -round(e.abs_d, 9),
            -len(e.members),
            e.start,
            e.product_key,
            e.region,
            e.members,
        )
    )
    return episodes


def _single_jumps(
    moves: pd.DataFrame, params: RetailParams, date_from: date | None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Per owner and SKU, one value per day (median over regions); the history of day t is every value on the
    calendar days t-28 .. t-1. Vectorised over a calendar grid; empty days are NaN and never count as history."""
    jumps: list[dict[str, Any]] = []
    reasons: list[dict[str, Any]] = []
    if moves.empty:
        return jumps, reasons
    w = params.jump_window_days
    for product, part in moves.groupby("product_key", sort=True):
        per = part.groupby(["owner_id", "obs_date"], sort=True)["r"].median()
        owners = sorted({str(o) for o in per.index.get_level_values(0)})
        first = min(per.index.get_level_values(1))
        last = max(per.index.get_level_values(1))
        n_days = (last - first).days + 1
        grid = np.full((len(owners), n_days), np.nan)
        row_of = {o: i for i, o in enumerate(owners)}
        for (owner, day), r in per.items():
            grid[row_of[str(owner)], (day - first).days] = r
        padded = np.concatenate([np.full((len(owners), w), np.nan), grid], axis=1)
        windows = np.lib.stride_tricks.sliding_window_view(padded, w, axis=1)[:, :n_days]
        count = np.sum(~np.isnan(windows), axis=-1)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)  # all-NaN windows: no history
            m = np.nanmedian(windows, axis=-1)
            mad = np.nanmedian(np.abs(windows - m[..., None]), axis=-1)
        limit = np.maximum(params.jump_min_pp, params.jump_mad_k * 1.4826 * mad)
        current = ~np.isnan(grid)
        if date_from is not None:
            current[:, : max(0, (date_from - first).days)] = False
        enough = count >= params.jump_min_history
        is_jump = current & enough & (np.abs(grid - m) >= limit - EPS)
        short = current & ~enough & (np.abs(grid) >= params.jump_min_pp)
        for i, j in zip(*np.nonzero(is_jump), strict=True):
            r, med = float(grid[i, j]), float(m[i, j])
            jumps.append(
                {
                    "owner_id": owners[i],
                    "product_key": product,
                    "obs_date": first + timedelta(days=int(j)),
                    "r": r,
                    "median": med,
                    "mad": float(mad[i, j]),
                    "limit": float(limit[i, j]),
                    "direction": "up" if r - med > 0 else "down",
                    "card": None,
                }
            )
        for i, j in zip(*np.nonzero(short), strict=True):
            reasons.append(
                {
                    "owner_id": owners[i],
                    "product_key": product,
                    "obs_date": first + timedelta(days=int(j)),
                    "r": float(grid[i, j]),
                    "history": int(count[i, j]),
                    "reason_uz": f"Oldingi {w} kunda {int(count[i, j])} ta yaroqli o‘zgarish "
                    f"(kamida {params.jump_min_history} kerak)",
                }
            )
    jumps.sort(key=lambda j: (j["owner_id"], j["product_key"], j["obs_date"]))
    reasons.sort(key=lambda j: (j["owner_id"], j["product_key"], j["obs_date"]))
    return jumps, reasons


def export_card(result: RetailResult, episode: Episode) -> dict[str, Any]:
    """Everything needed to recompute a card by hand: the branch pairs of the group and of the control on the
    selected day (prices, r, source lines), each owner's median, both medians and d."""
    gd = episode.selected
    search, control = result.search_sets[gd.region]
    control_regions = control or search
    pairs = result.pairs[
        (result.pairs["product_key"] == gd.product_key)
        & (result.pairs["obs_date"] == gd.day)
        & (result.pairs["status"] == "valid")
    ]
    members, controls = set(gd.group.members), set(gd.control)

    def rows(owners: set[str], regions: frozenset[str], role: str) -> list[dict[str, Any]]:
        part = pairs[pairs["owner_id"].isin(owners) & pairs["region_id"].isin(regions)]
        return [
            {
                "role": role,
                "owner_id": r.owner_id,
                "entity_id": r.entity_id,
                "region_id": r.region_id,
                "prev_date": r.prev_date,
                "obs_date": r.obs_date,
                "price_before": r.price_before,
                "price_after": r.price_after,
                "r": r.r,
                "row_id": r.row_id,
                "prev_row_id": r.prev_row_id,
                "source_file_id": r.source_file_id,
                "source_line": r.source_line,
            }
            for r in part.sort_values(["owner_id", "entity_id"]).itertuples(index=False)
        ]

    return {
        "method": f"{METHOD_ID}@{METHOD_VERSION}",
        "data_class": result.data_class,
        "product_key": gd.product_key,
        "region": gd.region,
        "direction": gd.direction,
        "start": episode.start,
        "end": episode.end,
        "selected_date": gd.day,
        "repeated": episode.repeated,
        "owners": list(gd.group.members),
        "owner_r": dict(zip(gd.group.members, gd.group.moves, strict=True)),
        "control_owners": list(gd.control),
        "control_r": dict(zip(gd.control, gd.control_moves, strict=True)),
        "group_median": gd.assessment.group_median,
        "control_median": gd.assessment.control_median,
        "d_pp": gd.assessment.d_pp,
        "coverage": gd.coverage,
        "control_coverage": gd.control_coverage,
        "classification": gd.classification,
        "pairs": rows(members, search, "group") + rows(controls, control_regions, "control"),
        "jumps": episode.jumps,
    }


def category_change(
    value_a: float, date_a: date, value_b: float, date_b: date, *, label: str, source: str, url: str | None
) -> dict[str, Any]:
    """Change between two observations of one series (e.g. a published category price): the difference in so‘m and
    percent with both dates, values and the source, so a judge can recompute it."""
    if not (value_a > 0 and value_b > 0) or math.isnan(value_a) or math.isnan(value_b):
        raise ValueError("both observations must be positive prices")
    return {
        "date_a": date_a,
        "value_a": value_a,
        "date_b": date_b,
        "value_b": value_b,
        "diff": value_b - value_a,
        "diff_pct": 100.0 * (value_b / value_a - 1.0),
        "label": label,
        "source": source,
        "url": url,
    }
