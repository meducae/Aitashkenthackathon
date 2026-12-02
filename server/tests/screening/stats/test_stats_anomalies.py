"""detect_anomalies against the fixture's documented ground truth."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from xray.contracts.analytics import AnomalyRequest
from xray.core.errors import UnprocessableData
from xray.core.schemas import Provenance
from xray.modules.screening.stats.common import REGISTRY_SAMPLE, REGISTRY_SAMPLE_LABEL, data_context
from xray.modules.screening.stats.service import detect_anomalies
from xray.warehouse.access import fixture_context
from xray.warehouse.contract import create_contract_tables
from xray.warehouse.testing import CEMENT, FLOUR, TRUTH

DATASET = TRUTH.dataset_id
JUMP = TRUTH.single_jump_week.isoformat()
S8 = TRUTH.single_jump_seller


def _req(**kw) -> AnomalyRequest:  # type: ignore[no-untyped-def]
    return AnomalyRequest(dataset_id=DATASET, **kw)


def _flags(result) -> dict[str, list]:  # type: ignore[no-untyped-def]
    return {row[0]: row for row in result.table("flags").rows}


def test_single_jump_is_flagged_in_its_seller_series(ctx, wire_clean) -> None:  # type: ignore[no-untyped-def]
    result = detect_anomalies(ctx, _req(product_key=[CEMENT], seller_inn=[S8]))
    wire_clean(result)
    assert result.eligibility.eligible
    flags = _flags(result)
    assert JUMP in flags
    jump = flags[JUMP]
    assert jump[1] == S8 and jump[7] == "up"
    assert jump[3] == pytest.approx(15.0, abs=1.5)  # +15 % with deal noise
    # The return to the old level the next week is flagged too, and marked as the reversal of a one-week jump.
    reversal = [row for row in result.table("flags").rows if row[8]]
    assert len(reversal) == 1 and reversal[0][7] == "down"
    assert result.fact("reversals").value == 1
    # Lineage: the flagged weeks point at their deals.
    assert result.source_refs[0].observation_ids
    assert jump[9]


def test_single_jump_is_not_a_market_anomaly(ctx) -> None:  # type: ignore[no-untyped-def]
    """One seller of eight moving does not move the market median, so the market series stays quiet that week."""
    result = detect_anomalies(ctx, _req(product_key=[CEMENT]))
    assert result.eligibility.eligible
    assert JUMP not in _flags(result)
    week = {row[0]: row for row in result.table("series").rows}[JUMP]
    assert week[10] == "evaluated" and abs(week[5]) < 2.0


@pytest.mark.parametrize("method", ["robust_z", "iqr", "rolling_mad"])
def test_smooth_trend_has_no_anomalies(ctx, method: str) -> None:  # type: ignore[no-untyped-def]
    market = detect_anomalies(ctx, _req(product_key=[FLOUR], method=method))
    sellers = detect_anomalies(
        ctx, _req(product_key=[FLOUR], method=method, seller_inn=[f"91000000{i}" for i in range(1, 6)])
    )
    assert market.eligibility.eligible and sellers.eligibility.eligible
    assert market.fact("anomalies").value == 0
    assert sellers.fact("anomalies").value == 0


def test_too_few_points_for_the_window_is_not_eligible(ctx, wire_clean) -> None:  # type: ignore[no-untyped-def]
    # 17 months give 16 returns; a 52-month window needs 26 of them.
    result = detect_anomalies(ctx, _req(product_key=[FLOUR], freq="month", window=52))
    wire_clean(result)
    assert not result.eligibility.eligible
    assert "26" in result.eligibility.reasons[0]
    assert result.fact("anomalies").value == 0
    statuses = {row[10] for row in result.table("series").rows}
    assert statuses <= {"first", "insufficient_window"}


def test_global_methods_need_twelve_returns(ctx) -> None:  # type: ignore[no-untyped-def]
    result = detect_anomalies(ctx, _req(product_key=[CEMENT], freq="quarter", method="robust_z"))
    assert not result.eligibility.eligible
    assert "12" in result.eligibility.reasons[0]


def test_unknown_product_is_not_eligible_and_missing_product_is_invalid(ctx) -> None:  # type: ignore[no-untyped-def]
    result = detect_anomalies(ctx, _req(product_key=["nope~00000000"]))
    assert not result.eligibility.eligible and result.tables == []
    with pytest.raises(UnprocessableData):
        detect_anomalies(ctx, _req())
    with pytest.raises(UnprocessableData):
        detect_anomalies(ctx, _req(product_key=[CEMENT, FLOUR]))
    with pytest.raises(UnprocessableData, match="yo‘q"):
        detect_anomalies(ctx, AnomalyRequest(dataset_id="missing", product_key=[CEMENT]))


def test_context_and_method_are_reported(ctx) -> None:  # type: ignore[no-untyped-def]
    result = detect_anomalies(ctx, _req(product_key=[CEMENT]))
    assert result.context.dataset_id == DATASET
    assert result.context.provenance == Provenance.synthetic_evaluation
    assert result.context.snapshot_id == "snp_fixture"
    assert result.method.method_id == "rolling_mad_returns"
    assert result.method.parameters["window"] == 26
    assert result.source_refs[0].observation_count == result.quality.eligible_observations > 0
    assert any("Sun’iy" in text for text in result.quality.limitations)
    assert result.table("series").columns[2].unit == "so‘m/t"


def test_reliability_all_reads_every_realized_deal(ctx) -> None:  # type: ignore[no-untyped-def]
    eligible = detect_anomalies(ctx, _req(product_key=[FLOUR]))
    everything = detect_anomalies(ctx, _req(product_key=[FLOUR], reliability="all"))
    assert everything.quality.eligible_observations >= eligible.quality.eligible_observations


def test_organizer_sample_always_carries_its_honesty_label(tmp_path: Path) -> None:
    path = tmp_path / "label.duckdb"
    con = duckdb.connect(str(path))
    create_contract_tables(con)
    con.execute(
        "INSERT INTO meta.datasets VALUES (?, 'uzex', 'Some other label', 'synthetic_evaluation',"
        " 'executed_transactions', NULL, NULL, 0, '[]', NULL)",
        [REGISTRY_SAMPLE],
    )
    con.close()
    context = data_context(fixture_context(str(path), snapshot_id="snp_x"), REGISTRY_SAMPLE)
    assert context.dataset_label == REGISTRY_SAMPLE_LABEL
    assert context.provenance == Provenance.synthetic_evaluation


# ------------------------------------------------------------------------- robustness to threshold changes


@settings(max_examples=40, deadline=None, derandomize=True)
@given(
    method=st.sampled_from(["robust_z", "iqr", "rolling_mad"]),
    threshold=st.floats(2.0, 10.0),
    window=st.integers(8, 58),
)
def test_ground_truth_holds_across_thresholds(ctx, method: str, threshold: float, window: int) -> None:  # type: ignore[no-untyped-def]
    """Across the whole allowed threshold range (and every window that can evaluate week 30), the S8 jump is flagged,
    the market series does not flag that week, and the smooth flour trend is never flagged."""
    kw = {"method": method, "threshold": threshold, "window": window}
    assert JUMP in _flags(detect_anomalies(ctx, _req(product_key=[CEMENT], seller_inn=[S8], **kw)))
    assert JUMP not in _flags(detect_anomalies(ctx, _req(product_key=[CEMENT], **kw)))
    assert detect_anomalies(ctx, _req(product_key=[FLOUR], **kw)).fact("anomalies").value == 0


def test_a_window_too_long_to_evaluate_the_jump_says_so(ctx) -> None:  # type: ignore[no-untyped-def]
    """Week 30 has 29 earlier returns; a 60-week window needs 30, so the week is reported as not evaluable rather
    than silently unflagged."""
    result = detect_anomalies(ctx, _req(product_key=[CEMENT], seller_inn=[S8], window=60))
    week = {row[0]: row for row in result.table("series").rows}[JUMP]
    assert week[10] == "insufficient_window" and week[11] is False
