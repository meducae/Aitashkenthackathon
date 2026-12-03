/**
 * Pure helpers of the Market DNA screens: dataset choice per mode, result tables as records, the price-type choice a
 * 422 offers, labels, and the evidence of one price decision (its rows traced through GET /sources/lineage).
 */
import { ApiProblem } from '../../api/client'
import { NON_OBSERVED, OBSERVED_FAMILY } from '../shared/dataClass'
import type { Evidence } from '../shared/evidence'
import { evidenceRow, evidenceSources } from '../shared/evidence'
import type { LineageOut } from '../shared/sourcesApi'
import type { AnalyticResult, DnaParameterOut, DnaProfileOut, ObservationDatasetOut, PriceDecision } from './api'

/** Datasets with seller-level rows, in the current mode: synthetic evaluation only in its explicit mode (eval=1). */
export function datasetsForMode(all: readonly ObservationDatasetOut[], synthetic: boolean): ObservationDatasetOut[] {
  return all.filter(
    (d) =>
      d.entity_level === 'seller' &&
      (synthetic ? d.data_class === 'synthetic_evaluation' : !NON_OBSERVED.has(d.data_class)),
  )
}

/**
 * Whether a unit's page may load data of this class in the current mode: observed sources always, the organizer's
 * synthetic sample only in synthetic evaluation mode (eval=1), simulation outputs and estimates never (they have their
 * own areas). Checked before any request, so a direct link cannot fetch what the mode does not show.
 */
export function classAllowed(dataClass: string, synthetic: boolean): boolean {
  return OBSERVED_FAMILY.has(dataClass as never) || (synthetic && dataClass === 'synthetic_evaluation')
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
