"""Server-side validation of analyst blocks (blocks.v1, chart.v1) before they are stored or streamed.

Rules (contracts/blocks.py, contracts/charts.py):
  * every referenced result exists, belongs to the caller and to this research session;
  * every referenced column exists and has a type the use accepts; annotations point at x values in the result;
  * one block never mixes data classes: all results it references share one provenance;
  * key metric values are resolved here from their reference (a model-sent value is discarded);
  * a text that states numbers must cite the results they come from (refs); each number must exist in those results
    at the precision it is written with, by kind: plain values, percentages (with a matching direction word) and
    ratios have separate pools (numbers.py). Years, dates and ordinals such as "5-hafta" are exempt. This is a
    consistency check, not verification: whether the sentence attributes a number to the right seller or period
    is left to the reader, who sees the cited results in the evidence panel;
  * text is plain: no HTML and no markdown links or images;
  * text never states a cartel, collusion or guilt as fact (a negated, questioned or hypothetical mention is fine).
Charts get their server fields (chart_id, run id, dataset, units, currency, source references, quality notes) from the
referenced result. Reasons are written for the model, which receives them as a tool error and may retry."""

from __future__ import annotations

import contextlib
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
from xray.modules.analyst.numbers import (
    NumberPool,
    combined,
    method_pool,
    pool_of,
    problems_in,
)
from xray.modules.analyst.results import (
    NUMERIC_TYPES,
    RefError,
    Stored,
    resolve_path,
    unit_of,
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
# Directive 14 §16 and docs/PRODUCT.md: a signal is a place in the investigation queue, never a verdict. A sentence that
# names a cartel, collusion or guilt passes only when it negates it, asks it or frames it as a hypothesis to check, after
# the term (Uzbek puts the negation at the clause end: «… kartel ekanini isbotlamaydi»).
_VERDICT = re.compile(r"kartel|til\s+biriktir|aybdor|cartel|collusion|guilty", re.IGNORECASE)
_VERDICT_HEDGE = re.compile(
    r"\b(emas|yo[‘'’ʻ]?q|bo[‘'’ʻ]?lmaydi|isbotlanmagan|aniqlanmagan|tasdiqlanmagan|isbotlamaydi|anglatmaydi|"
    r"bildirmaydi|ko[‘'’ʻ]?rsatmaydi|topilmaydi|demaydi|aytmaydi|gipoteza\w*|tekshir\w*|ehtimol\w*|not|no|never)\b",
    re.IGNORECASE,
)
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


def plain_text_problems(value: str) -> list[str]:
    problems = []
    if _HTML.search(value):
        problems.append("text must be plain: HTML tags are not allowed")
    if _MD_LINK.search(value):
        problems.append("text must be plain: markdown links and images are not allowed")
    return problems


def verdict_sentences(text: str) -> list[str]:
    """Sentences that state a cartel, collusion or guilt as fact: the term with no negation, question or hypothesis
    after it in the same sentence."""
    found = []
    for sentence in _SENTENCE.split(text):
        hit = _VERDICT.search(sentence)
        if hit and not sentence.rstrip().endswith("?") and not _VERDICT_HEDGE.search(sentence[hit.start() :]):
            found.append(sentence.strip())
    return found


def verdict_problems(value: str) -> list[str]:
    return [
        "a screening result is never a verdict: do not state a cartel, collusion or guilt as fact; say what the "
        f"evidence shows and that the investigation decides ({s[:80]!r})"
        for s in verdict_sentences(value)
    ]


def check_text(
    label: str,
    value: str | None,
    pool: NumberPool,
    problems: list[str],
    *,
    has_refs: bool = True,
    source: str = "the cited results",
) -> None:
    if not value:
        return
    problems.extend(f"{label}: {p}" for p in plain_text_problems(value))
    problems.extend(f"{label}: {p}" for p in verdict_problems(value))
    problems.extend(problems_in(label, value, pool, has_refs=has_refs, source=source))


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


def _cited_paths(block: Any) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for ref in _refs_of(block):
        if ref.path is not None:
            out.setdefault(ref.result_id, []).append(ref.path)
    return out


def _data_pool(results: Iterable[Stored], cited: dict[str, list[str]]) -> NumberPool:
    return combined([pool_of(s, cited.get(s.result_id, ())) for s in results])


def _label_pool(results: Sequence[Stored], cited: dict[str, list[str]]) -> NumberPool:
    """Titles and labels may also quote method parameters ("7 kunlik oyna")."""
    return combined([_data_pool(results, cited), *(method_pool(s) for s in results)])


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
    if len({found[r].demo for r in ids}) > 1:  # README decision 53: demo results never stand beside real ones
        problems.append(
            "one block cannot mix demo-dataset results (Namuna ma’lumot) with real ones; split it into one block each"
        )

    for ref in _refs_of(block):
        if ref.path is not None:
            try:
                resolve_path(found[ref.result_id], ref.path)
            except RefError as exc:
                problems.append(f"ref {ref.result_id} {ref.path}: {exc}")

    referenced = [found[r] for r in dict.fromkeys(ids)]
    cited = _cited_paths(block)
    data = _data_pool(referenced, cited)
    labels = _label_pool(referenced, cited)
    # A block that states numbers must cite the results they come from (no refs: nothing supports a number), so its
    # numbers are checked against one data class only and the block carries that class's badge.
    has_refs = bool(referenced)
    run_methods = combined([method_pool(s) for s in scope.run_results])
    run_all = combined([_label_pool(scope.run_results, {}), run_methods])

    updates: dict[str, Any] = {}
    if isinstance(block, SummaryBlock | NarrativeBlock):
        check_text("text", block.text, data, problems, has_refs=has_refs)
    elif isinstance(block, FindingBlock):
        check_text("title", block.title, data, problems)
        check_text("text", block.text, data, problems)
    elif isinstance(block, KeyMetricBlock):
        updates = _key_metric(block, found, problems)
        check_text("label", block.label, labels, problems)
        check_text("comparison_label", block.comparison_label, labels, problems)
    elif isinstance(block, ChartBlock):
        updates = {"chart": _chart(block.chart, found, scope.run_id, labels, problems)}
    elif isinstance(block, DataTableBlock):
        _data_table(block, found[block.result_id], problems)
        check_text("title", block.title, labels, problems)
    elif isinstance(block, EvidenceBlock):
        check_text("title", block.title, labels, problems)
        updates = {"sources": _sources(referenced)}
    elif isinstance(block, MethodologyBlock | LimitationBlock):
        # No refs in the contract: these may quote method parameters and counts of this run, never data values.
        check_text(
            "text", block.text, run_methods, problems, source="the method parameters and counts of this run"
        )
    elif isinstance(block, EconomicContextBlock):
        for i, factor in enumerate(block.factors):
            factor_results = [found[r] for r in dict.fromkeys(r.result_id for r in factor.refs)]
            check_text(
                f"factors.{i}.text",
                factor.text,
                _data_pool(factor_results, cited),
                problems,
                has_refs=bool(factor_results),
            )
            problems.extend(f"factors.{i}.factor: {p}" for p in plain_text_problems(factor.factor))
    elif isinstance(block, AlternativeExplanationBlock):
        check_text("text", block.text, data, problems, has_refs=has_refs)
        problems.extend(f"factor: {p}" for p in plain_text_problems(block.factor))
    elif isinstance(block, FollowUpBlock):
        # Questions and proposals, not statements: their numbers may come from any result of this run.
        for i, action in enumerate(block.actions):
            check_text(f"actions.{i}.label", action.label, run_all, problems, source="this run's results")
            check_text(
                f"actions.{i}.question", action.question, run_all, problems, source="this run's results"
            )
    if problems:
        raise BlockRejected(problems)
    return block.model_copy(update=updates) if updates else block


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
    # Directive 11 §20: the number's unit is its result's, never the model's guess (kilograms versus tons, currency
    # scaling), a comparison is in the same unit, and the cited results' quality limitations stand beside it.
    unit = unit_of(found[block.ref.result_id], block.ref.path)
    if unit is not None:
        if block.unit and _unit_key(block.unit) != _unit_key(unit):
            problems.append(
                f"unit '{block.unit}' is not the unit of {block.ref.path} ('{unit}'); leave unit empty and the server "
                "fills it"
            )
        updates["unit"] = unit
    cited = [found[block.ref.result_id]]
    if block.comparison is not None:
        if block.comparison.path is None:
            problems.append("comparison.path is required when a comparison is given")
        else:
            other = found[block.comparison.result_id]
            cited.append(other)
            with contextlib.suppress(RefError):  # reported with the other refs
                updates["comparison_value"] = _scalar(resolve_path(other, block.comparison.path))
            other_unit = unit_of(other, block.comparison.path)
            if unit and other_unit and _unit_key(unit) != _unit_key(other_unit):
                problems.append(
                    f"comparison {block.comparison.path} is in '{other_unit}' and the value in '{unit}'; compare "
                    "values in one unit"
                )
    updates["quality_notes"] = quality_notes(cited)
    return updates


_APOSTROPHES = str.maketrans(dict.fromkeys("ʼ’‘`ʻ", "'"))
MAX_QUALITY_NOTES = 4


def _unit_key(unit: str) -> str:
    return re.sub(r"\s+", "", unit.translate(_APOSTROPHES).casefold())


def quality_notes(results: Iterable[Stored]) -> list[str]:
    """The data-quality limitations and warnings of the cited results, each once, at most MAX_QUALITY_NOTES."""
    notes: list[str] = []
    for stored in results:
        for key in ("limitations", "warnings"):
            for note in stored.quality.get(key) or []:
                if str(note) not in notes:
                    notes.append(str(note))
    return notes[:MAX_QUALITY_NOTES]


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
    numbers: NumberPool,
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
