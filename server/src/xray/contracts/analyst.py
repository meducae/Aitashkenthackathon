"""AI analyst API models: sessions, turns, runs and the SSE event stream (docs/directives/03 + README decisions).

Endpoints (all under /api/v1/analyst, owner-scoped, permission `ai.use`):
  POST   /sessions                       create            -> SessionOut
  GET    /sessions?q=&limit=&offset=     list / search     -> Page[SessionSummary]
  GET    /sessions/{id}                  get with turns    -> SessionDetail
  DELETE /sessions/{id}                  soft delete       -> 204
  PATCH  /sessions/{id}                  title/state       -> SessionOut
  POST   /sessions/{id}/turns            ask               -> text/event-stream of RunEvent
  POST   /runs/{id}/cancel               cancel            -> RunOut
  GET    /runs/{id}                      run with usage    -> RunOut
  GET    /runs/{id}/export?format=csv|json|html            -> file (blocks + result tables + sources)
  GET    /results/{result_id}            authorised data   -> StoredResult
  GET    /status                         provider config   -> AnalystStatus
  GET    /suggestions                    from real coverage-> list[Suggestion]

SSE: `event: <type>` + `data: <json>`; ids are per-run sequence numbers. Durations are measured on the server;
no event is emitted for an operation that did not run."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import Field, StringConstraints

from xray.contracts.blocks import Block
from xray.contracts.results import ResultColumn, SourceRef
from xray.core.schemas import ApiModel, Eligibility

Mode = Literal["standard", "deep"]
MarketType = Literal["exchange_wholesale", "retail", "fiscal_retail", "reference_statistics"]


class SessionState(ApiModel):
    """Structured context a follow-up question inherits unless the user changes it."""

    dataset_id: str | None = None
    product_keys: list[str] = Field(default_factory=list, max_length=10)
    market_type: MarketType | None = None
    region_ids: list[str] = Field(default_factory=list, max_length=14)
    period_start: date | None = None
    period_end: date | None = None
    seller_inns: list[str] = Field(default_factory=list, max_length=50)
    reliability: Literal["eligible", "all"] = "eligible"
    language: Literal["uz", "uz-Cyrl", "ru", "en"] = "uz"


class SessionCreate(ApiModel):
    title: str | None = Field(default=None, max_length=160)
    state: SessionState = Field(default_factory=SessionState)


class SessionPatch(ApiModel):
    title: str | None = Field(default=None, max_length=160)
    state: SessionState | None = None


class SessionSummary(ApiModel):
    id: str
    title: str
    dataset_id: str | None
    product_labels: list[str] = Field(default_factory=list)
    turn_count: int
    created_at: datetime
    updated_at: datetime


class SessionOut(ApiModel):
    id: str
    title: str
    state: SessionState
    created_at: datetime
    updated_at: datetime


class TurnOut(ApiModel):
    id: str
    seq: int
    role: Literal["user", "assistant"]
    text: str | None = None
    blocks: list[Block] = Field(default_factory=list)
    context: dict[str, Any] = Field(default_factory=dict)
    mode: Mode | None = None
    model: str | None = None
    run_id: str | None = None
    created_at: datetime


class SessionDetail(SessionOut):
    turns: list[TurnOut]


class ChartSelection(ApiModel):
    """A chart point or range the user selected, sent with a follow-up action."""

    result_id: str
    x: str | None = None
    x_end: str | None = None
    series: str | None = None
    action: Literal[
        "explain_movement",
        "compare_previous_period",
        "inspect_sellers",
        "show_observations",
        "check_quality",
        "investigate_anomaly",
        "custom",
    ] = "custom"


class TurnCreate(ApiModel):
    text: Annotated[str, StringConstraints(min_length=1, max_length=4000)]
    mode: Mode = "standard"
    state: SessionState | None = None  # composer scope changes, merged into the session state
    selection: ChartSelection | None = None


class Usage(ApiModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    estimated_cost_usd: float = 0.0


class RunOut(ApiModel):
    id: str
    session_id: str
    turn_id: str
    mode: Mode
    model: str
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    started_at: datetime | None
    first_output_at: datetime | None
    finished_at: datetime | None
    tool_call_count: int
    usage: Usage
    error_category: str | None = None
    error_detail: str | None = None
    cancel_reason: str | None = None
    stages: dict[str, Any] = Field(default_factory=dict)


class StoredResult(ApiModel):
    result_id: str
    tool: str
    dataset_id: str
    dataset_label: str
    provenance: str
    snapshot_id: str | None
    params: dict[str, Any]
    columns: list[ResultColumn]
    rows: list[list[Any]]
    row_count: int
    facts: dict[str, Any]
    source_refs: list[SourceRef]
    quality: dict[str, Any]
    method: dict[str, Any]
    created_at: datetime
    # Since migration 0005 (empty for results stored before it):
    kind: str = ""
    title: str = ""
    table: str | None = None  # the ResultTable this row stores; None when the result has no tables
    eligibility: Eligibility | None = None
    truncated: bool = False  # rows cut to the inline cap; row_count counts all


class AnalystStatus(ApiModel):
    configured: bool
    provider: Literal["anthropic"] = "anthropic"
    models: dict[str, str]  # standard / deep / fast -> model id
    models_verified: bool  # True once models.list confirmed the ids with the configured key
    missing: list[str] = Field(default_factory=list)  # e.g. ["ANTHROPIC_API_KEY"]
    daily_token_budget: int
    used_tokens_today: int


class Suggestion(ApiModel):
    label: str
    question: str
    state: SessionState
    requires: list[str] = Field(default_factory=list)  # unmet prerequisites, empty when answerable


# ---------------------------------------------------------------------------------------------------- SSE events


class RunStarted(ApiModel):
    type: Literal["run.started"] = "run.started"
    run_id: str
    turn_id: str
    mode: Mode
    model: str
    started_at: datetime


class ToolStarted(ApiModel):
    type: Literal["tool.started"] = "tool.started"
    run_id: str
    call_id: str
    seq: int
    tool: str
    label_uz: str
    started_at: datetime


class ToolFinished(ApiModel):
    type: Literal["tool.finished"] = "tool.finished"
    run_id: str
    call_id: str
    seq: int
    tool: str
    status: Literal["succeeded", "failed", "rejected", "timeout", "cancelled"]
    finished_at: datetime
    duration_ms: int
    result_ids: list[str] = Field(default_factory=list)
    row_count: int | None = None
    message_uz: str | None = None


class BlockEvent(ApiModel):
    type: Literal["block"] = "block"
    run_id: str
    seq: int
    block: Block


class RunFinished(ApiModel):
    type: Literal["run.finished"] = "run.finished"
    run_id: str
    finished_at: datetime
    duration_ms: int
    time_to_first_output_ms: int | None
    tool_call_count: int
    usage: Usage


class RunFailed(ApiModel):
    type: Literal["run.failed"] = "run.failed"
    run_id: str
    error_category: str
    message_uz: str
    finished_at: datetime


class RunCancelled(ApiModel):
    type: Literal["run.cancelled"] = "run.cancelled"
    run_id: str
    reason: str
    finished_at: datetime


RunEvent = Annotated[
    RunStarted | ToolStarted | ToolFinished | BlockEvent | RunFinished | RunFailed | RunCancelled,
    Field(discriminator="type"),
]
