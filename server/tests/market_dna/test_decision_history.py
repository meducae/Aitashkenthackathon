"""A store's DNA as its history of price decisions (directive 06 frame 4): decisions with their rows, the parity
movements of hackathonuzdec2 (adjacent change, consecutive rises, rise start), bounds labelled as bounds, documented
events, the same-day USD/UZS context, staleness, origins, and parallel moves as a chance-tested question."""

from __future__ import annotations

import dataclasses
from datetime import date
from pathlib import Path

import duckdb
import pytest

from xray.contracts.dna import DecisionHistoryQuery
from xray.core.errors import UnprocessableData
from xray.modules.market_dna import history
from xray.modules.market_dna.estimate import not_posted_note
from xray.modules.market_dna.history import EMPTY_HISTORY_UZ, decision_history
from xray.modules.market_dna.testing import TRUTH
from xray.modules.screening.stats.obs_series import dataset_info, entities
from xray.warehouse.access import AnalyticsContextImpl
from xray.warehouse.contract import create_contract_tables

DAILY = "fixture_uzex_daily"
SUGAR = "sugar~fx000003"


def _daily(ctx: AnalyticsContextImpl, entity: str, price_type: str | None = "initial_offered"):  # type: ignore[no-untyped-def]
    return decision_history(
        ctx,
        DecisionHistoryQuery(dataset_id=DAILY, entity_id=entity, product_key=SUGAR, price_type=price_type),
    )


def _world(
    ctx: AnalyticsContextImpl, entity: str, key: str = TRUTH.retail_key, price_type: str | None = None
):  # type: ignore[no-untyped-def]
    return decision_history(
        ctx,
        DecisionHistoryQuery(
            dataset_id=TRUTH.dataset_id, entity_id=entity, product_key=key, price_type=price_type
        ),
    )


def test_posted_decisions_keep_the_parity_movements(history_ctx: AnalyticsContextImpl) -> None:
    """E1: +1 % on five consecutive trading days from 17 February 2025, then +8 % on 1 April (a new rise)."""
    h = _daily(history_ctx, "E1")
    assert h.series_kind == "posted" and h.origin == "synthetic_test" and h.freq == "day"
    assert h.model_version == "market_dna/1.1.0"
    assert (h.valid_intervals, h.changes, h.ups, h.downs, h.unchanged) == (119, 6, 6, 0, 113)
    feb = [d for d in h.decisions if d.obs_date < date(2025, 3, 1)]
    assert [d.consecutive_rises for d in feb] == [1, 2, 3, 4, 5]
    assert {d.rise_started for d in feb} == {date(2025, 2, 17)}
    assert all(d.direction == "up" and d.change_pct == pytest.approx(1.0) for d in feb)
    april = h.decisions[-1]
    assert april.obs_date == date(2025, 4, 1) and april.previous_date == date(2025, 3, 31)
    assert april.consecutive_rises == 1 and april.rise_started == date(2025, 4, 1)
    assert april.change_pct == pytest.approx(8.0) and april.change == pytest.approx(
        april.price - april.previous_price
    )
    for d in h.decisions:  # each decision carries its two original rows
        assert [r.obs_date for r in d.rows] == [d.previous_date, d.obs_date]
        assert all(
            r.dataset_id == DAILY and r.line > 0 and r.observation_id.startswith("initial_offered:")
            for r in d.rows
        )
    assert h.up_frequency == pytest.approx(6 / 119, abs=1e-6) and h.down_frequency == 0.0
    assert h.up_frequency_ci is not None and h.up_frequency_ci.ci_low < 6 / 119 < h.up_frequency_ci.ci_high
    assert h.typical_step_pct == pytest.approx(1.0)  # median |move| of 1, 1, 1, 1, 1, 8
    assert h.as_of == date(2025, 6, 23) and not h.stale and h.stale_reason_uz is None  # built 25 June 2025


def test_published_bounds_are_the_bounds_history_never_the_stores(history_ctx: AnalyticsContextImpl) -> None:
    h = _daily(history_ctx, "E1", "range_min")
    assert h.series_kind == "published_bound"
    assert "do‘konning o‘z narx siyosati emas" in h.series_kind_label_uz
    assert not_posted_note("range_min") in h.limitations
    assert any("e’lon qilingan chegaraning" in text for text in h.limitations)
    assert h.changes == 5  # the bound's own moves; the posted copy's April rise is not in it


def test_documented_events_and_promo_states(history_ctx: AnalyticsContextImpl) -> None:
    events = [(e.kind, e.obs_date) for e in _daily(history_ctx, "E1").events]
    assert events == [
        ("supplier_price", date(2025, 2, 17)),
        ("promo_started", date(2025, 3, 3)),
        ("promo_ended", date(2025, 3, 6)),
    ]  # no event around the unknown day (10 March)
    h = _daily(history_ctx, "E1")
    started = next(e for e in h.events if e.kind == "promo_started")
    assert "-5%" in started.note_uz and [r.obs_date for r in started.rows] == [
        date(2025, 2, 28),
        date(2025, 3, 3),
    ]
    supplier = h.events[0]
    assert supplier.source == "Faktura 12 (sinov)" and supplier.rows[0].obs_date == date(2025, 2, 17)
    assert not any("observation_evidence" in text for text in h.limitations)  # the evidence table is there


def test_snapshots_before_contract_2_4_0_read_promo_only(
    history_before_evidence: AnalyticsContextImpl,
) -> None:
    h = _daily(history_before_evidence, "E1")
    assert [(e.kind, e.obs_date) for e in h.events] == [
        ("promo_started", date(2025, 3, 3)),
        ("promo_ended", date(2025, 3, 6)),
    ]
    assert any("observation_evidence" in text and "faqat chegirma" in text for text in h.limitations)


@pytest.mark.parametrize(
    ("values", "state"),
    [
        (["yes"], ("yes", "")),
        (["-10%", "no"], ("yes", "-10%")),
        (["no", "no"], ("no", "")),
        (["no", "unknown"], ("unknown", "")),
        ([""], ("unknown", "")),
        (["Ha"], ("yes", "")),
        (["yo'q"], ("no", "")),
        (["yoʻq"], ("no", "")),
        (["0%"], ("no", "")),
        (["-"], ("unknown", "")),
        (["-10%"], ("yes", "-10%")),
    ],
)
def test_promo_state_of_a_period(values: list[str], state: tuple[str, str]) -> None:
    assert history._promo(values) == state


def test_parallel_moves_are_tested_against_chance(history_ctx: AnalyticsContextImpl) -> None:
    """E2's +8 % on 1 April: E1, E3 and E4 (independent, each rising on about 1-5 % of days) rise the same day."""
    h = _daily(history_ctx, "E2")
    assert [d.obs_date for d in h.decisions] == [date(2025, 4, 1)]
    (move,) = h.parallel_moves
    assert move.obs_date == date(2025, 4, 1) and move.direction == "up" and move.independent_peers == 3
    assert [p.entity_id for p in move.peers] == ["E1", "E3", "E4"] and not any(
        p.same_owner for p in move.peers
    )
    assert all(p.change_pct == pytest.approx(8.0) and len(p.rows) == 2 for p in move.peers)
    rates = [6 / 119, 1 / 113, 1 / 119]  # each peer's own up rate on its valid intervals
    assert move.expected_same_way == pytest.approx(sum(rates), abs=1e-6)
    assert move.p_value == pytest.approx(rates[0] * rates[1] * rates[2], rel=1e-4)
    assert "xulosa emas" in move.question_uz
    assert any("tekshiriladigan savol" in text for text in h.limitations)
    # E1's February rises: nobody else moved, so no question is raised for them.
    assert [m.obs_date for m in _daily(history_ctx, "E1").parallel_moves] == [date(2025, 4, 1)]


def test_verified_siblings_are_listed_never_counted(
    history_ctx: AnalyticsContextImpl, monkeypatch: pytest.MonkeyPatch
) -> None:
    def with_owner(con: duckdb.DuckDBPyConnection, dataset_id: str) -> dict:  # type: ignore[type-arg]
        known = entities(con, dataset_id)
        for entity_id in ("E2", "E4"):  # one verified owner: E4 is E2's sibling
            known[entity_id] = dataclasses.replace(known[entity_id], owner_id="E2", owner_verified=True)
        return known

    monkeypatch.setattr(history, "entities", with_owner)
    (move,) = _daily(history_ctx, "E2").parallel_moves
    assert move.independent_peers == 2 and move.peers_total == 3
    assert {p.entity_id: p.same_owner for p in move.peers} == {"E1": False, "E3": False, "E4": True}
    assert move.p_value == pytest.approx((6 / 119) * (1 / 113), rel=1e-4)
    assert "Egasining yana 1 ta birligi" in move.question_uz


def test_weekly_movers_raise_no_parallel_question(world_ctx: AnalyticsContextImpl) -> None:
    """In the DNA world every store moves almost every week: three independent peers moving with it is chance."""
    h = _world(world_ctx, "R1")
    assert h.changes > 100 and h.parallel_moves == []


def test_usd_context_is_the_same_day_factor_row(world_ctx: AnalyticsContextImpl) -> None:
    h = _world(world_ctx, "R1")
    with_fx = [d for d in h.decisions if d.usd_uzs is not None]
    assert with_fx
    con = world_ctx.duck()
    for d in with_fx[:5]:
        fx = d.usd_uzs
        assert fx is not None and fx.obs_date == d.obs_date and fx.previous_date is not None
        now, before = (
            float(
                con.execute(
                    "SELECT value FROM obs.factor_observations WHERE factor_id = 'usd_uzs' AND dataset_id = ?"
                    " AND obs_date = ?",
                    [fx.dataset_id, day],
                ).fetchone()[0]  # type: ignore[index]
            )
            for day in (fx.obs_date, fx.previous_date)
        )
        assert fx.value == pytest.approx(now) and fx.change_pct == pytest.approx(
            100 * (now / before - 1), abs=1e-6
        )
        assert fx.line > 0 and fx.file_id


def test_stale_series_say_why(world_ctx: AnalyticsContextImpl) -> None:
    h = _world(world_ctx, "R1")
    assert h.freq == "week" and h.as_of == date(2026, 4, 13)
    assert (
        h.stale
        and h.stale_reason_uz is not None
        and "13.04.2026" in h.stale_reason_uz
        and "21 kun" in h.stale_reason_uz
    )


def test_an_empty_history_says_so(world_ctx: AnalyticsContextImpl) -> None:
    h = _world(world_ctx, "R1", key=TRUTH.wholesale_key)
    assert h.observations == 0 and h.decisions == [] and h.events == [] and h.parallel_moves == []
    assert h.limitations[0] == EMPTY_HISTORY_UZ and h.as_of is None and not h.stale
    assert h.up_frequency is None and h.typical_step_pct is None


@pytest.mark.parametrize(
    ("entity", "key", "price_type", "code"),
    [
        (TRUTH.district_aggregate, TRUTH.retail_key, None, "aggregate_not_a_store"),
        ("R1", TRUTH.retail_key, "district_average", "aggregate_not_a_store"),
        ("R404", TRUTH.retail_key, None, "unknown_entity"),
        ("R1", "oil~nope", None, "unknown_product_key"),
        ("R1", TRUTH.retail_key, "executed", "unknown_price_type"),
    ],
)
def test_refusals(
    world_ctx: AnalyticsContextImpl, entity: str, key: str, price_type: str | None, code: str
) -> None:
    with pytest.raises(UnprocessableData) as err:
        _world(world_ctx, entity, key, price_type)
    assert err.value.code == code


def test_several_price_types_need_a_choice(history_ctx: AnalyticsContextImpl) -> None:
    with pytest.raises(UnprocessableData) as err:
        _daily(history_ctx, "E1", None)
    assert err.value.code == "price_type_required"
    with pytest.raises(UnprocessableData) as unknown:
        decision_history(
            history_ctx, DecisionHistoryQuery(dataset_id="nope", entity_id="E1", product_key=SUGAR)
        )
    assert unknown.value.code == "unknown_dataset"


@pytest.mark.parametrize(
    ("source_id", "provenance", "origin"),
    [
        ("price_observation_csv", "observed_public", "uploaded"),
        ("uzex_monitoring", "observed_public", "public_source"),
        ("partner_feed", "observed_authorized", "authorized_source"),
        ("fixture", "synthetic_evaluation", "synthetic_test"),
        ("simulation", "simulation_output", "computed_scenario"),
    ],
)
def test_origin_labels(tmp_path: Path, source_id: str, provenance: str, origin: str) -> None:
    con = duckdb.connect(str(tmp_path / "origin.duckdb"))
    create_contract_tables(con)
    con.execute(
        "INSERT INTO meta.datasets VALUES ('ds', ?, 'Sinov to‘plami', ?, 'store_prices', NULL, NULL, 0, '[]', NULL)",
        [source_id, provenance],
    )
    info = dataset_info(con, "ds")
    assert info is not None
    found, label = history._origin(con, info)
    assert found == origin and "Sinov to‘plami" in label


def test_a_store_without_rows_gets_the_empty_history_whatever_the_types(
    history_ctx: AnalyticsContextImpl,
) -> None:
    """E5 has no rows; the product has three price types: no choice is forced, the history is empty."""
    h = _daily(history_ctx, "E5", None)
    assert h.observations == 0 and h.series_kind is None and h.price_type is None
    assert h.limitations == [EMPTY_HISTORY_UZ] and h.freq == "day" and h.origin == "synthetic_test"
    named = _daily(history_ctx, "E5", "range_min")  # a named type gives that type's empty history
    assert named.series_kind == "published_bound" and named.observations == 0
    assert named.limitations[0] == EMPTY_HISTORY_UZ


def _listed(result: object) -> list[dict[str, object]]:
    table = result.tables[0]  # type: ignore[attr-defined]
    return [dict(zip([c.name for c in table.columns], r, strict=True)) for r in table.rows]


def test_units_list_stores_and_leaves_averages_out(
    world_ctx: AnalyticsContextImpl, history_ctx: AnalyticsContextImpl
) -> None:
    from xray.modules.market_dna.units import units

    result = units(world_ctx, TRUTH.dataset_id, TRUTH.retail_key)
    listed = _listed(result)
    assert [u["entity_id"] for u in listed] == ["R1", "R2", "R3", "R4", "R5"]
    assert all(u["owner_id"] is None for u in listed)  # a synthetic sample: sellers appear as codes alone
    assert all(
        u["posted"] and u["price_types"] == "retail_shelf" and u["observations"] == 120 for u in listed
    )
    facts = {f.name: f.value for f in result.facts}
    assert facts["aggregates_left_out"] == 1 and facts["last_date"] == "2026-04-13"  # DIST-MIROBOD
    assert result.context.provenance.value == "synthetic_evaluation"
    assert all(
        u["freq"] == "week" and u["stale"] for u in listed
    )  # weekly, last 13.04.2026, built 21 days later
    assert facts["stale"] is True
    stale_note = next(f.note for f in result.facts if f.name == "stale")
    assert stale_note is not None and "21 kun" in stale_note
    everything = units(world_ctx, TRUTH.dataset_id, None)
    assert len(everything.tables[0].rows) == 8  # W1-W3 and R1-R5; CITY and DIST-MIROBOD left out
    daily = {u["entity_id"]: u for u in _listed(units(history_ctx, DAILY, SUGAR))}
    assert daily["E1"]["freq"] == "day" and daily["E1"]["stale"] is False  # last 23.06.2025, built 25.06.2025
    with pytest.raises(UnprocessableData) as err:
        units(world_ctx, TRUTH.dataset_id, "oil~nope")
    assert err.value.code == "unknown_product_key"


def test_owners_are_named_for_observed_sources_only(
    world_ctx: AnalyticsContextImpl, history_ctx: AnalyticsContextImpl, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A verified owner is named for observed sources; sample and simulated sellers appear as codes alone."""
    from xray.modules.market_dna import units as units_mod

    def with_owner(con: duckdb.DuckDBPyConnection, dataset_id: str) -> dict:  # type: ignore[type-arg]
        known = entities(con, dataset_id)
        known["E2"] = dataclasses.replace(known["E2"], owner_id="OWN-E", owner_verified=True)
        return known

    monkeypatch.setattr(history, "entities", with_owner)
    assert _daily(history_ctx, "E2").owner_id is None  # the synthetic test set: a code alone

    def observed(module: object):  # type: ignore[no-untyped-def]
        real = module.require_dataset  # type: ignore[attr-defined]
        return lambda con, dataset_id: dataclasses.replace(
            real(con, dataset_id), provenance="observed_public"
        )

    monkeypatch.setattr(units_mod, "require_dataset", observed(units_mod))
    monkeypatch.setattr(history, "require_dataset", observed(history))
    listed = _listed(units_mod.units(world_ctx, TRUTH.dataset_id, TRUTH.retail_key))
    owners = {u["entity_id"]: u["owner_id"] for u in listed}
    assert owners["R1"] == "OWN-A" and owners["R4"] is None  # verified owner named; unverified never shown
    h = _daily(history_ctx, "E2")
    assert h.context.provenance.value == "observed_public" and h.owner_id == "OWN-E"
