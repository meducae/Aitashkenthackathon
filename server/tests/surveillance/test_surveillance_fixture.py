"""Exact behaviour on the fixture's daily dataset (ground truth in xray.warehouse.testing.FixtureTruth):
E1 +1 % on trading days 30-34 (strict 5-day episode), E2 +8 % on day 60, E3 flat with no observations on days 40-44,
E4 -3 % on day 80, and a holiday after trading day 49. Two price types per entity: range_min and range_max."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from surveillance_helpers import DAYS, NO_RATES, rates

from xray.contracts.surveillance import MatrixRequest
from xray.core.errors import UnprocessableData
from xray.modules.surveillance import data, service
from xray.modules.surveillance.data import SeriesFilter
from xray.modules.surveillance.rules import LEGAL_BASIS_716
from xray.warehouse.testing import TRUTH

HOLIDAY = DAYS[49] + timedelta(days=3)  # DAYS[49] is a Friday; the following Monday is the holiday
assert HOLIDAY.weekday() == 0 and HOLIDAY not in DAYS
E1_R = 100 * (1.01**5 - 1)


def compute(con, meta, rules, rate_table):  # type: ignore[no-untyped-def]
    return service.compute_dataset(con, meta, rules, rate_table)


def by_series(comp, entity: str, price_type: str = "range_min"):  # type: ignore[no-untyped-def]
    return next(
        r for r in comp.results if r.series.key.entity_id == entity and r.series.key.price_type == price_type
    )


def signals(comp, kind: str, entity: str | None = None, price_type: str | None = "range_min"):  # type: ignore[no-untyped-def]
    return [
        s
        for s in comp.signals
        if s.kind == kind
        and (entity is None or s.entity_id == entity)
        and (price_type is None or s.price_type == price_type)
    ]


# ---------------------------------------------------------------------------------------------- series, calendar


def test_series_never_mix_price_types(con, daily_meta) -> None:  # type: ignore[no-untyped-def]
    series = data.load_series(con, daily_meta, SeriesFilter())
    keys = {(s.key.entity_id, s.key.price_type) for s in series}
    assert keys == {(e, p) for e in ("E1", "E2", "E3", "E4") for p in ("range_min", "range_max")}
    e1_min = next(s for s in series if s.key.entity_id == "E1" and s.key.price_type == "range_min")
    e1_max = next(s for s in series if s.key.entity_id == "E1" and s.key.price_type == "range_max")
    assert e1_min.points[0].price == Decimal("12000000") and e1_max.points[0].price == Decimal("12048000")
    assert e1_min.points[0].observation_ids == (f"E1:{DAYS[0].isoformat()}:range_min",)
    assert (
        e1_min.key.key == "fixture_uzex_daily|E1|sugar~fx000003|range_min|t|exchange|spot|toshkent_viloyati|-"
    )
    e3 = next(s for s in series if s.key.entity_id == "E3" and s.key.price_type == "range_min")
    assert len(e3.points) == 115 and not {DAYS[i] for i in TRUTH.gap_days} & {p.obs_date for p in e3.points}


def test_dataset_calendar_is_the_official_schedule(con, daily_meta) -> None:  # type: ignore[no-untyped-def]
    cal = data.load_calendar(con, daily_meta)
    assert (cal.calendar_id, cal.basis) == ("fixture_exchange", "official_schedule")
    assert cal.is_trading(HOLIDAY) is False and cal.is_trading(DAYS[0]) is True
    assert cal.is_trading(DAYS[0] + timedelta(days=5)) is False  # Saturday
    assert len(cal.trading) == 120


def test_calendar_falls_back_to_weekdays(con) -> None:  # type: ignore[no-untyped-def]
    meta = data.require_dataset(con, TRUTH.dataset_id)  # the registry has no calendar_id
    cal = data.load_calendar(con, meta)
    assert cal.basis == "weekday_rule" and cal.calendar_id is None
    assert all(cal.is_trading(d) for d in cal.days if d.weekday() < 5)  # no weekday is ever non-trading
    assert "weekday_rule" in service.calendar_limitation(cal)


# ----------------------------------------------------------------------------------------------------- episodes


def test_e1_strict_episode_exact(con, daily_meta, rules) -> None:  # type: ignore[no-untyped-def]
    r = by_series(compute(con, daily_meta, rules, NO_RATES), "E1")
    assert len(r.episodes) == 1
    e = r.episodes[0]
    assert (e.before_date, e.start_date, e.end_date) == (DAYS[29], DAYS[30], DAYS[34])
    assert e.before_price == Decimal("12000000") and e.end_price == Decimal("12612120.60")
    assert e.cumulative_pct == pytest.approx(E1_R, abs=1e-5)
    assert e.cumulative_pct != pytest.approx(sum(c.pct for c in r.changes[29:34]), abs=1e-3)  # never a sum
    assert (e.increases, e.observed_days, e.calendar_days, e.missing_trading_days) == (5, 5, 5, 0)
    assert e.status == "closed"
    assert e.observation_ids == tuple(f"E1:{DAYS[i].isoformat()}:range_min" for i in range(29, 35))


def test_episode_modes_on_e1(con, daily_meta, rules) -> None:  # type: ignore[no-untyped-def]
    cal = data.load_calendar(con, daily_meta)
    series = next(
        s
        for s in data.load_series(
            con, daily_meta, SeriesFilter(entity_ids=("E1",), price_types=("range_min",))
        )
    )
    out = {}
    for mode in ("strict", "non_decreasing", "flat_interrupted"):
        params = service.episode_params(rules, mode)  # type: ignore[arg-type]
        out[mode] = service.analyse(series, cal, params, rules, NO_RATES, DAYS[-1]).episodes
    assert [(e.start_date, e.end_date, e.increases) for e in out["strict"]] == [(DAYS[30], DAYS[34], 5)]
    # non_decreasing: flat days never end it and E1 never decreases, so it is still open at the end
    assert [(e.start_date, e.end_date, e.status) for e in out["non_decreasing"]] == [
        (DAYS[30], DAYS[34], "ongoing")
    ]
    # flat_interrupted: the third flat day in a row closes it at the last increase
    assert [(e.start_date, e.end_date, e.status) for e in out["flat_interrupted"]] == [
        (DAYS[30], DAYS[34], "closed")
    ]
    assert all(e.cumulative_pct == pytest.approx(E1_R, abs=1e-5) for m in out.values() for e in m)


def test_min_move_threshold_drops_the_one_percent_steps(con, daily_meta, rules) -> None:  # type: ignore[no-untyped-def]
    cal = data.load_calendar(con, daily_meta)
    series = data.load_series(con, daily_meta, SeriesFilter(entity_ids=("E1",), price_types=("range_min",)))[
        0
    ]
    r = service.analyse(series, cal, service.episode_params(rules, "strict", 1.5), rules, NO_RATES, DAYS[-1])
    assert r.episodes == []
    assert [c.kind for c in r.changes[29:34]] == ["below_min"] * 5


def test_gap_is_missing_not_unchanged_and_stable_prices_make_no_episode(con, daily_meta, rules) -> None:  # type: ignore[no-untyped-def]
    comp = compute(con, daily_meta, rules, NO_RATES)
    r = by_series(comp, "E3")
    across = next(c for c in r.changes if c.obs_date == DAYS[45])
    assert (across.prev_date, across.missing_between, across.kind) == (DAYS[39], 5, "unchanged")
    assert r.episodes == []
    assert [s for s in comp.signals if s.entity_id == "E3"] == []


def test_holiday_is_neither_missing_nor_stable(con, daily_meta, rules) -> None:  # type: ignore[no-untyped-def]
    r = by_series(compute(con, daily_meta, rules, NO_RATES), "E2")
    after = next(c for c in r.changes if c.obs_date == DAYS[50])
    assert after.prev_date == DAYS[49] and after.missing_between == 0
    assert HOLIDAY not in [p.obs_date for p in r.series.points]


def test_reduction_makes_no_episode(con, daily_meta, rules) -> None:  # type: ignore[no-untyped-def]
    comp = compute(con, daily_meta, rules, NO_RATES)
    r = by_series(comp, "E4")
    drop = next(c for c in r.changes if c.obs_date == DAYS[80])
    assert drop.kind == "down" and drop.pct == pytest.approx(-3.0)
    assert r.episodes == []
    assert {s.kind for s in comp.signals if s.entity_id == "E4"} == {"structural_price_change"}


# ------------------------------------------------------------------------------------------------------ signals


def test_sudden_increase_only_for_e2(con, daily_meta, rules) -> None:  # type: ignore[no-untyped-def]
    comp = compute(con, daily_meta, rules, NO_RATES)
    found = signals(comp, "sudden_price_increase", price_type=None)
    assert sorted((s.entity_id, s.price_type) for s in found) == [("E2", "range_max"), ("E2", "range_min")]
    s = signals(comp, "sudden_price_increase", "E2")[0]
    assert s.start_date == s.end_date == DAYS[60]
    assert s.observed["change_pct"] == pytest.approx(8.0)
    assert s.observed["previous_date"] == DAYS[59].isoformat()
    assert s.threshold["min_change_pct"] == 5.0 and s.threshold["rule"] == "sudden_price_increase v1"
    assert s.evidence_ids == [f"E2:{DAYS[59].isoformat()}:range_min", f"E2:{DAYS[60].isoformat()}:range_min"]
    assert s.priority_tier == "medium"


def test_persistent_increase_one_signal_per_episode(con, daily_meta, rules) -> None:  # type: ignore[no-untyped-def]
    comp = compute(con, daily_meta, rules, NO_RATES)
    found = signals(comp, "persistent_price_increase", price_type=None)
    assert sorted((s.entity_id, s.price_type) for s in found) == [("E1", "range_max"), ("E1", "range_min")]
    s = signals(comp, "persistent_price_increase", "E1")[0]
    assert (s.start_date, s.end_date) == (DAYS[30], DAYS[34])
    assert s.observed["cumulative_pct"] == pytest.approx(E1_R, abs=1e-4)
    assert s.observed["increases"] == 5 and s.observed["repeated_episodes_in_series"] == 1
    assert s.baseline["before_price"] == "12000000.0000" and s.baseline["benchmark_series"] == 3
    assert len(s.evidence_ids) == 6
    common = s.alternatives[0]
    assert common["status"] == "tested" and "3 ta" in common["detail"]
    assert {a["status"] for a in s.alternatives} <= {"tested", "supported", "unavailable", "unresolved"}
    assert any(a["status"] == "unresolved" for a in s.alternatives)  # range bound semantics are not published
    assert "qoidabuzarlik isboti emas" in s.recommendation_uz


def test_abnormal_market_deviation_against_peers(con, daily_meta, rules) -> None:  # type: ignore[no-untyped-def]
    comp = compute(con, daily_meta, rules, NO_RATES)
    found = signals(comp, "abnormal_market_deviation")
    assert sorted(s.entity_id for s in found) == ["E1", "E2"]
    e1 = next(s for s in found if s.entity_id == "E1")
    assert e1.baseline["benchmark_median_pct"] == 0.0 and e1.baseline["benchmark_series"] == 3
    assert "|E1|" not in str(e1.baseline["benchmark_series_keys"])  # the entity itself is excluded
    assert e1.observed["deviation_pp"] == pytest.approx(E1_R, abs=1e-4)
    e2 = next(s for s in found if s.entity_id == "E2")
    assert e2.observed["deviation_pp"] == pytest.approx(8.0)


def test_structural_breaks_use_the_shared_method(con, daily_meta, rules) -> None:  # type: ignore[no-untyped-def]
    comp = compute(con, daily_meta, rules, NO_RATES)
    found = {s.entity_id: s for s in signals(comp, "structural_price_change")}
    assert set(found) == {"E2", "E4"}
    assert found["E2"].start_date == DAYS[60] and found["E2"].observed["shift_pct"] == pytest.approx(
        8.0, abs=0.05
    )
    assert found["E2"].priority_tier == "low" and found["E2"].direction == "up"
    assert found["E4"].start_date == DAYS[80] and found["E4"].observed["shift_pct"] == pytest.approx(
        -3.0, abs=0.05
    )
    assert found["E4"].priority_tier == "info"
    assert "pelt_piecewise_linear" in found["E2"].method


def test_sharp_swing_against_the_base_rate_in_force(observed_con, observed_meta, rules) -> None:  # type: ignore[no-untyped-def]
    comp = compute(observed_con, observed_meta, rules, rates(5.0))
    found = {s.entity_id: s for s in signals(comp, "sharp_price_swing")}
    assert set(found) == {"E1", "E2"}
    e1 = found["E1"]
    flagged = [d for d in DAYS if date(2025, 2, 21) <= d <= date(2025, 3, 18)]
    assert e1.observed["flagged_days"] == len(flagged) == 17
    assert e1.observed["first_flagged_date"] == "2025-02-21" and e1.end_date == date(2025, 3, 18)
    assert e1.start_date == date(
        2025, 1, 22
    )  # the reference observation 30 days before the first flagged day
    assert e1.observed["max_rise_pct"] == pytest.approx(E1_R, abs=1e-4)
    assert e1.threshold["base_rate_pct"] == 5.0 and e1.threshold["legal_basis"] == LEGAL_BASIS_716
    assert e1.priority_tier == "high"
    assert (
        "jamoaning tahliliy qo‘llanmasi" in e1.method
    )  # the per-series application is the team's, not the law's
    assert not [s for s in comp.signals if s.kind == "insufficient_data"]


def test_swing_evidence_cites_every_row_the_decision_used(observed_con, observed_meta, rules) -> None:  # type: ignore[no-untyped-def]
    """Review L11: each flagged day and its own reference observation are cited, so every flagged day recomputes from
    the evidence alone."""
    comp = compute(observed_con, observed_meta, rules, rates(5.0))
    e1 = signals(comp, "sharp_price_swing", "E1")[0]
    points = by_series(comp, "E1").series.points
    flagged = [s for s in by_series(comp, "E1").swings if s.flagged]
    assert len(flagged) == 17
    cited = set(e1.evidence_ids)
    for s in flagged:
        assert (
            set(points[s.index].observation_ids) <= cited
            and set(points[s.ref_index].observation_ids) <= cited
        )
    used = {i for s in flagged for i in (s.index, s.ref_index)}
    assert len(e1.evidence_ids) == len({oid for i in used for oid in points[i].observation_ids})
    data_error = next(a for a in e1.alternatives if a["explanation"] == "Ma’lumot xatosi")
    assert data_error["status"] == "unresolved"  # review L5: eligible rows do not rule out an error


def test_sharp_swing_below_the_rate_is_not_flagged(observed_con, observed_meta, rules) -> None:  # type: ignore[no-untyped-def]
    comp = compute(observed_con, observed_meta, rules, rates(13.5))
    assert signals(comp, "sharp_price_swing", price_type=None) == []


def test_sharp_swing_is_not_evaluated_on_synthetic_data(con, daily_meta, rules) -> None:  # type: ignore[no-untyped-def]
    """Review H1: the real CBU base rate is never applied to synthetic prices, and the Nizom is never cited for them."""
    for rate_table in (rates(5.0), NO_RATES):
        comp = compute(con, daily_meta, rules, rate_table)
        assert not [s for s in comp.signals if s.kind in ("sharp_price_swing", "insufficient_data")]
        assert all(not r.swings for r in comp.results)
        note = next(x for x in comp.limitations if "716" in x)
        assert "8 ta qatorda baholanmadi" in note and "kuzatilgan emas" in note
        assert service.LIMIT_NO_RATE not in comp.limitations


def test_sharp_swing_only_for_verified_registry_b_entries_in_force(
    observed_snapshot, rules, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    """Review H1: observed data of a product outside Registry B (here: sugar's entry unverified, then expired before
    E1's swing) is not evaluated; only dates on which a verified entry is in force can be flagged."""
    import shutil

    import duckdb

    path = tmp_path / "scoped.duckdb"
    shutil.copyfile(observed_snapshot, path)
    c = duckdb.connect(str(path))
    try:
        meta = data.require_dataset(c, TRUTH.daily_dataset)
        c.execute(
            "UPDATE obs.monitored_products SET entry_status = 'team_list_unverified' WHERE registry_id = 'essential_goods'"
        )
        comp = compute(c, meta, rules, rates(5.0))
        assert signals(comp, "sharp_price_swing", price_type=None) == []
        assert any("B reyestrida" in x for x in comp.limitations)
        c.execute(
            "UPDATE obs.monitored_products SET entry_status = 'verified_from_source', effective_to = DATE '2025-03-01'"
            " WHERE registry_id = 'essential_goods'"
        )
        comp = compute(c, meta, rules, rates(5.0))
        e1 = next(s for s in signals(comp, "sharp_price_swing") if s.entity_id == "E1")
        assert e1.observed["flagged_days"] == 6 and e1.end_date == date(2025, 2, 28)  # 02-21 .. 02-28 only
        assert not [
            s for s in signals(comp, "sharp_price_swing") if s.entity_id == "E2"
        ]  # E2's +8 % is 2025-04-01
    finally:
        c.close()


def test_without_a_stored_rate_the_rule_reports_insufficient_data(observed_con, observed_meta, rules) -> None:  # type: ignore[no-untyped-def]
    comp = compute(observed_con, observed_meta, rules, NO_RATES)
    assert signals(comp, "sharp_price_swing", price_type=None) == []
    missing = [s for s in comp.signals if s.kind == "insufficient_data"]
    assert len(missing) == 1
    s = missing[0]
    assert s.rule_id == "sharp_price_swing" and s.threshold["required"] == "cbu_base_rate"
    assert s.observed["series_affected"] == 8 and s.priority_tier == "info"
    assert service.LIMIT_NO_RATE in comp.limitations


def test_no_double_counting_across_episodes_and_signals(observed_con, observed_meta, rules) -> None:  # type: ignore[no-untyped-def]
    comp = compute(observed_con, observed_meta, rules, rates(5.0))
    keys = [s.signal_key for s in comp.signals]
    assert len(keys) == len(set(keys))
    for r in comp.results:
        covered = [i for e in r.episodes for i in range(e.start_index, e.end_index + 1)]
        assert len(covered) == len(set(covered))
        assert sum(e.increases for e in r.episodes) == sum(1 for c in r.changes if c.kind == "up")
    # one persistent signal per qualifying episode, per series
    assert len(signals(comp, "persistent_price_increase", price_type=None)) == 2


def test_signals_are_ranked_by_tier(observed_con, observed_meta, rules) -> None:  # type: ignore[no-untyped-def]
    comp = compute(observed_con, observed_meta, rules, rates(5.0))
    order = {"high": 0, "medium": 1, "low": 2, "info": 3}
    tiers = [order[s.priority_tier] for s in comp.signals]
    assert tiers == sorted(tiers) and comp.signals[0].kind == "sharp_price_swing"


def test_region_is_in_the_key_with_its_reference_name(con) -> None:  # type: ignore[no-untyped-def]
    """Review M3: the series key carries the region, and the label is the norm.regions name."""
    meta = data.require_dataset(con, TRUTH.dataset_id)
    series = data.load_series(con, meta, SeriesFilter())
    names = {s.key.region_id: s.region_label for s in series}
    assert names == {
        "toshkent_shahri": "Toshkent shahri",
        "samarqand": "Samarqand viloyati",
        "fargona": "Farg‘ona viloyati",
    }
    assert all(s.key.key.endswith(f"|{s.key.region_id}|-") for s in series)


def test_registry_dataset_runs_supply_and_auction_rules(con, rules) -> None:  # type: ignore[no-untyped-def]
    meta = data.require_dataset(con, TRUTH.dataset_id)
    comp = service.compute_dataset(con, meta, rules, NO_RATES)
    assert {r.series.key.price_type for r in comp.results} == {"executed", "initial_offered"}
    assert len({s.signal_key for s in comp.signals}) == len(comp.signals)  # review M4: keys never collide
    supply = [s for s in comp.signals if s.kind == "offered_supply_reduction"]
    assert supply and all(s.data_class == "synthetic_evaluation" for s in comp.signals)
    assert all(s.evidence_ids and s.evidence_ids[0].startswith("supply:") for s in supply)


# ------------------------------------------------------------------------------------------------------- matrix

FULL = {"dataset_id": TRUTH.daily_dataset, "date_from": DAYS[0], "date_to": DAYS[-1]}


def test_matrix_rows_cells_and_flags(con, rules) -> None:  # type: ignore[no-untyped-def]
    service.clear_cache()
    resp = service.matrix(con, "snp_fixture", MatrixRequest(**FULL), rules, rates(5.0))
    assert resp.total_rows == 4 and {r.price_type for r in resp.rows} == {"range_min"}  # primary price type
    assert (
        resp.context.dataset_label == "Sun’iy sinov ma’lumoti"
        and resp.context.provenance == "synthetic_evaluation"
    )
    assert HOLIDAY in resp.dates and resp.calendar[HOLIDAY.isoformat()] is False
    assert DAYS[0] + timedelta(days=5) not in resp.dates  # weekends are not columns
    rows = {r.entity_id: r for r in resp.rows}
    col = {d: i for i, d in enumerate(resp.dates)}
    e1 = rows["E1"].cells
    assert e1[col[DAYS[30]]].flags[:3] == ["increase", "episode_start", "episode"]
    assert "consecutive_increase" in e1[col[DAYS[34]]].flags
    assert e1[col[DAYS[34]]].change_pct == pytest.approx(1.0, abs=1e-6)
    assert e1[col[DAYS[34]]].observation_ids == [f"E1:{DAYS[34].isoformat()}:range_min"]
    assert not [
        c for r in resp.rows for c in r.cells if "sharp_price_swing" in c.flags
    ]  # synthetic: not evaluated
    assert e1[col[DAYS[35]]].flags == ["unchanged"]
    e2 = rows["E2"].cells[col[DAYS[60]]]
    assert {"increase", "sudden_increase", "episode_start"} <= set(e2.flags)
    assert "consecutive_increase" not in e2.flags  # one increase is not a consecutive run
    e3 = rows["E3"].cells
    assert [e3[col[DAYS[i]]].status for i in TRUTH.gap_days] == ["missing"] * 5
    assert e3[col[DAYS[45]]].flags == ["unchanged"]
    assert all(r.cells[col[HOLIDAY]].status == "non_trading" for r in resp.rows)
    e4 = rows["E4"].cells[col[DAYS[80]]]
    assert e4.flags == ["decrease"] and e4.change_abs == Decimal("-378000.0000")
    assert rows["E2"].period_change_pct == pytest.approx(8.0)
    assert rows["E1"].episodes_in_window == 1 and rows["E1"].current_episode is None


def test_matrix_swing_cells_on_observed_data(observed_con, rules) -> None:  # type: ignore[no-untyped-def]
    service.clear_cache()
    resp = service.matrix(observed_con, "snp_fixture_observed", MatrixRequest(**FULL), rules, rates(5.0))
    service.clear_cache()
    col = {d: i for i, d in enumerate(resp.dates)}
    e1 = next(r for r in resp.rows if r.entity_id == "E1").cells
    assert (
        "sharp_price_swing" in e1[col[DAYS[34]]].flags and "sharp_price_swing" not in e1[col[DAYS[33]]].flags
    )
    assert e1[col[DAYS[35]]].flags == ["unchanged", "sharp_price_swing"]  # still inside the 30-day window
    assert not [x for x in resp.limitations if "716" in x]  # every series is in scope


def test_matrix_legend_red_only_for_documented_conditions(con, rules) -> None:  # type: ignore[no-untyped-def]
    resp = service.matrix(con, "snp_fixture", MatrixRequest(**FULL), rules, NO_RATES)
    tones = {item.flag: item.tone for item in resp.legend}
    assert {f for f, t in tones.items() if t == "flag"} == {
        "consecutive_increase",
        "sudden_increase",
        "sharp_price_swing",
    }
    assert all(item.meaning_uz and item.condition for item in resp.legend)
    swing = next(i for i in resp.legend if i.flag == "sharp_price_swing")
    assert swing.legal_basis == LEGAL_BASIS_716 and "hisoblanmadi" in swing.condition  # no stored base rate
    sudden = next(i for i in resp.legend if i.flag == "sudden_increase")
    assert "5 %" in sudden.condition and "sudden_price_increase v1" in sudden.condition
    assert {r.rule_id for r in resp.rules} >= {"sharp_price_swing", "price_episode"}


def test_matrix_sorting_paging_and_modes(con, rules) -> None:  # type: ignore[no-untyped-def]
    order = lambda resp: [r.entity_id for r in resp.rows]  # noqa: E731
    strict = service.matrix(
        con, "snp_fixture", MatrixRequest(**FULL, sort="cumulative_desc"), rules, NO_RATES
    )
    assert order(strict) == ["E2", "E1", "E3", "E4"]  # no ongoing episode: period change decides
    page = service.matrix(
        con, "snp_fixture", MatrixRequest(**FULL, sort="cumulative_desc", limit=2, offset=2), rules, NO_RATES
    )
    assert order(page) == ["E3", "E4"] and page.total_rows == 4 and (page.limit, page.offset) == (2, 2)
    nd = MatrixRequest(**FULL, mode="non_decreasing", sort="consecutive_desc")
    resp = service.matrix(con, "snp_fixture", nd, rules, NO_RATES)
    assert order(resp) == ["E1", "E2", "E3", "E4"]
    e1 = resp.rows[0]
    assert e1.consecutive_increases == 5 and e1.current_episode is not None
    assert e1.current_episode.status == "ongoing" and e1.current_episode.cumulative_pct == pytest.approx(
        E1_R, abs=1e-5
    )
    by_cum = service.matrix(
        con, "snp_fixture", nd.model_copy(update={"sort": "cumulative_desc"}), rules, NO_RATES
    )
    assert order(by_cum)[:2] == ["E2", "E1"]
    by_entity = service.matrix(con, "snp_fixture", MatrixRequest(**FULL, sort="entity"), rules, NO_RATES)
    assert order(by_entity) == ["E1", "E2", "E3", "E4"]


def test_matrix_filters_and_default_window(con, rules) -> None:  # type: ignore[no-untyped-def]
    one = service.matrix(
        con, "snp_fixture", MatrixRequest(**FULL, entity_id=["E2"], price_type="range_max"), rules, NO_RATES
    )
    assert [(r.entity_id, r.price_type) for r in one.rows] == [("E2", "range_max")]
    reg = service.matrix(
        con, "snp_fixture", MatrixRequest(**FULL, registry_id="essential_goods"), rules, NO_RATES
    )
    assert reg.total_rows == 4  # sugar is in Registry B
    default = service.matrix(
        con, "snp_fixture", MatrixRequest(dataset_id=TRUTH.daily_dataset), rules, NO_RATES
    )
    assert default.dates[-1] == DAYS[-1] and default.dates[0] >= DAYS[-1] - timedelta(days=91)
    assert any("Sana oralig‘i berilmagan" in x for x in default.limitations)
    with pytest.raises(UnprocessableData) as err:
        service.matrix(con, "snp_fixture", MatrixRequest(**FULL, price_type="executed"), rules, NO_RATES)
    assert err.value.code == "unknown_price_type"
    with pytest.raises(UnprocessableData) as err:
        service.matrix(con, "snp_fixture", MatrixRequest(dataset_id="nope"), rules, NO_RATES)
    assert err.value.code == "unknown_dataset"


def test_datasets_list_filters(con) -> None:  # type: ignore[no-untyped-def]
    out = {d.dataset_id: d for d in service.datasets(con)}
    daily = out[TRUTH.daily_dataset]
    assert [(p.price_type, p.primary) for p in daily.price_types] == [
        ("range_min", True),
        ("range_max", False),
    ]
    assert [(p.product_key, p.registry_ids) for p in daily.products] == [
        (TRUTH.sugar, ["essential_goods", "exchange_listed"])
    ]
    assert [e.entity_id for e in daily.entities] == ["E1", "E2", "E3", "E4"]
    assert daily.series_count == 8 and daily.source_url is None and daily.data_class == "synthetic_evaluation"
    assert out[TRUTH.dataset_id].label == "Sun’iy sinov ma’lumoti"


def test_enterprise_series(con, rules) -> None:  # type: ignore[no-untyped-def]
    es = service.enterprise_series(
        con, "snp_fixture", TRUTH.daily_dataset, "E1", None, None, rules, rates(5.0)
    )
    assert (es.series_key, es.price_type, es.price_unit_label, es.owner_verified) == (
        "fixture_uzex_daily|E1|sugar~fx000003|range_min|t|exchange|spot|toshkent_viloyati|-",
        "range_min",
        "so‘m/t",
        False,
    )
    assert es.spec_label == "Shakar TS-2, 50 kg (sinov)"
    assert len([p for p in es.points if p.status == "observed"]) == 120
    assert [p.status for p in es.points if p.date == HOLIDAY] == ["non_trading"]
    assert [(e.start_date, e.increases) for e in es.episodes] == [(DAYS[30], 5)]
    assert {s.kind for s in es.signals} == {"persistent_price_increase", "abnormal_market_deviation"}
    assert all(s.id == s.signal_key for s in es.signals)  # no stored run: live ids
    with pytest.raises(UnprocessableData):
        service.enterprise_series(con, "snp_fixture", TRUTH.daily_dataset, "E9", None, None, rules, NO_RATES)


def test_enterprise_series_swing_on_observed_data(observed_con, rules) -> None:  # type: ignore[no-untyped-def]
    es = service.enterprise_series(
        observed_con, "snp_fixture_observed", TRUTH.daily_dataset, "E1", None, None, rules, rates(5.0)
    )
    assert "sharp_price_swing" in {s.kind for s in es.signals}


def test_unpublished_supply_quantity_is_a_stated_limitation(surveillance_snapshot, rules, tmp_path) -> None:  # type: ignore[no-untyped-def]
    """The rebuilt registry publishes no offered_qty: the supply rule yields nothing and says why."""
    import shutil

    import duckdb

    path = tmp_path / "no_qty.duckdb"
    shutil.copyfile(surveillance_snapshot, path)
    with duckdb.connect(str(path)) as c:
        c.execute(
            "UPDATE obs.supply_observations SET offered_qty = NULL WHERE dataset_id = ?", [TRUTH.dataset_id]
        )
    with duckdb.connect(str(path), read_only=True) as c:
        comp = service.compute_dataset(c, data.require_dataset(c, TRUTH.dataset_id), rules, NO_RATES)
    assert not [s for s in comp.signals if s.kind == "offered_supply_reduction"]
    assert service.LIMIT_SUPPLY_NO_QTY in comp.limitations


def test_published_supply_quantity_has_no_supply_limitation(con, rules) -> None:  # type: ignore[no-untyped-def]
    comp = service.compute_dataset(con, data.require_dataset(con, TRUTH.dataset_id), rules, NO_RATES)
    assert service.LIMIT_SUPPLY_NO_QTY not in comp.limitations
