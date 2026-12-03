"""detect_structural_changes against the fixture's documented ground truth."""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from xray.contracts.analytics import StructuralChangeRequest
from xray.core.errors import UnprocessableData
from xray.modules.screening.stats.service import detect_structural_changes
from xray.warehouse.testing import CEMENT, FLOUR, TRUTH

DATASET = TRUTH.dataset_id
SHOCK = TRUTH.common_shock_week.isoformat()
JUMP = TRUTH.single_jump_week.isoformat()


def _req(**kw) -> StructuralChangeRequest:  # type: ignore[no-untyped-def]
    return StructuralChangeRequest(dataset_id=DATASET, **kw)


def _breaks(result) -> dict[str, list]:  # type: ignore[no-untyped-def]
    return {row[0]: row for row in result.table("change_points").rows}


@pytest.mark.parametrize("method", ["pelt", "cusum"])
def test_common_shock_is_a_change_point(ctx, wire_clean, method: str) -> None:  # type: ignore[no-untyped-def]
    result = detect_structural_changes(ctx, _req(product_key=[CEMENT], method=method))
    wire_clean(result)
    assert result.eligibility.eligible
    breaks = _breaks(result)
    assert SHOCK in breaks
    shock = breaks[SHOCK]
    assert shock[2] == "up"
    assert 3.0 <= shock[3] <= 7.5  # +5 % common shock, measured at the break
    segments = result.table("segments").rows
    assert segments[0][2] == "2025-01-06" and segments[1][2] == SHOCK
    assert segments[1][9] is not None  # % change between segment medians
    assert result.source_refs[0].observation_ids  # deals of the first week of each new segment


def test_cusum_reports_its_alarm(ctx) -> None:  # type: ignore[no-untyped-def]
    shock = _breaks(detect_structural_changes(ctx, _req(product_key=[CEMENT], method="cusum")))[SHOCK]
    assert shock[6] is not None and shock[7] > 5.0  # alarm week and a statistic above h


@pytest.mark.parametrize("method", ["pelt", "cusum"])
def test_smooth_trend_has_no_change_points(ctx, method: str) -> None:  # type: ignore[no-untyped-def]
    for kw in ({}, {"seller_inn": [f"91000000{i}" for i in range(1, 6)]}, {"measure": "start_price"}):
        result = detect_structural_changes(ctx, _req(product_key=[FLOUR], method=method, **kw))
        assert result.eligibility.eligible
        assert result.fact("change_points").value == 0, kw


def test_single_jump_is_an_outlier_not_a_structural_change(ctx) -> None:  # type: ignore[no-untyped-def]
    result = detect_structural_changes(ctx, _req(product_key=[CEMENT], seller_inn=[TRUTH.single_jump_seller]))
    breaks = _breaks(result)
    assert SHOCK in breaks
    assert not set(breaks) & {JUMP, "2025-08-11"}
    cleaned = {row[0] for row in result.table("cleaned_points").rows}
    assert JUMP in cleaned


def test_group_moves_are_found_in_the_group_sellers(ctx) -> None:  # type: ignore[no-untyped-def]
    result = detect_structural_changes(ctx, _req(product_key=[CEMENT], seller_inn=list(TRUTH.group_sellers)))
    by_seller: dict[str, set[str]] = {}
    for row in result.table("change_points").rows:
        by_seller.setdefault(row[1], set()).add(row[0])
    for inn in TRUTH.group_sellers:
        assert {w.isoformat() for w in TRUTH.group_weeks} <= by_seller[inn]


def test_short_history_is_not_eligible(ctx, wire_clean) -> None:  # type: ignore[no-untyped-def]
    result = detect_structural_changes(ctx, _req(product_key=[CEMENT], freq="quarter"))
    wire_clean(result)
    assert not result.eligibility.eligible
    assert "16" in result.eligibility.reasons[0]


def test_results_are_reproducible(ctx) -> None:  # type: ignore[no-untyped-def]
    req = _req(product_key=[CEMENT], seller_inn=[f"90000000{i}" for i in range(1, 9)])
    first = detect_structural_changes(ctx, req).model_dump(exclude={"computed_at"})
    second = detect_structural_changes(ctx, req).model_dump(exclude={"computed_at"})
    assert first == second


def test_method_parameters_are_stated(ctx) -> None:  # type: ignore[no-untyped-def]
    result = detect_structural_changes(ctx, _req(product_key=[CEMENT]))
    params = result.method.parameters
    assert result.method.method_id == "pelt_piecewise_linear"
    assert params["min_segment"] == 8 and "BIC" in params["penalty"]
    assert result.fact("penalty").value > 0 and result.fact("sigma").value > 0
    with pytest.raises(UnprocessableData):
        detect_structural_changes(ctx, _req(product_key=[]))


@settings(max_examples=25, deadline=None, derandomize=True)
@given(method=st.sampled_from(["pelt", "cusum"]), min_segment=st.integers(3, 20))
def test_ground_truth_holds_across_min_segment(ctx, method: str, min_segment: int) -> None:  # type: ignore[no-untyped-def]
    cement = detect_structural_changes(
        ctx, _req(product_key=[CEMENT], method=method, min_segment=min_segment)
    )
    flour = detect_structural_changes(ctx, _req(product_key=[FLOUR], method=method, min_segment=min_segment))
    assert SHOCK in _breaks(cement)
    assert flour.fact("change_points").value == 0
