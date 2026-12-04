"""Directive 07 validation scenarios on the engine (pure: as-of view in, evaluations out). Scenarios 12 (simulation
comparison) and 15 (evidence update with a preserved run) need persistence and live in the service tests."""

from __future__ import annotations

import dataclasses
import json
import re
import shutil
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import duckdb
import pytest
from hypothesis_world import EVENTS, EventSpec, location_rows, weekday

from xray.contracts.hypotheses import LocationRecord
from xray.core.errors import ApiError
from xray.core.schemas import Provenance
from xray.modules.explanation import engine as explanation_engine
from xray.modules.hypotheses import canonical
from xray.modules.hypotheses.evaluators.base import RecordIn

Evaluate = Callable[..., Any]
ECONOMIC = ("H01", "H02", "H05", "H10", "H11")


def _links(evaluation: Any) -> list[Any]:
    return [
        *evaluation.supporting_evidence,
        *evaluation.contradicting_evidence,
        *evaluation.consistent_evidence,
        *evaluation.unresolved_evidence,
    ]


def test_scenario_01_common_wholesale_shock(world: Path, evaluate: Evaluate) -> None:
    run = evaluate(world, EVENTS["common_shock"])
    assert (
        run.get("H14").evidence_assessment == "CONTRADICTING_EVIDENCE"
    )  # lineage is complete: nothing gated
    assert run.get("H01").evidence_assessment == "SUPPORTING_EVIDENCE"
    h11 = run.get("H11")
    assert h11.evaluation_status == "EVALUATED"
    assert h11.evidence_assessment != "SUPPORTING_EVIDENCE"  # parallel movement alone is not synchronization


def test_scenario_02_exchange_rate_with_a_lag(lagged_world: Path, evaluate: Evaluate) -> None:
    h02 = evaluate(lagged_world, EVENTS["fx_move"]).get("H02")
    assert h02.evidence_assessment == "SUPPORTING_EVIDENCE"
    assert h02.model_reference is not None and h02.model_reference.kind == "price_explanation"
    assert any(u.kind == "parameter_interval" for u in h02.uncertainty)
    assert any("asimmetriya" in note for note in h02.limitations_uz)  # not tested in this version: said so


def test_scenario_03_group_specific_synchronization(world: Path, evaluate: Evaluate) -> None:
    h11 = evaluate(world, EVENTS["group_sync"]).get("H11")
    assert h11.evidence_assessment == "SUPPORTING_EVIDENCE"
    assert "isboti emas" in h11.status_reason_uz  # a lead for review, never a finding
    assert h11.benchmark_reference is not None and len(h11.benchmark_reference.members) == 6


def test_scenario_04_branches_of_one_owner_get_one_vote(world: Path, evaluate: Evaluate) -> None:
    run = evaluate(world, EVENTS["branches"])
    assert run.get("H08").evidence_assessment == "SUPPORTING_EVIDENCE"
    h11 = run.get("H11")
    assert h11.evidence_assessment != "SUPPORTING_EVIDENCE"
    units = [m.unit_id for m in h11.benchmark_reference.members]
    assert units.count("owner:OWN-CH") == 1 and "entity:B1" not in units


def test_scenario_05_promotion_expiration(world: Path, evaluate: Evaluate) -> None:
    h06 = evaluate(world, EVENTS["promotion"]).get("H06")
    assert h06.evidence_assessment == "SUPPORTING_EVIDENCE"
    text = " ".join([h06.status_reason_uz, *h06.limitations_uz]).lower()
    assert "noqonuniy" not in text and "kartel" not in text


def test_scenario_06_missing_internal_cost_data(world: Path, evaluate: Evaluate) -> None:
    run = evaluate(world, EVENTS["idiosyncratic"])
    h12 = run.get("H12")
    assert h12.evaluation_status == "INSUFFICIENT_DATA" and h12.evidence_assessment is None
    assert h12.missing_data == ["H12.R1"]
    requests = {r.request_id: r for r in run.result.requests}
    assert h12.recommended_evidence_requests
    assert all("H12" in requests[i].hypothesis_ids for i in h12.recommended_evidence_requests)
    ranks = [r.priority_rank for r in run.result.requests]
    assert ranks == list(range(1, len(ranks) + 1))


def test_scenario_07_product_mismatch_gates_economic_hypotheses(world: Path, evaluate: Evaluate) -> None:
    run = evaluate(world, EVENTS["pack_change"])
    assert run.get("H07").evidence_assessment == "SUPPORTING_EVIDENCE"
    for hid in ECONOMIC:
        evaluation = run.get(hid)
        assert evaluation.evaluation_status == "NOT_EVALUATED", hid
        assert evaluation.gated_by == ["H07"]
        assert evaluation.evidence_assessment is None


def test_scenario_08_competitor_across_the_district_line(world: Path, evaluate: Evaluate) -> None:
    rows = tuple(LocationRecord(**r) for r in location_rows())
    record = RecordIn("rec-loc", Provenance.synthetic_evaluation, ("H09",), rows, True, "Joylashuvlar")
    h09 = evaluate(world, EVENTS["local"], records=(record,)).get("H09")
    assert h09.evaluation_status == "EVALUATED"
    in_radius = next(m for m in h09.computed_metrics if m.name == "competitors_in_radius")
    assert in_radius.value == 2  # G2 and G5 are in another district, 1 and 2 km away: they stay competitors
    assert h09.evidence_assessment == "CONTRADICTING_EVIDENCE"


def test_scenario_08_unverified_locations_are_not_evidence(world: Path, evaluate: Evaluate) -> None:
    rows = tuple(LocationRecord(**r) for r in location_rows())
    record = RecordIn("rec-loc", Provenance.synthetic_evaluation, ("H09",), rows, False, "Joylashuvlar")
    h09 = evaluate(world, EVENTS["local"], records=(record,)).get("H09")
    assert h09.evaluation_status == "INSUFFICIENT_DATA"
    assert any("Tasdiqlanmagan" in note for note in h09.limitations_uz)


def test_scenario_09_synthetic_rows_into_an_observed_case(world: Path, evaluate: Evaluate) -> None:
    with pytest.raises(ApiError) as caught:
        evaluate(world, EVENTS["common_shock"], mode="observed")
    assert caught.value.code == "mixed_data_class"


def test_scenario_10_shared_model_evidence_is_not_double_counted(
    co_move_world: Path, evaluate: Evaluate
) -> None:
    run = evaluate(co_move_world, EVENTS["common_shock"])
    h01, h02 = run.get("H01"), run.get("H02")
    for own, other in ((h01, "H02"), (h02, "H01")):
        links = _links(own)
        assert links and all(not link.independent and other in link.shared_with for link in links)
        assert (
            own.evidence_assessment == "INCONCLUSIVE"
        )  # the split between co-moving drivers is not identified
        assert any(u.kind == "unidentified_factor" for u in own.uncertainty)
    shared = [s for s in run.result.shared if {"H01", "H02"} <= set(s.hypothesis_ids)]
    assert shared and all("qayta sanalmaydi" in s.note_uz for s in shared)


def test_scenario_10_independent_drivers_keep_their_reading(world: Path, evaluate: Evaluate) -> None:
    run = evaluate(world, EVENTS["common_shock"])
    assert run.get("H01").evidence_assessment == "SUPPORTING_EVIDENCE"
    assert not any(u.kind == "unidentified_factor" for u in run.get("H01").uncertainty)
    assert all(not link.independent for link in _links(run.get("H01")))  # still one model: dependent, marked


def test_scenario_11_unavailable_fiscal_data(reference: Path, evaluate: Evaluate) -> None:
    con = duckdb.connect(str(reference), read_only=True)
    dataset_id, key, last = con.execute(
        "SELECT dataset_id, product_key, max(obs_date) FROM obs.price_observations"
        " WHERE price_type = 'average_market' AND market_type = 'retail' AND freq = 'month' AND eligible"
        " GROUP BY 1, 2 ORDER BY 3 DESC, 2 LIMIT 1"
    ).fetchone()
    entity = con.execute(
        "SELECT min(entity_id) FROM obs.price_observations WHERE dataset_id = ? AND product_key = ?",
        [dataset_id, key],
    ).fetchone()[0]
    con.close()
    spec = EventSpec(key, "average_market", (entity,), last, last + timedelta(days=27))
    run = evaluate(reference, spec, dataset_id=dataset_id, mode="observed", as_of=last + timedelta(days=90))
    h06 = run.get("H06")
    assert h06.evaluation_status == "INSUFFICIENT_DATA"
    assert next(r for r in h06.required_data if r.requirement_id == "H06.R3").met is False
    assert all(item.kind != "analyst_record" for item in run.result.evidence)  # no receipts invented
    assert any(r.template.template_id == "H06.receipts" for r in run.result.requests)


def test_scenario_13_future_rows_do_not_change_an_as_of_result(
    world: Path, future_world: Path, evaluate: Evaluate
) -> None:
    spec = EVENTS["common_shock"]
    as_of = spec.end + timedelta(days=8)
    base = evaluate(world, spec, as_of=as_of)
    later = evaluate(future_world, spec, as_of=as_of, run_id="run-2")
    assert {e.hypothesis_id: e.result_sha256 for e in base.result.evaluations} == {
        e.hypothesis_id: e.result_sha256 for e in later.result.evaluations
    }


def test_equal_inputs_give_equal_hashes(world: Path, evaluate: Evaluate) -> None:
    first = evaluate(world, EVENTS["branches"])
    second = evaluate(world, EVENTS["branches"], run_id="run-other")
    assert [e.result_sha256 for e in first.result.evaluations] == [
        e.result_sha256 for e in second.result.evaluations
    ]
    assert first.result.evaluations[0].evaluation_id != second.result.evaluations[0].evaluation_id


def test_as_of_view_holds_no_row_after_as_of(future_world: Path, evaluate: Evaluate) -> None:
    spec = EVENTS["common_shock"]
    as_of = spec.end + timedelta(days=8)
    run = evaluate(future_world, spec, as_of=as_of)
    assert run.event.event.observation_end <= as_of
    assert all(e.as_of == as_of for e in run.result.evaluations)


def test_scenario_14_noise_stays_inside_the_prediction_interval(
    world: Path, noisy_world: Path, evaluate: Evaluate
) -> None:
    def interval(run: Any) -> tuple[float, float]:
        item = next(u for u in run.get("H01").uncertainty if u.kind == "prediction_interval")
        return item.low, item.high

    clean = evaluate(world, EVENTS["quiet_week"])
    noisy = evaluate(noisy_world, EVENTS["quiet_week"])
    low, high = interval(noisy)
    observed = next(m for m in noisy.get("H01").computed_metrics if m.name == "observed_change_pct").value
    assert low <= observed <= high  # the move is within what the model expects: nothing is called unusual
    clean_low, clean_high = interval(clean)
    assert high - low > 3 * (
        clean_high - clean_low
    )  # noisier data widen the interval instead of sharpening claims


def test_exchange_auction_supply_and_leadership(world: Path, evaluate: Evaluate) -> None:
    auction = evaluate(world, EVENTS["auction"])
    assert auction.get("H13").evidence_assessment == "SUPPORTING_EVIDENCE"
    assert auction.get("H04").evidence_assessment == "SUPPORTING_EVIDENCE"
    assert auction.get("H06").evaluation_status == "NOT_APPLICABLE"  # retail only
    lead = evaluate(world, EVENTS["leadership"])
    h10 = lead.get("H10")
    assert h10.evidence_assessment == "SUPPORTING_EVIDENCE"
    assert next(t for t in h10.tests).statistics["p_exact"] <= 0.05


def test_every_evaluation_keeps_two_dimensions_and_no_scores(world: Path, evaluate: Evaluate) -> None:
    run = evaluate(world, EVENTS["idiosyncratic"])
    assert [e.hypothesis_id for e in run.result.evaluations][:2] == ["H14", "H07"]
    for evaluation in run.result.evaluations:
        assert (evaluation.evaluation_status == "EVALUATED") == (evaluation.evidence_assessment is not None)
    ids = {item.evidence_id for item in run.result.evidence}
    for rel in run.result.relationships:
        if rel.source.node_type == "evidence":
            assert rel.source.node_id in ids


def test_evaluations_serialize_to_json(world: Path, evaluate: Evaluate) -> None:
    run = evaluate(world, EVENTS["promotion"])
    for evaluation in run.result.evaluations:
        assert not dataclasses.is_dataclass(evaluation)
        evaluation.model_dump(mode="json")


INTERNAL_REFERENCE = re.compile(r"README|qarori \d|POST /|GET /")


def test_texts_an_analyst_reads_name_no_internal_reference(world: Path, evaluate: Evaluate) -> None:
    """Final-round copy (P1): the event and every evaluation's reason and limitations name no README decision or
    API path. Registry definition texts are versioned and are not checked here."""
    for name, spec in EVENTS.items():
        run = evaluate(world, spec, run_id=f"copy-{name}")
        shown: list[Any] = [run.event.event.model_dump(mode="json")]
        shown += [[e.status_reason_uz, e.limitations_uz] for e in run.result.evaluations]
        found = INTERNAL_REFERENCE.search(json.dumps(shown, ensure_ascii=False))
        assert found is None, (name, found.group(0) if found else None)


def test_a_factor_reading_needs_a_defensible_attribution(
    world: Path, evaluate: Evaluate, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Directive 14, sections 12 and 13: when the price explanation withholds attribution (its drivers do not beat
    drift out of sample), H01-H03 and H05 are evaluated but inconclusive, with that reason; a defensible model's
    reading stands."""
    assert evaluate(world, EVENTS["common_shock"]).get("H01").evidence_assessment == "SUPPORTING_EVIDENCE"
    monkeypatch.setattr(
        explanation_engine,
        "attribution_rule",
        lambda scores, has_drivers: (False, explanation_engine.NOT_DEFENSIBLE_UZ),
    )
    h01 = evaluate(world, EVENTS["common_shock"], run_id="run-withheld").get("H01")
    assert h01.evaluation_status == "EVALUATED" and h01.evidence_assessment == "INCONCLUSIVE"
    assert "drift modelidan aniqroq emas" in h01.status_reason_uz and not h01.supporting_evidence


def test_an_interval_spanning_zero_reads_as_inconclusive_not_as_missing_data(
    world: Path, evaluate: Evaluate, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Directive 14, section 13: an evaluated factor whose interval spans zero is INCONCLUSIVE, and its reason says
    so; it never reads like missing data («Dalil yetarli emas»)."""
    monkeypatch.setattr(explanation_engine, "evidence_state", lambda *args, **kwargs: "insufficient_evidence")
    h01 = evaluate(world, EVENTS["common_shock"], run_id="run-spans-zero").get("H01")
    assert h01.evaluation_status == "EVALUATED" and h01.evidence_assessment == "INCONCLUSIVE"
    assert "nolni qamraydi" in h01.status_reason_uz and "Dalil yetarli emas" not in h01.status_reason_uz


E1_ON = (
    "dataset_id = 'hyp_world' AND product_key = ? AND price_type = ? AND entity_id = 'E1' AND obs_date = ?"
)


def _world_copy(world: Path, tmp_path: Path, *statements: tuple[str, list[Any]]) -> Path:
    path = tmp_path / "world.duckdb"
    shutil.copy(world, path)
    con = duckdb.connect(str(path))
    try:
        for sql, params in statements:
            con.execute(sql, params)
    finally:
        con.close()
    return path


def test_several_deals_of_one_seller_on_one_day_are_not_conflicting_prices(
    world: Path, evaluate: Evaluate, tmp_path: Path
) -> None:
    """Directive 14, section 13 (H14 1.1.0): on exchange deal data a seller may close several deals a day at
    different prices; that is no data conflict, so H10 and H11 are not held back by it."""
    spec = EVENTS["auction"]
    key = [spec.product_key, spec.price_type, spec.start]
    path = _world_copy(
        world,
        tmp_path,
        (
            "INSERT INTO obs.price_observations SELECT * REPLACE (observation_id || '-lot2' AS observation_id,"
            f" price * 1.03 AS price, price_value * 1.03 AS price_value) FROM obs.price_observations WHERE {E1_ON}",
            key,
        ),
    )
    run = evaluate(path, spec, run_id="run-lots")
    assert "zid narxlar" not in run.get("H14").status_reason_uz, run.get("H14").status_reason_uz
    assert run.get("H10").gated_by == [] and run.get("H11").gated_by == []


def test_a_quality_finding_that_names_the_deal_counts_for_h14(
    world: Path, evaluate: Evaluate, tmp_path: Path
) -> None:
    """Directive 14, section 13 (H14 1.1.0): a registry finding names the deal, the observation is deal:price_type;
    H14 sees it."""
    spec = EVENTS["auction"]
    key = [spec.product_key, spec.price_type, spec.start]
    path = _world_copy(
        world,
        tmp_path,
        (
            "INSERT INTO obs.price_observations SELECT * REPLACE ('D-77:executed' AS observation_id)"
            f" FROM obs.price_observations WHERE {E1_ON}",
            key,
        ),
        (
            "INSERT INTO meta.quality_rules VALUES ('Q09_test', 'hyp_world', 'Sinov qoidasi', 'C', 'low', false, 1, NULL)",
            [],
        ),
        (
            "INSERT INTO meta.quality_findings VALUES ('Q09_test', 'hyp_world', 'D-77', 'sinov', 'accept',"
            " TIMESTAMPTZ '2026-12-03 08:00:00+05', 'accepted')",
            [],
        ),
    )
    h14 = evaluate(path, spec, run_id="run-finding").get("H14")
    assert "sifat qoidasi topilmalari: 1" in h14.status_reason_uz, h14.status_reason_uz


LEADER_DAYS = "dataset_id = 'hyp_world' AND product_key = ? AND price_type = ? AND obs_date"


def test_h10_names_the_evidence_it_lacks_when_no_day_to_day_change_exists(
    world: Path, evaluate: Evaluate, tmp_path: Path
) -> None:
    """Directive 14, section 13 (H10 1.1.0): with no observations on consecutive trading days in the window no change
    can be computed (a gap is never filled): INSUFFICIENT_DATA that says so and names the next evidence, never «no unit
    changed its price»."""
    spec = EVENTS["leadership"]
    path = _world_copy(
        world,
        tmp_path,
        (
            f"DELETE FROM obs.price_observations WHERE {LEADER_DAYS} IN (?, ?)",
            [spec.product_key, spec.price_type, weekday(49), weekday(51)],
        ),
    )
    h10 = evaluate(path, spec, run_id="run-gaps").get("H10")
    assert h10.evaluation_status == "INSUFFICIENT_DATA" and "ketma-ket savdo kunlari" in h10.status_reason_uz
    assert h10.recommended_evidence_requests, "the analyst must see the evidence needed next"


def test_h10_is_inconclusive_when_day_to_day_changes_exist_but_none_passes_the_threshold(
    world: Path, evaluate: Evaluate, tmp_path: Path
) -> None:
    """Directive 14, section 13 (H10 1.1.0): the data are there but flat, so H10 is evaluated and inconclusive."""
    spec = EVENTS["leadership"]
    path = _world_copy(
        world,
        tmp_path,
        (
            f"UPDATE obs.price_observations SET price = 100, price_value = 100 WHERE {LEADER_DAYS} BETWEEN ? AND ?",
            [spec.product_key, spec.price_type, weekday(49), weekday(52)],
        ),
    )
    h10 = evaluate(path, spec, run_id="run-flat").get("H10")
    assert h10.evaluation_status == "EVALUATED" and h10.evidence_assessment == "INCONCLUSIVE", (
        h10.status_reason_uz
    )
    assert "o‘zgarmagan" in h10.status_reason_uz


def test_a_not_applicable_reason_names_labels_not_codes(world: Path, evaluate: Evaluate) -> None:
    """Final-round copy (P1): «Birja bozori uchun qo‘llanmaydi (faqat chakana).», never «"exchange" bozor turi …»."""
    reasons = []
    for name, spec in EVENTS.items():
        run = evaluate(world, spec, run_id=f"labels-{name}")
        reasons += [
            e.status_reason_uz for e in run.result.evaluations if e.evaluation_status == "NOT_APPLICABLE"
        ]
    assert any("bozori uchun qo‘llanmaydi (faqat " in r for r in reasons), reasons
    for reason in reasons:
        assert not re.search(r"\b[a-z]+_[a-z_]+\b|\b(exchange|wholesale|retail)\b", reason), reason


def test_a_request_keeps_its_id_in_every_run_of_the_event(world: Path, evaluate: Evaluate) -> None:
    """The id an evaluation names (and hashes) is the stored hyp.evidence_requests id: one per event and template."""
    first = evaluate(world, EVENTS["idiosyncratic"], run_id="run-a")
    second = evaluate(world, EVENTS["idiosyncratic"], run_id="run-b")
    ids = [(r.request_key, r.request_id) for r in first.result.requests]
    assert ids and ids == [(r.request_key, r.request_id) for r in second.result.requests]
    assert all(rid == canonical.request_uuid(key) and str(UUID(rid)) == rid for key, rid in ids)
    named = {i for e in first.result.evaluations for i in e.recommended_evidence_requests}
    assert named and named <= {rid for _, rid in ids}
