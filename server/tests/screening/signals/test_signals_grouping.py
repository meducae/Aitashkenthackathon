"""Group finding, classification and ownership units: pure rules, no data access."""

from __future__ import annotations

import math
import random

import pytest

from xray.modules.screening.signals.grouping import (
    COMMON_SHOCK,
    GROUP_SPECIFIC,
    INSUFFICIENT_CONTROL,
    NOT_DISTINCT,
    Group,
    Thresholds,
    assess,
    find_group,
    pct_from_log,
)
from xray.modules.screening.signals.ownership import NOT_VERIFIED, RELATED_MERGED, build_view

T = Thresholds()


def group_of(moves: dict[str, float], direction: str = "up") -> Group | None:
    return find_group(moves, direction, min_move=3.0, max_spread=2.0, min_group=3)  # type: ignore[arg-type]


def test_finds_the_moving_three_without_being_told_who_they_are() -> None:
    moves = {"A": 8.0, "B": 0.0, "C": 8.0, "D": 0.0, "E": 8.0, "F": 0.0}
    group = group_of(moves)
    assert group is not None
    assert group.members == ("A", "C", "E")
    assert group.moves == (8.0, 8.0, 8.0)


def test_input_order_never_changes_the_group() -> None:
    moves = {f"U{i:02d}": v for i, v in enumerate([3.1, 4.0, 4.9, 5.2, 7.5, 7.9, 8.8, -6.0, 0.4, 9.4])}
    expected = group_of(moves)
    items = list(moves.items())
    for seed in range(20):
        random.Random(seed).shuffle(items)
        assert group_of(dict(items)) == expected


def test_largest_window_then_larger_median() -> None:
    # {3, 4, 5} and {4, 5, 5.5} both have three members within 2 pp; the larger median |r| wins.
    group = group_of({"a": 3.0, "b": 4.0, "c": 5.0, "d": 5.5})
    assert group is not None and group.members == ("b", "c", "d")
    # A larger window beats any median.
    group = group_of({"a": 3.0, "b": 3.5, "c": 4.0, "d": 4.5, "x": 20.0, "y": 20.5, "z": 21.0})
    assert group is not None and group.members == ("a", "b", "c", "d")


def test_equal_size_prefers_the_larger_median() -> None:
    group = group_of({"m": 4.0, "n": 4.5, "o": 5.0, "a": 14.0, "b": 14.5, "c": 15.0, "q": 40.0})
    assert group is not None and group.members == ("a", "b", "c")


def test_full_tie_goes_to_the_lexicographically_first_ids() -> None:
    # {x, b, c} and {b, c, a} both have three members and median 5: ids (a, b, c) < (b, c, x).
    group = group_of({"x": 3.0, "b": 5.0, "c": 5.0, "a": 7.0})
    assert group is not None and group.members == ("a", "b", "c")
    flipped = group_of({"a": 3.0, "b": 5.0, "c": 5.0, "x": 7.0})
    assert flipped is not None and flipped.members == ("a", "b", "c")


def test_size_beats_median_and_down_moves_use_magnitudes() -> None:
    larger = group_of({"q": 5.0, "r": 5.0, "s": 5.0, "t": 5.0, "p": 9.0, "o": 9.0, "n": 9.0})
    assert larger is not None and larger.members == ("q", "r", "s", "t")
    down = find_group(
        {"b1": -6.0, "b2": -6.5, "b3": -7.0, "a1": 6.0, "a2": 6.0, "a3": 6.0, "c1": -9.5},
        "down",
        min_move=3.0,
        max_spread=2.0,
        min_group=3,
    )
    assert down is not None and down.members == ("b1", "b2", "b3")
    assert down.moves == (-6.0, -6.5, -7.0) and down.median_abs == pytest.approx(6.5)


def test_thresholds_are_inclusive() -> None:
    assert group_of({"a": 3.0, "b": 4.0, "c": 5.0}) is not None  # |r| = 3 and spread = 2 are allowed
    assert group_of({"a": 2.99, "b": 4.0, "c": 4.5}) is None
    assert group_of({"a": 3.0, "b": 4.0, "c": 5.01}) is None
    assert group_of({"a": pct_from_log(math.log(1.03)), "b": 4.0, "c": 4.0}) is not None  # float noise


def test_up_and_down_are_separate() -> None:
    moves = {"A": 5.0, "B": 5.2, "C": 5.1, "D": -5.0, "E": -5.5, "F": -4.9}
    up, down = group_of(moves, "up"), group_of(moves, "down")
    assert up is not None and up.members == ("A", "B", "C")
    assert down is not None and down.members == ("D", "E", "F")
    assert down.moves == (-5.0, -5.5, -4.9)


def test_too_few_movers_is_no_group() -> None:
    assert group_of({"A": 15.0, "B": 0.1, "C": 0.2, "D": -0.1}) is None


def _assess(group_moves: list[float], control: list[float], **kw: object):  # type: ignore[no-untyped-def]
    ids = tuple(f"g{i}" for i in range(len(group_moves)))
    direction = "up" if group_moves[0] > 0 else "down"
    group = Group(direction, ids, tuple(group_moves), abs(sorted(group_moves)[len(group_moves) // 2]), 0.0)  # type: ignore[arg-type]
    options = {
        "coverage": 1.0,
        "control_coverage": 1.0,
        "all_valid_moved": False,
        "n_valid": len(group_moves) + len(control),
        "thresholds": T,
    }
    options.update(kw)
    return assess(group, control, **options)  # type: ignore[arg-type]


def test_group_specific_against_a_flat_control() -> None:
    a = _assess([8.0, 8.0, 8.0], [0.0, 0.0, 0.0])
    assert a.classification == GROUP_SPECIFIC and a.d_pp == pytest.approx(8.0)
    down = _assess([-6.0, -6.5, -7.0], [0.5, 0.0, -0.5])
    assert down.classification == GROUP_SPECIFIC and down.d_pp == pytest.approx(-6.5)


def test_control_moving_the_same_way_is_a_common_shock() -> None:
    a = _assess([8.0, 8.0, 8.0], [8.0, 8.0, 8.0])
    assert a.classification == COMMON_SHOCK and a.d_pp == pytest.approx(0.0) and a.control_moved
    # A deviation in the other direction never enters the queue.
    b = _assess([4.0, 4.0, 4.0], [9.0, 9.0, 9.0])
    assert b.classification == COMMON_SHOCK and b.d_pp == pytest.approx(-5.0)


def test_group_beyond_a_moving_control_stays_group_specific() -> None:
    a = _assess([12.0, 12.5, 13.0], [5.0, 5.0, 5.0])
    assert a.classification == GROUP_SPECIFIC and a.control_moved and a.d_pp == pytest.approx(7.5)


def test_small_gap_with_quiet_control_is_not_distinct() -> None:
    assert _assess([4.0, 4.0, 4.0], [2.0, 2.0, 2.0]).classification == NOT_DISTINCT


def test_insufficient_control_reasons() -> None:
    small = _assess([8.0, 8.0, 8.0], [0.0, 0.0])
    assert small.classification == INSUFFICIENT_CONTROL and small.reasons == ("control_too_small",)
    assert small.d_pp == pytest.approx(8.0)  # still shown as context
    low = _assess([8.0, 8.0, 8.0], [0.0, 0.0, 0.0], coverage=0.5)
    assert low.classification == INSUFFICIENT_CONTROL and low.reasons == ("low_coverage",)
    low_control = _assess([8.0, 8.0, 8.0], [0.0, 0.0, 0.0], control_coverage=0.5)
    assert low_control.classification == INSUFFICIENT_CONTROL and low_control.reasons == (
        "low_control_coverage",
    )


def test_market_wide_move_needs_a_market_large_enough_for_a_control() -> None:
    wide = _assess([5.0] * 7, [], all_valid_moved=True, n_valid=7)
    assert wide.classification == COMMON_SHOCK and wide.market_wide and wide.d_pp is None
    few = _assess([5.0] * 4, [], all_valid_moved=True, n_valid=4)
    assert few.classification == INSUFFICIENT_CONTROL  # four sellers all moving: cannot tell
    partial = _assess([5.0] * 6, [0.0, 0.0], all_valid_moved=False, n_valid=8)
    assert partial.classification == INSUFFICIENT_CONTROL


def test_ownership_units_come_only_from_verified_links() -> None:
    links = [("A", "B", "parent_subsidiary"), ("P", "C", "common_owner"), ("P", "D", "common_owner")]
    view = build_view(["A", "B", "C", "D", "E"], links, None)
    assert view.status == RELATED_MERGED
    assert view.unit("A") == view.unit("B") == "A+B"
    assert view.unit("C") == view.unit("D") == "C+D"  # common owner P is not a seller
    assert view.unit("E") == "E"
    assert view.members("C+D") == ["C", "D"]
    none = build_view(["A", "B"], [], None)
    assert none.status == NOT_VERIFIED and none.unit("A") == "A"
