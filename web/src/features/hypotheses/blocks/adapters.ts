/**
 * Contract objects onto the blocks' plain-data props. Pure and total: every value is copied or relabelled, nothing is
 * computed beyond exact unit conversions. The analyst's canvas and /narx-izohi call these with the API objects as
 * they arrive; the hypotheses workspace uses the same functions, so all hosts render one mapping.
 */
import type {
  AnalystEvidenceOut,
  CounterfactualComparison,
  EvidenceGraph,
  EvidenceItem,
  EvidenceLink,
  EvidenceRequest,
  HypothesisEvaluation,
  HypothesisMatrix,
  HypothesisMatrixRow,
  ObservedExpected,
  RecommendedActions,
} from '../../../api/generated/contracts'
import { AVAILABILITY_UZ, EPISTEMIC_UZ, RECORD_STATUS, RELATIONSHIP_UZ, REVIEW_KIND_UZ, type Relationship as LinkRelationship } from '../model'
import type { ExpectedEndPoint, ExpectedPathStep, EvidenceView, FlowStep, InspectorView, MatrixRowView, NoteView, QualityMarkerLike, Relationship, RequestView, SeriesPoint } from './types'

export function matrixRows(rows: readonly HypothesisMatrixRow[], requests?: ReadonlyMap<string, EvidenceRequest>): MatrixRowView[] {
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
/**
 * One period of the expected path GET …/observed-expected returns (xray-hypotheses): the decomposition's expected value
 * and its band in the observed series' unit. Periods without a decomposition are absent, never interpolated. Read
 * structurally, so the generated ObservedExpected fits it as it gains the field.
 */
export interface ExpectedPathPointLike {
  date: string
  observed: number | null
  expected: number
  expected_low: number
  expected_high: number
  n_obs: number
}

/** The model's name once: its version string when it already names the kind (price_explanation/1.1.0), else both. */
function modelName(kind: string, version: string | null | undefined): string {
  if (!version) return kind
  return version.startsWith(kind) ? version : `${kind} ${version}`
}

/** The additive observed-expected fields of xray-hypotheses 882d87f (directive 11); absent on older servers. */
export interface ObservedExpectedChartFields {
  expected_path?: readonly ExpectedPathPointLike[]
  dataset_id?: string | null
  period?: { start: string; end: string } | null
  as_of?: string | null
  quality_markers?: readonly QualityMarkerLike[]
  quality_markers_total?: number
}

export function observedExpectedProps(oe: ObservedExpected & ObservedExpectedChartFields) {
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
        model: modelName(e.model.kind, e.model.model_version),
        // Only fit_window.end (the base period, where training stops) and the row count are the training's own.
        training: e.model.fit_window?.end
          ? { end: e.model.fit_window.end, periods: typeof e.model.diagnostics?.training_rows === 'number' ? e.model.diagnostics.training_rows : null }
          : null,
      }
    : null
  const observed: SeriesPoint[] = oe.observed.map((p) => ({ date: p.date, value: p.value, ref: p.observation_id }))
  return {
    dataClass: oe.data_class,
    unit: oe.unit,
    observed,
    // Drawn only beside a model's end point: without one the API gives no expected side at all.
    expectedPath: e ? (oe.expected_path ?? []).map((p) => ({ date: p.date, value: p.expected, low: p.expected_low, high: p.expected_high })) : [],
    expected,
    expectedUnavailableReason: oe.expected_unavailable_reason_uz ?? (e ? null : 'Ishonchli model moslashtirilmagan.'),
    markers: oe.event_markers.map((m) => ({ date: m.date, label: m.label_uz })),
    disclosure: oe.dataset_id && oe.period ? { source: oe.dataset_id, freq: oe.freq, period: oe.period, asOf: oe.as_of ?? null } : null,
    qualityMarkers: oe.quality_markers ?? [],
    qualityTotal: oe.quality_markers_total ?? oe.quality_markers?.length ?? 0,
  }
}

/**
 * The fields of GET /simulation/runs/{id}/paths (RunPaths, xray-simulation) the comparison reads; the generated type
 * fits it structurally once it is in api/generated.
 */
export interface RunPathsLike {
  run_id: string
  role: string
  freq: 'day' | 'week'
  unit: string
  interval_label: string
  data_class: 'simulation_output'
  notes: readonly string[]
  paths: readonly {
    product_key: string
    period: string
    price_wavg: number | null
    price_wavg_lo: number | null
    price_wavg_hi: number | null
    change_pct: number | null
    change_pct_lo: number | null
    change_pct_hi: number | null
  }[]
}

/**
 * Runs' paths for one product onto the comparison: the cumulative change from the base period (each replicate
 * against its own base, the server's band) or the price level with its replicate interval. Runs of one comparison
 * share their frequency (and, for price levels, their unit); a mismatch throws rather than drawing them on one axis,
 * so a host calls this where it can show the error (a memo with a try, not bare in render).
 */
export function runPathsProps(runs: readonly RunPathsLike[], opts: { productKey: string; measure?: 'change' | 'price' }) {
  const measure = opts.measure ?? 'change'
  const freqs = new Set(runs.map((r) => r.freq))
  if (freqs.size > 1) throw new Error('runs of one comparison must share their frequency')
  const units = new Set(runs.map((r) => r.unit))
  if (measure === 'price' && units.size > 1) throw new Error('runs of one comparison must share their unit')
  const series = runs.map((r) => {
    const role: 'baseline' | 'scenario' = r.role === 'baseline' ? 'baseline' : 'scenario'
    return {
      id: r.run_id,
      runId: r.run_id,
      label: `${role === 'baseline' ? 'Bazaviy' : 'Stsenariy'} ${r.run_id.slice(0, 8)}`,
      role,
      points: r.paths
        .filter((p) => p.product_key === opts.productKey)
        .sort((a, b) => (a.period < b.period ? -1 : a.period > b.period ? 1 : 0))
        .map((p) =>
          measure === 'change'
            ? { x: p.period, value: p.change_pct, low: p.change_pct_lo, high: p.change_pct_hi }
            : { x: p.period, value: p.price_wavg, low: p.price_wavg_lo, high: p.price_wavg_hi },
        ),
    }
  })
  return {
    series,
    x: 'date' as const,
    unit: measure === 'change' ? '% (bazaviy davrdan)' : (runs[0]?.unit ?? ''),
    // Each run's band is its own replicate range ("n = …" differs between runs): name every distinct one.
    intervalLabel: [...new Set(runs.map((r) => r.interval_label))].join('; ') || null,
    notes: [...new Set(runs.flatMap((r) => r.notes))],
  }
}

/** The hypotheses counterfactual comparison (POST …/counterfactual/compare) onto the same block. */
export function counterfactualProps(cmp: CounterfactualComparison) {
  return {
    series: cmp.paths.map((p) => ({
      id: p.run_id,
      runId: p.run_id,
      label: p.role === 'baseline' ? 'Bazaviy' : p.mechanism,
      role: p.role,
      // The generated tuple type is loose ([unknown, unknown, ...]); the server sends (day, percent) number pairs. A
      // band is used only when both bounds align with the points; otherwise the path is drawn without one.
      points: p.points.map((pt, i) => {
        const band = p.low?.length === p.points.length && p.high?.length === p.points.length
        return { x: Number(pt[0]), value: Number(pt[1]), low: band ? (p.low?.[i] ?? null) : null, high: band ? (p.high?.[i] ?? null) : null }
      }),
    })),
    x: 'day' as const,
    unit: '% (0-kundan)',
    intervalLabel: [...new Set(cmp.paths.map((p) => p.interval_label).filter((l): l is string => Boolean(l)))].join('; ') || null,
  }
}

/** An evaluation's review history as notes. */
export function notesFromEvaluation(ev: HypothesisEvaluation): NoteView[] {
  return (ev.reviews ?? []).map((r) => ({
    id: `review:${r.id}`,
    at: r.created_at,
    author: r.created_by.display_name,
    kind: REVIEW_KIND_UZ[r.kind] ?? r.kind,
    text: r.note,
    subject: `${ev.hypothesis_id} · v${ev.hypothesis_version}`,
  }))
}

/** Analyst records as notes, with their state (active, superseded, withdrawn) and verification. */
export function notesFromRecords(records: readonly AnalystEvidenceOut[]): NoteView[] {
  return records.map((r) => ({
    id: `record:${r.record_id}`,
    at: r.created_at,
    author: r.created_by.display_name,
    kind: 'Tahlilchi yozuvi',
    text: r.status === 'withdrawn' && r.withdrawn_reason ? `${r.title} — qaytarib olindi: ${r.withdrawn_reason}` : r.note ? `${r.title} — ${r.note}` : r.title,
    subject: r.hypothesis_ids.join(', ') || null,
    dataClass: r.data_class,
    tags: [RECORD_STATUS[r.status], ...(r.verified ? [{ label: 'Tasdiqlangan', tone: 'success' as const }] : [])],
  }))
}

const CLOSED_REVIEW: ReadonlySet<string> = new Set(['accepted', 'rejected', 'not_needed'])

/**
 * The flow's counts from what the page already loaded: the case's signals, its market events, the matrix, the run's
 * evidence graph and its recommended actions. Missing information counts distinct unmet requirements across the
 * hypotheses; evidence counts items once however many hypotheses use them.
 */
export function flowSteps(input: {
  signals?: number | null
  events?: number | null
  matrix?: HypothesisMatrix | null
  graph?: EvidenceGraph | null
  actions?: RecommendedActions | null
}): FlowStep[] {
  const { matrix, graph, actions } = input
  const missing = matrix ? new Set(matrix.rows.flatMap((r) => r.missing_data.filter((m) => !m.met).map((m) => m.requirement_id))).size : null
  return [
    { id: 'alert', label: 'Signal', count: input.signals ?? null },
    { id: 'event', label: 'Bozor hodisasi', count: input.events ?? null, target: 'hodisa' },
    { id: 'hypotheses', label: 'Gipotezalar', count: matrix ? matrix.rows.length : null, target: 'gipotezalar' },
    { id: 'tests', label: 'Analitik testlar', count: graph ? graph.nodes.filter((n) => n.ref.node_type === 'analytical_test').length : null, target: 'dalillar' },
    { id: 'evidence', label: 'Dalillar', count: graph ? graph.evidence.length : null, target: 'dalillar' },
    { id: 'missing', label: 'Yetishmayotgan ma’lumot', count: missing, target: 'gipotezalar' },
    { id: 'next', label: 'Keyingi qadam', count: actions ? actions.evidence_requests.filter((r) => !CLOSED_REVIEW.has(r.review_status)).length : null, target: 'harakatlar' },
  ]
}

/**
 * The fields of a price explanation (GET /price-explanations/{id}, xray-dna) the observed-vs-expected block reads,
 * including its path: cumulative log changes from the base period (path[0] all zero; a null observed_log is a
 * missing period; expected values are null when the decomposition is not valid). The generated ExplanationOut fits
 * it structurally.
 */
export interface ExplanationLike {
  context: { provenance: string; dataset_id?: string; dataset_label?: string }
  event_start: string
  event_end: string
  observed_change_pct: number
  expected_change_pct: number | null
  residual_change_pct: number | null
  prediction_interval: { ci_low?: number | null; ci_high?: number | null; level?: number | null } | null
  model_version: string
  path?: readonly { period: string; observed_log: number | null; expected_log: number | null; expected_low_log: number | null; expected_high_log: number | null }[]
  base_price?: number | null
  unit_label?: string | null
}

export const PERCENT_FROM_BASE = '% (bazaviy davrga nisbatan)'

/**
 * The observed-vs-expected block from a price explanation. Values are exact conversions of the path's log changes:
 * the price level base_price·e^log when the series has one unit, otherwise the change 100·(e^log − 1) in percent
 * from the base period. Nothing is drawn as expected when the engine reports no valid model.
 */
export function fromExplanation(ex: ExplanationLike) {
  const price = ex.base_price != null && ex.base_price > 0 && ex.unit_label != null
  const base = ex.base_price ?? 0
  const conv = (log: number | null) => (log === null ? null : price ? base * Math.exp(log) : 100 * Math.expm1(log))
  const path = ex.path ?? []
  const observed: SeriesPoint[] = path.map((s) => ({ date: s.period, value: conv(s.observed_log), ref: null }))
  const expectedPath: ExpectedPathStep[] = path.map((s) => ({ date: s.period, value: conv(s.expected_log), low: conv(s.expected_low_log), high: conv(s.expected_high_log) }))
  const pi = ex.prediction_interval
  const expected: ExpectedEndPoint | null =
    ex.expected_change_pct === null
      ? null
      : {
          observedPct: ex.observed_change_pct,
          expectedPct: ex.expected_change_pct,
          lowPct: pi?.ci_low ?? null,
          highPct: pi?.ci_high ?? null,
          level: pi?.level ?? null,
          residualPct: ex.residual_change_pct,
          baseDate: path[0]?.period ?? ex.event_start,
          endDate: path.at(-1)?.period ?? ex.event_end,
          model: ex.model_version,
        }
  return {
    dataClass: ex.context.provenance,
    // The chart names its source (directive 11 §20); the grid's periods carry no frequency of their own here.
    disclosure: ex.context.dataset_label || ex.context.dataset_id ? { source: ex.context.dataset_label ?? ex.context.dataset_id ?? '' } : null,
    unit: price ? (ex.unit_label as string) : PERCENT_FROM_BASE,
    observed,
    expectedPath: expected && expectedPath.some((s) => s.value !== null) ? expectedPath : null,
    expected,
    expectedUnavailableReason: expected ? null : 'Ishonchli model moslashtirilmagan: kutilgan qiymat hisoblanmadi.',
    window: { start: ex.event_start, end: ex.event_end },
  }
}
