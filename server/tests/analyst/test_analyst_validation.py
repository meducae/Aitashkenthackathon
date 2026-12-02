"""Server-side block validation: numbers in text must come from cited results, one data class per block, charts
reference real columns of their result, references resolve, and server-owned fields never come from the model."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from typing import Any

import pytest

from xray.contracts.results import ColumnRole, ColumnType, ResultColumn, SourceRef
from xray.core.schemas import Eligibility, Provenance
from xray.modules.analyst.numbers import NumberPool, supported, written_numbers
from xray.modules.analyst.prompt import MAX_SUMMARY_CHARS, tool_result_text
from xray.modules.analyst.results import RefError, Stored, aggregate, resolve_path
from xray.modules.analyst.validation import BlockRejected, BlockScope, block_provenance, validate_block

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
            ["2025-01-06", "9200000", "E1"],
            ["2025-01-13", "9350000", "E1"],
            ["2025-01-20", "9500000", "E2"],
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
            "change_pct": {"name": "change_pct", "value": 3.26},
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
        ("Narx 9 500 000 so‘mga yetdi.", True),
        ("Narx 9,5 mln so‘m atrofida.", True),
        ("950 ta kuzatuv.", True),
        ("O‘sish 3,3 % bo‘ldi.", True),
        ("Narx 10 000 000 so‘m.", False),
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
        assert any("is not a" in r for r in rejected(raw, A))


def test_written_number_readings_and_precision() -> None:
    [n] = written_numbers("1,234")
    assert {r.value for r in n.readings} == {1.234, 1234.0}
    [m] = written_numbers("9,5 mln")
    assert [r.value for r in m.readings] == [9_500_000.0] and m.readings[0].precision == 50_000
    assert supported(m, NumberPool(plain=[9_540_000.0])) and not supported(m, NumberPool(plain=[9_560_000.0]))
    [full] = written_numbers("9 500 001")
    assert not supported(full, NumberPool(plain=[9_500_000.0]))  # written in full digits: read as exact
    [p] = written_numbers("narx 5 % ga tushdi")
    assert p.kind == "percent" and p.direction == "down"
    assert supported(p, NumberPool(percent=[-5.0])) and not supported(
        p, NumberPool(percent=[5.0], plain=[5.0])
    )
    [x] = written_numbers("1,5 marta oshdi")
    assert (
        x.kind == "multiple"
        and supported(x, NumberPool(multiple=[1.52]))
        and not supported(x, NumberPool(plain=[1.5]))
    )


def test_product_codes_are_not_numbers() -> None:
    text = "Shakar (TS-2), Avtobenzin A-92 va Dizel EVRO K-4 kotirovkalari."
    assert [n.text for n in written_numbers(text)] == []
    assert [n.text for n in written_numbers("Narx 5-hafta, 12-15 oralig‘ida")] == [
        "12",
        "15",
    ]  # a range is checked


def _series(n: int) -> Stored:
    prices = [9_000_000 + (i * 7_919_993) % 1_800_000 for i in range(n)]
    rows = [[f"2025-{1 + i // 28:02d}-{1 + i % 28:02d}", str(p), "E1"] for i, p in enumerate(prices)]
    facts = {"observations": {"name": "observations", "value": 10, "unit": "kuzatuv"}}
    return stored("res-long", rows=rows, row_count=n, facts=facts)


def _ok(text: str, *items: Stored, refs: list[str] | None = None) -> bool:
    raw = {
        "type": "summary",
        "text": text,
        "refs": [{"result_id": r} for r in (refs or [items[0].result_id])],
    }
    try:
        validate_block(raw, scope(*items))
    except BlockRejected:
        return False
    return True


def test_prices_inside_the_range_are_not_supported_by_magnitude_alone() -> None:
    long = _series(41)
    prices = [9_000_000 + i * (1_800_000 // 400) for i in range(400)]
    accepted = [p for p in prices if _ok(f"Narx {p:,} so‘m.".replace(",", " "), long)]
    assert len(accepted) <= 4  # only the column's first, last, min, max, mean or median
    values = [float(v) for v in long.values("price")]
    middle = values[17]
    assert middle not in (values[0], values[-1], min(values), max(values))
    cell = f"Narx {int(middle):,} so‘m.".replace(",", " ")
    assert not _ok(cell, long)
    cited = {"type": "summary", "text": cell, "refs": [{"result_id": "res-long", "path": "rows.17.price"}]}
    assert validate_block(cited, scope(long)).text == cell  # a cell is quotable when its path is cited


def test_a_count_never_supports_a_percentage_and_direction_must_match() -> None:
    long = _series(41)
    assert _ok("10 ta kuzatuv.", long) and not _ok("Narx 10 % ga oshdi.", long)
    assert _ok("Narx 3,3 % ga oshdi.", A) and not _ok("Narx 3,3 % ga tushdi.", A)
    assert _ok("Narx 3,3 % ga oshdi, lekin hajm kamaydi.", A)
    assert not _ok("Narx −3,3 % o‘zgardi.", A)
    assert not _ok("Narx o‘n besh foiz oshdi.", A)  # a percentage in words cannot be checked


def test_the_change_between_extremes_keeps_its_direction() -> None:
    # A falling series whose maximum comes first: 9 500 000 -> 8 600 000 is -9,47 %; the spread is +10,47 %.
    rows = [["2025-01-06", "9500000", "E1"], ["2025-01-13", "9100000", "E1"], ["2025-01-20", "8600000", "E1"]]
    falling = stored("res-fall", rows=rows, facts={})
    assert _ok("Narx 9,5 % ga tushdi.", falling)
    assert not _ok("Narx 10,5 % ga oshdi.", falling) and not _ok("Narx 9,5 % ga oshdi.", falling)
    rising = stored("res-rise", rows=list(reversed(rows)), facts={})
    assert _ok("Narx 10,5 % ga oshdi.", rising) and not _ok("Narx 10,5 % ga tushdi.", rising)


# ------------------------------------------------------------------------------------------------ one class per block


def test_numbers_need_refs_and_one_class_with_a_badge() -> None:
    observed = stored("res-obs", rows=[["2025-01-06", "9200000", "E1"]], facts={})
    synthetic = stored(
        "res-syn", provenance="synthetic_evaluation", rows=[["2025-01-06", "956792", "S-1"]], facts={}
    )
    mixed = "Bozor narxi 956 792 so‘m/t, kuzatilgan narx esa 9 200 000 so‘m/t"
    reasons = rejected({"type": "summary", "text": mixed}, observed, synthetic)
    assert any("needs a source" in r for r in reasons)
    reasons = rejected(
        {"type": "narrative", "text": mixed, "refs": [{"result_id": "res-obs"}]}, observed, synthetic
    )
    assert any("956 792" in r for r in reasons)
    assert rejected(
        {"type": "summary", "text": mixed, "refs": [{"result_id": "res-obs"}, {"result_id": "res-syn"}]},
        observed,
        synthetic,
    )
    block = validate_block(
        {"type": "summary", "text": "Kuzatilgan narx 9 200 000 so‘m/t.", "refs": [{"result_id": "res-obs"}]},
        scope(observed, synthetic),
    )
    assert block_provenance(block, scope(observed, synthetic)) == "observed_public"
    plain = validate_block({"type": "summary", "text": "Narx barqaror."}, scope(observed, synthetic))
    assert block_provenance(plain, scope(observed, synthetic)) is None  # states no data, so no badge


def test_tool_results_are_trimmed_by_whole_results_into_valid_json() -> None:
    wide = [
        stored(f"res-{i}", rows=[["2025-01-06", str(9_200_000 + j), "E" * 400] for j in range(30)], facts={})
        for i in range(12)
    ]
    text = tool_result_text(wide)
    assert len(text) <= MAX_SUMMARY_CHARS * 2
    payload = json.loads(text)
    assert payload["results"] and len(payload["results"]) + len(payload.get("omitted_results", [])) == 12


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
    assert resolve_path(A, "rows.2.price") == "9500000"
    assert aggregate(A, "price", "max") == "9500000"
    assert aggregate(A, "price", "first") == "9200000"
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
    assert float(block.value) == 9_500_000 and float(block.comparison_value) == 9_200_000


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


def test_replay_is_refused_at_production_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    import xray.settings
    from xray.modules.analyst import config

    class Prod:
        env = "prod"

    monkeypatch.setattr(xray.settings, "get_settings", lambda: Prod())
    monkeypatch.setenv("XRAY_ANALYST_REPLAY_DIR", "/tmp/replay")
    config.get_analyst_config.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="not allowed in production"):
            config.check_production_config()
    finally:
        config.get_analyst_config.cache_clear()
