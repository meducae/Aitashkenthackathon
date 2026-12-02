import { describe, expect, it } from 'vitest'
import recordedDatasets from './fixtures/observation-datasets.json'
import {
  agentModelHref,
  agentShocks,
  changedEntities,
  changedInput,
  eligibleDatasets,
  prefillFromSearch,
  type EntityRow,
  type Inputs,
  type ObservationDataset,
} from './priceScenario'

// GET /api/v1/observations/datasets on a throwaway database, open-window snapshot snp_20261202T124116_4caf53 (README
// decision 13: uzex.uz monitoring has no rows outside the open 4-week window there, so it is not listed), recorded on
// 2026-12-02. Unedited.
const RECORDED = recordedDatasets as unknown as ObservationDataset[]

/** A per-seller daily dataset of the given class, shaped like a recorded entry. */
function sellerDaily(data_class: ObservationDataset['data_class'], price_type = 'retail_shelf'): ObservationDataset {
  return {
    ...RECORDED[0],
    dataset_id: `test_${data_class}`,
    data_class,
    entity_level: 'seller',
    freq: 'day',
    price_types: [{ price_type, label_uz: 'test', primary: true }],
  }
}

describe('eligibleDatasets', () => {
  it('offers none of the recorded aggregates: they are not one price per seller per day', () => {
    expect(RECORDED.length).toBeGreaterThan(0)
    expect(eligibleDatasets(RECORDED, false)).toEqual([])
    expect(eligibleDatasets(RECORDED, true)).toEqual([])
  })

  it('offers a synthetic test only in evaluation mode, and never simulation output', () => {
    const synthetic = sellerDaily('synthetic_evaluation')
    const observed = sellerDaily('observed_public', 'range_min')
    const all = [synthetic, observed, sellerDaily('simulation_output')]
    expect(eligibleDatasets(all, false).map((d) => d.dataset_id)).toEqual([observed.dataset_id])
    expect(eligibleDatasets(all, true).map((d) => d.dataset_id)).toEqual([synthetic.dataset_id, observed.dataset_id])
  })

  it('needs a price type the scenario accepts', () => {
    expect(eligibleDatasets([sellerDaily('observed_public', 'range')], true)).toEqual([])
  })
})

const row = (entity_id: string, scenario_price: number | null, status = 'applied'): EntityRow => ({
  entity_id,
  base_date: '2026-11-30',
  base_price: 10_000,
  unit: 'so‘m/kg',
  modelled_change_pct: null,
  scenario_price,
  diff: null,
  diff_pct: null,
  threshold_pct: null,
  history_moves: null,
  status,
  internal_applied: false,
})

describe('what the last change touched', () => {
  it('names the rows whose result or status changed', () => {
    const before = [row('D-01', 10_300), row('D-02', 10_300), row('D-03', 10_000, 'below_threshold_kept')]
    const after = [row('D-01', 10_500), row('D-02', 10_300), row('D-03', 10_150)]
    expect([...changedEntities(before, after)]).toEqual(['D-01', 'D-03'])
  })

  it('names the single input that changed, or none when several did', () => {
    const base: Inputs = { fx: 0, local: 0, internal: 0, importShare: null, threshold: false, entity: null }
    expect(changedInput(base, { ...base, fx: 10 })).toBe('fx')
    expect(changedInput(base, { ...base, entity: 'D-02' })).toBe('entity')
    expect(changedInput(base, { ...base, fx: 10, local: 5 })).toBeNull()
    expect(changedInput(base, base)).toBeNull()
  })
})

describe('agent-model prefill (taxminiy moslik)', () => {
  it('maps USD to usd_uzs and the local cost to wholesale price and transport, never to inflation', () => {
    const shocks = agentShocks(10, 5, ['shakar'])
    expect(shocks.map((s) => [s.target, s.unit, s.value, s.product_keys])).toEqual([
      ['usd_uzs', 'percent_change', 10, []],
      ['wholesale_price', 'percent_change', 5, ['shakar']],
      ['fuel_transport', 'percent_change', 5, []],
    ])
    expect(shocks.some((s) => s.target === 'inflation')).toBe(false)
    expect(agentShocks(0, 0, ['shakar'])).toEqual([])
  })

  it('carries only the two common changes, not the observation product, and ignores links it cannot trust', () => {
    const href = agentModelHref(-7.5, 3)
    const url = new URL(href, 'http://localhost')
    expect(url.pathname).toBe('/simulyator')
    expect([...url.searchParams.keys()].sort()).toEqual(['fx', 'mahalliy', 'oldindan'])
    const prefill = prefillFromSearch(url.searchParams)
    expect(prefill && [prefill.fx, prefill.local]).toEqual([-7.5, 3])
    expect(prefill?.name).toContain('taxminiy moslik')
    const params = (q: string) => prefillFromSearch(new URLSearchParams(q))
    expect(params('fx=10&mahalliy=5')).toBeNull()
    expect(params('oldindan=bir-oylik&fx=10')).toBeNull()
    expect(params('oldindan=bir-oylik&fx=500&mahalliy=5')).toBeNull()
    expect(params('oldindan=bir-oylik&fx=abc&mahalliy=5')).toBeNull()
    expect(params('oldindan=bir-oylik&fx=0&mahalliy=0')).toBeNull()
  })
})
