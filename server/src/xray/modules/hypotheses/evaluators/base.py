"""What an evaluator returns, and the context it reads. Evaluators are pure: an as-of view, the normalized event,
the analyst records and the registry version in; an Outcome out. Evidence is referenced by `key` (its shared key);
the engine assigns ids, computes dependence and builds the graph."""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any, cast

import pandas as pd

from xray.contracts.dna import DnaProfileOut, Uncertainty
from xray.contracts.hypotheses import (
    AnalystRecord,
    AnalyticalAction,
    Availability,
    BenchmarkDefinition,
    DataRequirementState,
    DateRange,
    HypothesisVersionOut,
    MarketEvent,
    ModelReference,
    OpenRef,
    RequirementSpec,
)
from xray.core.schemas import Provenance
from xray.modules.hypotheses.asof import AsOfView
from xray.modules.screening.stats.obs_series import DatasetInfo, EntityInfo

EVENT_OBSERVATIONS = "event_observations"  # the shared key of the event's own observation set
MATERIAL_PCT = 1.0  # a change below 1 % is not a material move for the comparison rules
SAME_MOVE_PP = 2.0  # changes within 2 percentage points are "the same move"

OBSERVED_KINDS = {"source_observations", "quality_check", "analyst_record"}


def epistemic_for(kind: str, data_class: Provenance) -> str:
    if kind == "assumption":
        return "assumption"
    if data_class == Provenance.synthetic_evaluation:
        return "synthetic_evaluation"
    if data_class == Provenance.simulation_output:
        return "simulation"
    return "observed" if kind in OBSERVED_KINDS else "model_estimate"


def estimate_class(data_class: Provenance) -> Provenance:
    """The class of a model estimate over data of `data_class` (stats.obs_series.output_class rule)."""
    if data_class in (Provenance.synthetic_evaluation, Provenance.simulation_output):
        return data_class
    return Provenance.estimated_parameters


@dataclass
class Draft:
    key: str
    kind: str
    data_class: Provenance
    title_uz: str
    values: dict[str, float | int | str | bool | None]
    units: dict[str, str] = field(default_factory=dict)
    dataset_id: str | None = None
    observation_ids: list[str] = field(default_factory=list)
    observation_count: int = 0
    period: DateRange | None = None
    method_id: str | None = None
    method_version: str | None = None
    model_version: str | None = None
    parameters: dict[str, Any] = field(default_factory=dict)
    limitations_uz: list[str] = field(default_factory=list)
    open_ref: OpenRef = field(default_factory=lambda: OpenRef(kind="none"))
    derived_from: list[str] = field(default_factory=list)  # ancestor keys

    @property
    def epistemic_type(self) -> str:
        return epistemic_for(self.kind, self.data_class)


@dataclass
class Link:
    key: str
    relationship: str  # SUPPORTS | CONTRADICTS | CONSISTENT_WITH | UNRESOLVED


@dataclass
class Metric:
    name: str
    label_uz: str
    value: float | int | str | bool | None
    key: str
    unit: str | None = None
    interval: Uncertainty | None = None


@dataclass
class Test:
    test_id: str
    label_uz: str
    method_id: str
    method_version: str
    outcome: str
    statistics: dict[str, float | int | str | bool | None]
    reason_uz: str
    keys: list[str]


@dataclass
class Spread:
    kind: str
    label_uz: str
    low: float | None = None
    high: float | None = None
    level: float | None = None
    unit: str | None = None
    note_uz: str | None = None
    key: str | None = None


@dataclass
class Outcome:
    status: str
    assessment: str | None = None
    reason_uz: str = ""
    applicability_uz: str = ""
    requirements: list[DataRequirementState] = field(default_factory=list)
    drafts: list[Draft] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    tests: list[Test] = field(default_factory=list)
    metrics: list[Metric] = field(default_factory=list)
    uncertainty: list[Spread] = field(default_factory=list)
    benchmark: BenchmarkDefinition | None = None
    model: ModelReference | None = None
    confounders_uz: list[str] = field(default_factory=list)
    limitations_uz: list[str] = field(default_factory=list)
    actions: list[AnalyticalAction] = field(default_factory=list)
    datasets_read: set[str] = field(default_factory=set)
    files_read: set[str] = field(default_factory=set)
    gate: bool = False  # H07 / H14: a problem that stops the hypotheses this one gates


@dataclass(frozen=True)
class RecordIn:
    """An active analyst record of this event (superseded and withdrawn ones are never passed)."""

    record_id: str
    data_class: Provenance
    hypothesis_ids: tuple[str, ...]
    rows: tuple[AnalystRecord, ...]
    verified: bool
    title: str
    document_sha256: str | None = None
    attachment_evidence_id: str | None = None
    entered_on: date | None = (
        None  # when the record entered the case (a later one is retrospective at this as_of)
    )


@dataclass(frozen=True)
class DnaSet:
    """One listed enterprise's stored market DNA parameter set known by the event start (decision 42), looked up once
    for the run so the run keeps the id it saw; None with the reason when there is none."""

    entity_id: str
    profile: DnaProfileOut | None
    reason_uz: str | None = None


@dataclass
class EvalContext:
    view: AsOfView
    event: MarketEvent
    info: DatasetInfo
    known: dict[str, EntityInfo]
    rows: pd.DataFrame  # the event's own observations available by as_of
    records: list[RecordIn]
    as_of: date
    run_key: str  # canonical identity of the run inputs (for model evidence keys)
    store_explanation: Callable[[Any], str | None] | None = None
    # Ownership links frozen for the run (ref.ownership_links known by as_of, not retracted by then): entity -> unit.
    linked_units: dict[str, str] = field(default_factory=dict)
    # The listed enterprises' market DNA parameter sets known by the event start (service._dna_sets).
    dna_sets: list[DnaSet] = field(default_factory=list)
    cache: dict[str, Any] = field(default_factory=dict)

    @property
    def con(self) -> Any:
        return self.view.con

    @property
    def data_class(self) -> Provenance:
        return Provenance(self.event.data_origin)

    def records_for(self, hypothesis_id: str, kind: str) -> list[tuple[RecordIn, Any]]:
        out: list[tuple[RecordIn, Any]] = []
        for record in self.records:
            if hypothesis_id in record.hypothesis_ids:
                out.extend((record, row) for row in record.rows if row.kind == kind)
        return out

    def owner_overrides(self) -> dict[str, str]:
        """Verified ownership records (any hypothesis): entity -> owner id. An analyst-documented link verifies
        ownership the snapshot did not; unverified records never do."""
        out: dict[str, str] = {}
        for record in self.records:
            if record.verified:
                for row in record.rows:
                    if row.kind == "ownership":
                        out[row.entity_id] = row.owner_id
        return out

    def competitor_unit(self, entity_id: str) -> tuple[str, bool]:
        """(unit id, verified): a verified owner groups its entities; otherwise the entity stands alone. Sources in
        order: a verified analyst ownership record, the snapshot's verified owner, a frozen ownership link."""
        override = self.owner_overrides().get(entity_id)
        if override:
            return f"owner:{override}", True
        info = self.known.get(entity_id)
        if info is not None and info.owner_verified and info.owner_id:
            return f"owner:{info.owner_id}", True
        linked = self.linked_units.get(entity_id)
        if linked:
            return f"linked:{linked}", True
        return f"entity:{entity_id}", False


def requirement(
    version: HypothesisVersionOut,
    requirement_id: str,
    met: bool,
    detail_uz: str,
    availability: str | None = None,
) -> DataRequirementState:
    spec = _spec(version, requirement_id)
    if availability is None:
        if met:
            availability = "available_in_snapshot"
        else:
            template = next(
                (t for t in version.evidence_request_templates if t.requirement_id == requirement_id), None
            )
            availability = template.default_availability if template else "not_in_platform"
    return DataRequirementState(
        requirement_id=requirement_id,
        label_uz=spec.label_uz,
        met=met,
        detail_uz=detail_uz,
        availability=cast(Availability, availability),
    )


def _spec(version: HypothesisVersionOut, requirement_id: str) -> RequirementSpec:
    for spec in [*version.required_observations, *version.minimum_data_requirements]:
        if spec.requirement_id == requirement_id:
            return spec
    raise KeyError(f"{version.hypothesis_id}: unknown requirement {requirement_id}")


def parameter(version: HypothesisVersionOut, requirement_id: str, name: str) -> Any:
    return _spec(version, requirement_id).parameters[name]


def insufficient(reason_uz: str, requirements: list[DataRequirementState], **extra: Any) -> Outcome:
    return Outcome(status="INSUFFICIENT_DATA", reason_uz=reason_uz, requirements=requirements, **extra)


def evaluated(
    assessment: str, reason_uz: str, requirements: list[DataRequirementState], **extra: Any
) -> Outcome:
    return Outcome(
        status="EVALUATED", assessment=assessment, reason_uz=reason_uz, requirements=requirements, **extra
    )


def pct(a: float, b: float) -> float:
    return 100.0 * (b / a - 1.0)


def finite(value: float | None) -> float | None:
    return None if value is None or not math.isfinite(value) else float(value)


def median(values: list[float]) -> float:
    return float(statistics.median(values))


def entity_changes(
    ctx: EvalContext, entity_ids: list[str] | None = None
) -> dict[str, tuple[float, float, float]]:
    """Each entity's own change over the event, on the event's product key and price type: the last observation
    before observation_start and the last one inside [observation_start, observation_end] (rows available by
    as_of; an entity without both is left out). Returns entity -> (price before, price after, % change)."""
    e = ctx.event
    params: list[Any] = [
        e.source_dataset_ids[0],
        e.product_key,
        e.price_type,
        e.observation_end,
        e.observation_start,
        e.observation_start,
        e.observation_end,
    ]
    where = ""
    if entity_ids is not None:
        if not entity_ids:
            return {}
        where = f" AND entity_id IN ({', '.join('?' for _ in entity_ids)})"
        params.extend(entity_ids)
    rows = ctx.con.execute(
        "WITH o AS (SELECT entity_id, obs_date, median(price_value) AS p FROM obs.price_observations"
        " WHERE dataset_id = ? AND product_key = ? AND price_type = ? AND eligible AND obs_date <= ?"
        " GROUP BY 1, 2),"
        " b AS (SELECT entity_id, arg_max(p, obs_date) AS p0 FROM o WHERE obs_date < ? GROUP BY 1),"
        " a AS (SELECT entity_id, arg_max(p, obs_date) AS p1 FROM o WHERE obs_date >= ? AND obs_date <= ?"
        " GROUP BY 1)"
        " SELECT b.entity_id, b.p0, a.p1 FROM b JOIN a USING (entity_id)"
        f" WHERE b.p0 > 0 AND a.p1 > 0{where.replace('entity_id', 'b.entity_id')} ORDER BY 1",
        params,
    ).fetchall()
    return {str(r[0]): (float(r[1]), float(r[2]), pct(float(r[1]), float(r[2]))) for r in rows}
