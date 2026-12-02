"""Server-side block validation: numbers in text must come from cited results, one data class per block, charts
reference real columns of their result, references resolve, and server-owned fields never come from the model."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

import pytest

from xray.contracts.results import ColumnRole, ColumnType, ResultColumn, SourceRef
from xray.core.schemas import Eligibility, Provenance
from xray.modules.analyst.results import RefError, Stored, aggregate, resolve_path
from xray.modules.analyst.validation import (
    BlockRejected,
    BlockScope,
    number_supported,
    validate_block,
    written_numbers,
)

D, N, S = ColumnType.date, ColumnType.decimal, ColumnType.string


def stored(result_id: str, provenance: str = "observed_public", **kw: Any) -> Stored:
    columns = kw.pop(
        "columns",
        [
            ResultColumn(name="period", type=D, role=ColumnRole.dimension, label_uz="Davr"),
            ResultColumn(
                name="price", type=N, role=ColumnRole.measure, label_uz="Narx", unit="so‘m/t", currency="UZS"
            ),
            ResultColumn(name="entity", type=S, role=ColumnRole.dimension, label_uz="Korxona"),
        ],
    )
    rows = kw.pop(
        "rows",
        [
            ["2025-01-06", "12300000", "E1"],
            ["2025-01-13", "12450000", "E1"],
            ["2025-01-20", "12600000", "E2"],
        ],
    )
    values: dict[str, Any] = {
        "result_id": result_id,
        "run_id": "run-1",
        "tool": "get_observed_price_series",
        "kind": "observations.series",
        "title": "Narx",
        "table": "series",
        "dataset_id": f"ds_{provenance}",
        "dataset_label": "To‘plam",
        "provenance": provenance,
        "snapshot_id": "snp",
        "params": {},
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
        "facts": {
            "observations": {"name": "observations", "value": 950, "unit": "kuzatuv"},
            "change_pct": {"name": "change_pct", "value": 2.44},
        },
        "source_refs": [
            SourceRef(
                dataset_id=f"ds_{provenance}",
                provenance=Provenance(provenance),
                observation_count=950,
                period_start=date(2025, 1, 6),
                period_end=date(2025, 1, 20),
            )
        ],
        "quality": {"limitations": ["Kunlar orasida bo‘shliqlar bor."]},
        "method": {"method_id": "envelope_then_median", "version": "1", "parameters": {"window": 8}},
        "eligibility": Eligibility(eligible=True),
        "created_at": datetime(2026, 12, 2, tzinfo=UTC),
    }
    values.update(kw)
    return Stored(**values)


A = stored("res-a")
B = stored("res-b", provenance="synthetic_evaluation")


def scope(*items: Stored) -> BlockScope:
    known = {s.result_id: s for s in items}
    return BlockScope(
        run_id="run-1", lookup=lambda ids: {i: known[i] for i in ids if i in known}, run_results=list(items)
    )


def rejected(raw: dict[str, Any], *items: Stored) -> list[str]:
    with pytest.raises(BlockRejected) as exc:
        validate_block(raw, scope(*items))
    return exc.value.reasons


# ------------------------------------------------------------------------------------------------ numbers in text


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        ("Narx 12 600 000 so‘mga yetdi.", True),
        ("Narx 12,6 mln so‘m atrofida.", True),
        ("950 ta kuzatuv.", True),
        ("O‘sish 2,4 % bo‘ldi.", True),
        ("Narx 13 000 000 so‘m.", False),
        ("O‘sish 7 % bo‘ldi.", False),
        (
            "2025-01-06 dan 2025-01-20 gacha, 3-hafta, 2024-yilda.",
            True,
        ),  # dates, ordinals and years are not values
    ],
)
def test_numbers_must_match_cited_results(text: str, ok: bool) -> None:
    raw = {"type": "summary", "text": text, "refs": [{"result_id": "res-a"}]}
    if ok:
        assert validate_block(raw, scope(A)).text == text
    else:
        assert any("not found" in r or "number" in r for r in rejected(raw, A))


def test_written_number_readings_and_tolerance() -> None:
    [n] = written_numbers("1,234")
    assert set(n.values) == {1.234, 1234.0}
    [m] = written_numbers("12,6 mln")
    assert m.values == (12_600_000.0,) and number_supported(m, [12_600_000.0])
    [p] = written_numbers("5 %")
    assert p.percent and number_supported(p, [0.05])
    assert not number_supported(written_numbers("5,2")[0], [5.4])


def test_markup_is_rejected() -> None:
    reasons = rejected(
        {"type": "summary", "text": "<b>Narx</b> [manba](http://x)", "refs": [{"result_id": "res-a"}]}, A
    )
    assert any("HTML" in r for r in reasons) and any("markdown" in r for r in reasons)


# ------------------------------------------------------------------------------------------------ references and classes


def test_unknown_result_and_bad_path_are_rejected() -> None:
    assert rejected({"type": "summary", "text": "Narx.", "refs": [{"result_id": "nope"}]}, A)
    assert rejected(
        {"type": "summary", "text": "Narx.", "refs": [{"result_id": "res-a", "path": "rows.9.price"}]}, A
    )
    assert rejected(
        {"type": "summary", "text": "Narx.", "refs": [{"result_id": "res-a", "path": "facts.missing"}]}, A
    )


def test_one_block_never_mixes_data_classes() -> None:
    reasons = rejected(
        {"type": "summary", "text": "Ikki manba.", "refs": [{"result_id": "res-a"}, {"result_id": "res-b"}]},
        A,
        B,
    )
    assert any("class" in r for r in reasons)


def test_paths_resolve_from_rows_facts_and_aggregates() -> None:
    assert resolve_path(A, "facts.observations") == 950
    assert resolve_path(A, "rows.2.price") == "12600000"
    assert aggregate(A, "price", "max") == "12600000"
    assert aggregate(A, "price", "first") == "12300000"
    with pytest.raises(RefError):
        resolve_path(A, "column.entity.sum")


# ------------------------------------------------------------------------------------------------ server-owned fields


def test_key_metric_value_is_resolved_by_the_server() -> None:
    block = validate_block(
        {
            "type": "key_metric",
            "label": "Oxirgi narx",
            "ref": {"result_id": "res-a", "path": "column.price.last"},
            "comparison": {"result_id": "res-a", "path": "column.price.first"},
            "value": 1,
            "comparison_value": 2,
        },
        scope(A),
    )
    assert float(block.value) == 12_600_000 and float(block.comparison_value) == 12_300_000


def test_key_metric_needs_a_path() -> None:
    assert rejected({"type": "key_metric", "label": "Narx", "ref": {"result_id": "res-a"}}, A)


def test_evidence_sources_come_from_the_results() -> None:
    block = validate_block({"type": "evidence", "refs": [{"result_id": "res-a"}], "sources": []}, scope(A))
    assert block.sources[0].dataset_id == "ds_observed_public" and block.sources[0].observation_count == 950


# ------------------------------------------------------------------------------------------------ charts

CHART = {
    "chart_type": "line",
    "title": "Narx",
    "query_result_id": "res-a",
    "x_axis": {"column": "period", "scale": "time"},
    "y_axes": [{"column": "price"}],
    "series": [{"y_column": "price"}],
}


def test_chart_gets_server_fields_and_keeps_no_numbers() -> None:
    block = validate_block(
        {"type": "chart", "chart": {**CHART, "dataset_id": "forged", "units": {"x": "y"}}}, scope(A)
    )
    chart = block.chart
    assert (
        chart.dataset_id == "ds_observed_public"
        and chart.units == {"price": "so‘m/t"}
        and chart.currency == "UZS"
    )
    assert chart.analysis_run_id == "run-1" and chart.chart_id
    assert chart.source_references[0].observation_count == 950
    assert chart.data_quality_notes == ["Kunlar orasida bo‘shliqlar bor."]


@pytest.mark.parametrize(
    ("change", "needle"),
    [
        ({"y_axes": [{"column": "volume"}]}, "volume"),
        ({"series": [{"y_column": "entity"}]}, "numeric"),
        ({"chart_type": "region_map"}, "cannot be rendered"),
        ({"chart_type": "boxplot"}, "boxplot"),
        ({"annotations": [{"kind": "vline", "x": "2030-01-01", "label": "Kelajak"}]}, "annotations"),
        ({"title": "Narx 99 000 000 so‘m"}, "99"),
    ],
)
def test_chart_must_match_its_result(change: dict[str, Any], needle: str) -> None:
    reasons = rejected({"type": "chart", "chart": {**CHART, **change}}, A)
    assert any(needle in r for r in reasons), reasons


def test_data_table_columns_exist() -> None:
    reasons = rejected(
        {"type": "data_table", "title": "Jadval", "result_id": "res-a", "columns": ["period", "secret"]}, A
    )
    assert any("secret" in r for r in reasons)


def test_blocks_carry_at_most_50_observation_ids_with_the_total() -> None:
    ids = [f"obs-{i}" for i in range(120)]
    ref = SourceRef(
        dataset_id="ds_observed_public",
        provenance=Provenance.observed_public,
        observation_ids=ids,
        observation_count=120,
    )
    many = stored("res-many", source_refs=[ref])
    chart = validate_block(
        {"type": "chart", "chart": {**CHART, "query_result_id": "res-many"}}, scope(many)
    ).chart
    evidence = validate_block({"type": "evidence", "refs": [{"result_id": "res-many"}]}, scope(many))
    for shown in (chart.source_references[0], evidence.sources[0]):
        assert shown.observation_ids == ids[:50] and shown.observation_count == 120
    assert len(many.source_refs[0].observation_ids) == 120  # the stored result keeps the full list
