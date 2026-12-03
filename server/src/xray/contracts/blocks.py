"""Analyst response block protocol, version blocks.v1 (docs/directives/03, structured_response_contract).

An assistant answer is an ordered list of blocks, never free markdown. Claude emits each block through the
`emit_block` tool; the server validates it before persisting and pushing it over SSE:

  * every `result_id` exists, belongs to the run's owner and every referenced column exists;
  * `key_metric.value` is resolved by the server from `ref` (the model's value, if any, is discarded);
  * numbers written in `text` fields must match a number in the block's referenced results within tolerance
    (relative 0.5 %, or the displayed precision); four-digit years and numbers inside dates are exempt;
  * text is plain: no HTML, no markdown links or images; the web renders it as text nodes only.

A failed block returns to the model as a tool error with the reasons (bounded retries)."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from xray.contracts.charts import ChartDescriptor
from xray.contracts.results import ColumnName, SourceRef
from xray.core.schemas import ApiModel

BLOCK_PROTOCOL = "blocks.v1"

PlainText = Annotated[str, StringConstraints(min_length=1, max_length=4000)]
ShortText = Annotated[str, StringConstraints(min_length=1, max_length=200)]
# facts.<name> | rows.<index>.<column> | column.<column>.<min|max|first|last|sum|mean|median>
RefPath = Annotated[
    str,
    StringConstraints(
        pattern=r"^(facts\.[a-z][a-z0-9_]{0,62}|rows\.\d{1,5}\.[a-z][a-z0-9_]{0,62}|column\.[a-z][a-z0-9_]{0,62}\.(min|max|first|last|sum|mean|median))$"
    ),
]


class ResultRef(ApiModel):
    result_id: str
    path: RefPath | None = None


class ValueFormat(StrEnum):
    number = "number"
    integer = "integer"
    percent = "percent"  # value is already in percent units
    percent_points = "percent_points"
    money = "money"


class SummaryBlock(ApiModel):
    type: Literal["summary"] = "summary"
    text: PlainText
    refs: list[ResultRef] = Field(default_factory=list)


class NarrativeBlock(ApiModel):
    type: Literal["narrative"] = "narrative"
    text: PlainText
    refs: list[ResultRef] = Field(default_factory=list)


class KeyMetricBlock(ApiModel):
    type: Literal["key_metric"] = "key_metric"
    label: ShortText
    ref: ResultRef  # path is required for key metrics (validated server-side)
    format: ValueFormat = ValueFormat.number
    unit: str | None = None
    comparison: ResultRef | None = None
    comparison_label: str | None = None
    # Resolved by the server from `ref` / `comparison`; never trusted from the model.
    value: float | int | str | None = None
    comparison_value: float | int | str | None = None
    # Directive 11 §20, resolved by the server: the cited results' data-quality limitations and warnings, shown beside
    # the number (unit, scale, coverage, synthetic contamination); never from the model.
    quality_notes: list[str] = Field(default_factory=list)


class FindingBlock(ApiModel):
    type: Literal["finding"] = "finding"
    title: ShortText
    text: PlainText
    significance: Literal["info", "notable", "significant"] = "info"
    # observed_fact | calculated_finding | plausible_interpretation | unresolved_hypothesis | missing_evidence
    epistemic_status: Literal[
        "observed_fact",
        "calculated_finding",
        "plausible_interpretation",
        "unresolved_hypothesis",
        "missing_evidence",
    ]
    refs: list[ResultRef] = Field(min_length=1)


class ChartBlock(ApiModel):
    type: Literal["chart"] = "chart"
    chart: ChartDescriptor


class DataTableBlock(ApiModel):
    type: Literal["data_table"] = "data_table"
    title: ShortText
    result_id: str
    table: ColumnName | None = None
    columns: list[ColumnName] = Field(min_length=1, max_length=12)
    max_rows: int = Field(default=20, ge=1, le=200)
    sort_by: ColumnName | None = None
    sort_desc: bool = False


class EvidenceBlock(ApiModel):
    type: Literal["evidence"] = "evidence"
    title: ShortText | None = None
    refs: list[ResultRef] = Field(min_length=1)
    # Filled by the server from the referenced results.
    sources: list[SourceRef] = Field(default_factory=list)


class MethodologyBlock(ApiModel):
    type: Literal["methodology"] = "methodology"
    text: PlainText
    method_ids: list[str] = Field(default_factory=list)


class LimitationBlock(ApiModel):
    type: Literal["limitation"] = "limitation"
    text: PlainText
    missing_prerequisite: str | None = None
    severity: Literal["info", "material", "blocking"] = "info"


class FactorStatus(StrEnum):
    tested = "tested"
    supported = "supported"
    unavailable = "unavailable"
    unresolved = "unresolved"
    rejected = "rejected"


class ContextFactor(ApiModel):
    factor: ShortText  # e.g. exchange_rate, seasonality, common_market_shock, retail_benchmark
    status: FactorStatus
    text: PlainText
    refs: list[ResultRef] = Field(default_factory=list)


class EconomicContextBlock(ApiModel):
    type: Literal["economic_context"] = "economic_context"
    factors: list[ContextFactor] = Field(min_length=1, max_length=12)


class AlternativeExplanationBlock(ApiModel):
    type: Literal["alternative_explanation"] = "alternative_explanation"
    factor: ShortText
    status: FactorStatus
    text: PlainText
    refs: list[ResultRef] = Field(default_factory=list)


class FollowUpAction(ApiModel):
    label: ShortText
    question: PlainText
    context: dict[str, str] = Field(default_factory=dict)


class FollowUpBlock(ApiModel):
    type: Literal["follow_up"] = "follow_up"
    actions: list[FollowUpAction] = Field(min_length=1, max_length=6)


Block = Annotated[
    SummaryBlock
    | NarrativeBlock
    | KeyMetricBlock
    | FindingBlock
    | ChartBlock
    | DataTableBlock
    | EvidenceBlock
    | MethodologyBlock
    | LimitationBlock
    | EconomicContextBlock
    | AlternativeExplanationBlock
    | FollowUpBlock,
    Field(discriminator="type"),
]


class BlockEnvelope(ApiModel):
    """What `emit_block` receives and what the API stores and streams."""

    protocol_version: Literal["blocks.v1"] = "blocks.v1"
    block: Block
