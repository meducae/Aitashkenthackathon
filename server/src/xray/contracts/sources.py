"""Data-and-methodology models other screens compose: which snapshot is current ("data as of"), what each dataset in
it covers (calendar, files with sha256), how fresh each source is, and the lineage of one observation (drill-down from
any chart point to file, line and ingestion run).

Owner: session `data` (module `sources`). Endpoints (/api/v1), permission sources.read:
  GET /sources/snapshots                                list[SnapshotOut]
  GET /sources/datasets                                 list[DatasetInventoryOut]   (current snapshot)
  GET /sources/freshness                                list[FreshnessOut]
  GET /sources/lineage?dataset_id=&observation_id=      LineageOut                  (current snapshot)
Lineage shows the verbatim source row only where it is safe: registry rows through an allow-list of columns with
seller and buyer INNs replaced by the snapshot's codes; public CSV rows as published.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import Field

from xray.core.schemas import ApiModel, Provenance

FreshnessStatus = Literal["fresh", "stale", "static", "never"]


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
