"""Contract guards for directive 07: two status dimensions, no probabilities, and the directive's vocabularies."""

from __future__ import annotations

import json
import typing
from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from xray.contracts import hypotheses as h

FORBIDDEN = ("probability", "confidence", "likelihood", "score")


def _evaluation(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "evaluation_id": "e1",
        "run_id": "r1",
        "investigation_id": "c1",
        "event_id": "ev1",
        "hypothesis_id": "H01",
        "hypothesis_version": "1.0.0",
        "methodology_version": "hypotheses-methodology/1.0.0",
        "title_uz": "t",
        "mechanism_uz": "m",
        "evaluation_status": "EVALUATED",
        "evidence_assessment": "SUPPORTING_EVIDENCE",
        "status_reason_uz": "r",
        "method_id": "m",
        "method_version": "1",
        "applicability_reason_uz": "a",
        "required_data": [],
        "available_data": [],
        "missing_data": [],
        "supporting_evidence": [],
        "contradicting_evidence": [],
        "consistent_evidence": [],
        "unresolved_evidence": [],
        "tests": [],
        "computed_metrics": [],
        "benchmark_reference": None,
        "model_reference": None,
        "uncertainty": [],
        "observation_coverage": None,
        "confounding_factors_uz": [],
        "competing_hypothesis_ids": [],
        "limitations_uz": [],
        "recommended_evidence_requests": [],
        "recommended_analytical_actions": [],
        "source_observation_count": 0,
        "source_dataset_versions": [],
        "data_origin": "observed_public",
        "mode": "observed",
        "as_of": date(2026, 11, 30),
        "snapshot_id": "snp",
        "retrospective": False,
        "execution_timestamp": datetime(2026, 12, 2, tzinfo=UTC),
        "result_sha256": "0" * 64,
    }
    body.update(overrides)
    return body


def test_assessment_exists_exactly_when_evaluated() -> None:
    h.HypothesisEvaluation.model_validate(_evaluation())
    h.HypothesisEvaluation.model_validate(
        _evaluation(evaluation_status="INSUFFICIENT_DATA", evidence_assessment=None)
    )
    with pytest.raises(ValidationError):
        h.HypothesisEvaluation.model_validate(_evaluation(evidence_assessment=None))
    with pytest.raises(ValidationError):
        # Missing data is never evidence: an unevaluated hypothesis carries no assessment.
        h.HypothesisEvaluation.model_validate(
            _evaluation(evaluation_status="INSUFFICIENT_DATA", evidence_assessment="CONTRADICTING_EVIDENCE")
        )


def test_directive_vocabularies() -> None:
    assert typing.get_args(h.EvaluationStatus) == (
        "NOT_APPLICABLE",
        "NOT_EVALUATED",
        "INSUFFICIENT_DATA",
        "EVALUATED",
        "FAILED",
    )
    assert typing.get_args(h.EvidenceAssessment) == (
        "SUPPORTING_EVIDENCE",
        "CONSISTENT_WITH_AVAILABLE_DATA",
        "MIXED_EVIDENCE",
        "CONTRADICTING_EVIDENCE",
        "INCONCLUSIVE",
    )
    assert set(typing.get_args(h.RelationshipType)) == {
        "SUPPORTS",
        "CONTRADICTS",
        "CONSISTENT_WITH",
        "REQUIRES",
        "DEPENDS_ON",
        "ALTERNATIVE_TO",
        "DERIVED_FROM",
        "UNRESOLVED",
    }
    assert set(h.EVALUATION_STATUS_LABELS_UZ) == set(typing.get_args(h.EvaluationStatus))
    assert set(h.EVIDENCE_ASSESSMENT_LABELS_UZ) == set(typing.get_args(h.EvidenceAssessment))


@pytest.mark.parametrize(
    "model",
    [
        h.MarketEvent,
        h.HypothesisVersionOut,
        h.HypothesisEvaluation,
        h.EvidenceGraph,
        h.EvidenceRequest,
        h.HypothesisMatrix,
        h.ObservedExpected,
        h.CounterfactualComparison,
        h.HypothesisReport,
    ],
)
def test_no_probability_or_score_fields(model: type) -> None:
    schema = json.dumps(model.model_json_schema()).lower()  # type: ignore[attr-defined]
    properties = [p for p in _property_names(json.loads(schema)) if any(w in p for w in FORBIDDEN)]
    assert properties == []


def _property_names(schema: object) -> list[str]:
    out: list[str] = []
    if isinstance(schema, dict):
        for key, value in schema.items():
            if key == "properties" and isinstance(value, dict):
                out.extend(value)
            out.extend(_property_names(value))
    elif isinstance(schema, list):
        for item in schema:
            out.extend(_property_names(item))
    return out


def test_event_source_needs_its_reference() -> None:
    with pytest.raises(ValidationError):
        h.MarketEventSource(origin="signal")
    with pytest.raises(ValidationError):
        h.MarketEventSource(origin="analyst_interval", dataset_id="d", product_key="p")
    with pytest.raises(ValidationError):
        h.MarketEventSource(
            origin="analyst_interval",
            dataset_id="d",
            product_key="p",
            observation_start=date(2026, 2, 1),
            observation_end=date(2026, 1, 1),
        )
    ok = h.MarketEventSource(
        origin="analyst_interval",
        dataset_id="d",
        product_key="p",
        observation_start=date(2026, 1, 1),
        observation_end=date(2026, 2, 1),
    )
    assert ok.mode == "observed"


def test_price_classes_cover_every_observed_price_type() -> None:
    # obs.price_observations.price_type values (warehouse contract 2.3.0 comment) never fall back to a guess.
    types = {
        "initial_offered",
        "listed",
        "range_min",
        "range_max",
        "avg_transaction",
        "executed",
        "weighted_avg",
        "average_market",
        "district_average",
        "retail_shelf",
        "receipt_line",
        "exchange_quote",
        "simulated",
    }
    assert types <= set(h.PRICE_CLASS_OF_TYPE)
    assert set(h.PRICE_CLASS_OF_TYPE.values()) <= set(typing.get_args(h.PriceClass))


def test_gated_hypothesis_is_not_evaluated() -> None:
    h.HypothesisEvaluation.model_validate(
        _evaluation(evaluation_status="NOT_EVALUATED", evidence_assessment=None, gated_by=["H07"])
    )
    with pytest.raises(ValidationError):
        h.HypothesisEvaluation.model_validate(_evaluation(gated_by=["H07"]))


def _row(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "evaluation_id": "e1",
        "hypothesis_id": "H01",
        "hypothesis_version": "1.0.0",
        "title_uz": "t",
        "mechanism_uz": "m",
        "family": "cost",
        "evaluation_status": "INSUFFICIENT_DATA",
        "evidence_assessment": None,
        "status_reason_uz": "r",
        "supporting_evidence_ids": [],
        "contradicting_evidence_ids": [],
        "shared_evidence_ids": [],
        "missing_data": [],
        "method_id": "m",
        "method_version": "1",
        "competing_hypothesis_ids": [],
        "gated_by": [],
        "next_request_id": None,
        "data_origin": "observed_public",
        "retrospective": False,
    }
    body.update(overrides)
    return body


def test_matrix_row_keeps_the_two_dimensions() -> None:
    h.HypothesisMatrixRow.model_validate(_row())
    with pytest.raises(ValidationError):
        h.HypothesisMatrixRow.model_validate(_row(evidence_assessment="CONTRADICTING_EVIDENCE"))
    with pytest.raises(ValidationError):
        h.HypothesisMatrixRow.model_validate(
            _row(evaluation_status="EVALUATED", evidence_assessment="INCONCLUSIVE", gated_by=["H14"])
        )


def test_values_cannot_carry_probabilities_or_scores() -> None:
    with pytest.raises(ValidationError):
        h.ComputedMetric(name="cartel_probability", label_uz="x", value=0.87, unit="%", evidence_id="ev")
    with pytest.raises(ValidationError):
        h.AnalyticalTestResult(
            test_id="t",
            label_uz="x",
            method_id="m",
            method_version="1",
            outcome="supports",
            statistics={"confidence": 0.93},
            reason_uz="r",
            evidence_ids=[],
        )
    with pytest.raises(ValidationError):
        h.EvidenceItem.model_validate(_item(values={"collusion_score": 3}))


@pytest.mark.parametrize(
    "text",
    [
        "Chek ishonchliligi holati",
        "95% ishonch oralig‘i",
        "Suyultirilgan gaz ballonlari narxi",
        "ishonchli manba soni",
        "robust_z_score",
        "confidence interval",
        "Robust z-baho",
        "95% ишонч оралиғи",
        "Суюлтирилган газ баллонлари нархи",
        "ишончли манба сони",
    ],
)
def test_legitimate_wording_is_allowed(text: str) -> None:
    assert not h.forbidden_term(text)
    h.ComputedMetric(name="value", label_uz=text, value=1.0, unit=None, evidence_id="ev")
    h.EvidenceItem.model_validate(_item(title_uz=text, values={text: 1.0}))


@pytest.mark.parametrize(
    "text",
    [
        "collusion_score",
        "confidence_level",
        "confidence",
        "Ishonch",
        "Ishonch bali",
        "Kartellar",
        "cartel_flag",
        "guilty",
        "likelihood_ratio",
        "Келишув эҳтимоли",
        "эхтимоллик",
        "Вероятность сговора",
        "Хавф балли",
        "балл",
        "Картел белгиси",
        "картельный сговор",
        "Ишонч даражаси",
        "ишонч",
        "Айбдорлик",
    ],
)
def test_score_like_names_are_refused(text: str) -> None:
    assert h.forbidden_term(text)


@pytest.mark.parametrize(
    "label",
    ["Kelishuv ehtimoli", "Ehtimollik", "Ishonch darajasi", "Xavf balli", "Kartel belgisi", "Aybdorlik"],
)
def test_uzbek_probability_and_score_terms_are_refused(label: str) -> None:
    with pytest.raises(ValidationError):
        h.ComputedMetric(name="value", label_uz=label, value=90.0, unit="%", evidence_id="ev")
    with pytest.raises(ValidationError):
        h.AnalyticalTestResult(
            test_id="t",
            label_uz=label,
            method_id="m",
            method_version="1",
            outcome="supports",
            statistics={},
            reason_uz="r",
            evidence_ids=[],
        )
    with pytest.raises(ValidationError):
        h.EvidenceItem.model_validate(_item(title_uz=label))
    with pytest.raises(ValidationError):
        h.AnalyticalTestResult(
            test_id="t",
            label_uz="x",
            method_id="m",
            method_version="1",
            outcome="supports",
            statistics={"ehtimollik": 0.9},
            reason_uz="r",
            evidence_ids=[],
        )
    h.ComputedMetric(name="contribution_pct", label_uz="Omil hissasi", value=1.2, unit="%", evidence_id="ev")


def _item(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "evidence_id": "ev",
        "run_id": "r",
        "case_id": "c",
        "kind": "model_estimate",
        "epistemic_type": "model_estimate",
        "data_class": "estimated_parameters",
        "title_uz": "t",
        "values": {"contribution_pct": 1.0},
        "dataset_id": None,
        "dataset_version": None,
        "observation_period": None,
        "method_id": None,
        "method_version": None,
        "model_version": None,
        "shared_key": "k",
        "used_by": ["H01"],
        "open_ref": {"kind": "none"},
        "content_sha256": "0" * 64,
    }
    body.update(overrides)
    return body


@pytest.mark.parametrize(
    ("kind", "epistemic", "data_class", "ok"),
    [
        ("model_estimate", "model_estimate", "estimated_parameters", True),
        ("source_observations", "observed", "observed_public", True),
        ("simulation_comparison", "simulation", "simulation_output", True),
        ("assumption", "assumption", "simulation_output", True),
        ("model_estimate", "synthetic_evaluation", "synthetic_evaluation", True),
        ("simulation_comparison", "observed", "observed_public", False),
        ("assumption", "observed", "observed_public", False),
        ("model_estimate", "observed", "observed_public", False),
        ("source_observations", "observed", "synthetic_evaluation", False),
        ("model_estimate", "simulation", "estimated_parameters", False),
        ("analyst_record", "observed", "observed_authorized", True),
        ("quality_check", "observed", "aggregated_observations", True),
        ("model_estimate", "model_estimate", "observed_public", False),
        ("analytic_result", "model_estimate", "aggregated_observations", False),
        ("source_observations", "observed", "estimated_parameters", False),
        ("quality_check", "observed", "estimated_parameters", False),
    ],
)
def test_kind_epistemic_type_and_class_are_coupled(
    kind: str, epistemic: str, data_class: str, ok: bool
) -> None:
    body = _item(kind=kind, epistemic_type=epistemic, data_class=data_class)
    if ok:
        h.EvidenceItem.model_validate(body)
    else:
        with pytest.raises(ValidationError):
            h.EvidenceItem.model_validate(body)


def test_link_independence_follows_sharing() -> None:
    h.EvidenceLink(evidence_id="e", relationship="SUPPORTS", independent=True)
    h.EvidenceLink(
        evidence_id="e", relationship="SUPPORTS", shared_with=["H02"], dependent_via=["m"], independent=False
    )
    with pytest.raises(ValidationError):
        h.EvidenceLink(evidence_id="e", relationship="SUPPORTS", shared_with=["H02"], independent=True)
    with pytest.raises(ValidationError):  # shared with another hypothesis without naming the common evidence
        h.EvidenceLink(evidence_id="e", relationship="SUPPORTS", shared_with=["H02"], independent=False)
    # Two links of one hypothesis from the same run or series are dependent too.
    h.EvidenceLink(evidence_id="e", relationship="SUPPORTS", dependent_via=["run_x"], independent=False)
    with pytest.raises(ValidationError):
        h.EvidenceLink(evidence_id="e", relationship="SUPPORTS", dependent_via=["run_x"], independent=True)


def test_analyst_record_needs_rows_or_an_attachment() -> None:
    with pytest.raises(ValidationError):
        h.AnalystEvidenceCreate(
            event_id="e", title="t", data_class="observed_authorized", hypothesis_ids=["H12"], verified=True
        )
    with pytest.raises(ValidationError):  # a client-supplied hash is no longer accepted
        h.AnalystEvidenceCreate.model_validate(
            {
                "event_id": "e",
                "title": "t",
                "data_class": "observed_authorized",
                "hypothesis_ids": ["H12"],
                "verified": True,
                "document": {"name": "x", "sha256": "0" * 64},
            }
        )
    h.AnalystEvidenceCreate(
        event_id="e",
        title="t",
        data_class="observed_authorized",
        hypothesis_ids=["H12"],
        verified=True,
        attachment_evidence_id="inv-ev-1",
    )


def test_counterfactual_compare_takes_run_ids_only() -> None:
    with pytest.raises(ValidationError):
        h.CounterfactualCompareRequest.model_validate(
            {"paths": [{"mechanism": "x", "run_id": "any", "points": [[0, 0.0], [1, 9.0]]}]}
        )
    assert h.CounterfactualCompareRequest(run_ids=["r1"]).tolerance_pp == 1.0
