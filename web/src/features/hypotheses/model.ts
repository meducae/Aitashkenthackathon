/**
 * Adapters from the hypotheses contract to what the regions draw, and the Uzbek words for its enums. Pure functions:
 * every number they return is an API value or an exact unit conversion of one (percent ↔ log points).
 */
import type { AnalystEvidenceOut, EvidenceRequest, ExplanationOut, HypothesisMatrixRow, MarketEvent, MarketEventSource, ObservedExpected } from '../../api/generated/contracts'
import { ApiProblem } from '../../api/client'
import { openAnalyst } from '../analyst/context'
import { explanationHref } from '../uzex/jumpModel'
import type { CaseRef } from './api'
import { isMarketId } from './marketId'
import type { Decomposition, EventMarker, MovementComparison } from './charts'
import type { MatrixRowView } from './blocks/types'
import { assessmentOf, EVALUATION_STATUS, isUnresolved, type EvidenceAssessment, type StatusPresentation } from './status'

export type Availability = EvidenceRequest['current_availability']
export type ReviewStatus = EvidenceRequest['review_status']
export type Relationship = 'SUPPORTS' | 'CONTRADICTS' | 'CONSISTENT_WITH' | 'REQUIRES' | 'DEPENDS_ON' | 'ALTERNATIVE_TO' | 'DERIVED_FROM' | 'UNRESOLVED'

export const CASE_STATUS_UZ: Record<CaseRef['status'], string> = {
  open: 'Ochiq',
  in_review: 'Ko‘rib chiqilmoqda',
  awaiting_evidence: 'Dalil kutilmoqda',
  escalated: 'Yuqoriga uzatilgan',
  closed_no_action: 'Yopilgan: chora ko‘rilmadi',
  closed_referred: 'Yopilgan: yuborilgan',
}

export const CLOSED_STATUSES: ReadonlySet<CaseRef['status']> = new Set(['closed_no_action', 'closed_referred'])

export const EVENT_TYPE_UZ: Record<MarketEvent['event_type'], string> = {
  sudden_price_increase: 'Keskin narx o‘sishi',
  persistent_price_increase: 'Barqaror narx o‘sishi',
  structural_change_point: 'Tuzilmaviy o‘zgarish nuqtasi',
  repeated_parallel_movement: 'Takroriy parallel harakat',
  sharp_price_swing: 'Keskin narx tebranishi',
  abnormal_benchmark_deviation: 'Benchmarkdan g‘ayrioddiy chetlanish',
  offered_supply_reduction: 'Taklif hajmining qisqarishi',
  unusual_auction_premium: 'G‘ayrioddiy auksion ustamasi',
  regional_price_divergence: 'Hududiy narx tafovuti',
  wholesale_retail_divergence: 'Ulgurji va chakana tafovuti',
  unusual_price_decrease: 'G‘ayrioddiy narx pasayishi',
  data_integrity_anomaly: 'Ma’lumot yaxlitligi anomaliyasi',
  analyst_interval: 'Tahlilchi tanlagan oraliq',
  simulated_scenario: 'Simulyatsiya stsenariysi',
}

/**
 * Uzbek names of the 19 method_ids the hypotheses engine emits (names from xray-hypotheses, the engine's owner), by
 * method_id without its version. The id and version stay available as a tooltip; the page never shows them as text.
 */
const METHOD_UZ: Record<string, string> = {
  'explanation.wholesale_pass_through': 'Ulgurji narx uzatilishi (narx izohi modeli)',
  'explanation.exchange_rate_pass_through': 'Valyuta kursi uzatilishi (narx izohi modeli)',
  'explanation.inflation': 'Inflyatsiya omili (narx izohi modeli)',
  'explanation.seasonal_profile': 'Mavsumiylik profili (narx izohi modeli)',
  'supply.co_movement': 'Taklif hajmi va narxning birgalikdagi harakati',
  'promotion.regular_price_return': 'Aksiyadan keyin odatiy narxga qaytish',
  'comparability.product_identity': 'Mahsulot taqqoslanuvchanligi tekshiruvi',
  'ownership.within_between': 'Bir egalik ichida va egaliklar o‘rtasida taqqoslash',
  'geography.distance_competitors': 'Raqobatchilargacha masofa',
  'strategic.leader_follower': 'Narx yetakchisi va ergashuvchilar tahlili',
  'screening.residual_synchronization': 'Qoldiqlar sinxronligi',
  'enterprise.documented_cost': 'Hujjatlashtirilgan korxona xarajati',
  'auction.premium_baseline': 'Auksion ustamasi va bazaviy taqsimot',
  'integrity.lineage_checks': 'Ma’lumot yaxlitligi va kelib chiqishi tekshiruvi',
  // On evidence items, not registry hypotheses.
  'explanation.explain': 'Narx izohi modeli',
  'explanation.driver_series': 'Omil qatori',
  'market_dna.parameter_set': 'Bozor DNKsi parametrlari',
  'events.normalize': 'Hodisani normallashtirish',
  'analyst.record': 'Tahlilchi yozuvi',
}

/** A method's Uzbek name from its id ("name@version" or "name"); an id outside the list reads as a plain method, never raw. */
export function methodLabel(method: string): string {
  return METHOD_UZ[method.split('@')[0]] ?? 'Tahliliy usul'
}

const MODEL_UZ: Record<string, string> = {
  price_explanation: 'Narx izohi modeli',
  market_dna: 'Bozor DNKsi modeli',
  // The other kinds of the hypotheses contract's ModelReference.
  lag_model: 'Kechikish modeli',
  seasonal_profile: 'Mavsumiylik profili',
  residual_correlation: 'Qoldiqlar korrelyatsiyasi',
  rule: 'Qoida',
}

/** A ModelReference (kind and version) by its Uzbek name and version, never the raw "kind/version" string. */
export function modelRefLabel(kind: string, version: string | null | undefined): string {
  if (!version) return modelLabel(kind)
  return modelLabel(version.startsWith(`${kind}/`) || version.startsWith(kind) ? version : `${kind}/${version}`)
}

/** A regulatory registry entry's status (reg.entries.status). */
export const ENTRY_STATUS_UZ: Record<string, string> = {
  verified_from_source: 'manbadan tasdiqlangan',
  team_list_unverified: 'jamoa ro‘yxati, manbadan tasdiqlanmagan',
  expired: 'muddati o‘tgan',
  superseded: 'yangisi bilan almashtirilgan',
}

const CALENDAR_BASIS_UZ: Record<string, string> = {
  official_schedule: 'rasmiy savdo jadvali',
  weekday_rule: 'ish kunlari qoidasi',
  observed_activity: 'kuzatilgan savdo kunlari',
  observed: 'kuzatilgan savdo kunlari',
}

/**
 * The observation calendar in words: a basis (official_schedule, weekday_rule, observed_activity) or a calendar id
 * ("trading_calendar:<dataset>:observed") read by its last part. The raw value stays available as a tooltip.
 */
export function calendarLabel(value: string): string {
  const basis = CALENDAR_BASIS_UZ[value] ?? CALENDAR_BASIS_UZ[value.split(':').pop() ?? '']
  return basis ? `savdo kalendari, ${basis}` : 'savdo kalendari'
}

/** A model version's Uzbek name with its version number ("price_explanation/1.1.0" → "Narx izohi modeli 1.1.0"). */
export function modelLabel(model: string): string {
  const [name, version] = model.split('/')
  return `${MODEL_UZ[name] ?? 'Model'}${version ? ` ${version}` : ''}`
}

/** A methodology version's number only ("hypotheses/1.0.0" → "1.0.0"). */
export const methodologyVersion = (methodology: string) => methodology.split('/').pop() ?? methodology

export const PRICE_CLASS_UZ: Record<MarketEvent['price_class'], string> = {
  transaction: 'bitim narxi',
  quotation: 'kotirovka',
  initial_auction: 'auksion boshlang‘ich narxi',
  range_bound: 'kunlik oraliq chegarasi',
  retail: 'chakana narx',
  aggregate: 'agregat narx',
  simulated: 'simulyatsiya narxi',
}

/** Uzbek names of stored price types (the server's surveillance PRICE_TYPE_LABELS_UZ); an unlisted type shows its code. */
export const PRICE_TYPE_UZ: Readonly<Record<string, string>> = {
  range_min: 'minimal narx',
  range_max: 'maksimal narx',
  executed: 'bitim narxi',
  initial_offered: 'boshlang‘ich (taklif) narx',
  listed: 'e’lon qilingan narx',
  avg_transaction: 'o‘rtacha bitim narxi',
  weighted_avg: 'hajm bo‘yicha o‘rtacha bitim narxi',
  average_market: 'o‘rtacha bozor narxi',
  district_average: 'tuman o‘rtacha narxi',
  retail_shelf: 'do‘kon peshtaxta narxi',
  receipt_line: 'chek qatori narxi',
  simulated: 'simulyatsiya narxi',
}

/**
 * The price types to choose from when an interval's series holds several (problem price_type_required, whose
 * price_types lists them comma-separated): the server never mixes types, so the analyst picks one. Empty otherwise.
 */
export function priceTypeChoices(error: unknown): string[] {
  if (!(error instanceof ApiProblem) || error.code !== 'price_type_required') return []
  const raw = error.body.price_types
  if (typeof raw !== 'string') return []
  return [...new Set(raw.split(',').map((t) => t.trim()).filter(Boolean))]
}

export const MARKET_TYPE_UZ: Record<MarketEvent['market_type'], string> = {
  exchange: 'birja',
  wholesale: 'ulgurji',
  retail: 'chakana',
}

export const OWNER_VERIFICATION_UZ: Record<MarketEvent['owner_verification'], string> = {
  verified: 'egalik tasdiqlangan',
  partly_verified: 'egalik qisman tasdiqlangan',
  not_verified: 'egalik tasdiqlanmagan',
  aggregate: 'agregat qator (korxona emas)',
}

export const ORIGIN_UZ: Record<MarketEvent['source']['origin'], string> = {
  signal: 'Signal',
  surveillance_episode: 'O‘sish epizodi',
  analyst_interval: 'Tahlilchi oralig‘i',
  simulation_run: 'Simulyatsiya',
}

export const QUALITY_UZ: Record<MarketEvent['data_quality_status'], { label: string; tone: 'success' | 'warning' | 'critical' | 'neutral' }> = {
  passed: { label: 'Tekshiruvdan o‘tdi', tone: 'success' },
  passed_with_limitations: { label: 'Cheklovlar bilan o‘tdi', tone: 'warning' },
  // A failed source validation is one of decision 17's red cases.
  failed: { label: 'Manba tekshiruvidan o‘tmadi', tone: 'critical' },
  not_checked: { label: 'Tekshirilmagan', tone: 'neutral' },
}

export const AVAILABILITY_UZ: Record<Availability, string> = {
  available_in_snapshot: 'Snapshotda bor',
  public_source_not_ingested: 'Ochiq manba bor, yuklanmagan',
  requires_authorization: 'Ruxsat talab qilinadi',
  analyst_can_provide: 'Tahlilchi biriktira oladi',
  not_in_platform: 'Platformada manbasi yo‘q',
}

export const REVIEW_STATUS_UZ: Record<ReviewStatus, string> = {
  proposed: 'Taklif qilingan',
  requested: 'So‘ralgan',
  received: 'Olingan',
  under_review: 'Ko‘rib chiqilmoqda',
  accepted: 'Qabul qilingan',
  rejected: 'Rad etilgan',
  not_needed: 'Kerak emas',
}

/** The review transitions an analyst may record next (the server enforces its own rules and keeps the history). */
export const NEXT_REVIEW: Record<ReviewStatus, readonly ReviewStatus[]> = {
  proposed: ['requested', 'not_needed'],
  requested: ['received', 'not_needed'],
  received: ['under_review'],
  under_review: ['accepted', 'rejected'],
  accepted: [],
  rejected: ['requested'],
  not_needed: ['proposed'],
}

export const RELATIONSHIP_UZ: Record<Relationship, string> = {
  SUPPORTS: 'qo‘llab-quvvatlaydi',
  CONTRADICTS: 'zid',
  CONSISTENT_WITH: 'zid emas',
  REQUIRES: 'talab qiladi',
  DEPENDS_ON: 'bog‘liq',
  ALTERNATIVE_TO: 'muqobil',
  DERIVED_FROM: 'hosil qilingan',
  UNRESOLVED: 'hal qilinmagan',
}

export const EPISTEMIC_UZ: Record<string, string> = {
  observed: 'Kuzatuv',
  model_estimate: 'Model bahosi',
  assumption: 'Faraz',
  synthetic_evaluation: 'Sintetik baholash',
  simulation: 'Simulyatsiya',
}

/** The factors in the timeline, each once, with the explanation engine's own label. */
export function factorsOf(oe: ObservedExpected): { id: string; label: string }[] {
  const seen = new Map<string, string>()
  for (const p of oe.factor_timeline) if (!seen.has(p.factor)) seen.set(p.factor, p.label_uz)
  return [...seen].map(([id, label]) => ({ id, label }))
}

/** The event's markers for the price chart, in the API's words. */
export function eventMarkers(oe: ObservedExpected): EventMarker[] {
  return oe.event_markers
    .map((m) => ({ date: String(m['date'] ?? ''), kind: String(m['kind'] ?? ''), label: String(m['label_uz'] ?? '') }))
    .filter((m) => m.date !== '')
}

/**
 * Observed against expected change over the explanation's window. Observed comes from the explanation run (the same
 * window as its expected change), so the two are comparable; without a fitted model there is nothing to compare.
 */
export function movementOf(oe: ObservedExpected): MovementComparison | null {
  const e = oe.expected
  if (!e) return null
  const { ci_low, ci_high, level } = e.interval
  if (ci_low == null || ci_high == null || level == null) return null
  return {
    observed_pct: e.observed_change_pct,
    expected_pct: e.expected_change_pct,
    low_pct: ci_low,
    high_pct: ci_high,
    level,
    residual_pct: e.residual_change_pct,
  }
}

const logPoints = (pct: number) => 100 * Math.log1p(pct / 100)

/**
 * The waterfall of a valid decomposition, or null: only factors with an estimated contribution, in log points, which
 * add up exactly with the residual to the observed change (the engine's own identity). Not drawn when the API says the
 * decomposition is not valid.
 */
export function decompositionOf(ex: Pick<ExplanationOut, 'decomposition_valid' | 'residual_change_pct' | 'factors' | 'observed_change_pct'>): Decomposition | null {
  if (!ex.decomposition_valid || ex.residual_change_pct == null) return null
  const contributions = ex.factors
    .filter((f) => f.contribution_log != null && f.evidence_state !== 'not_evaluated')
    .map((f) => ({
      factor: f.factor,
      label: typeof f.details['label_uz'] === 'string' ? f.details['label_uz'] : f.factor,
      log_points: 100 * (f.contribution_log as number),
      pct: f.contribution_pct ?? null,
    }))
  if (contributions.length === 0) return null
  return {
    total_log_points: logPoints(ex.observed_change_pct),
    total_pct: ex.observed_change_pct,
    contributions,
    unexplained_log_points: logPoints(ex.residual_change_pct),
    unexplained_pct: ex.residual_change_pct,
  }
}

export type AssessmentFilter = 'all' | 'unresolved' | EvidenceAssessment | 'no_assessment'
export type DataFilter = 'all' | 'complete' | 'missing'

/** Matrix filters: by assessment (or "unresolved", or no assessment at all) and by evidence availability. */
export function filterRows<R extends MatrixRowView>(rows: readonly R[], assessment: AssessmentFilter, data: DataFilter): R[] {
  return rows.filter((r) => {
    if (data === 'complete' && r.missing.some((m) => !m.met)) return false
    if (data === 'missing' && !r.missing.some((m) => !m.met)) return false
    if (assessment === 'all') return true
    if (assessment === 'unresolved') return isUnresolved(r.status, r.assessment)
    if (assessment === 'no_assessment') return r.status !== 'EVALUATED'
    return r.status === 'EVALUATED' && r.assessment === assessment
  })
}

/** Counts per assessment for the filter chips (evaluated rows only; the rest have no assessment). */
export function assessmentCounts(rows: readonly MatrixRowView[]): Record<string, number> {
  const out: Record<string, number> = { all: rows.length, unresolved: 0, no_assessment: 0 }
  for (const r of rows) {
    if (isUnresolved(r.status, r.assessment)) out['unresolved'] += 1
    if (r.status !== 'EVALUATED') out['no_assessment'] += 1
    else if (r.assessment) out[r.assessment] = (out[r.assessment] ?? 0) + 1
  }
  return out
}

/** Several hypotheses are supported at once: the workspace says so instead of picking one explanation. */
export function supportedTogether(rows: readonly MatrixRowView[]): string[] {
  return rows.filter((r) => r.status === 'EVALUATED' && r.assessment === 'SUPPORTING_EVIDENCE').map((r) => r.id)
}

/** Signals of the case that can become a market event (origin by the engine that produced them). */
/** A case signal as an event source; the server records the producing engine itself. */
export function eventSourceOf(signal: CaseRef['signals'][number]): MarketEventSource {
  return { origin: 'signal', signal_id: signal.signal_id }
}

/**
 * The case's own scope as an analyst interval: its dataset, product, period and entities (none: the market median
 * series). Null when the scope does not name a series and a period, or for simulation output (simulated events start
 * from a simulation run).
 */
export function scopeEventOf(c: CaseRef): MarketEventSource | null {
  if (!c.dataset_id || !c.product_key || !c.period_start || !c.period_end) return null
  if (c.data_classes.includes('simulation_output')) return null
  return {
    origin: 'analyst_interval',
    dataset_id: c.dataset_id,
    product_key: c.product_key,
    observation_start: c.period_start,
    observation_end: c.period_end,
    entity_ids: c.entity_ids ?? [],
    // A malformed id never reaches the event (the case stores it as opaque text); the server then derives the area.
    market_id: c.market_id && isMarketId(c.market_id) ? c.market_id : null,
    mode: c.data_classes.includes('synthetic_evaluation') ? 'synthetic_evaluation' : 'observed',
  }
}

/** A long id shortened for display (the full id stays in the API and the report). */
export function shortId(id: string) {
  return id.length > 10 ? id.slice(0, 8) : id
}

/** Rows by what they show: the assessment when evaluated, otherwise the evaluation status; in first-seen order. */
export function stateTally(rows: readonly HypothesisMatrixRow[]): { p: StatusPresentation; ids: string[] }[] {
  const out = new Map<string, { p: StatusPresentation; ids: string[] }>()
  for (const r of rows) {
    const p = r.evaluation_status === 'EVALUATED' ? assessmentOf(r.evaluation_status, r.evidence_assessment) : EVALUATION_STATUS[r.evaluation_status]
    const entry = out.get(p.label) ?? { p, ids: [] }
    entry.ids.push(r.hypothesis_id)
    out.set(p.label, entry)
  }
  return [...out.values()]
}

/** Kinds of an analyst's review note on an evaluation (it never changes the evaluation's status). */
export const REVIEW_KIND_UZ: Record<string, string> = {
  note: 'Izoh',
  accepted_for_case: 'Tekshiruv uchun qabul qilindi',
  disputed: 'E’tiroz',
  needs_rerun: 'Qayta hisoblash kerak',
}

export const RECORD_STATUS: Record<AnalystEvidenceOut['status'], { label: string; tone: 'neutral' | 'info' }> = {
  active: { label: 'Faol', tone: 'info' },
  superseded: { label: 'Almashtirilgan', tone: 'neutral' },
  withdrawn: { label: 'Qaytarib olingan', tone: 'neutral' },
}

/**
 * Directive 14 §9: the event's context carried to the screens that hold it. These are its one enterprise series on
 * /uzex, the price explanation and the AI analyst (which reads the stored event itself). They are built from the event
 * alone, so no key of an earlier selection carries over. Null where the event cannot be pinned to one dataset (and, for
 * the series, to one exchange enterprise). A synthetic-sample event keeps the synthetic mode (eval=1).
 */
export function eventContextLinks(event: MarketEvent): { series: string | null; explanation: string | null; analyst: string | null } {
  if (event.source_dataset_ids.length !== 1) return { series: null, explanation: null, analyst: null }
  const dataset = event.source_dataset_ids[0]
  const synthetic = event.data_origin === 'synthetic_evaluation'
  const entity = event.enterprise_ids.length === 1 ? event.enterprise_ids[0] : null
  let series: string | null = null
  if (entity && event.market_type === 'exchange') {
    const q = new URLSearchParams({ dataset, product: event.product_key, price_type: event.price_type, date: event.observation_end })
    if (synthetic) q.set('eval', '1')
    series = `/uzex/${encodeURIComponent(entity)}?${q.toString()}`
  }
  const explanation = explanationHref({
    dataset_id: dataset,
    product_key: event.product_key,
    entity_id: entity,
    price_type: event.price_type,
    start_date: event.observation_start,
    end_date: event.observation_end,
    data_class: event.data_origin,
  })
  const analyst = openAnalyst({ kind: 'price_movement', dataset_id: dataset, product_key: event.product_key, event: `event:${event.event_id}` })
  return { series, explanation, analyst }
}
