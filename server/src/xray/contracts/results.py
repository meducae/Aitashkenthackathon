"""The unit of analytical output: `AnalyticResult`.

Every analytics service returns one. The dashboard REST endpoints return it as JSON; the AI analyst stores each of its
tables as an `ai.analysis_results` row (result_id) and lets charts, tables and key metrics reference those rows. So the
dashboard and the analyst render the same numbers from the same service, and a chart never carries copied values.

Rules:
  * Tables are row-major with typed columns. Dates are ISO strings; exact money is a decimal string; statistical
    values are numbers (float/int) or null. NaN and infinity are never emitted (null instead).
  * `facts` are named scalars an answer may quote; each has a unit. Exact money facts set exact=True.
  * `eligibility` says whether the method's prerequisites held. When they do not, tables may be empty and the reasons
    are listed; a service never returns a number it could not defensibly compute.
  * `source_refs` make the result reproducible: dataset, snapshot, observation ids (capped), filters, method version.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Any

from pydantic import Field, StringConstraints

from xray.core.schemas import ApiModel, DataContext, Eligibility, Provenance

ColumnName = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,62}$")]

MAX_INLINE_ROWS = 5000  # larger tables go to the object store
MAX_OBSERVATION_IDS = 500  # per SourceRef; observation_count always gives the full number


class ColumnType(StrEnum):
    date = "date"
    datetime = "datetime"
    number = "number"
    integer = "integer"
    decimal = "decimal"  # exact money as a string
    string = "string"
    boolean = "boolean"


class ColumnRole(StrEnum):
    dimension = "dimension"  # x axis, category, group
    measure = "measure"  # a value that can be plotted
    identifier = "identifier"  # seller INN, deal id, product key
    annotation = "annotation"  # flags, notes, reasons


class ResultColumn(ApiModel):
    name: ColumnName
    type: ColumnType
    role: ColumnRole
    label_uz: str
    unit: str | None = None  # "so‘m/t", "%", "t", "bitim", "foiz punkti"
    currency: str | None = None  # "UZS" when the column is money
    description: str | None = None


class ResultTable(ApiModel):
    name: ColumnName
    title_uz: str
    columns: list[ResultColumn]
    rows: list[list[Any]]
    row_count: int  # rows in the full result (rows may be truncated to the row cap)
    truncated: bool = False


class Fact(ApiModel):
    name: ColumnName
    label_uz: str
    value: float | int | str | bool | None
    unit: str | None = None
    exact: bool = False  # True when value is an exact decimal string (money)
    note: str | None = None


class SourceFileRef(ApiModel):
    file_id: str
    name: str
    sha256: str


class SourceRef(ApiModel):
    dataset_id: str
    provenance: Provenance
    snapshot_id: str | None = None
    table: str | None = None  # e.g. norm.deals
    observation_ids: list[str] = Field(default_factory=list, max_length=MAX_OBSERVATION_IDS)
    observation_count: int = 0
    observation_ids_truncated: bool = False  # True when observation_ids lists fewer than observation_count
    period_start: date | None = None
    period_end: date | None = None
    filters: dict[str, Any] = Field(default_factory=dict)
    method_id: str | None = None
    method_version: str | None = None
    source_files: list[SourceFileRef] = Field(default_factory=list)


class QualityReport(ApiModel):
    eligible_observations: int = 0
    excluded_observations: int = 0
    exclusion_reasons: dict[str, int] = Field(default_factory=dict)  # reason code -> count
    coverage: dict[str, Any] = Field(default_factory=dict)  # e.g. sellers_with_pairs / sellers_expected
    limitations: list[str] = Field(default_factory=list)  # Uzbek, shown to the user
    warnings: list[str] = Field(default_factory=list)


class MethodInfo(ApiModel):
    method_id: str
    version: str
    description_uz: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    requirements: dict[str, str] = Field(default_factory=dict)  # prerequisite -> Uzbek explanation


class AnalyticResult(ApiModel):
    kind: str  # e.g. market.price_history, screening.sync_events
    title_uz: str
    context: DataContext
    params: dict[str, Any]
    eligibility: Eligibility
    tables: list[ResultTable] = Field(default_factory=list)  # the primary table first
    facts: list[Fact] = Field(default_factory=list)
    quality: QualityReport = Field(default_factory=QualityReport)
    method: MethodInfo
    source_refs: list[SourceRef] = Field(default_factory=list)
    computed_at: datetime

    def table(self, name: str) -> ResultTable:
        for table in self.tables:
            if table.name == name:
                return table
        raise KeyError(name)

    def fact(self, name: str) -> Fact:
        for fact in self.facts:
            if fact.name == name:
                return fact
        raise KeyError(name)
