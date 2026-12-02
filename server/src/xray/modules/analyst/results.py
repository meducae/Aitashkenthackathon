"""Authoritative analysis results of the AI analyst (`ai.analysis_results`), owner-scoped.

A tool returns one or more `AnalyticResult`s; each of their tables becomes one stored result (result_id), and a
result without tables (an ineligible calculation) is stored once with no rows, so its facts, eligibility and reasons
stay citable. Blocks, charts and exports reference these rows by result_id, never by copied numbers.

`resolve_path` reads a value from a stored result for a `ResultRef.path` (blocks.v1):
  facts.<name>                                  a named fact
  rows.<index>.<column>                         one cell of the table
  column.<column>.<min|max|first|last|sum|mean|median>   an aggregate over the column's non-null numeric values

Every query filters by owner_id: one user's results are never visible to another."""

from __future__ import annotations

import json
import math
import statistics
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import Connection, select

from xray.contracts.analyst import StoredResult
from xray.contracts.results import AnalyticResult, ResultColumn, ResultTable, SourceRef
from xray.core.ids import uuid7
from xray.core.schemas import Eligibility
from xray.core.timeutil import utcnow
from xray.db.schema import ai

NUMERIC_TYPES = frozenset({"number", "integer", "decimal"})
AGGREGATES = ("min", "max", "first", "last", "sum", "mean", "median")
# Columns the lead adds to ai.analysis_results (requested 2026-12-02). Until the migration lands the same values are
# kept in the `method` JSONB under this key, and read back from there.
_META_KEY = "stored_meta"
_META_COLUMNS = ("kind", "title", "table_name", "dataset_label", "provenance", "eligibility", "tool_call_id")


@dataclass(frozen=True)
class Stored:
    """One stored result as the analyst loop and the validators use it."""

    result_id: str
    run_id: str | None
    tool: str
    kind: str
    title: str
    table: str | None
    dataset_id: str
    dataset_label: str
    provenance: str
    snapshot_id: str | None
    params: dict[str, Any]
    columns: list[ResultColumn]
    rows: list[list[Any]]
    row_count: int
    facts: dict[str, dict[str, Any]]
    source_refs: list[SourceRef]
    quality: dict[str, Any]
    method: dict[str, Any]
    eligibility: Eligibility
    created_at: datetime
    truncated: bool = False
    _index: dict[str, int] = field(default_factory=dict, repr=False, compare=False)

    def column_index(self, name: str) -> int | None:
        if not self._index:
            self._index.update({c.name: i for i, c in enumerate(self.columns)})
        return self._index.get(name)

    def column(self, name: str) -> ResultColumn | None:
        index = self.column_index(name)
        return self.columns[index] if index is not None else None

    def values(self, name: str) -> list[Any]:
        index = self.column_index(name)
        return [] if index is None else [row[index] for row in self.rows]

    def to_api(self) -> StoredResult:
        payload: dict[str, Any] = {
            "result_id": self.result_id,
            "tool": self.tool,
            "dataset_id": self.dataset_id,
            "dataset_label": self.dataset_label,
            "provenance": self.provenance,
            "snapshot_id": self.snapshot_id,
            "params": self.params,
            "columns": self.columns,
            "rows": self.rows,
            "row_count": self.row_count,
            "facts": self.facts,
            "source_refs": self.source_refs,
            "quality": self.quality,
            "method": self.method,
            "created_at": self.created_at,
        }
        extra = {
            "kind": self.kind,
            "title": self.title,
            "table": self.table,
            "eligibility": self.eligibility,
            "truncated": self.truncated,
        }
        # Fields the contract gains with the requested change; set only once StoredResult has them.
        payload.update({k: v for k, v in extra.items() if k in StoredResult.model_fields})
        return StoredResult.model_validate(payload)


# ------------------------------------------------------------------------------------------------- numbers


def as_number(value: Any) -> float | None:
    """A cell or fact as a float, or None. Decimal strings (exact money) parse; booleans are not numbers."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, str):
        try:
            parsed = Decimal(value.strip())
        except (InvalidOperation, ValueError):
            return None
        return float(parsed) if parsed.is_finite() else None
    return None


def _exact(value: Any) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return parsed if parsed.is_finite() else None


def aggregate(stored: Stored, column: str, agg: str) -> float | str | None:
    """An aggregate over a column's non-null numeric values. Sums of exact decimals stay exact (string)."""
    col = stored.column(column)
    if col is None or col.type not in NUMERIC_TYPES:
        return None
    raw = [v for v in stored.values(column) if as_number(v) is not None]
    if not raw:
        return None
    nums = [as_number(v) for v in raw]
    numbers = [n for n in nums if n is not None]
    if agg == "first":
        return _plain(raw[0], col)
    if agg == "last":
        return _plain(raw[-1], col)
    if agg == "min":
        return _plain(raw[min(range(len(numbers)), key=numbers.__getitem__)], col)
    if agg == "max":
        return _plain(raw[max(range(len(numbers)), key=numbers.__getitem__)], col)
    if agg == "sum":
        if col.type == "decimal":
            exact = [_exact(v) for v in raw]
            return format(sum((e for e in exact if e is not None), Decimal(0)), "f")
        total = sum(numbers)
        return int(total) if col.type == "integer" else total
    if agg == "mean":
        return statistics.fmean(numbers)
    if agg == "median":
        return float(statistics.median(numbers))
    return None


def _plain(value: Any, col: ResultColumn) -> float | str | None:
    if col.type == "decimal":
        exact = _exact(value)
        return format(exact, "f") if exact is not None else None
    number = as_number(value)
    if number is None:
        return None
    return int(number) if col.type == "integer" else number


class RefError(ValueError):
    pass


def resolve_path(stored: Stored, path: str) -> Any:
    """The value a ResultRef path names in a stored result. Raises RefError with the reason (sent to the model)."""
    parts = path.split(".")
    if parts[0] == "facts" and len(parts) == 2:
        fact = stored.facts.get(parts[1])
        if fact is None:
            raise RefError(f"the result has no fact '{parts[1]}'")
        return fact.get("value")
    if parts[0] == "rows" and len(parts) == 3:
        index = int(parts[1])
        col_index = stored.column_index(parts[2])
        if col_index is None:
            raise RefError(f"the result has no column '{parts[2]}'")
        if index >= len(stored.rows):
            raise RefError(f"the result has no row {index} (it has {len(stored.rows)} rows)")
        return stored.rows[index][col_index]
    if parts[0] == "column" and len(parts) == 3 and parts[2] in AGGREGATES:
        col = stored.column(parts[1])
        if col is None:
            raise RefError(f"the result has no column '{parts[1]}'")
        if col.type not in NUMERIC_TYPES:
            raise RefError(f"column '{parts[1]}' is not numeric")
        value = aggregate(stored, parts[1], parts[2])
        if value is None:
            raise RefError(f"column '{parts[1]}' has no numeric values")
        return value
    raise RefError(f"invalid path: {path}")


def candidate_numbers(stored: Stored) -> list[float]:
    """Every number a text may quote from this result: facts, numeric cells, column aggregates, counts."""
    out: list[float] = [float(stored.row_count), float(len(stored.rows))]
    for fact in stored.facts.values():
        number = as_number(fact.get("value"))
        if number is not None:
            out.append(number)
    for col in stored.columns:
        if col.type not in NUMERIC_TYPES:
            continue
        for value in stored.values(col.name):
            number = as_number(value)
            if number is not None:
                out.append(number)
        for agg in ("sum", "mean", "median"):
            number = as_number(aggregate(stored, col.name, agg))
            if number is not None:
                out.append(number)
    for key in ("eligible_observations", "excluded_observations"):
        number = as_number(stored.quality.get(key))
        if number is not None:
            out.append(number)
    for ref in stored.source_refs:
        out.append(float(ref.observation_count))
    return out


def method_numbers(stored: Stored) -> list[float]:
    """Numbers a methodology text may quote: method parameters and request parameters."""
    out: list[float] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, list | tuple):
            for item in value:
                walk(item)
        else:
            number = as_number(value)
            if number is not None:
                out.append(number)

    walk(stored.method.get("parameters", {}))
    walk(stored.params)
    return out


# ------------------------------------------------------------------------------------------------- storing


def _split(result: AnalyticResult, row_cap: int) -> list[tuple[ResultTable | None, str]]:
    if not result.tables:
        return [(None, result.title_uz)]
    return [(table, table.title_uz or result.title_uz) for table in result.tables]


def store_results(
    conn: Connection,
    *,
    owner_id: str,
    run_id: str | None,
    tool: str,
    tool_call_id: str | None,
    results: Sequence[AnalyticResult],
    row_cap: int,
) -> list[Stored]:
    """Insert every table of every result; returns the stored rows in order (primary table first)."""
    stored: list[Stored] = []
    has_columns = {name: name in ai.analysis_results.c for name in _META_COLUMNS}
    for result in results:
        facts = {f.name: f.model_dump(mode="json") for f in result.facts}
        source_refs = [ref.model_dump(mode="json") for ref in result.source_refs]
        quality = result.quality.model_dump(mode="json")
        eligibility = result.eligibility.model_dump(mode="json")
        for table, title in _split(result, row_cap):
            result_id = uuid7()
            columns = [c.model_dump(mode="json") for c in table.columns] if table else []
            rows = _json_rows(table.rows[:row_cap]) if table else []
            row_count = table.row_count if table else 0
            truncated = bool(table and (table.truncated or len(table.rows) > row_cap))
            meta = {
                "kind": result.kind,
                "title": title,
                "table_name": table.name if table else None,
                "dataset_label": result.context.dataset_label,
                "provenance": result.context.provenance.value,
                "eligibility": eligibility,
                "tool_call_id": tool_call_id,
                "truncated": truncated,
            }
            method = result.method.model_dump(mode="json")
            values: dict[str, Any] = {
                "id": result_id,
                "owner_id": uuid.UUID(owner_id),
                "run_id": uuid.UUID(run_id) if run_id else None,
                "tool": tool,
                "dataset_id": result.context.dataset_id,
                "snapshot_id": result.context.snapshot_id,
                "params": json.loads(json.dumps(result.params, default=str)),
                "columns": columns,
                "rows": rows,
                "row_count": row_count,
                "facts": facts,
                "source_refs": source_refs,
                "quality": quality,
            }
            if all(has_columns.values()):
                values.update({k: meta[k] for k in _META_COLUMNS if k != "tool_call_id"})
                values["tool_call_id"] = uuid.UUID(tool_call_id) if tool_call_id else None
                method = {**method, _META_KEY: {"truncated": truncated}}
            else:
                method = {**method, _META_KEY: meta}
            values["method"] = method
            conn.execute(ai.analysis_results.insert().values(**values))
            stored.append(_from_values(values, utcnow()))
    return stored


def _json_rows(rows: Iterable[Sequence[Any]]) -> list[list[Any]]:
    out: list[list[Any]] = []
    for row in rows:
        out.append([_json_cell(v) for v in row])
    return out


def _json_cell(value: Any) -> Any:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def _from_values(values: dict[str, Any], created_at: datetime) -> Stored:
    method = dict(values.get("method") or {})
    meta = dict(method.pop(_META_KEY, None) or {})

    def pick(name: str, default: Any = None) -> Any:
        value = values.get(name)
        return value if value not in (None, "") else meta.get(name, default)

    run_id = values.get("run_id")
    return Stored(
        result_id=str(values["id"]),
        run_id=str(run_id) if run_id else None,
        tool=str(values["tool"]),
        kind=str(pick("kind", "")),
        title=str(pick("title", "")),
        table=pick("table_name"),
        dataset_id=str(values["dataset_id"]),
        dataset_label=str(pick("dataset_label", values["dataset_id"])),
        provenance=str(pick("provenance", "")),
        snapshot_id=values.get("snapshot_id"),
        params=dict(values.get("params") or {}),
        columns=[ResultColumn.model_validate(c) for c in values.get("columns") or []],
        rows=[list(r) for r in values.get("rows") or []],
        row_count=int(values.get("row_count") or 0),
        facts=dict(values.get("facts") or {}),
        source_refs=[SourceRef.model_validate(r) for r in values.get("source_refs") or []],
        quality=dict(values.get("quality") or {}),
        method=method,
        eligibility=Eligibility.model_validate(pick("eligibility", {"eligible": True}) or {"eligible": True}),
        created_at=created_at,
        truncated=bool(meta.get("truncated", False)),
    )


def load_results(conn: Connection, owner_id: str, result_ids: Iterable[str]) -> dict[str, Stored]:
    """Owner-scoped lookup. Ids that are malformed, unknown or another user's are simply absent."""
    ids: list[uuid.UUID] = []
    for raw in result_ids:
        try:
            ids.append(uuid.UUID(str(raw)))
        except ValueError:
            continue
    if not ids:
        return {}
    rows = conn.execute(
        select(ai.analysis_results).where(
            ai.analysis_results.c.owner_id == uuid.UUID(owner_id), ai.analysis_results.c.id.in_(ids)
        )
    ).mappings()
    return {str(row["id"]): _from_values(dict(row), row["created_at"]) for row in rows}


def load_run_results(conn: Connection, owner_id: str, run_ids: Iterable[str]) -> list[Stored]:
    ids = [uuid.UUID(str(r)) for r in run_ids]
    if not ids:
        return []
    rows = conn.execute(
        select(ai.analysis_results)
        .where(ai.analysis_results.c.owner_id == uuid.UUID(owner_id), ai.analysis_results.c.run_id.in_(ids))
        .order_by(ai.analysis_results.c.id)
    ).mappings()
    return [_from_values(dict(row), row["created_at"]) for row in rows]
