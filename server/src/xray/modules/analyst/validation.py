"""Server-side validation of analyst blocks (blocks.v1, chart.v1) before they are stored or streamed.

Rules (contracts/blocks.py, contracts/charts.py):
  * every referenced result exists, belongs to the caller and to this research session;
  * every referenced column exists and has a type the use accepts; annotations point at x values in the result;
  * one block never mixes data classes: all results it references share one provenance;
  * key metric values are resolved here from their reference (a model-sent value is discarded);
  * a number written in a text field must match a number of the block's referenced results within 0.5 % (or the
    precision it is written with); four-digit years, dates and ordinals such as "5-hafta" are exempt;
  * text is plain: no HTML and no markdown links or images.
Charts get their server fields (chart_id, run id, dataset, units, currency, source references, quality notes) from the
referenced result. Reasons are written for the model, which receives them as a tool error and may retry."""

from __future__ import annotations

import contextlib
import math
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic import TypeAdapter, ValidationError

from xray.contracts.blocks import (
    AlternativeExplanationBlock,
    Block,
    ChartBlock,
    DataTableBlock,
    EconomicContextBlock,
    EvidenceBlock,
    FindingBlock,
    FollowUpBlock,
    KeyMetricBlock,
    LimitationBlock,
    MethodologyBlock,
    NarrativeBlock,
    ResultRef,
    SummaryBlock,
)
from xray.contracts.charts import ChartDescriptor, ChartType
from xray.contracts.results import SourceRef
from xray.core.ids import uuid7
from xray.modules.analyst.results import (
    NUMERIC_TYPES,
    RefError,
    Stored,
    as_number,
    candidate_numbers,
    method_numbers,
    resolve_path,
)

BLOCK_ADAPTER: TypeAdapter[Block] = TypeAdapter(Block)

# Chart types the web renders today (web/src/charts/buildOption.ts). Maps and graphs need their own components.
RENDERABLE_CHARTS = frozenset(
    {
        ChartType.line,
        ChartType.bar,
        ChartType.stacked_bar,
        ChartType.volume,
        ChartType.histogram,
        ChartType.boxplot,
        ChartType.scatter,
        ChartType.heatmap,
        ChartType.benchmark,
    }
)
BOXPLOT_COLUMNS = ("min", "q1", "median", "q3", "max")
# Observation ids per source reference in a streamed or persisted block. The full list stays in the stored result
# (GET /analyst/results/{id}); observation_count keeps the total, so len(observation_ids) < observation_count marks
# a shortened list.
STREAMED_OBSERVATION_IDS = 50
TRUNCATED_FLAG = (
    "observation_ids_truncated"  # requested on contracts/results.SourceRef; set when the field exists
)
TIME_TYPES = frozenset({"date", "datetime"})


class BlockRejected(ValueError):
    def __init__(self, reasons: Sequence[str]) -> None:
        super().__init__("; ".join(reasons))
        self.reasons = list(reasons)


@dataclass
class BlockScope:
    """What one block may reference: results of this research session that belong to the caller."""

    run_id: str
    lookup: Callable[[Iterable[str]], dict[str, Stored]]  # owner- and session-scoped
    run_results: list[Stored] = field(
        default_factory=list
    )  # results of the current run (blocks without refs)

    def get(self, result_ids: Iterable[str]) -> dict[str, Stored]:
        wanted = list(dict.fromkeys(result_ids))
        known = {r.result_id: r for r in self.run_results if r.result_id in wanted}
        missing = [r for r in wanted if r not in known]
        if missing:
            known.update(self.lookup(missing))
        return known


# --------------------------------------------------------------------------------------------- text and numbers

_HTML = re.compile(r"<\s*/?\s*[a-zA-Z!][^>]*>")
_MD_LINK = re.compile(r"!?\[[^\]]*\]\([^)]*\)")
_DATES = re.compile(
    r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?\b|\b\d{1,2}[./]\d{1,2}[./]\d{2,4}\b|\b\d{4}[./]\d{1,2}[./]\d{1,2}\b"
)
_NUMBER = re.compile(
    r"(?<![\w~./])(?P<sign>[-−])?(?P<num>\d{1,3}(?:[   ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)(?![\w~])"
)
_SCALE = re.compile(
    r"^\s*(?P<word>ming|mln|million|millon|mlrd|milliard|trln|тыс|млн|млрд|thousand|billion|k\b)",
    re.IGNORECASE,
)
_SCALES = {
    "ming": 1e3,
    "тыс": 1e3,
    "thousand": 1e3,
    "k": 1e3,
    "mln": 1e6,
    "million": 1e6,
    "millon": 1e6,
    "млн": 1e6,
    "mlrd": 1e9,
    "milliard": 1e9,
    "млрд": 1e9,
    "billion": 1e9,
    "trln": 1e12,
}
RELATIVE_TOLERANCE = 0.005


@dataclass(frozen=True)
class WrittenNumber:
    text: str
    values: tuple[float, ...]  # every reading of the token (decimal comma or thousands separator)
    tolerance: float
    percent: bool


def plain_text_problems(value: str) -> list[str]:
    problems = []
    if _HTML.search(value):
        problems.append("text must be plain: HTML tags are not allowed")
    if _MD_LINK.search(value):
        problems.append("text must be plain: markdown links and images are not allowed")
    return problems


def written_numbers(value: str) -> list[WrittenNumber]:
    """Numbers in a text as a reader would take them, without years, dates and ordinals."""
    text = _DATES.sub(" ", value)
    out: list[WrittenNumber] = []
    for match in _NUMBER.finditer(text):
        raw = match.group("num")
        after = text[match.end() : match.end() + 24]
        if re.match(r"^-[^\W\d_]", after):  # ordinal or suffix: "5-hafta", "2024-yil", "3-chorak"
            continue
        compact = re.sub(r"[   ]", "", raw)
        if re.fullmatch(r"(19|20|21)\d{2}", compact):  # a year
            continue
        readings: list[float] = []
        decimals = 0
        if "," in compact or "." in compact:
            sep = "," if "," in compact else "."
            whole, frac = compact.split(sep, 1)
            decimals = len(frac)
            readings.append(float(f"{whole}.{frac}"))
            if len(frac) == 3 and " " not in raw:
                readings.append(float(whole + frac))  # 1,234 or 1.234 as a thousands separator
        else:
            readings.append(float(compact))
        scale = 1.0
        scale_match = _SCALE.match(after)
        if scale_match:
            scale = _SCALES.get(scale_match.group("word").lower(), 1.0)
        sign = -1.0 if match.group("sign") else 1.0
        values = tuple(sign * r * scale for r in readings)
        percent = bool(re.match(r"^\s?%", after))
        out.append(WrittenNumber(raw, values, 0.5 * (10.0**-decimals) * scale, percent))
    return out


def number_supported(number: WrittenNumber, candidates: Sequence[float]) -> bool:
    """A written number matches a value when their magnitudes agree within 0.5 % or the written precision. A
    percentage also matches the same value stored as a ratio (5 % and 0.05). The sign is the text's wording
    ("fell 3 %"), so magnitudes are compared."""
    for written in number.values:
        options = [(abs(written), number.tolerance)]
        if number.percent:
            options.append((abs(written) / 100.0, number.tolerance / 100.0))
        for target, precision in options:
            for value in candidates:
                if not math.isfinite(value):
                    continue
                magnitude = abs(value)
                if abs(target - magnitude) <= max(RELATIVE_TOLERANCE * magnitude, precision):
                    return True
    return False


def check_text(label: str, value: str | None, candidates: Sequence[float], problems: list[str]) -> None:
    if not value:
        return
    problems.extend(f"{label}: {p}" for p in plain_text_problems(value))
    for number in written_numbers(value):
        if not number_supported(number, candidates):
            problems.append(
                f"{label}: the number '{number.text}' does not match any value of the referenced results; "
                "cite the result that contains it, or write the value through a key_metric"
            )


# ------------------------------------------------------------------------------------------------- validation


def _refs_of(block: Any) -> list[ResultRef]:
    if isinstance(block, SummaryBlock | NarrativeBlock | FindingBlock | EvidenceBlock):
        return list(block.refs)
    if isinstance(block, AlternativeExplanationBlock):
        return list(block.refs)
    if isinstance(block, KeyMetricBlock):
        return [block.ref] + ([block.comparison] if block.comparison else [])
    if isinstance(block, EconomicContextBlock):
        return [ref for factor in block.factors for ref in factor.refs]
    return []


def _result_ids(block: Any) -> list[str]:
    ids = [ref.result_id for ref in _refs_of(block)]
    if isinstance(block, ChartBlock):
        ids.append(block.chart.query_result_id)
        if block.chart.benchmark_reference:
            ids.append(block.chart.benchmark_reference.result_id)
    if isinstance(block, DataTableBlock):
        ids.append(block.result_id)
    return ids


def _numbers(results: Iterable[Stored], *, methods: bool = False) -> list[float]:
    out: list[float] = []
    for stored in results:
        out.extend(candidate_numbers(stored))
        if methods:
            out.extend(method_numbers(stored))
    return out


def validate_block(raw: Any, scope: BlockScope) -> Any:
    """A validated block (server fields filled) or BlockRejected with the reasons."""
    try:
        block = raw if not isinstance(raw, dict) else BLOCK_ADAPTER.validate_python(raw)
    except ValidationError as exc:
        reasons = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()[:8]]
        raise BlockRejected(reasons) from None

    problems: list[str] = []
    ids = _result_ids(block)
    found = scope.get(ids)
    for result_id in dict.fromkeys(ids):
        if result_id not in found:
            problems.append(f"result_id {result_id} is not a result of this research session")
    if problems:
        raise BlockRejected(problems)

    classes = {found[r].provenance for r in ids}
    if len(classes) > 1:
        problems.append(
            "one block cannot mix data classes ("
            + ", ".join(sorted(classes))
            + "); split it into one block per data class"
        )

    for ref in _refs_of(block):
        if ref.path is not None:
            try:
                resolve_path(found[ref.result_id], ref.path)
            except RefError as exc:
                problems.append(f"ref {ref.result_id} {ref.path}: {exc}")

    referenced = [found[r] for r in dict.fromkeys(ids)]
    candidates = _numbers(referenced) if referenced else _numbers(scope.run_results)
    with_methods = _numbers(referenced or scope.run_results, methods=True)

    updates: dict[str, Any] = {}
    if isinstance(block, SummaryBlock | NarrativeBlock):
        check_text("text", block.text, candidates, problems)
    elif isinstance(block, FindingBlock):
        check_text("title", block.title, candidates, problems)
        check_text("text", block.text, candidates, problems)
    elif isinstance(block, KeyMetricBlock):
        updates = _key_metric(block, found, problems)
        check_text("label", block.label, with_methods, problems)
        check_text("comparison_label", block.comparison_label, with_methods, problems)
    elif isinstance(block, ChartBlock):
        updates = {"chart": _chart(block.chart, found, scope.run_id, with_methods, problems)}
    elif isinstance(block, DataTableBlock):
        _data_table(block, found[block.result_id], problems)
        check_text("title", block.title, with_methods, problems)
    elif isinstance(block, EvidenceBlock):
        check_text("title", block.title, with_methods, problems)
        updates = {"sources": _sources(referenced)}
    elif isinstance(block, MethodologyBlock | LimitationBlock):
        check_text("text", block.text, _numbers(scope.run_results, methods=True), problems)
    elif isinstance(block, EconomicContextBlock):
        for i, factor in enumerate(block.factors):
            factor_results = [found[r.result_id] for r in factor.refs]
            check_text(
                f"factors.{i}.text",
                factor.text,
                _numbers(factor_results) if factor_results else _numbers(scope.run_results),
                problems,
            )
            problems.extend(f"factors.{i}.factor: {p}" for p in plain_text_problems(factor.factor))
    elif isinstance(block, AlternativeExplanationBlock):
        check_text("text", block.text, candidates, problems)
        problems.extend(f"factor: {p}" for p in plain_text_problems(block.factor))
    elif isinstance(block, FollowUpBlock):
        all_numbers = _numbers(scope.run_results, methods=True)
        for i, action in enumerate(block.actions):
            check_text(f"actions.{i}.label", action.label, all_numbers, problems)
            check_text(f"actions.{i}.question", action.question, all_numbers, problems)
    if problems:
        raise BlockRejected(problems)
    return block.model_copy(update=updates) if updates else block


def block_provenance(block: Any, scope: BlockScope) -> str | None:
    ids = _result_ids(block)
    if not ids:
        return None
    found = scope.get(ids)
    classes = {found[r].provenance for r in ids if r in found}
    return classes.pop() if len(classes) == 1 else None


def block_result_ids(block: Any) -> list[str]:
    return list(dict.fromkeys(_result_ids(block)))


def _key_metric(block: KeyMetricBlock, found: dict[str, Stored], problems: list[str]) -> dict[str, Any]:
    updates: dict[str, Any] = {"value": None, "comparison_value": None}
    if block.ref.path is None:
        problems.append(
            "ref.path is required for a key_metric (facts.<name>, rows.<i>.<column> or column.<c>.<agg>)"
        )
        return updates
    try:
        updates["value"] = _scalar(resolve_path(found[block.ref.result_id], block.ref.path))
    except RefError:
        return updates  # reported with the other refs
    if updates["value"] is None:
        problems.append(f"ref {block.ref.path} has no value (null); choose a reference with a value")
    if block.comparison is not None:
        if block.comparison.path is None:
            problems.append("comparison.path is required when a comparison is given")
        else:
            with contextlib.suppress(RefError):  # reported with the other refs
                updates["comparison_value"] = _scalar(
                    resolve_path(found[block.comparison.result_id], block.comparison.path)
                )
    return updates


def _scalar(value: Any) -> float | int | str | None:
    if value is None or isinstance(value, int | float | str):
        return value if not isinstance(value, bool) else str(value)
    return str(value)


def _data_table(block: DataTableBlock, stored: Stored, problems: list[str]) -> None:
    if block.table is not None and stored.table is not None and block.table != stored.table:
        problems.append(f"table '{block.table}' does not match the result's table '{stored.table}'")
    for name in [*block.columns, *([block.sort_by] if block.sort_by else [])]:
        if stored.column(name) is None:
            problems.append(f"column '{name}' is not in result {stored.result_id}")
    if not stored.columns:
        problems.append(f"result {stored.result_id} has no table to show")


def block_source_ref(ref: SourceRef) -> SourceRef:
    """A source reference as a block carries it: at most STREAMED_OBSERVATION_IDS observation ids, the total kept."""
    ids = ref.observation_ids
    if len(ids) <= STREAMED_OBSERVATION_IDS:
        return ref
    update: dict[str, Any] = {
        "observation_ids": ids[:STREAMED_OBSERVATION_IDS],
        "observation_count": max(ref.observation_count, len(ids)),
    }
    if TRUNCATED_FLAG in SourceRef.model_fields:
        update[TRUNCATED_FLAG] = True
    return ref.model_copy(update=update)


def _sources(results: Iterable[Stored]) -> list[SourceRef]:
    seen: set[str] = set()
    out: list[SourceRef] = []
    for stored in results:
        for ref in stored.source_refs:
            key = ref.model_dump_json()
            if key not in seen:
                seen.add(key)
                out.append(block_source_ref(ref))
    return out


def _chart(
    chart: ChartDescriptor,
    found: dict[str, Stored],
    run_id: str,
    numbers: Sequence[float],
    problems: list[str],
) -> ChartDescriptor:
    stored = found[chart.query_result_id]
    if chart.chart_type not in RENDERABLE_CHARTS:
        problems.append(
            f"chart_type '{chart.chart_type}' cannot be rendered yet; use a table or another chart type"
        )
    if not stored.columns or not stored.rows:
        problems.append(f"result {stored.result_id} has no rows to draw")
    if chart.table is not None and stored.table is not None and chart.table != stored.table:
        problems.append(f"table '{chart.table}' does not match the result's table '{stored.table}'")

    def need(name: str | None, where: str, numeric: bool = False) -> None:
        if name is None:
            return
        col = stored.column(name)
        if col is None:
            problems.append(f"{where}: column '{name}' is not in result {stored.result_id}")
        elif numeric and col.type not in NUMERIC_TYPES:
            problems.append(f"{where}: column '{name}' is {col.type}, a numeric column is required")

    x_col = stored.column(chart.x_axis.column)
    need(chart.x_axis.column, "x_axis")
    if x_col is not None and chart.x_axis.scale == "time" and x_col.type not in TIME_TYPES:
        problems.append(f"x_axis: scale 'time' needs a date column, '{x_col.name}' is {x_col.type}")
    for i, axis in enumerate(chart.y_axes):
        need(axis.column, f"y_axes.{i}", numeric=chart.chart_type != ChartType.heatmap)
    for i, series in enumerate(chart.series):
        need(series.y_column, f"series.{i}.y_column", numeric=True)
        need(series.group_by, f"series.{i}.group_by")
        if series.band:
            need(series.band[0], f"series.{i}.band", numeric=True)
            need(series.band[1], f"series.{i}.band", numeric=True)
    if chart.chart_type == ChartType.boxplot:
        for name in BOXPLOT_COLUMNS:
            need(name, "boxplot", numeric=True)
    if chart.benchmark_reference is not None:
        bench = found[chart.benchmark_reference.result_id]
        if bench.column(chart.benchmark_reference.y_column) is None:
            problems.append(
                f"benchmark_reference: column '{chart.benchmark_reference.y_column}' is not in result {bench.result_id}"
            )
    if x_col is not None:
        present = {str(v) for v in stored.values(x_col.name)}
        for i, note in enumerate(chart.annotations):
            if note.x not in present:
                problems.append(f"annotations.{i}: x '{note.x}' is not a value of column '{x_col.name}'")
            if note.x_end is not None and note.x_end not in present:
                problems.append(
                    f"annotations.{i}: x_end '{note.x_end}' is not a value of column '{x_col.name}'"
                )
            need(note.y_column, f"annotations.{i}.y_column", numeric=True)
            problems.extend(f"annotations.{i}.label: {p}" for p in plain_text_problems(note.label))
    check_text("title", chart.title, numbers, problems)
    check_text("description", chart.description, numbers, problems)

    used = [chart.x_axis.column, *(a.column for a in chart.y_axes), *(s.y_column for s in chart.series)]
    units: dict[str, str] = {}
    currency: str | None = None
    for name in used:
        col = stored.column(name)
        if col is None:
            continue
        if col.unit:
            units[name] = col.unit
        if col.currency and currency is None:
            currency = col.currency
    notes = list(stored.quality.get("limitations") or [])[:6]
    if not stored.eligibility.eligible:
        notes = [*stored.eligibility.reasons[:3], *notes]
    return chart.model_copy(
        update={
            "chart_id": str(uuid7()),
            "analysis_run_id": run_id,
            "table": stored.table,
            "dataset_id": stored.dataset_id,
            "units": units,
            "currency": currency,
            "source_references": [block_source_ref(ref) for ref in stored.source_refs],
            "data_quality_notes": [str(n) for n in notes],
        }
    )


def parse_number_text(value: str) -> list[float]:
    """Readings of the numbers in a text (tests and diagnostics)."""
    return [v for number in written_numbers(value) for v in number.values]


def number_in(value: Any, candidates: Sequence[float]) -> bool:
    number = as_number(value)
    return number is not None and any(abs(number - c) <= RELATIVE_TOLERANCE * abs(c) for c in candidates)
