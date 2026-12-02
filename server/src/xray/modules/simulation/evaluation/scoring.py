"""Scoring detector cards against the hidden truth table (pure functions; the evaluation service feeds them).

Matching (TEXNIK-TOPSHIRIQ §5 "Baholash"): a card matches a target event once, and only when the type (a group card
against an event whose expected classification is group_specific_<direction>), product, direction and region match
(the event's regions lie inside the card's search set), the card's and the event's days overlap on at least one day,
and the Jaccard ratio of the card's owners and the event's owners is at least 0.75. A card's owners are the true
owners of the entities behind it (the scorer may know ownership; the detector only knew disclosed owners). Cards are
taken in rank order; when a card could match several open events, the largest ratio wins, then the earliest event
start, then the smallest truth id.

Metrics (per detector, run and observation replicate, then pooled with numerators and denominators):
  precision@5            correct cards among the first five / 5 (the denominator is 5 even with fewer cards; the
                         number of filled places is reported next to it)
  recall@20              target events matched by the first twenty cards / target events
  event precision/recall over all cards
  detection delay        available day of the matching card - event start day, in days
  false cards            unmatched cards, attributed to the truth mechanism they overlap (same product, overlapping
                         days, and shared entities for agent-level mechanisms; common shocks need no shared entity):
                         target_overlap_unmatched (a target event of the same product, direction and days that shares
                         owners with the card but was not matched: ratio below 0.75 or already matched), same_owner, promotion_effect, data_quality,
                         independent_move, leader_follower, coordination_unwind, common_shock, else unexplained
  false cards during common shocks, from same-owner branches (two or more entities of one true owner in an
  unmatched card), and with a moved control.
Results are synthetic-market measurements of detector behaviour, never accuracy of real-world cartel detection."""

from __future__ import annotations

import statistics
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from xray.modules.simulation.mechanisms import NEUTRAL, POSITIVE_PREFIX

JACCARD_MIN = 0.75
K_PRECISION = 5
K_RECALL = 20
ATTRIBUTION_ORDER = (
    "same_owner",
    "promotion_effect",
    "data_quality",
    "independent_move",
    "leader_follower",
    "coordination_unwind",
    "common_shock",
)
AGENT_LEVEL = frozenset(ATTRIBUTION_ORDER) - {"common_shock"}


def target_direction(expected: str) -> str | None:
    return expected[len(POSITIVE_PREFIX) :] if expected.startswith(POSITIVE_PREFIX) else None


def jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    sa, sb = set(a), set(b)
    union = sa | sb
    return len(sa & sb) / len(union) if union else 0.0


def _overlap(a0: int, a1: int, b0: int, b1: int) -> bool:
    return max(a0, b0) <= min(a1, b1)


def card_owners(card: Mapping[str, Any], owner_of: Mapping[str, str]) -> set[str]:
    return {owner_of.get(a, a) for a in card["agents"]}


def _eligible(card: Mapping[str, Any], event: Mapping[str, Any]) -> bool:
    return (
        target_direction(event["expected_classification"]) == card["direction"]
        and event["product_key"] == card["product_key"]
        and set(event["geo_scope"].get("regions", [])) <= set(card["regions"])
        and _overlap(card["start_day"], card["end_day"], event["start_day"], event["end_day"])
    )


def match(
    cards: Sequence[Mapping[str, Any]], events: Sequence[Mapping[str, Any]], owner_of: Mapping[str, str]
) -> dict[int, tuple[str, float]]:
    """Card position (in rank order) -> (truth id, ratio) for every matched card."""
    targets = [e for e in events if target_direction(e["expected_classification"]) is not None]
    taken: set[str] = set()
    out: dict[int, tuple[str, float]] = {}
    for pos, card in enumerate(cards):
        owners = card_owners(card, owner_of)
        best: tuple[float, int, str] | None = None
        for e in targets:
            tid = str(e["id"])
            if tid in taken or not _eligible(card, e):
                continue
            ratio = jaccard(owners, e["owners"])
            if ratio < JACCARD_MIN:
                continue
            key = (-ratio, int(e["start_day"]), tid)
            if best is None or key < best:
                best = key
        if best is not None:
            taken.add(best[2])
            out[pos] = (best[2], -best[0])
    return out


def attribute(
    card: Mapping[str, Any], events: Sequence[Mapping[str, Any]], owner_of: Mapping[str, str] | None = None
) -> str:
    agents = set(card["agents"])
    owners = card_owners(card, owner_of or {})
    if any(_eligible(card, e) and owners & set(e["owners"]) for e in events):
        return "target_overlap_unmatched"
    found: set[str] = set()
    for e in events:
        cls = e["expected_classification"]
        if target_direction(cls) is not None or cls not in ATTRIBUTION_ORDER:
            continue
        if e["product_key"] != card["product_key"]:
            continue
        if not _overlap(card["start_day"], card["end_day"], e["start_day"], e["end_day"]):
            continue
        if cls in AGENT_LEVEL and not agents & set(e["agents"]):
            continue
        found.add(cls)
    for cls in ATTRIBUTION_ORDER:
        if cls in found:
            return cls
    return "unexplained"


def same_owner_branches(card: Mapping[str, Any], owner_of: Mapping[str, str]) -> bool:
    owners = [owner_of.get(a, a) for a in card["agents"]]
    return len(owners) != len(set(owners))


def score_ranked(
    cards: Sequence[Mapping[str, Any]], events: Sequence[Mapping[str, Any]], owner_of: Mapping[str, str]
) -> dict[str, Any]:
    """Metrics for one ranked card list (one detector, run and replicate) against the run's truth events."""
    cards = sorted(cards, key=lambda c: c["rank"])
    targets = {str(e["id"]): e for e in events if target_direction(e["expected_classification"]) is not None}
    matched = match(cards, events, owner_of)
    top_p = sum(1 for pos in matched if pos < K_PRECISION)
    top_r = {tid for pos, (tid, _) in matched.items() if pos < K_RECALL}
    delays = [
        int(cards[pos]["available_day"]) - int(targets[tid]["start_day"]) for pos, (tid, _) in matched.items()
    ]
    false_by: dict[str, int] = {}
    false_common = false_same_owner = false_control_moved = neutral = 0
    for pos, card in enumerate(cards):
        if pos in matched:
            continue
        cause = attribute(card, events, owner_of)
        if cause in NEUTRAL:
            neutral += 1
            continue
        false_by[cause] = false_by.get(cause, 0) + 1
        false_common += cause == "common_shock" or _during_common_shock(card, events)
        false_same_owner += same_owner_branches(card, owner_of)
        false_control_moved += bool(card.get("control_moved"))
    n_false = sum(false_by.values())
    return {
        "cards": len(cards),
        "targets": len(targets),
        "precision_at_5": {
            "numerator": top_p,
            "denominator": K_PRECISION,
            "filled": min(K_PRECISION, len(cards)),
        },
        "recall_at_20": {"numerator": len(top_r), "denominator": len(targets)},
        "event_precision": {"numerator": len(matched), "denominator": len(cards)},
        "event_recall": {"numerator": len(matched), "denominator": len(targets)},
        "delays_days": delays,
        "false_cards": {"numerator": n_false, "denominator": len(cards), "by_mechanism": false_by},
        "false_during_common_shock": {"numerator": int(false_common), "denominator": len(cards)},
        "false_same_owner_branches": {"numerator": int(false_same_owner), "denominator": len(cards)},
        "false_control_moved": {"numerator": int(false_control_moved), "denominator": len(cards)},
        "neutral_cards": neutral,
    }


def _during_common_shock(card: Mapping[str, Any], events: Sequence[Mapping[str, Any]]) -> bool:
    return any(
        e["expected_classification"] == "common_shock"
        and e["product_key"] == card["product_key"]
        and _overlap(card["start_day"], card["end_day"], e["start_day"], e["end_day"])
        for e in events
    )


RATIOS = (
    "precision_at_5",
    "recall_at_20",
    "event_precision",
    "event_recall",
    "false_cards",
    "false_during_common_shock",
    "false_same_owner_branches",
    "false_control_moved",
)


def pool(parts: Sequence[dict[str, Any]], run_ids: Sequence[str] | None = None) -> dict[str, Any]:
    """Pool per-replicate metrics: sums of numerators and denominators, the pooled ratio, the spread of the
    per-replicate ratios (per_sample) and of the per-run ratios (per_run).

    Replicates of one run share the virtual market and the planned events: only noise differs, so they are not
    independent evidence. Independent runs (own seed, population and event placement) are counted separately and
    per_run shows the variation between seeds."""
    runs_of = list(run_ids) if run_ids is not None else [str(i) for i in range(len(parts))]
    if len(runs_of) != len(parts):
        raise ValueError("one run id per part")
    out: dict[str, Any] = {"samples": len(parts), "independent_runs": len(set(runs_of))}
    for name in RATIOS:
        num = sum(p[name]["numerator"] for p in parts)
        den = sum(p[name]["denominator"] for p in parts)
        per = [p[name]["numerator"] / p[name]["denominator"] for p in parts if p[name]["denominator"]]
        by_run: dict[str, list[float]] = {}
        for p, r in zip(parts, runs_of, strict=True):
            acc = by_run.setdefault(r, [0.0, 0.0])
            acc[0] += p[name]["numerator"]
            acc[1] += p[name]["denominator"]
        out[name] = {
            "numerator": num,
            "denominator": den,
            "value": num / den if den else None,
            "per_sample": _spread(per),
            "per_run": _spread([n / d for n, d in by_run.values() if d]),
        }
    out["precision_at_5"]["filled"] = sum(p["precision_at_5"]["filled"] for p in parts)
    by: dict[str, int] = {}
    for p in parts:
        for k, v in p["false_cards"]["by_mechanism"].items():
            by[k] = by.get(k, 0) + v
    out["false_cards"]["by_mechanism"] = dict(sorted(by.items()))
    delays = [d for p in parts for d in p["delays_days"]]
    out["detection_delay_days"] = {
        "n": len(delays),
        "mean": statistics.fmean(delays) if delays else None,
        "median": statistics.median(delays) if delays else None,
        "min": min(delays) if delays else None,
        "max": max(delays) if delays else None,
    }
    out["cards"] = sum(p["cards"] for p in parts)
    out["targets"] = sum(p["targets"] for p in parts)
    out["neutral_cards"] = sum(p["neutral_cards"] for p in parts)
    return out


def _spread(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"min": None, "median": None, "max": None}
    return {"min": min(values), "median": statistics.median(values), "max": max(values)}
