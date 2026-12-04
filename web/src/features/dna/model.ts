/**
 * Pure helpers of the Market DNA screens: dataset choice per mode, result tables as records, the price-type choice a
 * 422 offers, labels, and the evidence of one price decision (its rows traced through GET /sources/lineage).
 */
import { ApiProblem } from '../../api/client'
import { OBSERVED_FAMILY } from '../shared/dataClass'
import type { Evidence } from '../shared/evidence'
import { evidenceRow, evidenceSources } from '../shared/evidence'
import type { LineageOut } from '../shared/sourcesApi'
import type {
  AnalyticResult,
  DnaParameterOut,
  DnaProfileOut,
  HistoryPeriod,
  ObservationDatasetOut,
  PriceDecision,
} from './api'

/** Datasets with seller-level rows, in the current mode: the synthetic sample in evaluation mode (eval=1), the
 * observed family otherwise. Estimated parameters and simulation outputs are never a mode's data. */
export function datasetsForMode(all: readonly ObservationDatasetOut[], synthetic: boolean): ObservationDatasetOut[] {
  return all.filter((d) => d.entity_level === 'seller' && classAllowed(d.data_class, synthetic))
}

export interface Mode {
  datasets: ObservationDatasetOut[]
  synthetic: boolean // the mode the screens run in (links carry eval=1 when true)
  demo: boolean // no observed seller data: the labelled synthetic sample stands in (decision 53)
}

/**
 * Decision 53: with no observed seller-level dataset in the snapshot, the screens run on the labelled synthetic sample
 * instead of an empty state. The sample alone, never mixed with observed rows.
 */
export function resolveMode(all: readonly ObservationDatasetOut[], synthetic: boolean): Mode {
  return chooseMode(datasetsForMode(all, false), datasetsForMode(all, true), synthetic)
}

/** Decided by the snapshot, not the URL (a stand-in stays one after its links add eval=1): evaluation mode, and a
 * snapshot with no observed dataset, show the organizer's sample. Generated demo datasets (contract 2.5.0 `demo`)
 * never appear here: synthetic demo data serves simulation and evaluation only (PRODUCT.md, final round). */
export function chooseMode<T extends { demo?: boolean }>(
  observed: T[],
  sample: T[],
  synthetic: boolean,
): { datasets: T[]; synthetic: boolean; demo: boolean } {
  const organizer = sample.filter((d) => !d.demo)
  if (observed.length === 0 && organizer.length > 0) return { datasets: organizer, synthetic: true, demo: true }
  return { datasets: synthetic ? organizer : observed, synthetic, demo: false }
}

/**
 * Whether a page may load data of this class in the current mode, strictly: the organizer's synthetic sample in
 * synthetic evaluation mode (eval=1, or the decision-53 demo), the observed family outside it, simulation outputs and
 * estimates never (they have their own areas). The two never share a screen. Checked before any request, so a direct
 * link cannot fetch what the mode does not show, and again on the answer.
 */
export function classAllowed(dataClass: string, synthetic: boolean): boolean {
  return synthetic ? dataClass === 'synthetic_evaluation' : OBSERVED_FAMILY.has(dataClass as never)
}

export type TableRecord = Record<string, string | number | boolean | null>

/** A result table as records keyed by column name. */
export function tableRecords(result: AnalyticResult | undefined, name: string): TableRecord[] {
  const table = result?.tables?.find((t) => t.name === name)
  if (!table) return []
  const names = table.columns.map((c) => c.name)
  return table.rows.map((row) => Object.fromEntries(names.map((n, i) => [n, (row[i] ?? null) as TableRecord[string]])))
}

export function factValue(result: AnalyticResult | undefined, name: string): unknown {
  return result?.facts?.find((f) => f.name === name)?.value ?? null
}

/** The price types a 422 price_type_required offers (its `known` list), or none for any other error. */
export function offeredPriceTypes(error: unknown): string[] {
  if (!(error instanceof ApiProblem) || error.code !== 'price_type_required') return []
  // Decision history and local markets list them as `known`, price explanation as `price_types`.
  const known = error.body.known ?? error.body.price_types
  return typeof known === 'string' ? known.split(', ').filter(Boolean) : []
}

export const PARAMETER_STATUS_LABEL: Record<DnaParameterOut['status'], string> = {
  observed: 'Kuzatilgan',
  estimated: 'Baholangan',
  assumed_for_simulation: 'Simulyatsiya uchun faraz',
  not_identifiable: 'Aniqlab bo‘lmaydi',
}

export const COMPONENT_LABEL: Record<DnaParameterOut['component'], string> = {
  price_behavior: 'Narx xulqi',
  sensitivity: 'Sezgirlik',
  pass_through: 'Ulgurji narx o‘tkazilishi',
  rigidity: 'Qat’iylik',
  competition: 'Raqobat',
  chain: 'Tarmoq',
  local: 'Mahalliy bozor',
}

export const EVENT_KIND_LABEL: Record<string, string> = {
  promo_started: 'Chegirma boshlandi',
  promo_ended: 'Chegirma tugadi',
}

/** The latest profile of this product and price type, if one was estimated. */
export function profileFor(
  profiles: readonly DnaProfileOut[] | undefined,
  productKey: string,
  priceType: string | null | undefined,
): DnaProfileOut | undefined {
  return profiles?.find((p) => p.product_key === productKey && p.price_type === priceType)
}

/** Evidence of one decision: the previous period's rows ("oldingi narx") and the decision period's ("oxirgi narx"). */
export function decisionEvidence(
  decision: PriceDecision,
  lineages: readonly LineageOut[],
  modelVersion: string,
  format: { price: (v: number) => string; percent: (v: number) => string },
): Evidence {
  const limitations: string[] = []
  const before = decision.rows.filter((r) => r.obs_date <= decision.previous_date)
  const after = decision.rows.filter((r) => r.obs_date > decision.previous_date)
  if (before.length > 1 || after.length > 1) {
    limitations.push('Davrda bir nechta kuzatuv bor: davr narxi ularning medianasi, barcha qatorlar quyida.')
  }
  const isBefore = new Set(before.map((r) => r.observation_id))
  return {
    sources: evidenceSources(lineages, null),
    rows: lineages
      .map((l) => evidenceRow(l, isBefore.has(l.observation_id) ? 'before' : 'end'))
      .sort((a, b) => a.date.localeCompare(b.date)),
    formula: `Δ = 100 × (${format.price(decision.price)} / ${format.price(decision.previous_price)} − 1) = ${format.percent(decision.change_pct)}`,
    method: { id: 'market_dna.decision_history', version: modelVersion },
    shown: { value: decision.change_pct, precision: 2, text: format.percent(decision.change_pct) },
    limitations,
  }
}

/** The evidence of one observed period of the series: its rows and how the period's price comes from them. */
export function periodEvidence(
  period: HistoryPeriod,
  lineages: readonly LineageOut[],
  modelVersion: string,
  format: { price: (v: number) => string },
): Evidence {
  const several = period.observation_ids.length > 1
  return {
    sources: evidenceSources(lineages, null),
    rows: lineages.map((l) => evidenceRow(l, 'end')).sort((a, b) => a.date.localeCompare(b.date)),
    formula: several
      ? `Davr narxi = ${period.observation_ids.length} ta kuzatuv medianasi = ${format.price(period.price)}`
      : `Davr narxi = ${format.price(period.price)} (bitta kuzatuv)`,
    method: { id: 'market_dna.decision_history', version: modelVersion },
    shown: { value: period.price, precision: 2, text: format.price(period.price) },
    limitations: [],
  }
}

/** The unit's series as chart points: each observed period with its first row as the ref, and a null point (a break
 * in the line, never interpolated) dated at the first unobserved grid period the server names (`missing_from`). */
export function seriesPoints(periods: readonly HistoryPeriod[]): { date: string; value: number | null; ref: string | null }[] {
  const out: { date: string; value: number | null; ref: string | null }[] = []
  for (const p of periods) {
    if (p.missing_from) out.push({ date: p.missing_from, value: null, ref: null })
    out.push({ date: p.period, value: p.price, ref: p.observation_ids[0] ?? null })
  }
  return out
}

export interface Scope {
  dataset: string | null
  product: string | null
  eval: boolean
  district?: string | null // the district evidence flow opens the stores of one district (directive 06 frame 5)
}

/** The workspace for a dataset and product: /korxonalar opens its first unit. */
export function scopeHref(scope: Scope): string {
  const q = new URLSearchParams()
  if (scope.dataset) q.set('dataset', scope.dataset)
  if (scope.product) q.set('product', scope.product)
  if (scope.eval) q.set('eval', '1')
  if (scope.district) q.set('district', scope.district)
  const query = q.toString()
  return `/korxonalar${query ? `?${query}` : ''}`
}

/** A unit's page in the mode the screens run in (the synthetic sample carries eval=1, observed data never does). */
export function unitHref(
  entityId: string,
  datasetId: string,
  productKey: string,
  synthetic: boolean,
  district: string | null = null,
): string {
  const q = new URLSearchParams({ dataset: datasetId, product: productKey })
  if (synthetic) q.set('eval', '1')
  if (district) q.set('district', district)
  return `/korxonalar/${encodeURIComponent(entityId)}?${q.toString()}`
}

export interface IntervalRow {
  id: string
  label: string
  value: number
  low: number // 95 % bounds; the estimate itself when the parameter carries no interval
  high: number
  status: DnaParameterOut['status']
}

/** One unit's parameters for an interval chart (directive 11 §11): those with a value as estimate and 95 % interval,
 * and the rest as labelled gaps, never as a value. Units are never mixed on one axis. */
export function parameterIntervals(
  parameters: readonly DnaParameterOut[],
  unit: string,
): { rows: IntervalRow[]; gaps: { id: string; label: string; note: string }[] } {
  const same = parameters.filter((p) => p.unit === unit)
  return {
    rows: same
      .filter((p): p is DnaParameterOut & { value: number } => p.value != null && Number.isFinite(p.value))
      .map((p) => ({
        id: p.parameter_id,
        label: p.label_uz,
        value: p.value,
        low: p.uncertainty?.ci_low ?? p.value,
        high: p.uncertainty?.ci_high ?? p.value,
        status: p.status,
      })),
    gaps: same
      .filter((p) => p.value == null)
      .map((p) => ({ id: p.parameter_id, label: p.label_uz, note: p.note_uz ?? PARAMETER_STATUS_LABEL[p.status] })),
  }
}

/** The units of one district (case-insensitive, as the units list states it); every unit without a filter. */
export function inDistrict(units: readonly TableRecord[], district: string | null): TableRecord[] {
  if (!district) return [...units]
  const want = district.trim().toLowerCase()
  return units.filter((u) => String(u.district ?? '').trim().toLowerCase() === want)
}

/** The source a unit's series names in its chart footer: the organizer's sample by name, generated demo data
 * (decision 53) and observed datasets by their own label. The dataset is always known here, so the footer never reads
 * "source not shown". */
export function seriesSource(dataClass: string, demo: boolean, datasetLabel: string): string {
  if (dataClass !== 'synthetic_evaluation') return datasetLabel
  return demo ? `${datasetLabel} (sintetik)` : 'tashkilotchi namunasi (sintetik)'
}

/** Past this many decisions the unit's chart marks only the largest moves: a label on every decision of a long history
 * is unreadable. The decision bars and the table keep all of them. */
const CHART_MARKER_LIMIT = 40
const CHART_MARKER_LARGEST = 12

/** The decisions the unit's chart marks, in date order: all of them up to the limit, otherwise the largest moves. */
export function chartDecisions<T extends { obs_date: string; change_pct: number }>(decisions: readonly T[]): T[] {
  if (decisions.length <= CHART_MARKER_LIMIT) return [...decisions]
  return [...decisions]
    .sort((a, b) => Math.abs(b.change_pct) - Math.abs(a.change_pct))
    .slice(0, CHART_MARKER_LARGEST)
    .sort((a, b) => a.obs_date.localeCompare(b.obs_date))
}

/** The chart panel's note when it marks only the largest moves. */
export function markerNote(decisions: number): string {
  return decisions > CHART_MARKER_LIMIT ? ` · eng katta ${CHART_MARKER_LARGEST} tasi belgilangan; hammasi jadvalda` : ''
}

/** The price type a unit's history opens on: the dataset's primary type when the unit has it, else the first of the
 * dataset's own types (in the dataset's order) that the unit has, else the unit's first. One type at a time, named on
 * the page, with the switch to the unit's others; null only when the unit's types are unknown. */
export function openingType(
  unitTypes: readonly string[],
  datasetTypes: readonly { price_type: string; primary?: boolean | null }[],
): string | null {
  if (unitTypes.length === 0) return null
  const primary = datasetTypes.find((t) => t.primary)?.price_type
  if (primary && unitTypes.includes(primary)) return primary
  return datasetTypes.map((t) => t.price_type).find((t) => unitTypes.includes(t)) ?? unitTypes[0]
}

/** Why a dataset a /korxonalar link names gives no Market DNA profile here, as the page states it (never a silent
 * switch to another dataset). `named` is the snapshot's dataset of that id, if any. */
export function noProfileReason(
  named: Pick<ObservationDatasetOut, 'label' | 'entity_level' | 'demo'> | undefined,
  asked: string,
  productLabel: string | null = null,
): string {
  const what = productLabel ? `«${productLabel}»: ` : ''
  if (!named) return `«${asked}» joriy snapshotda yo‘q.`
  if (named.entity_level !== 'seller') {
    return `${what}«${named.label}» mahsulot darajasida: sotuvchi narx qatori yo‘q, korxona profili tuzilmaydi.`
  }
  if (named.demo) return 'Sintetik demo maʼlumotlar faqat simulyatsiya va baholashda ishlatiladi.'
  return `${what}«${named.label}» joriy rejimda ko‘rsatilmaydi.`
}

/** Directive 14 §11: descriptive statistics (observed) apart from econometric estimates, and both apart from
 * simulation assumptions and from what could not be identified, in this order. */
export const PARAMETER_GROUPS: readonly { status: DnaParameterOut['status']; title: string }[] = [
  { status: 'observed', title: 'Tavsifiy statistika (kuzatilgan)' },
  { status: 'estimated', title: 'Ekonometrik baholar' },
  { status: 'assumed_for_simulation', title: 'Simulyatsiya uchun faraz' },
  { status: 'not_identifiable', title: 'Aniqlab bo‘lmaydi' },
]

/** A profile's parameters in their groups, each group in the server's order; empty groups left out. */
export function groupParameters<T extends { status: DnaParameterOut['status'] }>(
  parameters: readonly T[],
): { status: DnaParameterOut['status']; title: string; rows: T[] }[] {
  return PARAMETER_GROUPS.map((g) => ({ ...g, rows: parameters.filter((p) => p.status === g.status) })).filter(
    (g) => g.rows.length > 0,
  )
}
