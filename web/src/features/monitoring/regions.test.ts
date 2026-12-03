import { describe, expect, it } from 'vitest'
import type { AnalyticResult, ObservationDatasetOut } from '../../api/generated/contracts'
import { seriesResult } from '../goods/fixtures.test-helpers'
import { soatoByRegionId } from '../local/regions'
import { pickProductKey, regionalSource, regionView } from './regions'

function dataset(over: Partial<ObservationDatasetOut>): ObservationDatasetOut {
  return {
    dataset_id: 'narxstat_weekly',
    label: 'narx.stat.uz',
    data_class: 'aggregated_observations',
    market_type: 'retail',
    entity_level: 'product',
    geography: 'region',
    freq: 'week',
    product_keys: [
      { product_key: 'apples~53b11850', label: 'Olma' },
      { product_key: 'sugar~25740219', label: 'Shakar' },
    ],
    price_types: [
      { price_type: 'average_market', label_uz: 'O‘rtacha bozor narxi', primary: true, geography: 'region' },
      { price_type: 'district_average', label_uz: 'Tuman o‘rtacha narxi', primary: false, geography: 'district' },
    ],
    price_unit_label: 'so‘m/t',
    coverage_start: '2026-09-28',
    coverage_end: '2026-11-23',
    source_url: null,
    ...over,
  } as ObservationDatasetOut
}

function regions(rows: unknown[][]): AnalyticResult {
  return seriesResult({
    facts: [
      { name: 'period', label_uz: 'Davr', value: '2026-11-23', unit: null, exact: false, note: null },
      { name: 'previous_period', label_uz: 'Taqqoslash davri', value: '2026-11-16', unit: null, exact: false, note: null },
    ],
    tables: [
      {
        name: 'regions',
        title_uz: 'Shakar',
        columns: [
          { name: 'region_id', type: 'string', role: 'identifier', label_uz: 'Hudud kodi' },
          { name: 'region', type: 'string', role: 'dimension', label_uz: 'Hudud' },
          { name: 'value', type: 'decimal', role: 'measure', label_uz: 'O‘rtacha bozor narxi', unit: 'so‘m/t' },
          { name: 'change_pct', type: 'decimal', role: 'measure', label_uz: 'O‘zgarish, %', unit: '%' },
          { name: 'observations', type: 'integer', role: 'measure', label_uz: 'Kuzatuvlar', unit: 'kuzatuv' },
        ],
        rows,
        row_count: rows.length,
      },
    ],
  } as Partial<AnalyticResult>)
}

describe('regional view of the command center', () => {
  it('takes the observed dataset whose price type is reported per region, never a synthetic one', () => {
    const nx = dataset({})
    const quotes = dataset({ dataset_id: 'uzex_weekly_quotes', market_type: 'exchange', geography: 'national', price_types: [{ price_type: 'exchange_quote', label_uz: 'Kotirovka', primary: true, geography: 'national' }] })
    const sample = dataset({ dataset_id: 'sample', data_class: 'synthetic_evaluation' })
    expect(regionalSource([quotes, sample, nx])).toEqual({ dataset: nx, priceType: 'average_market' })
    expect(regionalSource([quotes, sample])).toBeNull()
  })

  it('opens on the product in the URL, else sugar, else the first product', () => {
    const nx = dataset({})
    expect(pickProductKey(nx, 'apples~53b11850')?.label).toBe('Olma')
    expect(pickProductKey(nx, null)?.label).toBe('Shakar')
    expect(pickProductKey(nx, 'beef~00000000')?.label).toBe('Shakar')
    expect(pickProductKey(dataset({ product_keys: [{ product_key: 'apples~53b11850', label: 'Olma' }] }), null)?.label).toBe('Olma')
  })

  it('keys the service values by SOATO code with their change and count, and skips regions without a value', () => {
    const view = regionView(
      regions([
        ['toshkent_shahri', 'Toshkent shahri', '15913135.7279', '-2.33', 1],
        ['andijon', 'Andijon viloyati', '15000000', '0.00', 3],
        ['xorazm', 'Xorazm viloyati', null, null, 0],
      ]),
    )
    const tashkent = soatoByRegionId('toshkent_shahri')!
    expect(view.values.get(tashkent)).toMatchObject({ value: 15913135.7279, direction: 'down', note: '1 ta kuzatuv' })
    expect(view.values.get(tashkent)!.text.replace(/\s/g, ' ')).toBe('15 913 136')
    expect(view.values.get(tashkent)!.changeText!.replace(/\s/g, ' ')).toMatch(/2,33%$/)
    expect(view.values.get(soatoByRegionId('andijon')!)?.direction).toBe('flat')
    expect(view.values.has(soatoByRegionId('xorazm')!)).toBe(false)
    expect(view).toMatchObject({ period: '2026-11-23', previousPeriod: '2026-11-16', valueLabel: 'O‘rtacha bozor narxi', unit: 'so‘m/t' })
  })
})
