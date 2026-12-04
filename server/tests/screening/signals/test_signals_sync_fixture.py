"""price_synchronization on the fixture snapshot: the documented ground truth must hold exactly."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import duckdb
import pytest
from sqlalchemy.exc import OperationalError

from xray.contracts.analytics import PriceMeasure, SynchronizationRequest
from xray.contracts.results import AnalyticResult
from xray.core.errors import UnprocessableData
from xray.modules.screening.signals import service
from xray.modules.screening.signals.service import price_synchronization
from xray.warehouse.access import AnalyticsContextImpl
from xray.warehouse.testing import CEMENT, DATASET, FLOUR, TRUTH

S = TRUTH.group_sellers
S8 = TRUTH.single_jump_seller
S7 = TRUTH.gap_seller


def run(ctx: AnalyticsContextImpl, **kw: Any) -> AnalyticResult:
    return price_synchronization(ctx, SynchronizationRequest(dataset_id=DATASET, **kw))


def rows(result: AnalyticResult, name: str) -> list[dict[str, Any]]:
    t = result.table(name)
    return [dict(zip([c.name for c in t.columns], r, strict=True)) for r in t.rows]


def events_at(result: AnalyticResult, week: Any) -> list[dict[str, Any]]:
    return [e for e in rows(result, "events") if e["week"] == week.isoformat()]


def test_week_40_is_exactly_the_group_s1_s2_s3_and_group_specific(sync_ctx: AnalyticsContextImpl) -> None:
    result = run(sync_ctx, product_key=[CEMENT])
    events = events_at(result, TRUTH.group_weeks[0])
    assert len(events) == 1
    event = events[0]
    assert event["group_members"] == ",".join(S)
    assert event["direction"] == "up" and event["classification"] == "group_specific"
    assert event["d_pp"] == pytest.approx(6.0, abs=0.5)
    assert event["control_size"] == 5 and event["coverage"] == pytest.approx(1.0)
    members = [m for m in rows(result, "members") if m["week"] == TRUTH.group_weeks[0].isoformat()]
    assert {m["seller_inn"] for m in members if m["role"] == "group"} == set(S)
    assert {m["seller_inn"] for m in members if m["role"] == "control"} == {*TRUTH.control_sellers, S8}
    for m in members:  # r is recomputable from the prices shown
        assert m["r_pct"] == pytest.approx(100 * (m["price_after"] / m["price_before"] - 1), abs=1e-6)


def test_week_48_is_the_same_group_again(sync_ctx: AnalyticsContextImpl) -> None:
    (event,) = events_at(run(sync_ctx, product_key=[CEMENT]), TRUTH.group_weeks[1])
    assert event["group_members"] == ",".join(S) and event["classification"] == "group_specific"
    assert event["d_pp"] == pytest.approx(4.0, abs=0.5)


def test_week_20_is_a_common_shock_not_a_group_signal(sync_ctx: AnalyticsContextImpl) -> None:
    (event,) = events_at(run(sync_ctx, product_key=[CEMENT]), TRUTH.common_shock_week)
    assert event["classification"] == "common_shock" and event["market_wide"] is True
    assert event["classification"] != "group_specific"
    assert event["units_valid"] >= 6 and event["coverage"] >= 0.6


def test_single_jump_seller_never_forms_a_group(sync_ctx: AnalyticsContextImpl) -> None:
    result = run(sync_ctx, product_key=[CEMENT])
    jump_weeks = {
        TRUTH.single_jump_week.isoformat(),
        (TRUTH.single_jump_week + timedelta(weeks=1)).isoformat(),
    }
    assert not [e for e in rows(result, "events") if e["week"] in jump_weeks]
    with_s8 = [e for e in rows(result, "events") if S8 in e["group_members"].split(",")]
    # S8 only appears in the week-20 market-wide shock, where every seller moved; never in a group-specific event.
    assert [(e["week"], e["classification"]) for e in with_s8] == [
        (TRUTH.common_shock_week.isoformat(), "common_shock")
    ]


def test_gap_weeks_produce_no_return_across_the_gap(
    sync_ctx: AnalyticsContextImpl, signals_snapshot: Any
) -> None:
    result = run(sync_ctx, product_key=[CEMENT])
    after_gap = TRUTH.gap_weeks[-1] + timedelta(weeks=1)
    s7_weeks = {m["week"] for m in rows(result, "members") if m["seller_inn"] == S7}
    assert not s7_weeks & {w.isoformat() for w in (*TRUTH.gap_weeks, after_gap)}
    assert result.quality.exclusion_reasons["non_consecutive_week"] >= 1
    con = duckdb.connect(str(signals_snapshot), read_only=True)
    (consecutive,) = con.execute(
        "SELECT consecutive FROM ana.seller_week_returns WHERE product_key = ? AND seller_inn = ? AND week = ?",
        [CEMENT, S7, after_gap],
    ).fetchone()
    assert consecutive is False  # the fixture's return after the gap exists and is excluded by the detector


def test_flour_has_no_group_signals(sync_ctx: AnalyticsContextImpl) -> None:
    result = run(sync_ctx, product_key=[FLOUR])
    assert result.eligibility.eligible is True
    assert rows(result, "events") == []
    assert result.fact("events_total").value == 0


def test_result_is_labelled_reproducible_and_json_safe(sync_ctx: AnalyticsContextImpl) -> None:
    first, second = run(sync_ctx), run(sync_ctx)
    assert first.tables == second.tables and first.facts == second.facts
    assert first.context.dataset_label == "Sun’iy sinov ma’lumoti"
    assert first.context.provenance.value == "synthetic_evaluation"
    assert first.method.method_id == "exchange_weekly_sync" and first.method.version == "2"
    assert first.fact("independence_status").value == "not_verified"
    assert any("tasdiqlanmagan" in text for text in first.quality.limitations)
    assert any("bir vaqtda" in text for text in first.quality.limitations)
    assert first.fact("group_specific_events").value == 2 and first.fact("common_shock_events").value == 1
    body = json.loads(first.model_dump_json())
    assert "NaN" not in json.dumps(body)
    AnalyticResult.model_validate(body)


def test_evidence_deal_ids_are_the_group_deals(sync_ctx: AnalyticsContextImpl, signals_snapshot: Any) -> None:
    ref = run(sync_ctx, product_key=[CEMENT]).source_refs[0]
    assert ref.observation_count == len(ref.observation_ids) > 0
    con = duckdb.connect(str(signals_snapshot), read_only=True)
    weeks = {w + timedelta(weeks=k) for w in TRUTH.group_weeks for k in (-1, 0)}
    found = con.execute(
        f"SELECT seller_inn, week FROM norm.deals WHERE eligible AND deal_id IN ({', '.join('?' * len(ref.observation_ids))})",
        ref.observation_ids,
    ).fetchall()
    assert {inn for inn, _ in found} == set(S)
    assert {w for _, w in found} == weeks


def test_date_window_uses_no_later_data(sync_ctx: AnalyticsContextImpl) -> None:
    full = events_at(run(sync_ctx, product_key=[CEMENT]), TRUTH.group_weeks[0])
    # v2: a week counts only when complete, so date_to = its Sunday includes it and its Monday does not
    cut = run(sync_ctx, product_key=[CEMENT], date_to=TRUTH.group_weeks[0] + timedelta(days=6))
    assert [e["week"] for e in rows(cut, "events")] == [
        TRUTH.common_shock_week.isoformat(),
        TRUTH.group_weeks[0].isoformat(),
    ]
    assert events_at(cut, TRUTH.group_weeks[0]) == full
    monday = run(sync_ctx, product_key=[CEMENT], date_to=TRUTH.group_weeks[0])
    assert [e["week"] for e in rows(monday, "events")] == [TRUTH.common_shock_week.isoformat()]
    late = run(sync_ctx, product_key=[CEMENT], date_from=TRUTH.group_weeks[0] + timedelta(weeks=1))
    assert [e["week"] for e in rows(late, "events")] == [TRUTH.group_weeks[1].isoformat()]
    assert events_at(late, TRUTH.group_weeks[1])[0]["coverage"] == pytest.approx(1.0)  # lookback still loaded


def test_seller_filter_keeps_events_with_that_seller_in_the_group(sync_ctx: AnalyticsContextImpl) -> None:
    s8 = rows(run(sync_ctx, seller_inn=[S8]), "events")
    assert [(e["week"], e["classification"]) for e in s8] == [
        (TRUTH.common_shock_week.isoformat(), "common_shock")
    ]
    weeks = [e["week"] for e in rows(run(sync_ctx, seller_inn=[S[1]]), "events")]
    assert weeks == [w.isoformat() for w in TRUTH.group_weeks]  # S2 has no deals in week 20


def test_verified_ownership_merges_sellers_into_one_vote(sync_ctx: AnalyticsContextImpl) -> None:
    sync_ctx.extras["ownership_links"] = [(S[0], S[1], "parent_subsidiary")]
    result = run(sync_ctx, product_key=[CEMENT])
    assert result.fact("independence_status").value == "related_merged"
    assert events_at(result, TRUTH.group_weeks[0]) == []  # two independent units moved: no group of three
    assert rows(result, "ownership_links") == [
        {"parent_inn": S[0], "child_inn": S[1], "kind": "parent_subsidiary"}
    ]


def test_ownership_lookup_failure_is_stated_not_hidden(
    signals_snapshot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from xray.warehouse.access import fixture_context

    def broken() -> Any:
        raise OperationalError("SELECT 1", {}, Exception("down"))

    monkeypatch.setattr("xray.core.db.get_engine", broken)
    ctx = fixture_context(str(signals_snapshot))
    result = run(ctx, product_key=[CEMENT])
    assert result.fact("independence_status").value == "not_verified"
    assert result.quality.warnings and "tasdiqlanmagan" in result.quality.warnings[0]
    ctx.close()


def test_unit_price_measure_runs_and_is_recorded(sync_ctx: AnalyticsContextImpl) -> None:
    result = run(sync_ctx, product_key=[CEMENT], measure=PriceMeasure.unit_price)
    assert result.eligibility.eligible and result.method.parameters["measure"] == "unit_price"
    assert any("unit_price" in text for text in result.quality.limitations)


def test_unknown_inputs(sync_ctx: AnalyticsContextImpl) -> None:
    with pytest.raises(UnprocessableData):
        price_synchronization(sync_ctx, SynchronizationRequest(dataset_id="no_such_dataset"))
    missing = run(sync_ctx, product_key=["nothing~00000000"])
    assert missing.eligibility.eligible is False and rows(missing, "events") == []
    assert "price_synchronization" in service.__all__


def test_a_repeat_is_served_from_the_cache_and_new_ownership_links_compute_again(
    sync_ctx: AnalyticsContextImpl, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review R6 (24 s on uzex_registry_sample): the same snapshot file, request and ownership links give the cached
    result, as a copy each caller may change; a new verified link computes the result again."""
    service.clear_sync_cache()
    calls: list[int] = []
    real = service._compute_price_synchronization

    def counted(ctx: Any, req: SynchronizationRequest) -> AnalyticResult:
        calls.append(1)
        return real(ctx, req)

    monkeypatch.setattr(service, "_compute_price_synchronization", counted)
    first = run(sync_ctx, product_key=[CEMENT])
    second = run(sync_ctx, product_key=[CEMENT])
    assert len(calls) == 1 and second == first and second is not first
    sync_ctx.extras["ownership_links"] = [("111111111", "222222222", "control")]
    run(sync_ctx, product_key=[CEMENT])
    assert len(calls) == 2
    service.clear_sync_cache()
