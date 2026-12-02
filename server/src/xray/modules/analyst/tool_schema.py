"""Tool definitions as the Messages API receives them.

`api_schema(model, strict=...)` turns a Pydantic input model into the tool `input_schema`: `$ref`s inlined, titles and
the OpenAPI `discriminator` dropped, `oneOf` written as `anyOf`, `additionalProperties: false` on every object, and the
null branch of an optional field dropped (the model omits the field instead of sending null). With `strict=True` the
keywords strict tool use rejects are removed and restated in the description, as the SDK helpers do. The server still
validates every input against the full Pydantic model, so a dropped constraint is never a dropped check.

Strict tool use (verified 2026-12-02, https://platform.claude.com/docs/en/build-with-claude/structured-outputs
#json-schema-limitations): supported are object/array/string/integer/number/boolean/null, enum and const, anyOf and
allOf, $ref/$defs, default, required, `additionalProperties: false`, the string formats in STRICT_FORMATS, minItems 0
or 1 and simple patterns. Unsupported: recursive schemas, oneOf, not, anyOf next to type/properties, minimum, maximum,
multipleOf, minLength, maxLength, other array constraints, backreferences and lookaround. Per request at most 20 strict
tools, 24 optional parameters and 16 union-typed parameters across all strict schemas; anything more returns 400.
`allocate_strict` stays inside those limits."""

from __future__ import annotations

import copy
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from pydantic import BaseModel

STRICT_MAX_TOOLS = 20
STRICT_MAX_OPTIONAL = 24
STRICT_MAX_UNIONS = 16
STRICT_FORMATS = frozenset(
    {"date-time", "time", "date", "duration", "email", "hostname", "uri", "ipv4", "ipv6", "uuid"}
)
_DROPPED = frozenset({"title", "discriminator", "examples", "$defs", "definitions", "$schema"})
_STRICT_UNSUPPORTED = {
    "minLength": "at least {} characters",
    "maxLength": "at most {} characters",
    "minimum": "minimum {}",
    "maximum": "maximum {}",
    "exclusiveMinimum": "greater than {}",
    "exclusiveMaximum": "less than {}",
    "multipleOf": "a multiple of {}",
    "maxItems": "at most {} items",
    "uniqueItems": "unique items: {}",
}
# Keywords strict mode cannot express at all: a schema containing one is sent without `strict`.
_STRICT_INCOMPATIBLE = frozenset(
    {
        "prefixItems",
        "patternProperties",
        "propertyNames",
        "contains",
        "if",
        "then",
        "else",
        "dependentRequired",
        "dependentSchemas",
        "unevaluatedProperties",
        "unevaluatedItems",
    }
)
_UNSAFE_PATTERN_PARTS = ("(?=", "(?!", "(?<=", "(?<!", "\\b", "\\B", "{")


class SchemaError(ValueError):
    pass


@dataclass(frozen=True)
class ToolDefinition:
    """One tool as sent to the model. `strict_schema` is None when the schema cannot be expressed in strict mode."""

    name: str
    description: str
    input_schema: dict[str, Any]
    strict_schema: dict[str, Any] | None = None
    strict: bool = False

    def to_param(self) -> dict[str, Any]:
        schema = self.strict_schema if self.strict and self.strict_schema is not None else self.input_schema
        param: dict[str, Any] = {
            "name": self.name,
            "description": self.description,
            "input_schema": copy.deepcopy(schema),
        }
        if self.strict:
            param["strict"] = True
        return param


def define_tool(name: str, description: str, model: type[BaseModel]) -> ToolDefinition:
    raw = model.model_json_schema()
    strict_schema: dict[str, Any] | None
    try:
        strict_schema = api_schema(raw, strict=True)
        if not strict_compatible(strict_schema):
            strict_schema = None
    except SchemaError:
        strict_schema = None
    return ToolDefinition(
        name=name, description=description, input_schema=api_schema(raw), strict_schema=strict_schema
    )


def api_schema(schema: Mapping[str, Any], *, strict: bool = False) -> dict[str, Any]:
    defs = dict(schema.get("$defs") or schema.get("definitions") or {})
    out = _convert(schema, defs, strict, ())
    if out.get("type") != "object":
        raise SchemaError("a tool input schema must be an object")
    return out


def _resolve(
    node: Mapping[str, Any], defs: Mapping[str, Any], stack: tuple[str, ...]
) -> tuple[dict[str, Any], tuple[str, ...]]:
    ref = node["$ref"]
    name = str(ref).rsplit("/", 1)[-1]
    if name in stack:
        raise SchemaError(f"recursive schema at {name}")
    if name not in defs:
        raise SchemaError(f"unresolved $ref {ref}")
    merged = {**defs[name], **{k: v for k, v in node.items() if k != "$ref"}}
    return merged, (*stack, name)


def _convert(
    node: Mapping[str, Any], defs: Mapping[str, Any], strict: bool, stack: tuple[str, ...]
) -> dict[str, Any]:
    if "$ref" in node:
        merged, stack = _resolve(node, defs, stack)
        return _convert(merged, defs, strict, stack)
    out: dict[str, Any] = {}
    notes: list[str] = []
    for key, value in node.items():
        if key in _DROPPED:
            continue
        if strict and key in _STRICT_UNSUPPORTED:
            notes.append(_STRICT_UNSUPPORTED[key].format(value))
            continue
        if strict and key == "minItems" and isinstance(value, int) and value > 1:
            notes.append(f"at least {value} items")
            continue
        if strict and key == "pattern" and any(part in str(value) for part in _UNSAFE_PATTERN_PARTS):
            notes.append(f"matching {value}")
            continue
        if strict and key == "format" and value not in STRICT_FORMATS:
            notes.append(f"format {value}")
            continue
        if key == "properties":
            out["properties"] = {
                prop: _convert(sub, defs, strict, stack) for prop, sub in dict(value).items()
            }
        elif key in ("items", "additionalProperties") and isinstance(value, Mapping):
            out[key] = _convert(value, defs, strict, stack)
        elif key in ("anyOf", "oneOf", "allOf"):
            out["allOf" if key == "allOf" else "anyOf"] = [_convert(s, defs, strict, stack) for s in value]
        elif key == "not":
            raise SchemaError("`not` is not supported in tool schemas")
        else:
            out[key] = copy.deepcopy(value)
    if out.get("type") == "object" or "properties" in out:
        out["type"] = "object"
        # A typed map (dict[str, X]) keeps its value schema; strict mode cannot express it (strict_compatible).
        typed_map = isinstance(out.get("additionalProperties"), Mapping) and "properties" not in out
        if not typed_map:
            out.setdefault("properties", {})
            out["additionalProperties"] = False
            required = set(out.get("required") or [])
            for prop, sub in out["properties"].items():
                if prop not in required:
                    out["properties"][prop] = _drop_null_branch(sub)
    if notes:
        text = "; ".join(notes)
        out["description"] = f"{out['description']} ({text})" if out.get("description") else f"({text})"
    return out


def _drop_null_branch(node: dict[str, Any]) -> dict[str, Any]:
    """`X | None = None` on an optional field becomes plain X: omitting the field means None."""
    branches = node.get("anyOf")
    if not isinstance(branches, list):
        return node
    kept = [b for b in branches if b != {"type": "null"}]
    if len(kept) == len(branches):
        return node
    rest = {k: v for k, v in node.items() if k != "anyOf"}
    if rest.get("default", 0) is None:
        rest.pop("default")
    if len(kept) == 1:
        merged = {**kept[0], **rest}
        inner, outer = kept[0].get("description"), rest.get("description")
        if inner and outer and inner != outer:
            merged["description"] = f"{outer} {inner}"  # the field's text, then the branch's constraint notes
        return merged
    return {**rest, "anyOf": kept}


def _schema_nodes(node: Any) -> Iterator[Mapping[str, Any]]:
    """Every subschema, following schema structure only (never `properties` maps, enums or defaults as schemas)."""
    if not isinstance(node, Mapping):
        return
    yield node
    properties = node.get("properties")
    if isinstance(properties, Mapping):
        for sub in properties.values():
            yield from _schema_nodes(sub)
    for key in ("items", "additionalProperties", "not", "contains", "if", "then", "else"):
        yield from _schema_nodes(node.get(key))
    for key in ("anyOf", "oneOf", "allOf", "prefixItems"):
        branches = node.get(key)
        if isinstance(branches, list):
            for sub in branches:
                yield from _schema_nodes(sub)


def strict_compatible(schema: Mapping[str, Any]) -> bool:
    for node in _schema_nodes(schema):
        if any(key in node for key in _STRICT_UNSUPPORTED) or "oneOf" in node or "not" in node:
            return False
        if any(key in node for key in _STRICT_INCOMPATIBLE):
            return False
        if "anyOf" in node and ("type" in node or "properties" in node):
            return False
        if node.get("type") == "object" and node.get("additionalProperties") is not False:
            return False
        if isinstance(node.get("minItems"), int) and node["minItems"] > 1:
            return False
        if "format" in node and isinstance(node["format"], str) and node["format"] not in STRICT_FORMATS:
            return False
    return True


def schema_cost(schema: Mapping[str, Any]) -> tuple[int, int]:
    """(optional parameters, union-typed parameters) as the strict-mode limits count them."""
    optional = unions = 0
    for node in _schema_nodes(schema):
        properties = node.get("properties")
        if not isinstance(properties, Mapping):
            continue
        required = set(node.get("required") or [])
        for name, sub in properties.items():
            if name not in required:
                optional += 1
            if isinstance(sub, Mapping) and ("anyOf" in sub or isinstance(sub.get("type"), list)):
                unions += 1
    return optional, unions


def allocate_strict(tools: Sequence[ToolDefinition], *, enabled: bool = True) -> list[ToolDefinition]:
    """Mark tools strict in the given priority order while the request stays within the documented limits."""
    count = optional = unions = 0
    out: list[ToolDefinition] = []
    for tool in tools:
        if not enabled or tool.strict_schema is None:
            out.append(replace(tool, strict=False))
            continue
        cost_optional, cost_unions = schema_cost(tool.strict_schema)
        fits = (
            count < STRICT_MAX_TOOLS
            and optional + cost_optional <= STRICT_MAX_OPTIONAL
            and unions + cost_unions <= STRICT_MAX_UNIONS
        )
        if fits:
            count += 1
            optional += cost_optional
            unions += cost_unions
        out.append(replace(tool, strict=fits))
    return out
