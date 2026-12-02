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
        h.MarketEventSource(origin="surveillance_signal")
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
