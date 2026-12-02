"""Group finding and classification shared by the synchronized-pricing detectors. Pure functions, no I/O.

A *move* is a simple percentage change r = 100 * (new / old - 1). For one product, period and direction the group is
the largest set of units whose same-direction moves have |r| >= min_move and lie within max_spread percentage points
of each other. Ties go to the larger median |r|, then to the lexicographically smaller sorted id list. Up and down
moves are searched separately, and each yields at most one group: a second, smaller group in the same period is not
reported (a documented limitation of version 1).

The comparison (control) is never chosen by outcome. The caller passes the control moves it defined before looking at
the result, with every candidate removed, and the coverage of both sets."""

from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

Direction = Literal["up", "down"]
DIRECTIONS: tuple[Direction, ...] = ("up", "down")
SIGN: dict[str, int] = {"up": 1, "down": -1}
EPS = 1e-9  # float tolerance for threshold comparisons (r is computed from prices)

GROUP_SPECIFIC = "group_specific"
COMMON_SHOCK = "common_shock"
INSUFFICIENT_CONTROL = "insufficient_control"
NOT_DISTINCT = "not_distinct"
CLASSIFICATIONS = (GROUP_SPECIFIC, COMMON_SHOCK, INSUFFICIENT_CONTROL, NOT_DISTINCT)

CLASSIFICATION_LABELS_UZ = {
    GROUP_SPECIFIC: "Guruhga xos siljish",
    COMMON_SHOCK: "Nazoratda ham o‘xshash siljish",
    INSUFFICIENT_CONTROL: "Taqqoslash yetishmaydi",
    NOT_DISTINCT: "Nazoratdan yetarli farq yo‘q",
}

# Reason codes attached to an assessment (shown with their Uzbek text).
REASON_LABELS_UZ = {
    "control_too_small": "Mustaqil nazoratda yetarli sotuvchi yo‘q",
    "low_coverage": "Kutilgan sotuvchilarning 60% dan kamida yaroqli kuzatuv jufti bor",
    "low_control_coverage": "Nazorat to‘plamida qamrov 60% dan past",
    "market_wide": "Yaroqli kuzatuvi bor barcha sotuvchilar bir yo‘nalishda siljigan",
    "control_moved": "Nazorat medianasi ham shu yo‘nalishda siljigan",
    "gap_below_threshold": "Guruh va nazorat medianalari farqi chegaradan kichik",
}


def pct_from_log(lr: float) -> float:
    """Simple percentage change from a log return: 100 * (exp(lr) - 1)."""
    return 100.0 * math.expm1(lr)


def median(values: Sequence[float]) -> float:
    return float(statistics.median(values))


@dataclass(frozen=True)
class Thresholds:
    min_move: float = 3.0  # |r| in percent
    max_spread: float = 2.0  # max r - min r inside the group, percentage points
    min_group: int = 3
    min_control: int = 3
    min_gap: float = 3.0  # |d| in percentage points, in the group's direction
    min_coverage: float = 0.6  # share of expected units with a valid pair, in both sets


@dataclass(frozen=True)
class Group:
    direction: Direction
    members: tuple[str, ...]  # sorted ids
    moves: tuple[float, ...]  # r of each member, in the order of `members`
    median_abs: float
    spread: float


def find_group(
    moves: Mapping[str, float],
    direction: Direction,
    *,
    min_move: float,
    max_spread: float,
    min_group: int,
) -> Group | None:
    """The largest same-direction window of moves with spread <= max_spread and at least min_group members.

    Every maximum-size valid set is a window anchored at the first occurrence of its smallest magnitude, so scanning
    those anchors is exhaustive. Input order never matters: candidates are sorted by (magnitude, id)."""
    sign = SIGN[direction]
    candidates = sorted(
        (sign * r, unit) for unit, r in moves.items() if math.isfinite(r) and sign * r >= min_move - EPS
    )
    n = len(candidates)
    if n < min_group:
        return None
    best: tuple[int, float, tuple[str, ...]] | None = None
    best_window: list[tuple[float, str]] = []
    j = 0
    for i in range(n):
        if i > 0 and candidates[i][0] == candidates[i - 1][0]:
            continue  # the earlier anchor with the same magnitude already contains this window
        j = max(j, i)
        while j < n and candidates[j][0] - candidates[i][0] <= max_spread + EPS:
            j += 1
        window = candidates[i:j]
        if len(window) < min_group:
            continue
        ids = tuple(sorted(unit for _, unit in window))
        key = (len(window), median([m for m, _ in window]), ids)
        if best is None or _better(key, best):
            best, best_window = key, window
    if best is None:
        return None
    by_id = {unit: sign * magnitude for magnitude, unit in best_window}
    members = best[2]
    magnitudes = [m for m, _ in best_window]
    return Group(
        direction=direction,
        members=members,
        moves=tuple(by_id[u] for u in members),
        median_abs=best[1],
        spread=max(magnitudes) - min(magnitudes),
    )


def _better(a: tuple[int, float, tuple[str, ...]], b: tuple[int, float, tuple[str, ...]]) -> bool:
    if a[0] != b[0]:
        return a[0] > b[0]
    if abs(a[1] - b[1]) > EPS:
        return a[1] > b[1]
    return a[2] < b[2]


@dataclass(frozen=True)
class Assessment:
    classification: str
    reasons: tuple[str, ...]
    group_median: float
    control_median: float | None
    d_pp: float | None  # group median - control median, percentage points
    market_wide: bool = False
    control_moved: bool = False


def assess(
    group: Group,
    control_moves: Sequence[float],
    *,
    coverage: float,
    control_coverage: float | None,
    all_valid_moved: bool,
    n_valid: int,
    thresholds: Thresholds,
) -> Assessment:
    """Classify one group against its pre-defined control.

    Order: coverage of the search set, control size (with the market-wide case), control coverage, the gap d in the
    group's direction, then a control that moved the same way. A market-wide move is a common shock only when every
    valid unit moved the same way and the market is large enough that a control would have existed otherwise."""
    sign = SIGN[group.direction]
    group_median = median(group.moves)
    control_median = median(control_moves) if control_moves else None
    d_pp = group_median - control_median if control_median is not None else None
    control_moved = control_median is not None and sign * control_median >= thresholds.min_move - EPS

    def result(classification: str, *reasons: str, market_wide: bool = False) -> Assessment:
        return Assessment(
            classification=classification,
            reasons=reasons,
            group_median=group_median,
            control_median=control_median,
            d_pp=d_pp,
            market_wide=market_wide,
            control_moved=control_moved,
        )

    if coverage < thresholds.min_coverage - EPS:
        return result(INSUFFICIENT_CONTROL, "low_coverage")
    if len(control_moves) < thresholds.min_control:
        if all_valid_moved and n_valid >= thresholds.min_group + thresholds.min_control:
            return result(COMMON_SHOCK, "market_wide", market_wide=True)
        return result(INSUFFICIENT_CONTROL, "control_too_small")
    if control_coverage is not None and control_coverage < thresholds.min_coverage - EPS:
        return result(INSUFFICIENT_CONTROL, "low_control_coverage")
    assert d_pp is not None
    if sign * d_pp >= thresholds.min_gap - EPS:
        return result(GROUP_SPECIFIC, *(("control_moved",) if control_moved else ()))
    if control_moved:
        return result(COMMON_SHOCK, "control_moved")
    return result(NOT_DISTINCT, "gap_below_threshold")
