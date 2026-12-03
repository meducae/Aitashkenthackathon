/**
 * Price explanation (/narx-izohi): the request read from the URL, and the stored run's figures arranged for the
 * screen. Every number comes from POST/GET /price-explanations (ExplanationOut); the client only converts log points
 * to percent (100·(e^x − 1)) and orders rows. The residual is the part the available data do not explain, never an
 * overcharge or a probability of collusion.
 */
import { parseDate } from '@internationalized/date'
import type { components } from '../../api/generated/openapi'
import { formatDate } from '../../lib/format'
import { OBSERVED_FAMILY } from '../shared/dataClass'
import { chooseMode } from './model'

type Schemas = components['schemas']
export type ExplanationOut = Schemas['ExplanationOut']
export type ExplanationRequest = Schemas['ExplanationRequest']
export type FactorOut = Schemas['FactorOut']
export type Driver = ExplanationRequest['drivers'] extends (infer D)[] | undefined ? D : never

/** The drivers a request may name, with the engine's own labels (engine.py LABELS / MACRO). */
export const DRIVER_OPTIONS: readonly { id: Driver; label: string }[] = [
  { id: 'usd_uzs', label: 'USD/UZS rasmiy kursi' },
  { id: 'wholesale_price', label: 'Ulgurji (birja) narx' },
  { id: 'seasonality', label: 'Mavsumiylik' },
  { id: 'common_market_shock', label: 'Umumiy bozor shoki' },
  { id: 'retail_benchmark', label: 'Chakana benchmark' },
  { id: 'inflation', label: 'Inflyatsiya (iste’mol narxlari indeksi)' },
  { id: 'fuel', label: 'Yoqilg‘i narxi' },
]
/** The server's default (contracts/dna.py DEFAULT_DRIVERS). */
export const DEFAULT_DRIVERS: readonly Driver[] = ['usd_uzs', 'wholesale_price', 'seasonality', 'common_market_shock']

const FACTOR_CLASS_LABEL: Record<string, string> = {
  external: 'Tashqi omil',
  internal: 'Ichki omil',
  competition: 'Raqobat omili',
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/

export interface RequestDraft {
  dataset_id: string | null
  product_key: string | null
  entity_id: string | null // null: the market median of the dataset
  price_type: string | null
  event_start: string | null
  event_end: string | null
  drivers: Driver[]
}

/** The request as the URL states it (?dataset&product&entity&price_type&start&end&drivers=a,b). Unknown drivers and
 * malformed dates are dropped, never guessed. */
export function draftFromParams(params: URLSearchParams): RequestDraft {
  const date = (key: string) => {
    const value = params.get(key)
    if (!value || !ISO_DATE.test(value)) return null
    try {
      parseDate(value) // 2025-02-31 has the shape of a date but is none
      return value
    } catch {
      return null
    }
  }
  const listed = params.get('drivers')
  const known = new Set(DRIVER_OPTIONS.map((d) => d.id))
  const drivers =
    listed === null ? [...DEFAULT_DRIVERS] : listed.split(',').filter((d): d is Driver => known.has(d as Driver))
  return {
    dataset_id: params.get('dataset') || null,
    product_key: params.get('product') || null,
    entity_id: params.get('entity') || null,
    price_type: params.get('price_type') || null,
    event_start: date('start'),
    event_end: date('end'),
    drivers,
  }
}

/** Why the draft cannot be sent yet (Uzbek), or null when it is complete. */
export function draftProblem(draft: RequestDraft): string | null {
  if (!draft.dataset_id || !draft.product_key) return 'Maʼlumotlar to‘plami va mahsulotni tanlang.'
  if (!draft.event_start || !draft.event_end) return 'Hodisa oynasining boshi va oxirini kiriting.'
  if (draft.event_start > draft.event_end) return 'Hodisa oynasining boshi oxiridan keyin bo‘lmasligi kerak.'
  return null
}

export function requestBody(draft: RequestDraft): ExplanationRequest {
  return {
    dataset_id: draft.dataset_id ?? '',
    product_key: draft.product_key ?? '',
    entity_id: draft.entity_id,
    price_type: draft.price_type,
    event_start: draft.event_start ?? '',
    event_end: draft.event_end ?? '',
    drivers: draft.drivers,
  }
}

/** The datasets a request may use in this mode: the synthetic sample in evaluation mode, the observed family
 * otherwise; estimated parameters and simulation outputs never (the explanation runs on observed or sample rows). */
export function explanationDatasets<T extends { data_class: string }>(all: readonly T[], synthetic: boolean): T[] {
  return all.filter((d) => (synthetic ? d.data_class === 'synthetic_evaluation' : OBSERVED_FAMILY.has(d.data_class as never)))
}

/** Decision 53: with no observed dataset in the snapshot, the request runs on the labelled synthetic sample instead
 * of an empty state (decided by the snapshot, so the run page keeps it after its link adds eval=1). Never mixed. */
export function explanationMode<T extends { data_class: string; demo?: boolean }>(
  all: readonly T[],
  synthetic: boolean,
): { datasets: T[]; synthetic: boolean; demo: boolean } {
  return chooseMode(explanationDatasets(all, false), explanationDatasets(all, true), synthetic)
}

/** Whether every input of a stored run is observed-family. A run carries its output class (server
 * obs_series.output_class): estimated_parameters only when every input is observed-family; an observed class itself
 * on runs that carry their input class. */
export function runObserved(provenance: string): boolean {
  return provenance === 'estimated_parameters' || OBSERVED_FAMILY.has(provenance as never)
}

/** The run page's mode gate: a run on observed prices outside evaluation mode, a synthetic run only in it, simulation
 * outputs never. */
export function runShown(provenance: string, synthetic: boolean): boolean {
  return synthetic ? provenance === 'synthetic_evaluation' : runObserved(provenance)
}

/** Log points as percent: 100·(e^x − 1). */
export function logToPct(value: number | null | undefined): number | null {
  return value === null || value === undefined || !Number.isFinite(value) ? null : 100 * Math.expm1(value)
}

export interface FactorRow {
  factor: string
  label: string
  factorClass: string
  state: string
  stateLabel: string
  contributionPct: number | null
  lowPct: number | null
  highPct: number | null
  minorShare: number | null // "kichik hissa": the share of the move under 10 % (engine minor_contribution)
  reason: string | null // why the factor was not evaluated, as the server states it
}

const text = (value: unknown): string | null => (typeof value === 'string' && value ? value : null)
const num = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null)

/** The factors in the server's order of the decomposition. */
export function factorRows(ex: ExplanationOut): FactorRow[] {
  return ex.factors.map((f) => {
    const details = (f.details ?? {}) as Record<string, unknown>
    return {
      factor: f.factor,
      label: text(details.label_uz) ?? f.factor,
      factorClass: FACTOR_CLASS_LABEL[f.factor_class] ?? f.factor_class,
      state: f.evidence_state,
      stateLabel: text(details.state_uz) ?? f.evidence_state,
      contributionPct: f.contribution_pct ?? null,
      lowPct: logToPct(f.interval?.ci_low),
      highPct: logToPct(f.interval?.ci_high),
      minorShare: num(details.minor_contribution),
      reason: storedText(text(details.reason)),
    }
  })
}

export interface MissingEvidence {
  factor: string
  label: string
  need: string
}

/** What would be needed to tell the explanations apart: the variables without a source, then the requested factors
 * the run could not evaluate, each with the server's own reason. */
/** Directive 14 §12: the displayed log contributions plus the residual reproduce the observed change within this
 * tolerance (log points; the server's DECOMPOSITION_TOL). Checked on the run as displayed, stored runs included. */
export const RECONCILE_TOL = 1e-6

/** observed − (Σ displayed contribution_log + residual), in log points; null when the run shows no decomposition. */
export function reconciliation(ex: ExplanationOut): { diff: number; ok: boolean } | null {
  if (!ex.decomposition_valid || ex.residual_change_pct == null || ex.observed_change_pct == null) return null
  const shown = ex.factors.reduce((sum, f) => sum + (f.contribution_log ?? 0), 0)
  const diff = Math.log1p(ex.observed_change_pct / 100) - (shown + Math.log1p(ex.residual_change_pct / 100))
  return { diff, ok: Math.abs(diff) <= RECONCILE_TOL }
}

/** Runs stored before the final round name two sources as warehouse tables; they read as new runs do. */
const STORED_SOURCE_TEXT: readonly [old: string, plain: string][] = [
  ['obs.price_observations.promo: hodisa davrida aksiya belgisi kuzatilmagan (manba bermaydi)', 'Narx kuzatuvlaridagi aksiya belgisi: hodisa davrida kuzatilmagan (manba bermaydi)'],
  ['obs.supply_observations: bu qator uchun taklif hajmi kuzatilmagan', 'Taklif hajmi kuzatuvlari: bu qator uchun kuzatilmagan'],
]

/** A source or reason as the page states it: the stored text, with the old table names replaced. */
export function sourceText(value: string): string {
  return STORED_SOURCE_TEXT.find(([old]) => value === old)?.[1] ?? value
}

function storedText(value: string | null): string | null {
  return value === null ? null : sourceText(value)
}

export function missingEvidence(ex: ExplanationOut): MissingEvidence[] {
  const out: MissingEvidence[] = []
  for (const raw of ex.unavailable_variables) {
    const item = raw as Record<string, unknown>
    const factor = text(item.factor) ?? ''
    const need = text(item.missing_source)
    if (need) out.push({ factor, label: text(item.label_uz) ?? factor, need: sourceText(need) })
  }
  const listed = new Set(out.map((m) => m.factor))
  for (const row of factorRows(ex)) {
    if (row.state === 'not_evaluated' && row.reason && !listed.has(row.factor)) {
      out.push({ factor: row.factor, label: row.label, need: row.reason })
    }
  }
  return out
}

const DIAGNOSTIC_LABELS: readonly [key: string, label: string][] = [
  ['freq', 'Tahlil chastotasi'],
  ['base_period', 'Bazaviy davr'],
  ['end_period', 'Oxirgi davr'],
  ['event_steps', 'Hodisa qadamlari'],
  ['training_rows', 'O‘qitish davrlari (hodisagacha)'],
  ['lags', 'Laglar (xronologik tekshiruv bilan tanlangan)'],
  ['drivers_in_model', 'Modeldagi omillar'],
  ['transformation', 'O‘zgartirish'],
  ['orthogonalization', 'Omillar tartibi'],
  ['oos_rmse', 'Namunadan tashqari xato (RMSE, log)'],
  ['null_oos_rmse', 'Faqat drift modeli xatosi (RMSE, log)'],
  ['ljung_box_p', 'Ljung–Box p (qoldiq avtokorrelyatsiyasi)'],
  ['adf_p', 'ADF p (statsionarlik)'],
  ['stability', 'Barqarorlik'],
  ['residual_z', 'Qoldiq / prognoz SD'],
]

const FREQ_LABEL: Record<string, string> = { day: 'kunlik', week: 'haftalik', month: 'oylik' }
const STABILITY_LABEL: Record<string, string> = { stable: 'barqaror', unstable: 'beqaror', not_evaluated: 'baholanmadi' }
const MODEL_TERM_LABEL: Record<string, string> = {
  trend: 'trend (drift)',
  ...Object.fromEntries(DRIVER_OPTIONS.map((d) => [d.id, d.label])),
}

/** How a diagnostic reads: frequency and stability in Uzbek, periods as dates, model terms by their labels, and a
 * p-value under 0.0001 as a bound (four decimals would read as zero). Unknown values stay as the server sent them. */
function diagnosticValue(key: string, value: string | number): string | number {
  if (typeof value === 'number') return (key === 'ljung_box_p' || key === 'adf_p') && value < 1e-4 ? '< 0,0001' : value
  if (key === 'freq') return FREQ_LABEL[value] ?? value
  if (key === 'stability') return STABILITY_LABEL[value] ?? value
  if (key === 'base_period' || key === 'end_period') return formatDate(value) || value
  if (key === 'drivers_in_model') return value.split(',').map((t) => MODEL_TERM_LABEL[t.trim()] ?? t.trim()).join(', ')
  return value
}

/** The run's diagnostics with labels, in a fixed order; keys the run does not carry are left out. */
export function diagnosticRows(ex: ExplanationOut): { key: string; label: string; value: string | number }[] {
  const d = (ex.diagnostics ?? {}) as Record<string, unknown>
  const rows: { key: string; label: string; value: string | number }[] = []
  for (const [key, label] of DIAGNOSTIC_LABELS) {
    const value = d[key]
    if (typeof value === 'string' && value) rows.push({ key, label, value: diagnosticValue(key, value) })
    else if (typeof value === 'number' && Number.isFinite(value)) rows.push({ key, label, value: diagnosticValue(key, value) })
  }
  return rows
}

export type ModelCheck =
  | { kind: 'beats'; skill: number }
  | { kind: 'no_better'; skill: number }
  | { kind: 'not_evaluated'; reason: string | null }

/** Chronological (rolling-origin) check of the model against the drift-only forecast: skill = 1 − RMSE/RMSE_null. A
 * skill under 0.5 % is no better (it would read as "0 % more accurate"). */
export function modelCheck(ex: ExplanationOut): ModelCheck {
  const d = (ex.diagnostics ?? {}) as Record<string, unknown>
  const skill = num(d.oos_skill)
  if (skill === null) return { kind: 'not_evaluated', reason: text(d.reason) }
  return skill >= 0.005 ? { kind: 'beats', skill } : { kind: 'no_better', skill }
}

export interface ComparisonRow {
  model: string
  label: string
  rmse: number | null
  n: number
  relativePct: number | null // this model's out-of-sample error against the driver model's, in percent
  verdict: 'base' | 'within' | 'drivers_better' | 'model_better' | 'not_scored'
  note: string | null
}

/** The chronological comparison (directive 09 §10), every model on the driver model's own origins: its error relative
 * to the driver model, and whether the paired difference exceeds one standard error. */
export function comparisonRows(ex: ExplanationOut): ComparisonRow[] {
  const scores = ex.model_comparison ?? []
  const base = scores.find((m) => m.model === 'drivers')?.oos_rmse ?? null
  return scores.map((m) => {
    const diff = m.mse_diff ?? null
    const scored = m.oos_rmse != null && diff != null
    const verdict: ComparisonRow['verdict'] = !scored
      ? 'not_scored'
      : m.model === 'drivers'
        ? 'base'
        : Math.abs(diff) <= (m.mse_diff_se ?? 0)
          ? 'within'
          : diff > 0
            ? 'drivers_better'
            : 'model_better'
    return {
      model: m.model,
      label: m.label_uz,
      rmse: m.oos_rmse ?? null,
      n: m.n,
      relativePct: scored && base ? 100 * ((m.oos_rmse as number) / base - 1) : null,
      verdict,
      note: m.note_uz ?? null,
    }
  })
}

export const VERDICT_LABEL: Record<ComparisonRow['verdict'], string> = {
  base: 'taqqoslash asosi',
  within: 'farq bir standart xato ichida',
  drivers_better: 'omillar modeli aniqroq',
  model_better: 'bu model aniqroq',
  not_scored: 'baholanmadi',
}

export interface BenchmarkView {
  rule: string | null
  members: { unit: string; entities: string }[]
  excluded: { entity: string; reason: string }[]
  observedPct: number | null
  minMembers: number | null
}

export function benchmarkView(ex: ExplanationOut): BenchmarkView {
  const b = (ex.benchmark ?? {}) as Record<string, unknown>
  const list = (value: unknown) => (Array.isArray(value) ? (value as Record<string, unknown>[]) : [])
  return {
    rule: text(b.rule),
    members: list(b.members).map((m) => ({ unit: text(m.unit) ?? '', entities: text(m.entities) ?? '' })),
    excluded: list(b.excluded).map((m) => ({ entity: text(m.entity) ?? '', reason: text(m.reason) ?? '' })),
    observedPct: num(b.observed_change_pct),
    minMembers: num(b.members_in_event_min),
  }
}

/** The /narx-izohi request page prefilled for one price decision (from /korxonalar): the event window is the
 * decision's own period, so the base is the previous observed period. */
export function explainHref(q: {
  dataset_id: string
  product_key: string
  entity_id: string | null
  price_type: string | null
  start: string
  end: string
  synthetic: boolean
}): string {
  const params = new URLSearchParams({ dataset: q.dataset_id, product: q.product_key, start: q.start, end: q.end })
  if (q.entity_id) params.set('entity', q.entity_id)
  if (q.price_type) params.set('price_type', q.price_type)
  if (q.synthetic) params.set('eval', '1')
  return `/narx-izohi?${params.toString()}`
}
