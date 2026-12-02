"""Detector evaluation per mechanism: the production detectors run on simulated observations, the cards are scored
against the truth. Hand-built observation frames isolate one mechanism each; an engine run checks the full path."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd
import pytest
from sim_helpers import make_plan, make_spec

from xray.contracts.simulation import CoordinationTest, PopulationSpec, ShockSpec
from xray.modules.simulation.artifacts import ArtifactWriter
from xray.modules.simulation.engine import simulate_replicate
from xray.modules.simulation.evaluation.detect import detect_cards, read_cards, run_detectors_on_artifact
from xray.modules.simulation.evaluation.scoring import score_ranked
from xray.modules.simulation.seeds import SPLITS, split_seed

START = date(2025, 1, 6)  # a Monday
DAYS = 42
MOVE = 30  # a Wednesday in the fifth week
ALL = ("exchange_weekly_sync", "retail_daily_sync", "naive_comovement")


def frame(agents: dict[str, dict[str, Any]], *, missing: set[tuple[str, int]] = frozenset()) -> pd.DataFrame:  # type: ignore[assignment]
    """agents: entity -> {owner, disclosed, region, after (price from MOVE on), promo_days (set of days)}."""
    rows = []
    line = 0
    for entity, a in agents.items():
        for day in range(DAYS):
            if (entity, day) in missing:
                continue
            price = a.get("after", 100.0) if day >= MOVE else 100.0
            promo = day in a.get("promo_days", set())
            if promo:
                price *= 0.9
            line += 1
            rows.append(
                {
                    "data_class": "simulation_output",
                    "obs_date": START + timedelta(days=day),
                    "entity_id": entity,
                    "owner_id": a["owner"] if a.get("disclosed", True) else None,
                    "product_key": "a",
                    "region_id": a.get("region", "r1"),
                    "price_value": price,
                    "promo": "yes" if promo else "no",
                    "eligible": True,
                    "observation_id": f"{entity}:{day}",
                    "_file_id": "sim:test",
                    "_line": line,
                }
            )
    return pd.DataFrame(rows)


def market(movers: dict[str, float], n_flat: int = 8, **extra: dict[str, Any]) -> dict[str, dict[str, Any]]:
    agents: dict[str, dict[str, Any]] = {}
    for i, (owner, after) in enumerate(movers.items(), start=1):
        agents[f"V-{i:04d}"] = {"owner": owner, "after": after}
    for j in range(n_flat):
        agents[f"V-{100 + j:04d}"] = {"owner": f"O-{100 + j:03d}"}
    agents.update(extra)
    return agents


def truth_event(
    tid: str,
    agents: list[str],
    owners: list[str],
    mechanism: str,
    expected: str,
    start: int = MOVE,
    end: int = MOVE + 6,
) -> dict[str, Any]:
    return {
        "id": tid,
        "mechanism": mechanism,
        "agents": agents,
        "owners": owners,
        "product_key": "a",
        "geo_scope": {"regions": ["r1"]},
        "start_day": start,
        "end_day": end,
        "expected_classification": expected,
    }


def scored(
    obs: pd.DataFrame, events: list[dict[str, Any]], owner_of: dict[str, str]
) -> dict[str, dict[str, Any]]:
    cards = detect_cards(obs, START, 0, ALL)
    out = {}
    for name in ALL:
        mine = [c.__dict__ for c in cards if c.detector == name]
        out[name] = score_ranked(mine, events, owner_of)
    return out


def owners_of(agents: dict[str, dict[str, Any]]) -> dict[str, str]:
    return {e: a["owner"] for e, a in agents.items()}


def test_coordination_is_found_by_every_detector() -> None:
    agents = market({"O-001": 108.0, "O-002": 108.0, "O-003": 108.0, "O-004": 108.0})
    ids = ["V-0001", "V-0002", "V-0003", "V-0004"]
    event = truth_event(
        "t1", ids, ["O-001", "O-002", "O-003", "O-004"], "coordinated_parallel", "group_specific_up"
    )
    result = scored(frame(agents), [event], owners_of(agents))
    for name in ALL:
        assert result[name]["precision_at_5"]["numerator"] == 1, name
        assert result[name]["recall_at_20"] == {"numerator": 1, "denominator": 1}, name
    assert result["retail_daily_sync"]["delays_days"] == [0]
    assert 0 <= result["exchange_weekly_sync"]["delays_days"][0] <= 6  # known at the end of the week


def test_a_common_shock_is_not_a_group_card_for_the_production_detectors() -> None:
    agents = market({f"O-{i:03d}": 108.0 for i in range(1, 13)}, n_flat=0)
    shock = truth_event(
        "s1",
        list(agents),
        sorted({a["owner"] for a in agents.values()}),
        "common_cost_shock",
        "common_shock",
        end=MOVE + 41,
    )
    result = scored(frame(agents), [shock], owners_of(agents))
    assert result["retail_daily_sync"]["cards"] == 0
    assert result["exchange_weekly_sync"]["cards"] == 0
    assert result["naive_comovement"]["false_during_common_shock"]["numerator"] >= 1


@pytest.mark.parametrize("disclosed", [True, False])
def test_same_owner_branches_never_vote_as_separate_owners_in_the_retail_detector(disclosed: bool) -> None:
    chain = {f"V-02{b:02d}": {"owner": "O-200", "after": 108.0, "disclosed": disclosed} for b in range(4)}
    agents = market({}, n_flat=8, **chain)
    event = truth_event(
        "c1", list(chain), ["O-200"], "chain_central_pricing", "same_owner", start=0, end=DAYS
    )
    result = scored(frame(agents), [event], owners_of(agents))
    assert result["retail_daily_sync"]["cards"] == 0
    weekly = result["exchange_weekly_sync"]
    if disclosed:  # the disclosed owner is one unit: no group of three
        assert weekly["cards"] == 0
    else:  # undisclosed branches look like four independent sellers: a false same-owner card
        assert weekly["false_same_owner_branches"]["numerator"] == 1
        assert weekly["false_cards"]["by_mechanism"] == {"same_owner": 1}


def test_synchronized_promotion_endings_are_excluded_by_the_retail_detector() -> None:
    promo_days = set(range(MOVE - 7, MOVE))  # promotions end together on the move day
    movers = {f"O-{i:03d}": 100.0 for i in range(1, 5)}
    agents = market(movers)
    for e in list(agents)[:4]:
        agents[e]["promo_days"] = promo_days
    ids = list(agents)[:4]
    event = truth_event(
        "p1",
        ids,
        [agents[e]["owner"] for e in ids],
        "promotion_end",
        "promotion_effect",
        start=MOVE,
        end=MOVE,
    )
    result = scored(frame(agents), [event], owners_of(agents))
    assert result["retail_daily_sync"]["cards"] == 0
    assert result["naive_comovement"]["false_cards"]["by_mechanism"].get("promotion_effect", 0) >= 1


def test_missing_observations_cost_recall_only_below_the_owner_overlap_threshold() -> None:
    movers = {f"O-{i:03d}": 108.0 for i in range(1, 5)}
    agents = market(movers)
    ids = list(agents)[:4]
    event = truth_event("t1", ids, list(movers), "coordinated_parallel", "group_specific_up")
    one_gap = scored(frame(agents, missing={(ids[0], MOVE - 1)}), [event], owners_of(agents))
    assert one_gap["retail_daily_sync"]["recall_at_20"]["numerator"] == 1  # 3 of 4 owners: ratio 0.75
    two_gaps = scored(
        frame(agents, missing={(ids[0], MOVE - 1), (ids[1], MOVE - 1)}), [event], owners_of(agents)
    )
    assert two_gaps["retail_daily_sync"]["recall_at_20"]["numerator"] == 0  # 2 owners: no group at all


def test_development_and_test_seeds_are_disjoint() -> None:
    dev = {split_seed(7, "development", i) for i in range(200)}
    test = {split_seed(7, "test", i) for i in range(200)}
    assert len(dev) == len(test) == 200 and not dev & test
    assert set(SPLITS) == {"development", "test"}


def test_engine_run_screened_from_its_artefact_finds_the_coordination(tmp_path) -> None:  # type: ignore[no-untyped-def]
    spec = make_spec(
        horizon_days=120,
        population=PopulationSpec(owners=14, branches_per_owner=[1, 2], regions=["r1", "r2"]),
        shocks=[ShockSpec(target="wholesale_price", unit="percent_change", value=12, start_day=30)],
        coordination_tests=[
            CoordinationTest(owners=4, product_key="a", start_day=75, duration_days=14, move_pct=8)
        ],
    )
    plan = make_plan(spec)
    writer = ArtifactWriter(plan, 1, "integration", tmp_path)
    writer.write_replicate(simulate_replicate(plan, 0, trace=True))
    run_detectors_on_artifact(writer.con)
    cards = read_cards(writer.con)
    events = [{**e, "id": f"t{i}"} for i, e in enumerate(plan.truth["scenario"])]
    owner_of = dict(zip(plan.population.agent_ids, plan.population.owner_ids, strict=True))
    retail = score_ranked(
        cards[cards["detector"] == "retail_daily_sync"].to_dict("records"), events, owner_of
    )
    assert retail["recall_at_20"] == {"numerator": 1, "denominator": 1}
    assert retail["precision_at_5"]["numerator"] == 1
    assert retail["false_same_owner_branches"]["numerator"] == 0
    assert np.isfinite(retail["delays_days"]).all()
    # the surveillance engine screens the same observations: per-series leads, attributed to what caused them
    surveillance = score_ranked(
        cards[cards["detector"] == "daily_surveillance"].to_dict("records"), events, owner_of
    )
    assert surveillance["cards"] > 0
    causes = surveillance["false_cards"]["by_mechanism"]
    assert causes.get("common_shock", 0) > 0 and causes.get("target_overlap_unmatched", 0) > 0
