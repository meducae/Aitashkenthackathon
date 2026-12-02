"""Analyst tool registry interface (README decision 2d).

A tool is a thin, typed, read-only wrapper over an analytics service. The registry is built per user and per request:
a tool is registered only when it is implemented, the user holds its permission and its data exists in the current
snapshot (`available`). Fiscal tools are therefore absent until authorized fiscal data is loaded, and
`get_analysis_limitations` names the missing prerequisite instead.

Execution order (enforced by the analyst loop, never by the model): complete tool_use block -> strict JSON schema ->
Pydantic `input_model` -> permission + dataset scope -> service call with `timeout_s` -> result tables stored as
analysis_results (row cap) -> compact summary (columns, row count, facts, result_ids; no raw rows) to the model."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

from pydantic import BaseModel

from xray.contracts.results import AnalyticResult

InputT = TypeVar("InputT", bound=BaseModel)


@dataclass(frozen=True)
class ToolContext:
    """What a tool may see: the caller, the current snapshot, the session state. Nothing else."""

    user_id: str
    permissions: frozenset[str]
    snapshot_id: str | None
    session_state: dict[str, Any]
    request_id: str | None = None
    extras: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ToolSpec(Generic[InputT]):
    name: str  # ^[a-z][a-z0-9_]{2,63}$, as sent to the model
    purpose: str  # one or two sentences for the model: when to use it and what it returns
    label_uz: str  # status line shown while it runs, e.g. "Tarixiy kuzatuvlar olinmoqda"
    input_model: type[InputT]  # strict: extra='forbid', bounded strings and lists
    permission: str
    dataset_scope: frozenset[str]  # dataset ids the tool can read
    # One AnalyticResult per data class: a tool that would mix classes (e.g. the dataset catalogue) returns a list.
    run: Callable[[ToolContext, InputT], AnalyticResult | list[AnalyticResult]]
    available: Callable[[ToolContext], bool] = lambda _ctx: True
    timeout_s: float = 20.0
    row_cap: int = 2000
    output_model: type[BaseModel] = AnalyticResult
    deep_stage: str | None = None  # which deep-mode checklist stage this tool can satisfy


DEEP_STAGES: tuple[tuple[str, str], ...] = (
    ("scope_coverage", "Qamrov va ma’lumot mavjudligi"),
    ("primary_calculation", "Asosiy hisob-kitob"),
    ("benchmark_control", "Taqqoslash va nazorat guruhi"),
    ("alternatives_context", "Muqobil izohlar va iqtisodiy kontekst"),
    ("sensitivity", "Sezgirlik: chiqarilgan yoki past sifatli yozuvlar bilan va ularsiz"),
    ("cross_source", "Boshqa manbalar bilan solishtirish"),
    ("limitations", "Cheklovlar"),
)
