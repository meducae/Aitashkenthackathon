/**
 * Plain-data props of the shared analytical blocks (directive 08; lead's decision: one implementation for the
 * hypotheses workspace, /narx-izohi and the analyst's canvas). No block fetches its data; adapters.ts maps API
 * objects onto these shapes. Every number a block draws is a value it was given, or an exact unit conversion of one.
 */
import type { EvaluationStatus, EvidenceAssessment } from '../status'

export type HeadingLevel = 2 | 3

export type Scalar = number | string | boolean | null

/** The two status dimensions (status.ts carries their labels, icons and decision-17 colours). */
export type { EvaluationStatus, EvidenceAssessment }

export interface SeriesPoint {
  date: string
  /** Null for a period without an observation: a gap, never interpolated. */
  value: number | null
  /** The stored observation behind the value, when there is one (opens its source row). */
  ref?: string | null
}

export interface ExpectedPathStep {
  date: string
  value: number | null
  low: number | null
  high: number | null
}

/** The model's end point over its window, in percent, for the labels and the interval comparison. */
export interface ExpectedEndPoint {
  observedPct: number
  expectedPct: number
  /** The prediction interval; null bounds when the run reports none (the comparison chart is then not drawn). */
  lowPct: number | null
  highPct: number | null
  /** Nominal interval level as a fraction (0.95): a property of the interval, never of a finding. */
  level: number | null
  residualPct: number | null
  residualZ?: number | null
  baseDate?: string | null
  endDate?: string | null
  /** The model's Uzbek name and version («Narx izohi modeli 1.1.0»). */
  model?: string | null
  /** The model's raw kind/version, for a tooltip only. */
  modelRef?: string | null
  /**
   * The model's training: it ends at the base period (`end`) and covers `periods` grid periods before it. No start is
   * served: the reference's fit_window.start is the event's own baseline, not where training begins (xray-dna).
   */
  training?: { end: string; periods: number | null } | null
}

export interface FactorSeries {
  label: string
  unit: string
  dataClass: string
  points: readonly { date: string; value: number }[]
}

export interface MatrixRowView {
  id: string
  title: string
  version?: string | null
  mechanism: string
  status: EvaluationStatus
  /** Only meaningful when the status is EVALUATED; shown as "Baho yo‘q" otherwise. */
  assessment: EvidenceAssessment | null
  supporting: readonly string[]
  contradicting: readonly string[]
  /** Evidence also counted for other hypotheses: one source, never an independent confirmation. */
  shared: readonly string[]
  missing: readonly { id: string; label: string; met: boolean; availability?: string | null }[]
  method?: string | null
  nextStep?: string | null
  retrospective?: boolean
  gatedBy?: readonly string[]
}

export type Relationship = 'SUPPORTS' | 'CONTRADICTS' | 'CONSISTENT' | 'UNRESOLVED'

export interface EvidenceView {
  id: string
  /** The group it is listed in; `relationLabel` names the precise relationship when it is narrower. */
  relationship: Relationship
  relationLabel?: string | null
  /** Null when the item is not in the run's evidence graph. */
  title: string | null
  epistemic?: string | null
  dataClass?: string | null
  independent: boolean
  sharedWith: readonly string[]
  values: Readonly<Record<string, Scalar>>
  units?: Readonly<Record<string, string>>
  datasetId?: string | null
  snapshotId?: string | null
  period?: { start: string; end: string } | null
  method?: string | null
  model?: string | null
  sha256?: string | null
  limitations: readonly string[]
  /** The original rows behind the item (opened through /sources/lineage by default). */
  source?: { datasetId: string; observationIds: readonly string[]; total: number } | null
  /** What the original is when it is not source rows (a stored analysis, or a computation). */
  originNote?: string | null
}

export interface InspectorView {
  id: string
  title: string
  version?: string | null
  mechanism?: string | null
  status: EvaluationStatus
  assessment: EvidenceAssessment | null
  reason: string
  /** The evaluation's provenance class; one class per analysis, never mixed. */
  dataClass?: string | null
  applicability?: string | null
  /** Non-null when the result is a retrospective reconstruction (empty: no reason given). */
  retrospectiveReasons?: readonly string[] | null
  gatedBy?: readonly string[]
  provenance?: { method?: string | null; methodology?: string | null; asOf?: string | null; observations?: number | null; sha256?: string | null }
  tests: readonly { id: string; label: string; method?: string | null; outcome: string; reason: string; statistics?: Readonly<Record<string, Scalar>> }[]
  metrics?: readonly { id: string; label: string; evidenceId?: string | null; value: Scalar; unit?: string | null; interval?: { low: number; high: number; level: number | null } | null }[]
  evidence: readonly EvidenceView[]
  missing: readonly { id: string; label: string; availability?: string | null; detail?: string | null }[]
  uncertainty?: readonly { label: string; low?: number | null; high?: number | null; unit?: string | null; level?: number | null; note?: string | null }[]
  competing?: readonly string[]
  confounders?: readonly string[]
  limitations: readonly string[]
}

export type { ReviewStatus } from '../model'
import type { ReviewStatus } from '../model'

export interface RequestView {
  id: string
  rank: number
  evidence: string
  reason: string
  expectedValue?: string | null
  priorityReason?: string | null
  hypotheses: readonly string[]
  distinguishes: readonly string[]
  period: { start: string; end: string }
  /** The availability label (already in Uzbek). */
  availability: string
  status: ReviewStatus
  history: readonly { at: string; actor: string | null; from: ReviewStatus | null; to: ReviewStatus; note?: string | null; evidenceId?: string | null }[]
}

/** One simulated path: a run's baseline or scenario, its values and, where the run has one, its replicate band. */
export interface SimulationSeries {
  id: string
  label: string
  role: 'baseline' | 'scenario'
  runId?: string | null
  /** x is a day index from day 0, or an ISO date; a null value is a gap. */
  points: readonly { x: number | string; value: number | null; low?: number | null; high?: number | null }[]
}

/** One note in an investigation's history: an analyst's review of an evaluation, or an analyst record. */
export interface NoteView {
  id: string
  at: string
  author: string | null
  /** What kind of note it is, in words ("E’tiroz", "Tahlilchi yozuvi"). */
  kind: string
  text: string
  /** What it is about (hypothesis ids, an evaluation). */
  subject?: string | null
  dataClass?: string | null
  tags?: readonly { label: string; tone: 'neutral' | 'info' | 'success' | 'warning' }[]
}

type FlowStepId = 'alert' | 'event' | 'hypotheses' | 'tests' | 'evidence' | 'missing' | 'next'

/** One step of the investigation flow (directive 09 §9) with its count from the APIs; null when not known yet. */
export interface FlowStep {
  id: FlowStepId
  label: string
  count: number | null
  /** The element id of the block that shows this step, when it is on the page. */
  target?: string | null
}

/**
 * Market replay (decision 46) as xray-surveillance's GET /surveillance/replay returns it (ReplayOut); the generated
 * type fits structurally. Values are sparse (only stored observations), prices are decimal strings, episodes and
 * signals are as known on each day.
 */
export interface ReplayLike {
  /** `demo` marks labelled sample data (decision 53); it lives in the DataContext with the dataset's label. */
  context: { dataset_id: string; dataset_label?: string; demo?: boolean }
  data_class: string
  demo?: boolean
  /**
   * The dates with a stored observation, in order, when the server lists them (directive 11 §14, proposed by
   * xray-surveillance); without it they are read off the frames' values.
   */
  observation_dates?: readonly string[]
  product_key: string
  price_type: string
  /** The replay's window as the server resolved it (without dates: the last 60 trading days). */
  date_from?: string
  date_to?: string
  series: readonly ReplaySeriesLike[]
  series_total: number
  frames: readonly ReplayFrameLike[]
  limitations: readonly string[]
}

export interface ReplaySeriesLike {
  series_key: string
  entity_id: string
  entity_label: string
  spec_label: string
  region_id?: string | null
  price_unit_label: string
}

export interface ReplayValueLike {
  series_key: string
  /** A decimal string, shown as given and parsed only to draw. */
  price: string
  observation_ids: readonly string[]
}

interface ReplayEpisodeLike {
  episode_key: string
  series_key: string
  start_date: string
  before_price: string
  last_price: string
  increases: number
  cumulative_pct: number
  status: 'ongoing' | 'closed'
}

interface ReplaySignalLike {
  signal_key: string
  kind: string
  title: string
  series_key: string
  priority_tier: 'high' | 'medium' | 'low' | 'info'
}

export interface ReplayFrameLike {
  date: string
  trading_day: boolean
  values: readonly ReplayValueLike[]
  episodes: readonly ReplayEpisodeLike[]
  signals: readonly ReplaySignalLike[]
}

/** What a chart states (directive 11 §20): its source, frequency, period and availability cut (the unit is the block's). */
export interface ChartDisclosure {
  source: string
  freq?: 'day' | 'week' | 'month' | null
  period?: { start: string; end: string } | null
  /** The availability cut of everything shown (a replay frame, the run's as-of or the event's availability). */
  asOf?: string | null
}

/**
 * An observation data quality excluded, limited or reviewed, as xray-hypotheses' observed-expected returns it
 * (QualityMarker, session/hypotheses 882d87f). Placed by date only: an excluded price may be an artefact.
 */
export interface QualityMarkerLike {
  date: string
  observation_id: string
  entity_id: string
  reliability_state: string
  /** Not eligible: never in the series, the event or any statistic. */
  excluded: boolean
  label_uz: string
  findings: readonly { rule_id: string; title_uz: string | null; classification: string | null; decision: string | null; resulting_state: string }[]
}
