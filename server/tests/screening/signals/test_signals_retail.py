"""AI-11 retail detector: the acceptance table of TEXNIK-TOPSHIRIQ §5 (one test per row, quality cases each on
their own) plus queue order and export recomputation."""

from __future__ import annotations

from datetime import date, timedelta
from statistics import median
from typing import Any

import pandas as pd
import pytest

from xray.modules.screening.signals.grouping import COMMON_SHOCK, GROUP_SPECIFIC, INSUFFICIENT_CONTROL
from xray.modules.screening.signals.retail_sync import category_change, detect, export_card

START = date(2026, 3, 1)
FLAT_DAYS = 20  # days 0..19 at the base price: 19 valid r of history before the move on day 20
MOVE_DAY = START + timedelta(days=FLAT_DAYS)


def rows(
    series: dict[tuple[str, str | None, str], list[float | None]],
    *,
    product: str = "oil-1l",
    data_class: str = "observed_public",
    promo: dict[tuple[str, int], str] | None = None,
    file_id: str = "f1",
) -> pd.DataFrame:
    out: list[dict[str, Any]] = []
    line = 0
    for (entity, owner, region), prices in series.items():
        for day, price in enumerate(prices):
            if price is None:
                continue
            line += 1
            out.append(
                {
                    "obs_date": START + timedelta(days=day),
                    "region_id": region,
                    "entity_id": entity,
                    "owner_id": owner,
                    "product_key": product,
                    "sku": product.split("-")[0],
                    "price": price,
                    "promo": (promo or {}).get((entity, day), "no"),
                    "data_class": data_class,
                    "row_id": f"{entity}:{day}",
                    "source_file_id": file_id,
                    "source_line": line,
                }
            )
    return pd.DataFrame(out)


def path(after: float, *, days: int = FLAT_DAYS + 1, base: float = 100.0) -> list[float | None]:
    return [base] * (days - 1) + [after]


def market(movers: dict[str, float], *, stayers: int = 3, control: dict[str, float] | None = None) -> dict:
    """Search region `s`: `movers` (owner -> new price) and `stayers` owners at 100; control region `c`."""
    series: dict[tuple[str, str | None, str], list[float | None]] = {}
    for owner, after in movers.items():
        series[(f"{owner}/B1", owner, "s")] = path(after)
    for i in range(stayers):
        series[(f"S{i}/B1", f"S{i}", "s")] = path(100.0)
    for owner, after in (control if control is not None else {"C0": 100.0, "C1": 100.0, "C2": 100.0}).items():
        series[(f"{owner}/B9", owner, "c")] = path(after)
    return series


THREE_UP = {"A": 108.0, "B": 108.0, "D": 108.0}


def run(frame: pd.DataFrame, **kw: Any):  # type: ignore[no-untyped-def]
    kw.setdefault("search_regions", ["s"])
    kw.setdefault("control_regions", ["c"])
    return detect(frame, **kw)


def signals(result) -> list:  # type: ignore[no-untyped-def]
    return [g for g in result.group_days if g.classification == GROUP_SPECIFIC]


def test_three_of_six_owners_up_8_percent_against_a_flat_control() -> None:
    frame = rows(market(THREE_UP))
    result = run(frame)
    assert len(result.episodes) == 1
    card = result.episodes[0]
    assert card.members == ("A", "B", "D")
    assert card.selected.assessment.d_pp == pytest.approx(8.0)
    assert card.selected.day == MOVE_DAY
    # each mover is also a single jump against its flat history: attached to the card, not listed apart
    assert sorted(j["owner_id"] for j in card.jumps) == ["A", "B", "D"]
    assert result.jumps == []
    shuffled = run(frame.sample(frac=1.0, random_state=11).reset_index(drop=True))
    assert [(e.members, e.selected.assessment.d_pp, e.start) for e in shuffled.episodes] == [
        (e.members, e.selected.assessment.d_pp, e.start) for e in result.episodes
    ]


def test_everyone_up_8_percent_gives_d_zero_and_no_card() -> None:
    everyone = dict.fromkeys(("A", "B", "D", "E", "F", "G"), 108.0)
    result = run(rows(market(everyone, stayers=0, control={"C0": 108.0, "C1": 108.0, "C2": 108.0})))
    ups = [g for g in result.group_days if g.direction == "up"]
    assert len(ups) == 1
    assert ups[0].classification == COMMON_SHOCK
    assert ups[0].assessment.control_median == pytest.approx(8.0)
    assert ups[0].assessment.d_pp == pytest.approx(0.0)
    assert ups[0].assessment.control_moved
    assert result.episodes == []


@pytest.mark.parametrize(
    ("control", "stayers", "drop_search", "reason"),
    [
        ({}, 3, 0, "control_too_small"),  # no control observed at all
        ({"A": 100.0, "B": 100.0, "C0": 100.0}, 3, 0, "control_too_small"),  # candidates removed from control
        (None, 3, 5, "low_coverage"),  # 5 of 11 expected search owners have no pair on the day
    ],
)
def test_missing_control_common_owner_or_low_coverage_is_insufficient(
    control: dict[str, float] | None, stayers: int, drop_search: int, reason: str
) -> None:
    series = market(THREE_UP, stayers=stayers + drop_search, control=control)
    for i in range(stayers, stayers + drop_search):  # these owners were seen before but not on the move day
        series[(f"S{i}/B1", f"S{i}", "s")][-1] = None
    result = run(rows(series))
    ups = [g for g in result.group_days if g.direction == "up"]
    assert len(ups) == 1
    assert ups[0].classification == INSUFFICIENT_CONTROL
    assert reason in ups[0].assessment.reasons
    assert result.episodes == []
    if reason == "low_coverage":
        assert ups[0].coverage == pytest.approx(6 / 11)  # 3 movers + 3 stayers of 11 expected owners


def test_one_owner_up_15_percent_on_a_flat_history_is_a_single_jump_even_with_three_branches() -> None:
    series = {(f"A/B{b}", "A", "s"): path(115.0) for b in (1, 2, 3)}
    series.update({(f"S{i}/B1", f"S{i}", "s"): path(100.0) for i in range(3)})
    result = run(rows(series), control_regions=[])
    assert result.group_days == []
    assert [(j["owner_id"], j["obs_date"], round(j["r"], 9)) for j in result.jumps] == [("A", MOVE_DAY, 15.0)]
    assert result.owner_moves.query("owner_id == 'A' and obs_date == @MOVE_DAY")["branches"].tolist() == [3]


def test_short_history_gives_the_reason_instead_of_a_jump() -> None:
    series = {("A/B1", "A", "s"): path(115.0, days=6), ("S0/B1", "S0", "s"): path(100.0, days=6)}
    result = run(rows(series), control_regions=[])
    assert result.jumps == []
    assert result.jump_reasons[0]["owner_id"] == "A"
    assert result.jump_reasons[0]["history"] == 4


def _invalidated(kind: str) -> tuple[pd.DataFrame, str]:
    """THREE_UP where owner D's move is invalid for one reason; returns the frame and the expected quality row."""
    series = market(THREE_UP)
    last = FLAT_DAYS
    promo: dict[tuple[str, int], str] = {}
    if kind == "unknown_owner":
        series[("D/B1", None, "s")] = series.pop(("D/B1", "D", "s"))
        return rows(series), f"D/B1:{last}"
    if kind == "promo":  # promotion ended on the move day: the price returns from the promo price
        promo = {("D/B1", last - 1): "yes"}
        return rows(series, promo=promo), f"D/B1:{last}"
    if kind == "promo_unknown":
        promo = {("D/B1", last): "unknown"}
        return rows(series, promo=promo), f"D/B1:{last}"
    if kind == "missing_day":
        series[("D/B1", "D", "s")][last - 1] = None
        return rows(series), f"D/B1:{last}"
    if kind == "conflict":
        frame = rows(series)
        extra = frame[frame["row_id"] == f"D/B1:{last}"].assign(price=109.0, source_line=999)
        return pd.concat([frame, extra], ignore_index=True), f"D/B1:{last}"
    if kind == "pack_changed":
        d = series.pop(("D/B1", "D", "s"))
        frame = rows(series)
        old = rows({("D/B1", "D", "s"): d[:-1]}, product="oil-1l")
        new = rows({("D/B1", "D", "s"): [None] * last + [d[-1]]}, product="oil-900ml")
        new["source_line"] += 500
        return pd.concat([frame, old, new], ignore_index=True), f"D/B1:{last}"
    raise AssertionError(kind)


@pytest.mark.parametrize(
    "kind", ["unknown_owner", "promo", "promo_unknown", "pack_changed", "conflict", "missing_day"]
)
def test_invalid_records_are_reported_and_never_form_a_group(kind: str) -> None:
    frame, row_id = _invalidated(kind)
    result = run(frame)
    assert signals(result) == []
    assert result.episodes == []
    reasons = {(q["row_id"], q["reason"]) for q in result.quality}
    assert (row_id, kind) in reasons
    flagged = [q for q in result.quality if q["row_id"] == row_id and q["reason"] == kind]
    assert all(q["source_line"] is not None and q["reason_uz"] for q in flagged)


def _two_moves(gap_observed: bool) -> pd.DataFrame:
    """A, B, D up 8 % on day 20, held for 7 days, then up 8 % again on day 28 (an independent second move)."""
    total = FLAT_DAYS + 9
    series: dict[tuple[str, str | None, str], list[float | None]] = {}
    for owner in ("A", "B", "D"):
        prices: list[float | None] = [100.0] * FLAT_DAYS + [108.0] * 8 + [116.64]
        series[(f"{owner}/B1", owner, "s")] = prices
    for owner in ("S0", "S1", "S2"):
        series[(f"{owner}/B1", owner, "s")] = [100.0] * total
    for owner in ("C0", "C1", "C2"):
        series[(f"{owner}/B1", owner, "c")] = [100.0] * total
    if not gap_observed:  # nobody is observed between the two moves except the day before the second one
        for key, prices in series.items():
            for day in range(FLAT_DAYS + 1, FLAT_DAYS + 7):
                prices[day] = None
            series[key] = prices
    return rows(series)


def test_a_held_rise_is_one_episode_and_repetition_needs_a_separated_second_move() -> None:
    frame = _two_moves(gap_observed=True)
    first = run(frame, date_to=MOVE_DAY + timedelta(days=7))
    assert len(first.episodes) == 1 and not first.episodes[0].repeated
    both = run(frame)
    assert [(e.start, e.repeated) for e in both.episodes] == [
        (MOVE_DAY + timedelta(days=8), True),  # repeated cards go first
        (MOVE_DAY, False),
    ]


def test_an_empty_stretch_is_no_evidence_of_repetition() -> None:
    result = run(_two_moves(gap_observed=False))
    assert len(result.episodes) == 2
    assert not any(e.repeated for e in result.episodes)


def test_a_real_card_never_uses_a_synthetic_control() -> None:
    real = rows(market(THREE_UP, control={}))
    synthetic = rows(
        {(f"C{i}/B1", f"C{i}", "c"): path(100.0) for i in range(3)},
        data_class="synthetic_evaluation",
        file_id="f2",
    )
    frame = pd.concat([real, synthetic], ignore_index=True)
    result = run(frame, data_class="observed_public")
    ups = [g for g in result.group_days if g.direction == "up"]
    assert ups[0].classification == INSUFFICIENT_CONTROL
    assert ups[0].control == ()
    assert {q["reason"] for q in result.quality} == {"other_data_class"}
    with pytest.raises(ValueError, match="data classes"):
        run(frame)


def test_reimporting_the_same_file_changes_nothing_and_the_export_recomputes() -> None:
    frame = rows(market(THREE_UP))
    once = run(frame)
    twice = run(pd.concat([frame, frame], ignore_index=True))
    assert [(e.members, e.selected.assessment.d_pp) for e in twice.episodes] == [
        (e.members, e.selected.assessment.d_pp) for e in once.episodes
    ]
    assert twice.quality == once.quality == []
    card = export_card(once, once.episodes[0])
    per_owner: dict[str, dict[str, list[float]]] = {"group": {}, "control": {}}
    for p in card["pairs"]:
        assert p["r"] == pytest.approx(100 * (p["price_after"] / p["price_before"] - 1))
        per_owner[p["role"]].setdefault(p["owner_id"], []).append(p["r"])
    group_median = median(median(v) for v in per_owner["group"].values())
    control_median = median(median(v) for v in per_owner["control"].values())
    assert group_median == pytest.approx(card["group_median"])
    assert control_median == pytest.approx(card["control_median"])
    assert group_median - control_median == pytest.approx(card["d_pp"])
    assert card["data_class"] == "observed_public" and card["method"] == "retail_daily_sync@1"


def test_queue_order_puts_larger_gaps_first_then_more_owners() -> None:
    series = market(THREE_UP, stayers=3)
    for owner in ("E", "F", "G"):
        series[(f"{owner}/B1", owner, "t")] = path(112.0)
    for i in range(3):
        series[(f"T{i}/B1", f"T{i}", "t")] = path(100.0)
    result = detect(rows(series), control_regions=["c"])
    assert [(e.region, e.members) for e in result.episodes] == [
        ("t", ("E", "F", "G")),
        ("s", ("A", "B", "D")),
    ]


def test_category_change_example_from_the_brief() -> None:
    change = category_change(
        29_500,
        date(2026, 6, 17),
        29_900,
        date(2026, 11, 25),
        label="Kungaboqar yog‘i, 1 litr",
        source="test",
        url=None,
    )
    assert change["diff"] == 400
    assert change["diff_pct"] == pytest.approx(100 * 400 / 29_500)
