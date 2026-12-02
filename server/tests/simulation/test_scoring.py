"""Card-to-truth matching and metric arithmetic (TEXNIK-TOPSHIRIQ §5 "Baholash")."""

from __future__ import annotations

from typing import Any

import pytest

from xray.modules.simulation.evaluation.scoring import attribute, jaccard, match, pool, score_ranked

OWNER = {f"V-{i:04d}": f"O-{i:03d}" for i in range(1, 40)}
OWNER.update({"V-0101": "O-100", "V-0102": "O-100", "V-0103": "O-100"})  # one owner, three branches


def card(
    rank: int,
    agents: list[int],
    *,
    product: str = "a",
    direction: str = "up",
    start: int = 10,
    end: int | None = None,
    regions: tuple[str, ...] = ("r1", "r2"),
    control_moved: bool = False,
) -> dict:
    return {
        "rank": rank,
        "product_key": product,
        "direction": direction,
        "regions": regions,
        "start_day": start,
        "end_day": start if end is None else end,
        "available_day": start if end is None else end,
        "agents": tuple(f"V-{a:04d}" for a in agents),
        "control_moved": control_moved,
    }


def event(
    tid: str,
    agents: list[int],
    *,
    mechanism: str = "coordinated_parallel",
    expected: str = "group_specific_up",
    product: str = "a",
    start: int = 10,
    end: int = 15,
    regions: list[str] | None = None,
) -> dict[str, Any]:
    ids = [f"V-{a:04d}" for a in agents]
    return {
        "id": tid,
        "mechanism": mechanism,
        "agents": ids,
        "owners": sorted({OWNER[a] for a in ids}),
        "product_key": product,
        "geo_scope": {"regions": regions or ["r1"]},
        "start_day": start,
        "end_day": end,
        "expected_classification": expected,
    }


def test_jaccard_threshold_is_inclusive_at_three_quarters() -> None:
    assert jaccard({"a", "b", "c"}, {"a", "b", "c", "d"}) == 0.75
    e = event("t1", [1, 2, 3, 4])
    assert match([card(1, [1, 2, 3])], [e], OWNER) == {0: ("t1", 0.75)}
    assert match([card(1, [1, 2])], [e], OWNER) == {}
    assert match([card(1, [1, 2, 3, 4, 5, 6])], [e], OWNER) == {}  # 4/6 < 0.75


@pytest.mark.parametrize(
    "bad",
    [
        card(1, [1, 2, 3, 4], direction="down"),
        card(1, [1, 2, 3, 4], product="b"),
        card(1, [1, 2, 3, 4], start=16, end=20),
        card(1, [1, 2, 3, 4], regions=("r2",)),
    ],
)
def test_type_product_direction_days_and_region_must_all_match(bad: dict) -> None:
    assert match([bad], [event("t1", [1, 2, 3, 4])], OWNER) == {}


def test_each_event_matches_once_and_ties_go_to_ratio_then_start_then_id() -> None:
    e_late = event("t2", [1, 2, 3, 4], start=8)
    e_early = event("t1", [1, 2, 3, 4], start=5)
    e_better = event("t3", [1, 2, 3], start=9)
    cards = [card(1, [1, 2, 3]), card(2, [1, 2, 3, 4]), card(3, [1, 2, 3, 4])]
    got = match(cards, [e_late, e_early, e_better], OWNER)
    assert got[0] == ("t3", 1.0)  # largest ratio first
    assert got[1] == ("t1", 1.0)  # same ratio: earliest start
    assert got[2] == ("t2", 1.0)  # the only one left
    assert match([card(1, [1, 2, 3, 4])], [event("b", [1, 2, 3, 4]), event("a", [1, 2, 3, 4])], OWNER) == {
        0: ("a", 1.0)
    }


def test_owners_come_from_the_true_ownership_of_the_card_entities() -> None:
    e = event("t1", [101, 1, 2])  # owners O-100, O-001, O-002
    assert match([card(1, [101, 102, 103, 1, 2])], [e], OWNER) == {0: ("t1", 1.0)}


def test_metrics_use_fixed_denominators_and_rank_cutoffs() -> None:
    target = event("t1", [1, 2, 3])
    missed = event("t2", [7, 8, 9], start=200, end=205)
    shock = event(
        "s1",
        list(range(1, 40)),
        mechanism="common_cost_shock",
        expected="common_shock",
        start=30,
        end=60,
        regions=["r1", "r2"],
    )
    chain = event(
        "c1", [101, 102, 103], mechanism="chain_central_pricing", expected="same_owner", start=0, end=300
    )
    cards = [
        card(1, [1, 2, 3], start=12),  # true, delay 2
        card(2, [20, 21, 22], start=40, control_moved=True),  # false, during the common shock
        card(3, [101, 102, 103], start=100),  # false, same-owner branches
        card(4, [1, 2, 3], start=13),  # the event is already matched: false
    ]
    m = score_ranked(cards, [target, missed, shock, chain], OWNER)
    assert m["precision_at_5"] == {"numerator": 1, "denominator": 5, "filled": 4}
    assert m["recall_at_20"] == {"numerator": 1, "denominator": 2}
    assert m["event_precision"] == {"numerator": 1, "denominator": 4}
    assert m["delays_days"] == [2]
    assert m["false_cards"]["by_mechanism"] == {
        "common_shock": 1,
        "same_owner": 1,
        "target_overlap_unmatched": 1,
    }
    assert m["false_during_common_shock"]["numerator"] == 1
    assert m["false_same_owner_branches"]["numerator"] == 1
    assert m["false_control_moved"]["numerator"] == 1


def test_recall_at_20_ignores_cards_ranked_below_twenty() -> None:
    events = [event("t1", [1, 2, 3], start=500, end=505)]
    cards = [card(r, [30 + r % 5, 31, 32], start=1) for r in range(1, 21)] + [card(21, [1, 2, 3], start=500)]
    m = score_ranked(cards, events, OWNER)
    assert m["recall_at_20"]["numerator"] == 0
    assert m["event_recall"]["numerator"] == 1


def test_no_cards_and_no_targets_give_explicit_zero_and_missing_ratios() -> None:
    m = score_ranked([], [], OWNER)
    pooled = pool([m, m])
    assert pooled["precision_at_5"]["value"] == 0.0 and pooled["precision_at_5"]["denominator"] == 10
    assert pooled["recall_at_20"]["value"] is None
    assert pooled["detection_delay_days"]["n"] == 0


def test_pooling_sums_numerators_and_denominators() -> None:
    a = score_ranked([card(1, [1, 2, 3])], [event("t1", [1, 2, 3])], OWNER)
    b = score_ranked([], [event("t1", [1, 2, 3])], OWNER)
    pooled = pool([a, b])
    assert pooled["recall_at_20"] == {
        "numerator": 1,
        "denominator": 2,
        "value": 0.5,
        "per_sample": {"min": 0.0, "median": 0.5, "max": 1.0},
        "per_run": {"min": 0.0, "median": 0.5, "max": 1.0},
    }
    assert pooled["independent_runs"] == 2  # without run ids every part is its own run


def test_pooling_counts_replicates_of_one_run_as_one_independent_run() -> None:
    hit = score_ranked([card(1, [1, 2, 3])], [event("t1", [1, 2, 3])], OWNER)
    miss = score_ranked([], [event("t1", [1, 2, 3])], OWNER)
    pooled = pool([hit, hit, miss, miss], ["r1", "r1", "r2", "r2"])
    assert pooled["samples"] == 4 and pooled["independent_runs"] == 2
    assert pooled["recall_at_20"]["per_run"] == {"min": 0.0, "median": 0.5, "max": 1.0}
    with pytest.raises(ValueError):
        pool([hit], ["r1", "r2"])


def test_attribution_prefers_agent_level_causes_over_common_shocks() -> None:
    promo = event("p", [5, 6, 7], mechanism="promotion_end", expected="promotion_effect", start=10, end=10)
    shock = event(
        "s", list(range(1, 40)), mechanism="common_cost_shock", expected="common_shock", start=0, end=50
    )
    assert attribute(card(1, [5, 6, 7]), [shock, promo]) == "promotion_effect"
    assert attribute(card(1, [8, 9, 10]), [shock, promo]) == "common_shock"
    assert attribute(card(1, [8, 9, 10], start=80), [shock, promo]) == "unexplained"
