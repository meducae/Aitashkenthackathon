"""Namuna ma’lumot (decision 53): the synthetic receipt sample of /cheklar. It is deterministic and labelled
synthetic_evaluation everywhere. Its identifiers are plainly synthetic. The real integrity engine finds every planted
case, and the real analytics compute its price band. It is never written to the operational store or the shared
snapshot, and it is never eligible for the model provider. No database is needed except for the endpoint test."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

import pytest

from xray.modules.fiscal import demo
from xray.modules.fiscal.privacy import MODEL_SAFE_DATASETS, find_fiscal_identifiers

SYNTHETIC = "synthetic_evaluation"


@pytest.fixture(scope="module")
def sample() -> Any:
    demo.bundle.cache_clear()
    return demo.bundle()


def _by_rule(sample: Any) -> dict[str, list[Any]]:
    out: dict[str, list[Any]] = {}
    for r in sample.receipts:
        for s in r.signals:
            out.setdefault(s.rule_id, []).append(r)
    return out


def test_the_sample_is_deterministic() -> None:
    a = [r.canon.canonical() for r in demo.generate()]
    b = [r.canon.canonical() for r in demo.generate()]
    assert a == b
    assert [r.id for r in demo.generate()] == [r.id for r in demo.generate()]
    assert [r.canon.canonical() for r in demo.generate(seed=1)] != a


def test_every_surface_carries_the_synthetic_class(sample: Any) -> None:
    assert sample.source.provenance == SYNTHETIC and sample.source.path == "demo"
    assert sample.source.dataset_id == demo.DEMO_DATASET
    assert {r.provenance for r in sample.receipts} == {SYNTHETIC}
    assert {r.dataset_id for r in sample.receipts} == {demo.DEMO_DATASET}
    for result in (sample.integrity, sample.series, sample.sampling, sample.impact):
        assert result.context.provenance == SYNTHETIC
        assert result.context.dataset_id == demo.DEMO_DATASET
    assert "Namuna" in sample.source.label_uz and "haqiqiy emas" in sample.source.label_uz


def test_identifiers_are_plainly_synthetic(sample: Any) -> None:
    for r in sample.receipts:
        assert r.merchant.startswith("NAMUNA-")
        assert r.terminal_id.startswith("NAMUNA-FM-")
        assert r.receipt_number.startswith("NAMUNA-") and r.fiscal_sign.startswith("NAMUNA-FB-")
        assert r.receipt_link is None and r.vat_amount is None
        for line in r.line_details:
            assert line.product_name.startswith("NAMUNA ")
            assert re.fullmatch(r"000\d{3}", line.classification_code or "")
            assert line.gtin is None and line.vat_rate is None and line.committent is None
        shown = [r.merchant, r.branch, r.terminal_id, r.receipt_number, r.fiscal_sign]
        shown += [x for line in r.line_details for x in (line.product_name, line.classification_code)]
        # nothing shown could pass for a tax number, a fiscal sign or a JSHSHIR (9 or more digits in a row)
        assert [x for x in shown if re.search(r"\d{9,}", x or "")] == []
    # no receipt link and no keyed merchant code anywhere (the ids are UUIDs and may hold digit runs: machine ids)
    payload = sample.model_dump_json()
    assert [k for k, _ in find_fiscal_identifiers(payload) if k != "digit_run"] == []


def test_the_real_engine_finds_every_planted_case(sample: Any) -> None:
    by_rule = _by_rule(sample)
    assert [r.reliability_state for r in by_rule["FV04"]] == ["quarantined"]
    assert [r.reliability_state for r in by_rule["FV08"]] == ["rejected"]
    assert sorted(r.reliability_state for r in by_rule["FC02"]) == ["quarantined", "quarantined"]
    assert len({(r.terminal_id, r.receipt_number) for r in by_rule["FC02"]}) == 1
    assert [r.reliability_state for r in by_rule["FS01"]] == ["accepted_with_limitations"]
    assert [r.reliability_state for r in by_rule["FS02"]] == ["accepted_with_limitations"]
    assert set(by_rule) == {"FV04", "FV08", "FC02", "FS01", "FS02"}
    refunds = [r for r in sample.receipts if r.receipt_kind == "refund"]
    assert len(refunds) == 1
    assert [r.reliability_state for r in sample.receipts if r.reliability_state == "reversed"] == ["reversed"]
    states = Counter(r.reliability_state for r in sample.receipts)
    assert states == Counter(sample.source.by_state)
    assert states["accepted"] > 40


def test_signals_and_history_come_from_the_engine(sample: Any) -> None:
    from xray.modules.fiscal import integrity

    for r in sample.receipts:
        assert r.signal_count == len(r.signals)
        assert [(h.from_state, h.to_state, h.actor) for h in r.history] == [(None, r.reliability_state, None)]
        for s in r.signals:
            rule = integrity.RULES_BY_ID[s.rule_id]
            assert (s.signal_class, s.severity, s.model_version) == (rule.signal_class, rule.severity,
                                                                      integrity.MODEL_VERSION)  # fmt: skip


def test_the_integrity_summary_counts_the_sample(sample: Any) -> None:
    facts = {f.name: f.value for f in sample.integrity.facts}
    assert facts["receipts"] == sample.source.receipts == len(sample.receipts)
    assert facts["eligible_receipts"] == sample.source.eligible_receipts
    assert facts["open_signals"] == sum(r.signal_count for r in sample.receipts)
    by_state = {row[0]: row[2] for row in sample.integrity.tables[0].rows}
    assert {k: v for k, v in by_state.items() if v} == sample.source.by_state


def test_the_price_band_is_computed_by_the_real_analytics(sample: Any) -> None:
    assert sample.series.eligibility.eligible
    assert sample.sampling.eligibility.eligible
    assert sample.impact.eligibility.eligible
    cols = [c.name for c in sample.series.tables[0].columns]
    rows = [dict(zip(cols, row, strict=True)) for row in sample.series.tables[0].rows]
    products = {r["product_key"].split("~")[0] for r in rows}
    assert products == {"sugar", "flour", "sunflower_oil", "rice"}
    entities = {r["entity_id"] for r in rows}
    assert entities and all(e.startswith("NAMUNA-S0") for e in entities)


def test_promotions_and_discounts_are_visible(sample: Any) -> None:
    promo = [
        line for r in sample.receipts if r.merchant == "NAMUNA-S02"
        for line in r.line_details if line.discount > 0
    ]  # fmt: skip
    assert promo and all(line.product_id == "sunflower_oil" for line in promo)
    discounted = [r for r in sample.receipts if r.discount_amount > 0]
    assert len(discounted) == 1
    assert any(line.effective_unit_price < line.unit_price for line in discounted[0].line_details)


def test_never_for_the_model_provider_and_never_stored() -> None:
    assert demo.DEMO_DATASET not in MODEL_SAFE_DATASETS
    import inspect

    source = inspect.getsource(demo)
    assert "sqlalchemy" not in source and "store." not in source and "objectstore" not in source
