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


# -------------------------------------------------------------------------- freshness (GET /sources/data-freshness)
class DatasetFreshnessOut(ApiModel):
    """How current one dataset of the current snapshot is, read from the snapshot only (meta.datasets, the obs
    tables, meta.dataset_publication, meta.source_file_receipts) and dated against `as_of` (today in Tashkent)."""

    dataset_id: str
    source_id: str
    label: str
    data_class: Provenance
    # README decision 53: a generated demo dataset (core.schemas.is_demo_dataset), so a screen can leave it out or
    # badge it without naming dataset ids. Never true for observed data or the organizer's sample.
    demo: bool = False
    rows: int
    freq: Literal["day", "week", "month", "quarter"] | None  # of the newest observation
    newest_obs_date: date | None  # the period start of the newest observation
    # When the newest observation became (or becomes) public: warehouse/asof.py over meta.dataset_publication.
    available_from: date | None
    retrospective_basis: (
        bool | None
    )  # True: available_from is a bound (lag lower bound or unknown), not a release
    publication_lag_days: int | None  # None: unknown, never 0
    lag_kind: (
        Literal["stated", "observed", "lower_bound", "unknown"] | None
    )  # None: snapshot before contract 2.4.0
    publication_basis: str | None
    newest_receipt_at: datetime | None  # newest stored file of the dataset; None: no file (or before 2.4.0)
    age_days: int | None  # as_of - newest_obs_date
    # The earliest date the next period can be public. None for daily series: the working or trading days ahead
    # are not known, so a gap is not judged.
    next_period_available_from: date | None
    overdue: bool | None  # as_of is past next_period_available_from: the next period should be public by now


class ClassFreshnessOut(ApiModel):
    data_class: Provenance
    datasets: int
    rows: int
    newest_obs_date: date | None
    newest_receipt_at: datetime | None
    overdue: int  # datasets of this class whose next period is overdue


class DataFreshnessOut(ApiModel):
    """Freshness per data class and dataset of the current snapshot (the Monitoring Center's KPI strip, /manbalar).
    GET /sources/freshness stays the per-source reading (received files, runs, expected cadence)."""

    snapshot_id: str
    contract_version: str | None
    built_at: datetime | None
    as_of: date  # today in Tashkent: the date ages and overdue periods are counted to
    classes: list[ClassFreshnessOut]  # one per data class present, never mixed
    datasets: list[DatasetFreshnessOut]


# ---------------------------------------------------------------- exchange coverage (GET /sources/exchange-coverage)
class ExchangeCoverageItemOut(ApiModel):
    product_id: str
    product_label: str
    # observed: exchange prices in the snapshot; listed_no_prices: active contracts on the newest complete uzex.uz
    # listing, no price stored; no_public_exchange_data: none on that listing under our name rules, no price stored.
    status: Literal["observed", "listed_no_prices", "no_public_exchange_data"]
    checked_on: date
    contracts_listed: int | None  # None: no complete listing stored (unknown, not 0)
    unmapped_listed: (
        int | None
    )  # listed contracts our name rules map to no product (the reading depends on them)
    observed_from: date | None
    observed_to: date | None
    datasets: list[str]
    note_uz: str


class ExchangeCoverageOut(ApiModel):
    snapshot_id: str
    data_class: Provenance  # observed_public: built from public exchange documents only
    supported: bool  # False: the snapshot predates contract 2.4.0 (no obs.exchange_coverage)
    items: list[ExchangeCoverageItemOut]
    # catalogue products with no row: no exchange price and no complete listing, so not checked (not "absent")
    not_checked: list[str]
