"""Tool input schemas as the Messages API receives them, and strict-mode allocation within the documented limits
(20 strict tools, 24 optional and 16 union-typed parameters per request)."""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Annotated, Any, Literal

import pytest
from pydantic import BaseModel, ConfigDict, Field, create_model

from xray.contracts.blocks import BlockEnvelope
from xray.modules.analyst.tool_schema import (
    STRICT_MAX_TOOLS,
    SchemaError,
    allocate_strict,
    api_schema,
    define_tool,
    schema_cost,
    strict_compatible,
)


class Freq(StrEnum):
    week = "week"
    month = "month"


class Inner(BaseModel):
    model_config = ConfigDict(extra="forbid")
    column: str = Field(max_length=63, pattern=r"^[a-z][a-z0-9_]{0,62}$")


class Sample(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_key: list[str] = Field(default_factory=list, max_length=10)
    q: str | None = Field(default=None, max_length=120, description="Search text")
    date_from: date | None = None
    freq: Freq = Freq.week
    limit: int = Field(default=20, ge=1, le=100)
    inner: Inner


class WithMap(Sample):
    labels: dict[str, str] = Field(default_factory=dict)


class Cat(BaseModel):
    kind: Literal["cat"] = "cat"
    lives: int


class Dog(BaseModel):
    kind: Literal["dog"] = "dog"
    good: bool


class Pet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pet: Annotated[Cat | Dog, Field(discriminator="kind")]


class TreeNode(BaseModel):
    children: list[TreeNode] = Field(default_factory=list)


def _nodes(node: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        found.append(node)
        for value in node.values():
            found += _nodes(value)
    elif isinstance(node, list):
        for value in node:
            found += _nodes(value)
    return found


def test_api_schema_inlines_refs_and_closes_every_object() -> None:
    schema = api_schema(WithMap.model_json_schema())
    keys = {key for node in _nodes(schema) for key in node}
    assert not keys & {"$ref", "$defs", "title", "discriminator", "oneOf"}
    props = schema["properties"]
    assert schema["additionalProperties"] is False and schema["required"] == ["inner"]
    assert props["inner"]["additionalProperties"] is False
    assert props["inner"]["properties"]["column"] == {
        "type": "string",
        "maxLength": 63,
        "pattern": "^[a-z][a-z0-9_]{0,62}$",
    }
    assert props["q"] == {"type": "string", "maxLength": 120, "description": "Search text"}, (
        "null branch dropped"
    )
    assert props["date_from"] == {"type": "string", "format": "date"}
    assert props["freq"]["enum"] == ["week", "month"] and props["freq"]["default"] == "week"
    assert props["product_key"]["maxItems"] == 10
    assert props["labels"]["additionalProperties"] == {"type": "string"}, "typed maps keep their value schema"


def test_strict_schema_moves_unsupported_constraints_into_descriptions() -> None:
    strict = api_schema(Sample.model_json_schema(), strict=True)
    props = strict["properties"]
    assert "maxLength" not in props["q"] and "at most 120 characters" in props["q"]["description"]
    assert "minimum" not in props["limit"] and "maximum" not in props["limit"]
    assert "minimum 1" in props["limit"]["description"] and "maximum 100" in props["limit"]["description"]
    assert props["q"]["description"].startswith("Search text"), "the field's own text comes first"
    assert (
        "maxItems" not in props["product_key"] and "at most 10 items" in props["product_key"]["description"]
    )
    assert "pattern" not in props["inner"]["properties"]["column"], (
        "quantifier ranges are not sent in strict mode"
    )
    assert strict_compatible(strict)
    assert schema_cost(strict) == (5, 0)

    assert not strict_compatible(api_schema(WithMap.model_json_schema(), strict=True))
    assert define_tool("with_map", "x", WithMap).strict_schema is None
    assert define_tool("sample", "x", Sample).strict_schema is not None


def test_discriminated_unions_become_anyof_and_recursion_is_refused() -> None:
    schema = api_schema(Pet.model_json_schema())
    branches = schema["properties"]["pet"]["anyOf"]
    assert [b["properties"]["kind"]["const"] for b in branches] == ["cat", "dog"]
    assert all(b["additionalProperties"] is False for b in branches)
    assert schema_cost(schema) == (2, 1)
    with pytest.raises(SchemaError):
        api_schema(TreeNode.model_json_schema())


def test_the_block_envelope_converts_but_is_never_strict() -> None:
    tool = define_tool("emit_block", "Emit one validated answer block.", BlockEnvelope)
    branches = tool.input_schema["properties"]["block"]["anyOf"]
    assert len(branches) == 12
    assert tool.strict_schema is None, "chart filters (a typed map) and the band tuple cannot be strict"
    assert allocate_strict([tool])[0].strict is False


def _small_tool(index: int) -> Any:
    model = create_model(f"Small{index}", __config__=ConfigDict(extra="forbid"), dataset_id=(str, ...))
    return define_tool(f"tool_{index:02d}", "x", model)


def _wide_tool(index: int) -> Any:
    fields: dict[str, Any] = {f"p{i}": (int | None, None) for i in range(10)}
    model = create_model(f"Wide{index}", __config__=ConfigDict(extra="forbid"), **fields)
    return define_tool(f"wide_{index}", "x", model)


def test_strict_allocation_respects_the_documented_limits() -> None:
    small = allocate_strict([_small_tool(i) for i in range(25)])
    assert [t.strict for t in small] == [True] * STRICT_MAX_TOOLS + [False] * 5

    mixed = allocate_strict([_wide_tool(1), _wide_tool(2), _wide_tool(3), _small_tool(99)])
    assert [t.strict for t in mixed] == [True, True, False, True], (
        "10 + 10 optional fit in 24; a third does not"
    )
    assert schema_cost(mixed[0].strict_schema or {}) == (10, 0), "optional fields drop their null branch"

    assert not any(t.strict for t in allocate_strict([_small_tool(1)], enabled=False))


def test_to_param_sends_strict_only_with_the_strict_schema() -> None:
    strict, loose = allocate_strict(
        [define_tool("sample", "Sample tool.", Sample), define_tool("m", "x", WithMap)]
    )
    param = strict.to_param()
    assert param["strict"] is True and "maxLength" not in param["input_schema"]["properties"]["q"]
    assert param["name"] == "sample" and param["description"] == "Sample tool."
    loose_param = loose.to_param()
    assert "strict" not in loose_param and loose_param["input_schema"]["properties"]["q"]["maxLength"] == 120
    param["input_schema"]["properties"].clear()
    assert strict.to_param()["input_schema"]["properties"], "to_param returns a copy"
