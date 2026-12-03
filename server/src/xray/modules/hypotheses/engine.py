"""The hypothesis engine: applicability, gating (H14 and H07 first), evaluator dispatch, the evidence graph with its
dependence structure, and the canonical result hashes. Pure over an as-of view: no database writes here (service.py
persists). Equal inputs (event content, as_of, snapshot rows, registry versions, analyst records) give equal
result_sha256 values; ids, people and timestamps never enter a hash."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, cast

from xray.contracts.hypotheses import (
    AnalyticalAction,
    AnalyticalTestResult,
    ComputedMetric,
    DateRange,
    EpistemicType,
    EvaluationStatus,
    EvidenceAssessment,
    EvidenceGraphNode,
    EvidenceItem,
    EvidenceKind,
    EvidenceLink,
    EvidenceRelationship,
    HypothesisEvaluation,
    HypothesisVersionOut,
    NodeRef,
    OpenRef,
    RelationshipType,
    SharedEvidence,
    TestOutcome,
    UncertaintyItem,
)
from xray.core.errors import ApiError
from xray.modules.hypotheses.canonical import normalize, sha256_of, short_id
from xray.modules.hypotheses.evaluators import explained, market, quality, records, structure
from xray.modules.hypotheses.evaluators.base import (
    EVENT_OBSERVATIONS,
    DnaSet,
    Draft,
    EvalContext,
    Outcome,
)
from xray.modules.hypotheses.events import event_canonical
from xray.modules.hypotheses.planner import RequestDraft, plan_requests
from xray.modules.hypotheses.registry import EVALUATION_ORDER, METHODOLOGY_VERSION, Registry

log = logging.getLogger(__name__)

ENGINE_VERSION = "hypotheses-engine/1.0.0"
DNA_METHOD_ID = "market_dna.parameter_set"
GATE_OWNERS = ("H14", "H07")
SHARED_NOTE_UZ = "Bitta manba yoki model: mustaqil tasdiq sifatida qayta sanalmaydi."
RECORD_LATER_REASON_UZ = "yozuv as-of sanasidan keyin kiritilgan: retrospektiv qayta hisoblash"
LINK_FIELD = {
    "SUPPORTS": "supporting_evidence",
    "CONTRADICTS": "contradicting_evidence",
    "CONSISTENT_WITH": "consistent_evidence",
    "UNRESOLVED": "unresolved_evidence",
}
TEST_RELATIONSHIP = {
    "supports": "SUPPORTS",
    "contradicts": "CONTRADICTS",
    "consistent": "CONSISTENT_WITH",
    "inconclusive": "UNRESOLVED",
}

Evaluator = Callable[[EvalContext, HypothesisVersionOut], Outcome]
EVALUATORS: dict[str, Evaluator] = {
    "H01": explained.evaluate_factor,
    "H02": explained.evaluate_factor,
    "H03": explained.evaluate_factor,
    "H04": market.supply,
    "H05": explained.evaluate_factor,
    "H06": records.promotion,
    "H07": quality.comparability,
    "H08": structure.chain_pricing,
    "H09": records.local_competition,
    "H10": structure.leadership,
    "H11": structure.residual_sync,
    "H12": records.documented_cost,
    "H13": market.auction_premium,
    "H14": quality.integrity,
}
CODE_METHODS: dict[str, str] = {
    **explained.METHODS,
    **market.METHODS,
    **quality.METHODS,
    **records.METHODS,
    **structure.METHODS,
}


def method_mismatches(registry: Registry) -> list[str]:
    """Registry versions in use (active) whose method has no code here or another code version than the registry's
    method_version: seeding refuses them (contract: the evaluator's code version equals the registry's)."""
    out = []
    for hid in registry.ids():
        v = registry.active(hid)
        code = CODE_METHODS.get(v.method_id)
        if code != v.method_version:
            out.append(f"{hid} {v.version}: {v.method_id} registry {v.method_version}, code {code or 'none'}")
    return out


METHOD_VERSIONS = {
    "engine": ENGINE_VERSION,
    "explanation": explained.MODEL_VERSION,
    "residual": structure.residual.METHOD_VERSION,
}


@dataclass
class EngineResult:
    evaluations: list[HypothesisEvaluation]
    evidence: list[EvidenceItem]
    relationships: list[EvidenceRelationship]
    nodes: list[EvidenceGraphNode]
    shared: list[SharedEvidence]
    requests: list[RequestDraft]
    registry_versions: dict[str, str]
    method_versions: dict[str, str]
    datasets_read: set[str] = field(default_factory=set)
    files_read: set[str] = field(default_factory=set)
    explanation_id: str | None = None
    retrospective_reasons_uz: list[str] = field(
        default_factory=list
    )  # the run's: given ones plus late records

    @property
    def partial(self) -> bool:
        return any(e.evaluation_status == "FAILED" for e in self.evaluations)


def selection(registry: Registry, requested: list[str]) -> list[str]:
    """Requested hypotheses in evaluation order; the gate owners always run (they decide what the rest may read)."""
    wanted = set(requested) if requested else set(registry.ids())
    wanted.update(GATE_OWNERS)
    return [h for h in EVALUATION_ORDER if h in wanted]


# The workspace's labels (web/src/features/hypotheses/model.ts), with surveillance's canonical names, so a reason
# reads as the screen does and never shows a code.
EVENT_TYPE_UZ = {
    "sudden_price_increase": "Keskin narx o‘sishi",
    "persistent_price_increase": "Barqaror narx o‘sishi",
    "structural_change_point": "Tuzilmaviy o‘zgarish nuqtasi",
    "repeated_parallel_movement": "Takroriy parallel harakat",
    "sharp_price_swing": "Keskin narx tebranishi",
    "abnormal_benchmark_deviation": "Benchmarkdan g‘ayrioddiy chetlanish",
    "offered_supply_reduction": "Taklif hajmining qisqarishi",
    "unusual_auction_premium": "G‘ayrioddiy auksion ustamasi",
    "regional_price_divergence": "Hududiy narx tafovuti",
    "wholesale_retail_divergence": "Ulgurji va chakana tafovuti",
    "unusual_price_decrease": "G‘ayrioddiy narx pasayishi",
    "data_integrity_anomaly": "Ma’lumot yaxlitligi anomaliyasi",
    "analyst_interval": "Tahlilchi tanlagan oraliq",
    "simulated_scenario": "Simulyatsiya stsenariysi",
}
MARKET_TYPE_UZ = {"exchange": "birja", "wholesale": "ulgurji", "retail": "chakana"}


def _applicability(version: HypothesisVersionOut, ctx: EvalContext) -> str | None:
    e = ctx.event
    if e.event_type not in version.applicable_event_types:
        return f"«{EVENT_TYPE_UZ.get(e.event_type, e.event_type)}» hodisasi uchun qo‘llanmaydi."
    if e.market_type not in version.applicable_market_types:
        market = MARKET_TYPE_UZ.get(e.market_type, e.market_type)
        only = ", ".join(MARKET_TYPE_UZ.get(m, m) for m in version.applicable_market_types)
        return f"{market.capitalize()} bozori uchun qo‘llanmaydi (faqat {only})."
    return None


def _run_one(
    ctx: EvalContext,
    version: HypothesisVersionOut,
    gates: dict[str, Outcome],
    registry: Registry,
    versions: dict[str, HypothesisVersionOut],
) -> tuple[Outcome, list[str]]:
    hid = version.hypothesis_id
    reason = _applicability(version, ctx)
    if reason is not None:
        return Outcome(status="NOT_APPLICABLE", reason_uz=reason, applicability_uz=reason), []
    gated_by = [g for g, out in gates.items() if out.gate and hid in versions[g].gates]
    if gated_by:
        names = ", ".join(gated_by)
        return Outcome(
            status="NOT_EVALUATED",
            reason_uz=f"{names} muammo topdi: iqtisodiy talqin ma’lumot yoki taqqoslash muammosi hal qilinguncha "
            "baholanmaydi.",
        ), gated_by
    try:
        out = EVALUATORS[hid](ctx, version)
    except ApiError as exc:
        out = Outcome(status="FAILED", reason_uz=f"Baholash bajarilmadi: {exc.detail}")
    except Exception:  # an evaluator bug never takes the run down; the hypothesis is FAILED, the rest stand
        log.exception("hypothesis evaluator %s failed", hid)
        out = Outcome(status="FAILED", reason_uz="Baholash ichki xato bilan to‘xtadi (jurnalda yozilgan).")
    if out.status == "EVALUATED" and out.assessment is None:
        raise AssertionError(f"{hid}: EVALUATED without an assessment")
    return out, []


def _event_draft(ctx: EvalContext) -> Draft:
    e = ctx.event
    return Draft(
        key=EVENT_OBSERVATIONS,
        kind="source_observations",
        data_class=ctx.data_class,
        title_uz="Hodisa kuzatuvlari",
        values={
            "price_before": str(e.price_before),  # money as a Decimal string (review N11)
            "price_after": str(e.price_after),
            "percentage_change": e.percentage_change,
            "observations": e.source_observation_count,
            "observation_set_sha256": e.source_observation_set_sha256,
        },
        units={
            "price_before": e.price_unit_label,
            "price_after": e.price_unit_label,
            "percentage_change": "%",
        },
        dataset_id=e.source_dataset_ids[0],
        observation_ids=list(e.source_observation_ids),
        observation_count=e.source_observation_count,
        period=DateRange(start=e.baseline_period.start, end=e.observation_end),
        method_id="events.normalize",
        method_version=ENGINE_VERSION,
        open_ref=OpenRef(
            kind="lineage", dataset_id=e.source_dataset_ids[0], observation_ids=e.source_observation_ids
        ),
    )


def _dna_draft(ctx: EvalContext, s: DnaSet) -> Draft:
    """Run context (decision 42): an enterprise's market DNA parameter set known by the event start, opened by its
    id, or its absence with DNA's reason. No evaluator reads it in this engine version: it is stored so that the run
    keeps the set it saw, and the inspector shows it."""
    e = ctx.event
    label = dict(zip(e.enterprise_ids, e.enterprise_labels, strict=False)).get(s.entity_id, s.entity_id)
    known_by = e.observation_start.isoformat()
    if s.profile is None:
        return Draft(
            key=f"dna:{s.entity_id}",
            kind="analytic_result",
            data_class=ctx.data_class,
            title_uz=f"Bozor DNKsi parametrlari: {label} (yo‘q)",
            values={"entity_id": s.entity_id, "parameter_set_id": None, "known_by": known_by},
            dataset_id=e.source_dataset_ids[0],
            method_id=DNA_METHOD_ID,
            limitations_uz=[s.reason_uz or "DNK parametrlari topilmadi."],
        )
    p = s.profile
    return Draft(
        key=f"dna:{s.entity_id}",
        kind="analytic_result",
        data_class=ctx.data_class,
        title_uz=f"Bozor DNKsi parametrlari: {label}",
        values={
            "entity_id": s.entity_id,
            "parameter_set_id": p.id,
            "known_by": known_by,
            "parameters": len(p.parameters),
            "missing_components": len(p.missing_components),
        },
        dataset_id=e.source_dataset_ids[0],
        period=DateRange(start=p.window_start, end=p.window_end),
        method_id=DNA_METHOD_ID,
        limitations_uz=[f"Baholanmagan qismlar: {', '.join(p.missing_components)}"]
        if p.missing_components
        else [],
        open_ref=OpenRef(kind="dna_profile", id=p.id),
    )


def _draft_body(d: Draft) -> dict[str, Any]:
    return normalize(
        {
            "key": d.key,
            "kind": d.kind,
            "data_class": d.data_class.value,
            "title": d.title_uz,
            "values": d.values,
            "units": d.units,
            "dataset_id": d.dataset_id,
            "observation_count": d.observation_count,
            "period": d.period,
            "method": [d.method_id, d.method_version, d.model_version],
            "parameters": d.parameters,
            "limitations": d.limitations_uz,
            "derived_from": sorted(d.derived_from),
        }
    )


def _ancestors(key: str, drafts: dict[str, Draft]) -> set[str]:
    """The item and every DERIVED_FROM ancestor, without the event observation set (every item is about the event:
    that shared root is the subject, not a common source)."""
    seen: set[str] = set()
    stack = [key]
    while stack:
        k = stack.pop()
        if k in seen or k == EVENT_OBSERVATIONS:
            continue
        seen.add(k)
        stack.extend(drafts[k].derived_from if k in drafts else [])
    return seen


def evaluate(
    ctx: EvalContext,
    registry: Registry,
    *,
    hypothesis_ids: list[str],
    run_id: str,
    case_id: str,
    now: datetime,
    pinned_versions: dict[str, str] | None = None,
    retrospective: bool = False,
    retrospective_reasons_uz: list[str] | None = None,
) -> EngineResult:
    e = ctx.event
    chosen = selection(registry, hypothesis_ids)
    versions = {
        h: (
            registry.version(h, pinned_versions[h])
            if pinned_versions and h in pinned_versions
            else registry.active(h)
        )
        for h in chosen
    }
    outcomes: dict[str, tuple[Outcome, list[str]]] = {}
    gates: dict[str, Outcome] = {}
    for hid in chosen:
        out, gated_by = _run_one(ctx, versions[hid], gates, registry, versions)
        outcomes[hid] = (out, gated_by)
        if hid in GATE_OWNERS:
            gates[hid] = out

    # ---- evidence: one item per shared key
    drafts: dict[str, Draft] = {EVENT_OBSERVATIONS: _event_draft(ctx)}
    context_keys = {EVENT_OBSERVATIONS}  # stored with the run whether or not a hypothesis links them
    for dna in ctx.dna_sets:
        d = _dna_draft(ctx, dna)
        drafts[d.key] = d
        context_keys.add(d.key)
    for hid in chosen:
        for d in outcomes[hid][0].drafts:
            drafts.setdefault(d.key, d)
    record_ids = {r.record_id for r in ctx.records}
    # A record entered after as_of (a recalculation at the parent's as_of) enters only as a retrospective input.
    late_records = {
        r.record_id: set(r.hypothesis_ids)
        for r in ctx.records
        if r.entered_on is not None and r.entered_on > ctx.as_of
    }

    event_files = {str(f) for f in ctx.rows["file_id"]} if "file_id" in ctx.rows else set()

    def reasons_for(hid: str) -> list[str]:
        """Retrospective reasons of one evaluation: availability decided by the period-end fallback or a lower bound,
        or a file received after as_of, for what it read (the event's own rows included), and analyst records
        entered after as_of."""
        out = outcomes[hid][0]
        read = ctx.view.retrospective_reasons(
            {*out.datasets_read, *e.source_dataset_ids}, {*out.files_read, *event_files}
        )
        late = [
            f"{rid}: {RECORD_LATER_REASON_UZ}" for rid, hids in sorted(late_records.items()) if hid in hids
        ]
        return sorted({*(retrospective_reasons_uz or []), *read, *late})

    def evidence_id(key: str) -> str:
        if key.startswith("record:") and key[7:] in record_ids:
            return key[7:]
        return short_id("ev", run_id, key)

    used_by: dict[str, list[str]] = {}
    for hid in chosen:
        for link in outcomes[hid][0].links:
            used_by.setdefault(link.key, [])
            if hid not in used_by[link.key]:
                used_by[link.key].append(hid)

    # ---- dependence: links (of one hypothesis or several) that reach the same item or a common ancestor
    linked: dict[str, list[tuple[str, set[str]]]] = {
        hid: [(link.key, _ancestors(link.key, drafts)) for link in outcomes[hid][0].links] for hid in chosen
    }
    shared_index: dict[str, dict[str, set[str]]] = {}  # ancestor -> hypothesis -> linked keys
    for hid, items in linked.items():
        for key, anc in items:
            for a in anc:
                shared_index.setdefault(a, {}).setdefault(hid, set()).add(key)
    shared_index = {a: hs for a, hs in shared_index.items() if sum(len(keys) for keys in hs.values()) > 1}

    evaluations: list[HypothesisEvaluation] = []
    relationships: list[EvidenceRelationship] = []
    nodes: list[EvidenceGraphNode] = [
        EvidenceGraphNode(
            ref=NodeRef(node_type="market_event", node_id=e.event_id),
            label_uz=f"{e.product_label}: {e.percentage_change:+.2f} %",
        )
    ]

    def rel(
        source: NodeRef, target: NodeRef, relationship: str, hid: str | None, note: str | None = None
    ) -> None:
        relationships.append(
            EvidenceRelationship(
                relationship_id=short_id(
                    "rel",
                    run_id,
                    source.node_type,
                    source.node_id,
                    target.node_type,
                    target.node_id,
                    relationship,
                    hid or "",
                ),
                run_id=run_id,
                source=source,
                target=target,
                relationship=cast(RelationshipType, relationship),
                hypothesis_id=hid,
                note_uz=note,
            )
        )

    rel(
        NodeRef(node_type="market_event", node_id=e.event_id),
        NodeRef(node_type="evidence", node_id=evidence_id(EVENT_OBSERVATIONS)),
        "DERIVED_FROM",
        None,
    )
    requests = plan_requests(ctx, chosen, versions, {h: o for h, (o, _) in outcomes.items()})
    request_ids: dict[str, list[str]] = {}
    for r in requests:
        for hid in r.hypothesis_ids:
            request_ids.setdefault(hid, []).append(r.request_id)
    event_body = event_canonical(e)

    for hid in chosen:
        out, gated_by = outcomes[hid]
        version = versions[hid]
        h_node = NodeRef(node_type="hypothesis", node_id=hid)
        nodes.append(EvidenceGraphNode(ref=h_node, label_uz=version.title_uz, status=out.status))
        link_lists: dict[str, list[EvidenceLink]] = {f: [] for f in LINK_FIELD.values()}
        for link in out.links:
            anc = _ancestors(link.key, drafts)
            common = [a for a in anc if a in shared_index]  # reached by at least one other link
            others = sorted({g for a in common for g in shared_index[a] if g != hid})
            via = sorted({evidence_id(a) for a in common})
            link_lists[LINK_FIELD[link.relationship]].append(
                EvidenceLink(
                    evidence_id=evidence_id(link.key),
                    relationship=cast(RelationshipType, link.relationship),
                    shared_with=others,
                    dependent_via=via,
                    independent=not via,
                )
            )
            rel(NodeRef(node_type="evidence", node_id=evidence_id(link.key)), h_node, link.relationship, hid)
        tests = []
        for t in out.tests:
            tests.append(
                AnalyticalTestResult(
                    test_id=t.test_id,
                    label_uz=t.label_uz,
                    method_id=t.method_id,
                    method_version=t.method_version,
                    outcome=cast(TestOutcome, t.outcome),
                    statistics=t.statistics,
                    reason_uz=t.reason_uz,
                    evidence_ids=[evidence_id(k) for k in t.keys],
                )
            )
            t_node = NodeRef(node_type="analytical_test", node_id=f"{hid}:{t.test_id}")
            nodes.append(EvidenceGraphNode(ref=t_node, label_uz=t.label_uz, status=t.outcome))
            if t.outcome in TEST_RELATIONSHIP:
                rel(t_node, h_node, TEST_RELATIONSHIP[t.outcome], hid)
            for k in t.keys:
                rel(t_node, NodeRef(node_type="evidence", node_id=evidence_id(k)), "DEPENDS_ON", hid)
        for g in gated_by:
            rel(
                h_node,
                NodeRef(node_type="hypothesis", node_id=g),
                "DEPENDS_ON",
                hid,
                "iqtisodiy talqin shu tekshiruvga bog‘liq",
            )
        for alt in version.alternative_hypothesis_ids:
            if alt in versions and alt > hid:
                rel(h_node, NodeRef(node_type="hypothesis", node_id=alt), "ALTERNATIVE_TO", hid)
        for rid in request_ids.get(hid, []):
            rel(h_node, NodeRef(node_type="investigation_action", node_id=rid), "REQUIRES", hid)
        metrics = [
            ComputedMetric(
                name=m.name,
                label_uz=m.label_uz,
                value=m.value,
                unit=m.unit,
                interval=m.interval,
                evidence_id=evidence_id(m.key),
            )
            for m in out.metrics
        ]
        spreads = [
            UncertaintyItem(
                kind=cast(Any, s.kind),
                label_uz=s.label_uz,
                low=s.low,
                high=s.high,
                level=s.level,
                unit=s.unit,
                note_uz=s.note_uz,
                evidence_id=evidence_id(s.key) if s.key else None,
            )
            for s in out.uncertainty
        ]
        actions = list(out.actions)
        if out.status == "EVALUATED" and version.counterfactual_mechanism:
            actions.append(
                AnalyticalAction(
                    action_id="test_in_simulator",
                    label_uz="Simulyatorda tekshirish",
                    reason_uz="Mexanizm qarama-qarshi senariy sifatida simulyatsiya qilinishi mumkin (simulyatsiya — "
                    "kuzatuv emas).",
                    hypothesis_ids=[hid],
                    parameters={"mechanism": version.counterfactual_mechanism},
                )
            )
        if out.model is not None and out.model.kind == "price_explanation" and out.model.id:
            actions.append(
                AnalyticalAction(
                    action_id="open_price_explanation",
                    label_uz="Narx izohini ochish",
                    reason_uz="Omil hissalari va model diagnostikasi.",
                    hypothesis_ids=[hid],
                    parameters={"explanation_id": out.model.id},
                )
            )
        assessment = out.assessment if out.status == "EVALUATED" else None
        reasons = reasons_for(hid)
        is_retrospective = bool(reasons) or retrospective
        body = normalize(
            {
                "hypothesis": hid,
                "version": version.version,
                "definition_sha256": version.content_sha256,
                "methodology": METHODOLOGY_VERSION,
                "event": event_body,
                "as_of": ctx.as_of,
                "status": out.status,
                "assessment": assessment,
                "reason": out.reason_uz,
                "gated_by": gated_by,
                "requirements": [r.model_dump(mode="json") for r in out.requirements],
                "links": sorted((link.key, link.relationship) for link in out.links),
                "evidence": {
                    k: _draft_body(drafts[k])
                    for k in sorted({a for link in out.links for a in _ancestors(link.key, drafts)})
                },
                "tests": [
                    [t.test_id, t.outcome, t.statistics, t.reason_uz, sorted(t.keys)] for t in out.tests
                ],
                "metrics": [[m.name, m.value, m.unit, m.interval, m.key] for m in out.metrics],
                "uncertainty": [[s.kind, s.low, s.high, s.level, s.unit, s.key] for s in out.uncertainty],
                "benchmark": out.benchmark,
                "model": None if out.model is None else out.model.model_dump(mode="json", exclude={"id"}),
                "limitations": out.limitations_uz,
                "retrospective": is_retrospective,
                "retrospective_reasons": reasons,
            }
        )
        method_id = version.method_id
        evaluations.append(
            HypothesisEvaluation(
                evaluation_id=short_id("hev", run_id, hid),
                run_id=run_id,
                investigation_id=case_id,
                event_id=e.event_id,
                hypothesis_id=hid,
                hypothesis_version=version.version,
                methodology_version=METHODOLOGY_VERSION,
                title_uz=version.title_uz,
                mechanism_uz=version.mechanism_uz,
                evaluation_status=cast(EvaluationStatus, out.status),
                evidence_assessment=cast(EvidenceAssessment | None, assessment),
                status_reason_uz=out.reason_uz,
                method_id=method_id,
                method_version=version.method_version,
                applicability_reason_uz=out.applicability_uz or "Hodisa turi va bozor turi uchun qo‘llanadi.",
                gated_by=gated_by,
                required_data=out.requirements,
                available_data=[r.requirement_id for r in out.requirements if r.met],
                missing_data=[r.requirement_id for r in out.requirements if not r.met],
                supporting_evidence=link_lists["supporting_evidence"],
                contradicting_evidence=link_lists["contradicting_evidence"],
                consistent_evidence=link_lists["consistent_evidence"],
                unresolved_evidence=link_lists["unresolved_evidence"],
                tests=tests,
                computed_metrics=metrics,
                benchmark_reference=out.benchmark,
                model_reference=out.model,
                uncertainty=spreads,
                observation_coverage=e.observation_coverage,
                confounding_factors_uz=[*version.known_confounders_uz, *out.confounders_uz],
                competing_hypothesis_ids=list(version.alternative_hypothesis_ids),
                limitations_uz=list(out.limitations_uz),
                recommended_evidence_requests=request_ids.get(hid, []),
                recommended_analytical_actions=actions,
                source_observation_ids=list(e.source_observation_ids),
                source_observation_count=e.source_observation_count,
                source_dataset_versions=list(e.source_dataset_versions),
                data_origin=e.data_origin,
                demo=e.demo,
                mode=e.mode,
                as_of=ctx.as_of,
                snapshot_id=ctx.view.snapshot_id,
                retrospective=is_retrospective,
                retrospective_reasons_uz=reasons,
                execution_timestamp=now,
                result_sha256=sha256_of(body),
            )
        )

    # ---- evidence items and DERIVED_FROM edges (only items some hypothesis reaches, plus the event set)
    reached = context_keys | {a for items in linked.values() for _, anc in items for a in anc}
    reached |= {k for hid in chosen for t in outcomes[hid][0].tests for k in t.keys}
    reached |= {m.key for hid in chosen for m in outcomes[hid][0].metrics}
    evidence: list[EvidenceItem] = []
    by_dataset = {v.dataset_id: v for v in e.source_dataset_versions}
    for key in sorted(reached):
        if key not in drafts:
            continue
        d = drafts[key]
        is_record = key.startswith("record:") and key[7:] in record_ids
        evidence.append(
            EvidenceItem(
                evidence_id=evidence_id(key),
                run_id=None if is_record else run_id,
                case_id=case_id,
                kind=cast(EvidenceKind, d.kind),
                epistemic_type=cast(EpistemicType, d.epistemic_type),
                data_class=d.data_class,
                title_uz=d.title_uz,
                values=d.values,
                units=d.units,
                dataset_id=d.dataset_id,
                dataset_version=by_dataset.get(d.dataset_id) if d.dataset_id else None,
                observation_ids=d.observation_ids[:500],
                observation_count=d.observation_count,
                observation_period=d.period,
                method_id=d.method_id,
                method_version=d.method_version,
                model_version=d.model_version,
                parameters=d.parameters,
                limitations_uz=d.limitations_uz,
                shared_key=key,
                derived_from=[evidence_id(k) for k in d.derived_from if k in drafts],
                used_by=used_by.get(key, []),
                open_ref=d.open_ref,
                content_sha256=sha256_of(_draft_body(d)),
            )
        )
        nodes.append(
            EvidenceGraphNode(
                ref=NodeRef(node_type="evidence", node_id=evidence_id(key)),
                label_uz=d.title_uz,
                data_class=d.data_class,
            )
        )
        for parent in d.derived_from:
            if parent in drafts:
                rel(
                    NodeRef(node_type="evidence", node_id=evidence_id(key)),
                    NodeRef(node_type="evidence", node_id=evidence_id(parent)),
                    "DERIVED_FROM",
                    None,
                )
    for r in requests:
        nodes.append(
            EvidenceGraphNode(
                ref=NodeRef(node_type="investigation_action", node_id=r.request_id),
                label_uz=r.template.requested_evidence_uz,
                status="proposed",
            )
        )
    shared = [
        SharedEvidence(
            evidence_id=evidence_id(a),
            hypothesis_ids=sorted(hs),
            linked_evidence_ids=sorted({evidence_id(k) for keys in hs.values() for k in keys}),
            note_uz=SHARED_NOTE_UZ,
        )
        for a, hs in sorted(shared_index.items())
    ]
    unique_rel = {r.relationship_id: r for r in relationships}
    unique_nodes = {(n.ref.node_type, n.ref.node_id): n for n in nodes}
    datasets = set().union(*(o.datasets_read for o, _ in outcomes.values())) | set(e.source_dataset_ids)
    files = set().union(*(o.files_read for o, _ in outcomes.values()))
    method_versions = dict(METHOD_VERSIONS)
    method_versions.update({f"{h}:{v.method_id}": v.method_version for h, v in versions.items()})
    return EngineResult(
        evaluations=evaluations,
        evidence=evidence,
        relationships=list(unique_rel.values()),
        nodes=list(unique_nodes.values()),
        shared=shared,
        requests=requests,
        registry_versions={h: v.version for h, v in versions.items()},
        method_versions=method_versions,
        datasets_read=datasets,
        files_read=files,
        explanation_id=ctx.cache.get("explanation_id"),
        retrospective_reasons_uz=sorted({r for ev in evaluations for r in ev.retrospective_reasons_uz}),
    )
