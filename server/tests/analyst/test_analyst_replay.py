"""The replay provider's lookup placeholder: a scripted run reads a key off the catalogue result it was shown, as a
model does, so the real-stack script survives a rebuilt snapshot with new product keys."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from test_analyst_validation import stored

from xray.contracts.results import ColumnRole, ColumnType, ResultColumn
from xray.modules.analyst.prompt import EDGE_ROWS, MAX_ROWS_INLINE, tool_result_text
from xray.modules.analyst.replay import Fixture, ReplayError, _substitute, lookup
from xray.modules.analyst.results import Stored

REAL_STACK = Path(__file__).parent / "fixtures" / "real_stack" / "weekly_quote.json"

CATALOGUE_COLUMNS = [
    ResultColumn(name=name, type=ColumnType.string, role=ColumnRole.dimension, label_uz=label)
    for name, label in (
        ("dataset_id", "To‘plam"),
        ("product_key", "Mahsulot kaliti"),
        ("label", "Mahsulot"),
        ("spec_label", "Tavsif"),
    )
]
WEEKLY_SUGAR = ["uzex_weekly_quotes", "sugar~ee79ebe7", "Shakar (TS-2 toifali)", "Shakar (TS-2 toifali)"]
RETAIL_SUGAR = ["siat_retail_prices", "sugar~0a1b2c3d", "Shakar", None]
WEEKLY_FLOUR = ["uzex_weekly_quotes", "flour~44556677", "Un (1-nav)", None]


def catalogue(rows: list[list[Any]], result_id: str = "cat-1") -> Stored:
    return stored(
        result_id,
        columns=CATALOGUE_COLUMNS,
        rows=rows,
        tool="list_available_datasets",
        kind="analyst.dataset_catalog",
        table="products",
    )


def request(*calls: Sequence[Stored], failed: Sequence[Stored] = ()) -> dict[str, Any]:
    """A Messages API request after these tool calls, their results in the text the model receives."""
    parts = [
        {"type": "tool_result", "tool_use_id": f"ok{i}", "content": tool_result_text(list(results))}
        for i, results in enumerate(calls)
    ]
    parts += [
        {"type": "tool_result", "tool_use_id": f"err{i}", "content": tool_result_text([s]), "is_error": True}
        for i, s in enumerate(failed)
    ]
    return {
        "messages": [
            {"role": "user", "content": "Shakar narxi qanday o‘zgardi?"},
            {"role": "user", "content": parts},
        ]
    }


def test_lookup_reads_the_key_of_the_row_that_has_every_term() -> None:
    params = request([catalogue([RETAIL_SUGAR, WEEKLY_FLOUR, WEEKLY_SUGAR])])
    assert lookup(params, "product_key", ["uzex_weekly_quotes", "TS-2"]) == "sugar~ee79ebe7"
    assert (
        lookup(params, "product_key", ["SIAT_RETAIL_PRICES", "shakar"]) == "sugar~0a1b2c3d"
    )  # case-insensitive
    assert lookup(params, "product_key", ["uzex_weekly_quotes"]) == "flour~44556677"  # the first matching row
    assert lookup(params, "product_key", ["uzex_weekly_quotes", "guruch"]) is None
    assert lookup(params, "unit", ["uzex_weekly_quotes"]) is None  # no such column


def test_lookup_reads_the_edge_rows_of_a_long_result_and_skips_failed_calls() -> None:
    filler = [
        ["uzex_weekly_quotes", f"item~{i:08x}", f"Mahsulot {i}", None] for i in range(MAX_ROWS_INLINE + 5)
    ]
    long = catalogue([*filler, WEEKLY_SUGAR])
    summary = json.loads(tool_result_text([long]))["results"][0]
    assert "rows" not in summary and summary["last_rows"][-1] == WEEKLY_SUGAR  # what the model sees of it
    assert lookup(request([long]), "product_key", ["TS-2"]) == "sugar~ee79ebe7"

    hidden = catalogue([*filler[: EDGE_ROWS + 1], WEEKLY_SUGAR, *filler[EDGE_ROWS + 1 :]])
    assert lookup(request([hidden]), "product_key", ["TS-2"]) is None  # a row the model was not shown

    failed_only = request(failed=[catalogue([WEEKLY_SUGAR], "cat-err")])
    assert lookup(failed_only, "product_key", ["TS-2"]) is None


def test_the_placeholder_fills_a_tool_input_and_a_miss_fails_loudly() -> None:
    params = request([catalogue([WEEKLY_FLOUR, WEEKLY_SUGAR])])
    tool_input = {
        "dataset_id": "uzex_weekly_quotes",
        "product_key": "{{lookup:product_key:uzex_weekly_quotes:TS-2}}",
        "keys": ["{{lookup:product_key:uzex_weekly_quotes:1-nav}}"],
        "freq": "week",
    }
    assert _substitute(tool_input, params) == {
        "dataset_id": "uzex_weekly_quotes",
        "product_key": "sugar~ee79ebe7",
        "keys": ["flour~44556677"],
        "freq": "week",
    }
    with pytest.raises(ReplayError, match="matches no row"):
        _substitute({"product_key": "{{lookup:product_key:uzex_weekly_quotes:guruch}}"}, params)


def test_the_real_stack_script_reads_its_product_key_at_run_time() -> None:
    text = REAL_STACK.read_text(encoding="utf-8")
    assert not re.search(r'"[a-z_]+~[0-9a-f]{8}"', text)  # no product key written into the script
    script = Fixture.load(REAL_STACK)
    calls = [c for r in script.responses for c in r["content"] if c.get("type") == "tool_use"]
    series = next(c for c in calls if c["name"] == "get_observed_price_series")
    params = request([catalogue([RETAIL_SUGAR, WEEKLY_SUGAR])])
    assert _substitute(series["input"], params)["product_key"] == "sugar~ee79ebe7"
