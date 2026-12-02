"""Chart descriptor, protocol chart.v1 (docs/directives/03, generative_analytics_and_chart_rendering).

A descriptor says *how* to draw a stored result; it never contains the numbers. It references one result
(`query_result_id`) and names its columns. The server validates that the result exists and belongs to the user, that
every named column exists with a type the chart type accepts, and that annotations point at x values present in the
result; then it fills `units`, `currency`, `dataset_id` and `source_references` from the result itself. The web
renders it with the shared `<Chart>` component, the same one the dashboard uses."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import Field

from xray.contracts.results import ColumnName, SourceRef
from xray.core.schemas import ApiModel

CHART_PROTOCOL = "chart.v1"


class ChartType(StrEnum):
    line = "line"  # time series, one or more series
    bar = "bar"  # categories or periods
    stacked_bar = "stacked_bar"
    volume = "volume"  # time series of volumes (bars) optionally with a price line on a second axis
    histogram = "histogram"  # pre-binned: x = bin label/start, y = count
    boxplot = "boxplot"  # columns min, q1, median, q3, max per category
    scatter = "scatter"
    heatmap = "heatmap"  # x category, y category, value
    benchmark = "benchmark"  # a series compared with a benchmark/control series
    region_map = "region_map"  # region_id + value (choropleth of Uzbekistan regions)
    network = "network"  # nodes/edges result (merchant relationship graph)


class AxisScale(StrEnum):
    time = "time"
    category = "category"
    linear = "linear"
    log = "log"


class AxisSpec(ApiModel):
    column: ColumnName
    label: str | None = None
    scale: AxisScale = AxisScale.linear
    # Price levels: false by default so the axis does not exaggerate small moves; the UI states the baseline.
    zero_based: bool | None = None


class SeriesRole(StrEnum):
    primary = "primary"
    group = "group"  # candidate group members
    control = "control"  # independent control
    benchmark = "benchmark"
    muted = "muted"  # context series
    scenario = (
        "scenario"  # a computed scenario path, drawn dashed beside the observed series; never an observation
    )


class SeriesSpec(ApiModel):
    y_column: ColumnName
    label: str | None = None
    group_by: ColumnName | None = None  # split into one series per value of this column
    kind: Literal["line", "bar", "area", "scatter"] = "line"
    axis: Literal["left", "right"] = "left"
    role: SeriesRole = SeriesRole.primary
    band: tuple[ColumnName, ColumnName] | None = None  # lower/upper columns drawn as an interval


class Annotation(ApiModel):
    kind: Literal["point", "vline", "band", "marker"]
    x: str  # an x value present in the result (ISO date or category)
    x_end: str | None = None  # bands
    y_column: ColumnName | None = None  # points/markers anchor to this column's value at x
    label: str
    severity: Literal["info", "notable", "significant"] = "info"


class BenchmarkRef(ApiModel):
    result_id: str
    y_column: ColumnName
    label: str


class ExportConfig(ApiModel):
    formats: list[Literal["csv", "json", "png"]] = Field(default_factory=lambda: ["csv", "json", "png"])  # type: ignore[arg-type]


class ChartDescriptor(ApiModel):
    protocol_version: Literal["chart.v1"] = "chart.v1"
    chart_id: str | None = None  # assigned by the server
    analysis_run_id: str | None = None  # assigned by the server
    chart_type: ChartType
    title: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=600)
    query_result_id: str
    table: ColumnName | None = None  # which table of the result (defaults to the primary)
    x_axis: AxisSpec
    y_axes: list[AxisSpec] = Field(min_length=1, max_length=2)
    series: list[SeriesSpec] = Field(min_length=1, max_length=12)
    annotations: list[Annotation] = Field(default_factory=list, max_length=40)
    benchmark_reference: BenchmarkRef | None = None
    filters: dict[str, str] = Field(default_factory=dict)  # human-readable filter summary
    aggregation_method: str | None = None
    # Filled by the server from the referenced result; ignored if sent by the model.
    dataset_id: str | None = None
    units: dict[str, str] = Field(default_factory=dict)
    currency: str | None = None
    source_references: list[SourceRef] = Field(default_factory=list)
    data_quality_notes: list[str] = Field(default_factory=list)
    export_configuration: ExportConfig = Field(default_factory=ExportConfig)
