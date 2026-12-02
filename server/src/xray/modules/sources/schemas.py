"""Typed response and request models of the /sources API (screen /manbalar: Data and Methodology)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import Field

from xray.core.schemas import ApiModel, JobRef, Provenance

Decision = Literal["accept", "accept_with_limitations", "reject", "keep_quarantined"]
FreshnessStatus = Literal["fresh", "stale", "static", "never"]


class DatasetBrief(ApiModel):
    dataset_id: str
    label: str
    observation_kind: str
    freq: str


class FileKindOut(ApiModel):
    kind: str
    format: str
    expected_columns: list[str]
    column_patterns: list[str]
    mapping_version: int | None = None


class RunBrief(ApiModel):
    id: str
    status: str
    mode: str
    started_at: datetime | None
    finished_at: datetime | None
    stats: dict[str, Any] = Field(default_factory=dict)


class FreshnessOut(ApiModel):
    source_id: str
    expected_cadence: str | None  # ISO 8601 duration (P1D, P7D, P1M) or "static"
    status: FreshnessStatus
    last_received_at: datetime | None  # newest file received
    last_success_at: datetime | None  # newest succeeded or partially succeeded run
    data_coverage_end: date | None  # newest observation in the current snapshot
    age_days: int | None  # days since the newest observation
    note: str | None = None


class SourceOut(ApiModel):
    id: str
    name: str
    kind: str  # file_bundle | http_public | upload_contract | authorized_api
    provenance: Provenance
    adapter: str
    adapter_version: str
    integration_state: str  # connected | manual_upload | awaiting_authorization | disabled | error
    integration_note: str | None
    description: str | None
    license: str | None
    homepage_url: str | None
    attribution: str | None
    datasets: list[DatasetBrief]
    file_kinds: list[FileKindOut]
    files_ingested: int
    files_rejected: int
    last_run: RunBrief | None
    freshness: FreshnessOut
    network_enabled: bool  # XRAY_ALLOW_NETWORK_SOURCES; refresh needs it


class SourceFileOut(ApiModel):
    id: str
    source_id: str
    original_name: str
    sha256: str
    bytes: int
    origin: str  # upload | fetch | registered_path
    origin_ref: str | None
    file_kind: str
    data_class: Provenance | None
    received_at: datetime
    status: str  # received | ingested | rejected
    row_count: int | None
    columns: list[str] | None


class IngestionRunOut(ApiModel):
    id: str
    source_id: str
    status: str  # queued | running | succeeded | partially_succeeded | failed | cancelled
    mode: str
    file_ids: list[str]
    stats: dict[str, Any]
    drift: dict[str, Any] | None
    error: dict[str, Any] | None
    error_count: int
    job_id: str | None
    triggered_by: str | None  # username
    started_at: datetime | None
    finished_at: datetime | None


class IngestionErrorOut(ApiModel):
    file_id: str | None
    record_ref: str | None  # the line (header = line 1) or record key
    code: str
    message: str
    excerpt: str | None


class SchemaMappingOut(ApiModel):
    file_kind: str
    version: int
    status: str
    expected_columns: list[str]


class IngestionRunDetail(IngestionRunOut):
    files: list[SourceFileOut]
    errors: list[IngestionErrorOut]
    errors_truncated: bool
    mapping: SchemaMappingOut | None


class UploadOut(ApiModel):
    file: SourceFileOut
    duplicate: bool  # the same bytes were already stored for this source: nothing changes
    job: JobRef | None  # source.ingest_file, when the file is new
    run_id: str | None  # the recorded no-op run, when the file is a duplicate


class CalendarBrief(ApiModel):
    calendar_id: str
    basis: str  # official_schedule | weekday_rule | observed_activity
    days: int
    trading_days: int


class DatasetFileOut(ApiModel):
    file_id: str
    name: str
    sha256: str
    bytes: int
    rows: int
    origin_ref: str | None


class DatasetInventoryOut(ApiModel):
    dataset_id: str
    source_id: str
    label: str
    data_class: Provenance
    observation_kind: str
    coverage_start: date | None
    coverage_end: date | None
    rows: int
    notes: list[str]
    calendar: CalendarBrief | None
    files: list[DatasetFileOut]
    snapshot_id: str


class QualityRuleOut(ApiModel):
    rule_id: str
    title: str
    classification: (
        str  # A verified_invalid | B suspicious | C legitimate_unusual | D incomplete | E unverified
    )
    severity: str
    excludes: bool
    violations: int
    note: str | None


class ColumnProfileOut(ApiModel):
    table_name: str
    column_name: str
    data_type: str
    non_null: int
    nulls: int
    distinct_count: int | None
    min_value: str | None
    max_value: str | None
    examples: list[Any] | None


class DatasetQualityOut(ApiModel):
    dataset_id: str
    data_class: Provenance
    snapshot_id: str
    rules: list[QualityRuleOut]
    reliability_states: dict[str, int]  # norm.deals or obs.price_observations reliability_state -> rows
    decisions: dict[str, int]  # analyst decision -> records
    missing_published_values: int  # ref.observations is_missing (e.g. SIAT zero cells)
    unmapped_series: int  # ref.series without a defensible product mapping (kept out of obs.*)
    profiles: list[ColumnProfileOut]


class QuarantineItemOut(ApiModel):
    dataset_id: str
    record_id: str
    rule_id: str
    classification: str | None
    detail: str | None
    resulting_state: str  # accepted | accepted_with_limitations | quarantined | rejected
    decision: str | None
    decision_at: datetime | None


class RecordDecisionIn(ApiModel):
    dataset_id: str
    record_id: str = Field(min_length=1, max_length=200)
    rule_id: str | None = Field(default=None, max_length=100)
    decision: Decision
    rationale: str = Field(min_length=5, max_length=2000)


class RecordDecisionOut(ApiModel):
    id: str
    dataset_id: str
    record_id: str
    rule_id: str | None
    decision: Decision
    rationale: str
    actor: str | None  # username
    supersedes_id: str | None
    at: datetime
    applies_from: str  # "next snapshot": decisions take effect when a snapshot is built


class LineageOut(ApiModel):
    dataset_id: str
    data_class: Provenance
    observation_id: str
    table: str
    obs_date: date
    entity_label: str
    product_key: str
    price_type: str | None
    value: str | None  # exact decimal as text
    unit_label: str | None
    reliability_state: str | None
    file: DatasetFileOut | None
    line: int
    ingestion_runs: list[RunBrief]
    raw: dict[str, str] | None  # the verbatim source row when it is safe to show (identities masked as codes)
    snapshot_id: str


class SnapshotOut(ApiModel):
    id: str
    status: str  # building | ready | failed | retired
    is_current: bool
    contract_version: str | None
    code_version: str
    created_at: datetime
    finished_at: datetime | None
    bytes: int | None
    seconds: float | None
    tables: dict[str, int]
    datasets: list[dict[str, Any]]
    error: dict[str, Any] | None
    created_by: str | None  # username
    job_id: str | None


class SnapshotBuildIn(ApiModel):
    promote: bool = True
