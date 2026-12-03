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

from pydantic import ConfigDict, Field, StringConstraints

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


ContextKind = Literal[
    "price_movement", "product", "region", "increase_episode", "dna_profile", "simulation_run"
]
_Id = Annotated[str, StringConstraints(min_length=1, max_length=120, pattern=r"^[\w.~:\-]+$")]


class AnalystContext(ApiModel):
    """Where a question is asked from (directive 11 §17): a view's selection, named with the terminal state keys
    (decision 62; `from`/`to` are date_from/date_to here). The server resolves it under the asking user's permissions
    before the model sees it, and refuses what does not resolve; the model gets the resolved labels, never this text."""

    model_config = ConfigDict(extra="forbid", from_attributes=True, populate_by_name=True)

    kind: ContextKind
    dataset_id: _Id | None = None
    product_key: _Id | None = None
    price_type: _Id | None = None
    region: Annotated[str, StringConstraints(pattern=r"^\d{4}$")] | None = None  # SOATO region code
    district: Annotated[str, StringConstraints(pattern=r"^\d{7}$")] | None = None  # SOATO district code
    entity: _Id | None = None
    event: (
        Annotated[str, StringConstraints(max_length=300, pattern=r"^(episode|signal|event):[\w.~:\-]+$")]
        | None
    ) = None
    run: _Id | None = None  # simulation run id
    range: Literal["1W", "1M", "3M", "6M", "1Y", "ALL"] | None = None
    date_from: date | None = None  # overrides range
    date_to: date | None = None


class ContextItem(ApiModel):
    key: str  # the AnalystContext field it resolves
    label_uz: str
    value: str


class ResolvedContext(ApiModel):
    """A context as the server resolved it: the chip, its labelled parts, the data class and the questions offered."""

    context: (
        AnalystContext  # normalised: a district sets its region; the period comes from range or the dates
    )
    title_uz: str
    items: list[ContextItem]
    data_class: str | None = None
    data_class_label_uz: str | None = None
    demo: bool = False  # README decision 53: a demo dataset carries the "Namuna maʼlumot" badge
    questions: list[str] = Field(default_factory=list)
    # the selection in the analyst tools' own argument names and values (entity_id, region_id as the snapshot's
    # region slug, date_from/date_to, baseline_run_id or scenario_run_id); what the model is told to use
    tool_args: dict[str, str] = Field(default_factory=dict)


class TurnCreate(ApiModel):
    text: Annotated[str, StringConstraints(min_length=1, max_length=4000)]
    mode: Mode = "standard"
    state: SessionState | None = None  # composer scope changes, merged into the session state
    selection: ChartSelection | None = None
    context: AnalystContext | None = None  # directive 11 §17: the view the question is asked from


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
    demo: bool = False  # README decision 53: computed over a generated demo dataset ("Namuna maʼlumot")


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
    demo: bool = False  # README decision 53: asks a demo dataset, offered only where no real one answers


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
