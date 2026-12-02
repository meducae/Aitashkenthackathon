/**
 * Contract objects onto the blocks' plain-data props. Pure and total: every value is copied or relabelled, nothing is
 * computed beyond exact unit conversions. The analyst's canvas and /narx-izohi call these with the API objects as
 * they arrive; the hypotheses workspace uses the same functions, so all hosts render one mapping.
 */
import type {
  EvidenceGraph,
  EvidenceItem,
  EvidenceLink,
  EvidenceRequest,
  HypothesisEvaluation,
  HypothesisMatrix,
  MatrixRow,
  ObservedExpected,
  RecommendedActions,
} from '../contract.draft'
import { AVAILABILITY_UZ, EPISTEMIC_UZ, RELATIONSHIP_UZ, type Relationship as LinkRelationship } from '../model'
import type { ExpectedEndPoint, EvidenceView, InspectorView, MatrixRowView, Relationship, RequestView, SeriesPoint } from './types'

export function matrixRows(rows: readonly MatrixRow[], requests?: ReadonlyMap<string, EvidenceRequest>): MatrixRowView[] {
  return rows.map((r) => ({
    id: r.hypothesis_id,
    title: r.title_uz,
    version: r.hypothesis_version,
    mechanism: r.mechanism_uz,
    status: r.evaluation_status,
    assessment: r.evidence_assessment ?? null,
    supporting: r.supporting_evidence_ids,
    contradicting: r.contradicting_evidence_ids,
    shared: r.shared_evidence_ids,
    missing: r.missing_data.map((m) => ({ id: m.requirement_id, label: m.label_uz, met: m.met, availability: AVAILABILITY_UZ[m.availability] })),
    method: `${r.method_id}@${r.method_version}`,
    nextStep: r.next_request_id ? (requests?.get(r.next_request_id)?.requested_evidence_uz ?? null) : null,
    retrospective: r.retrospective,
    gatedBy: r.gated_by,
  }))
}

/** The matrix block's props from GET …/hypothesis-matrix (requests name each row's next step when given). */
export function matrixProps(matrix: HypothesisMatrix, requests?: ReadonlyMap<string, EvidenceRequest>) {
  return {
    rows: matrixRows(matrix.rows, requests),
    note: matrix.note_uz,
    retrospectiveReasons: matrix.run?.retrospective ? (matrix.run.retrospective_reasons_uz ?? []) : null,
  }
}

const GROUP: [Relationship, keyof Pick<HypothesisEvaluation, 'supporting_evidence' | 'contradicting_evidence' | 'consistent_evidence' | 'unresolved_evidence'>][] = [
  ['SUPPORTS', 'supporting_evidence'],
  ['CONTRADICTS', 'contradicting_evidence'],
  ['CONSISTENT', 'consistent_evidence'],
  ['UNRESOLVED', 'unresolved_evidence'],
]

function originNote(item: EvidenceItem): string | null {
  const ref = item.open_ref
  if (ref.kind === 'lineage' && ref.dataset_id) return null
  if (ref.kind === 'price_explanation') return 'Asl hisob: narx izohi (omillar tushuntirishi).'
  if (ref.kind === 'none') return 'Asl manba havolasi yo‘q: bu hisob-kitob natijasi.'
  return `Asl yozuv: ${ref.kind}${ref.id ? ` ${ref.id}` : ''}`
}

function evidenceView(group: Relationship, link: EvidenceLink, item: EvidenceItem | undefined): EvidenceView {
  const label = RELATIONSHIP_UZ[link.relationship as LinkRelationship] ?? link.relationship
  if (!item) {
    return { id: link.evidence_id, relationship: group, relationLabel: label, title: null, independent: link.independent, sharedWith: link.shared_with ?? [], values: {}, limitations: [] }
  }
  const ref = item.open_ref
  const ids = ref.observation_ids ?? []
  return {
    id: item.evidence_id,
    relationship: group,
    relationLabel: label,
    title: item.title_uz,
    epistemic: EPISTEMIC_UZ[item.epistemic_type] ?? item.epistemic_type,
    dataClass: item.data_class,
    independent: link.independent,
    sharedWith: link.shared_with ?? [],
    values: item.values,
    units: item.units,
    datasetId: item.dataset_id,
    snapshotId: item.dataset_version?.snapshot_id ?? null,
    period: item.observation_period,
    method: item.method_id ? `${item.method_id}@${item.method_version ?? '–'}` : null,
    model: item.model_version,
    sha256: item.content_sha256,
    limitations: item.limitations_uz ?? [],
    source: ref.kind === 'lineage' && ref.dataset_id ? { datasetId: ref.dataset_id, observationIds: ids, total: item.observation_count ?? ids.length } : null,
    originNote: originNote(item),
  }
}

/** The inspector's props from GET /hypothesis-evaluations/{id}, with the run's evidence graph for the items. */
export function inspectorProps(ev: HypothesisEvaluation, graph?: EvidenceGraph | null): InspectorView {
  const items = new Map((graph?.evidence ?? []).map((e) => [e.evidence_id, e]))
  return {
    id: ev.evaluation_id,
    title: `${ev.hypothesis_id} · ${ev.title_uz}`,
    version: ev.hypothesis_version,
    mechanism: ev.mechanism_uz,
    status: ev.evaluation_status,
    assessment: ev.evidence_assessment ?? null,
    reason: ev.status_reason_uz,
    dataClass: ev.data_origin,
    applicability: ev.applicability_reason_uz,
    retrospectiveReasons: ev.retrospective ? (ev.retrospective_reasons_uz ?? []) : null,
    gatedBy: ev.gated_by ?? [],
    provenance: {
      method: `${ev.method_id}@${ev.method_version}`,
      methodology: ev.methodology_version,
      asOf: ev.as_of,
      observations: ev.source_observation_count,
      sha256: ev.result_sha256,
    },
    tests: ev.tests.map((t) => ({ id: t.test_id, label: t.label_uz, method: `${t.method_id}@${t.method_version}`, outcome: t.outcome, reason: t.reason_uz, statistics: t.statistics })),
    metrics: ev.computed_metrics.map((m) => ({
      id: `${m.name}:${m.evidence_id}`,
      label: m.label_uz,
      evidenceId: m.evidence_id,
      value: m.value,
      unit: m.unit ?? null,
      interval: m.interval?.ci_low != null && m.interval.ci_high != null ? { low: m.interval.ci_low, high: m.interval.ci_high, level: m.interval.level ?? null } : null,
    })),
    evidence: GROUP.flatMap(([group, key]) => ev[key].map((l) => evidenceView(group, l, items.get(l.evidence_id)))),
    missing: ev.required_data.filter((r) => !r.met).map((m) => ({ id: m.requirement_id, label: m.label_uz, availability: AVAILABILITY_UZ[m.availability], detail: m.detail_uz })),
    uncertainty: ev.uncertainty.map((u) => ({ label: u.label_uz, low: u.low, high: u.high, unit: u.unit, level: u.level, note: u.note_uz })),
    competing: ev.competing_hypothesis_ids,
    confounders: ev.confounding_factors_uz,
    limitations: ev.limitations_uz ?? [],
  }
}

export function requestViews(requests: readonly EvidenceRequest[]): RequestView[] {
  return [...requests]
    .sort((a, b) => a.priority_rank - b.priority_rank)
    .map((r) => ({
      id: r.request_id,
      rank: r.priority_rank,
      evidence: r.requested_evidence_uz,
      reason: r.reason_uz,
      expectedValue: r.expected_value_uz,
      priorityReason: r.priority_reason_uz,
      hypotheses: r.hypothesis_ids,
      distinguishes: r.distinguishes,
      period: r.required_period,
      availability: AVAILABILITY_UZ[r.current_availability],
      status: r.review_status,
      history: r.history.map((h) => ({ at: h.at, actor: h.actor?.display_name ?? null, from: h.from_status, to: h.to_status, note: h.note, evidenceId: h.evidence_id })),
    }))
}

/** The action block's props from GET …/recommended-actions. */
export function actionProps(actions: RecommendedActions) {
  return {
    requests: requestViews(actions.evidence_requests),
    analytical: actions.analytical_actions.map((a) => ({ id: `${a.action_id}:${a.hypothesis_ids.join(',')}`, label: a.label_uz, reason: a.reason_uz, hypotheses: a.hypothesis_ids })),
    note: actions.note_uz,
  }
}

/** Region 2's observed series and model end point from GET …/observed-expected. */
export function observedExpectedProps(oe: ObservedExpected) {
  const e = oe.expected
  const expected: ExpectedEndPoint | null = e
    ? {
        observedPct: e.observed_change_pct,
        expectedPct: e.expected_change_pct,
        lowPct: e.interval.ci_low ?? null,
        highPct: e.interval.ci_high ?? null,
        level: e.interval.level ?? null,
        residualPct: e.residual_change_pct,
        residualZ: e.residual_z,
        baseDate: e.base_date,
        endDate: e.end_date,
        model: `${e.model.kind}${e.model.model_version ? ` ${e.model.model_version}` : ''}`,
        fitWindow: e.model.fit_window ?? null,
      }
    : null
  const observed: SeriesPoint[] = oe.observed.map((p) => ({ date: p.date, value: p.value, ref: p.observation_id }))
  return {
    dataClass: oe.data_class,
    unit: oe.unit,
    observed,
    expected,
    expectedUnavailableReason: oe.expected_unavailable_reason_uz ?? (e ? null : 'Ishonchli model moslashtirilmagan.'),
    markers: oe.event_markers.map((m) => ({ date: m.date, label: m.label_uz })),
  }
}
