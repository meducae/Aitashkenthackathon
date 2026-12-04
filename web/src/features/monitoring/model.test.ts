import { readTerminalState } from '../../workspace/terminal/useTerminalState'
import { describe, expect, it } from 'vitest'
import { seriesResult } from '../goods/fixtures.test-helpers'
import { DATASETS, episode, signal } from '../uzex/fixtures.test-helpers'
import {
  daysBefore,
  episodeHref,
  lastObservation,
  freshnessStatus,
  monitoringSelection,
  signalLine,
  seriesLabel,
  signalHref,
  surveillancePool,
} from './model'

describe('monitoring model', () => {
  it('reads the dataset, mode and product from the terminal state, legacy links included, and rejects odd values', () => {
    const read = (q: string) => monitoringSelection(readTerminalState(new URLSearchParams(q)))
    const want = { dataset: 'uzex_sugar', synthetic: true, product: 'sugar~25740219' }
    // A legacy link, and the same link after the terminal state migrated it (what the map's mount writes).
    expect(read('dataset=uzex_sugar&eval=1&product=sugar~25740219')).toEqual(want)
    expect(read('dataset_id=uzex_sugar&origin=synthetic&product_key=sugar~25740219')).toEqual(want)
    expect(read('dataset=a%20b%3Cx&product=a%20b%3Cx')).toEqual({ dataset: null, synthetic: false, product: null })
  })

  it('uses observed surveillance data, and the synthetic sample as labelled demo only without it or on purpose', () => {
    const observed = DATASETS.filter((d) => d.data_class !== 'synthetic_evaluation')
    const sample = DATASETS.filter((d) => d.data_class === 'synthetic_evaluation')
    expect(observed.length).toBeGreaterThan(0)
    expect(sample.length).toBeGreaterThan(0)
    expect(surveillancePool(DATASETS, false)).toEqual({ pool: observed, demo: false })
    expect(surveillancePool(DATASETS, true)).toEqual({ pool: sample, demo: true })
    // No observed surveillance data: the sample stands in as demo data (README decision 53), never mixed.
    expect(surveillancePool(sample, false)).toEqual({ pool: sample, demo: true })
  })

  it('reads a dataset schedule state from the service flag', () => {
    expect(freshnessStatus(true)).toBe('overdue')
    expect(freshnessStatus(false)).toBe('on_time')
    expect(freshnessStatus(null)).toBe('unscheduled')
    expect(freshnessStatus(undefined)).toBe('unscheduled')
  })

  it('links episodes and signals to their analysis on /uzex', () => {
    expect(episodeHref(episode(), false)).toBe('/uzex/E1?dataset=uzex_sugar&product=sugar&price_type=range_min&episode=E1%3A2024-01-03')
    expect(signalHref(signal(), 'uzex_sugar', true)).toBe('/uzex/E1?dataset=uzex_sugar&product=sugar&price_type=range_min&date=2024-01-05&eval=1')
    expect(signalHref(signal({ entity_id: null }), 'uzex_sugar', false)).toBeNull()
  })

  it('reads the last observation of a series as returned, with its unit', () => {
    expect(lastObservation(seriesResult())).toEqual({ date: '2024-01-03', value: '9050000', unit: 'so‘m/t' })
    expect(lastObservation(seriesResult({ tables: [] }))).toBeNull()
    expect(lastObservation(undefined)).toBeNull()
    // Trailing periods without observations are gaps: the last observation is the last value.
    const gaps = seriesResult()
    gaps.tables![0] = { ...gaps.tables![0], rows: [...gaps.tables![0].rows, ['2024-01-04', null, 0]] }
    expect(lastObservation(gaps)?.date).toBe('2024-01-03')
    gaps.tables![0] = { ...gaps.tables![0], rows: [['2024-01-04', null, 0]] }
    expect(lastObservation(gaps)).toBeNull()
  })

  it('counts calendar days back across month and year ends', () => {
    expect(daysBefore('2026-03-01', 1)).toBe('2026-02-28')
    expect(daysBefore('2026-01-10', 180)).toBe('2025-07-14')
  })

  it('names a series with the dataset labels and falls back to codes', () => {
    const ds = DATASETS[0]
    const product = ds.products[0]
    const price = ds.price_types[0]
    expect(seriesLabel(ds, product.product_key, price.price_type)).toBe(`${product.label} · ${price.label_uz}`)
    expect(seriesLabel(ds, 'unknown', null)).toBe('unknown')
    expect(seriesLabel(ds, null)).toBe('')
  })

  it('builds a signal’s line from its own fields: kind, price type, measure with its span, seller and Uzbek product (web9)', () => {
    const stored = 'Keskin narx o‘sishi 34,93% — TRIMARD BIZNES МЧЖ · Сжиженный газ углеродный марки ПБТ · maksimal narx'
    const base = { ...signal(), title: stored, entity_label: 'TRIMARD BIZNES МЧЖ', price_type: 'range_max', product_key: 'lpg~1d230f7a' }
    const label = 'Suyultirilgan gaz · uglerodniy marki PBT (propan-butan texnicheskiy)'
    const sudden = (previous: string) =>
      signalLine(
        { ...base, kind: 'sudden_price_increase', start_date: '2026-11-17', end_date: '2026-11-17', observed: { change_pct: 34.9327, previous_date: previous } },
        label,
      )
    // One day between the compared dates: «bir kunda»; across a weekend: the dates themselves.
    expect(sudden('2026-11-16')).toBe(`Keskin narx o‘sishi, maksimal narx +34,93% bir kunda — TRIMARD BIZNES МЧЖ · ${label}`)
    expect(sudden('2026-11-14')).toBe(`Keskin narx o‘sishi, maksimal narx +34,93% 14.11.2026–17.11.2026 — TRIMARD BIZNES МЧЖ · ${label}`)
    const persistent = signalLine(
      {
        ...base,
        kind: 'persistent_price_increase',
        entity_label: 'ООО " INTERNEFT"',
        start_date: '2026-11-27',
        end_date: '2026-12-01',
        observed: { increases: 3, cumulative_pct: 26.3987, before_date: '2026-11-26' },
      },
      'Suyultirilgan gaz · propan-butan texnicheskiy',
    )
    expect(persistent).toBe('Barqaror narx o‘sishi, maksimal narx 3 marta, jami +26,40%, 26.11.2026–01.12.2026 — ООО " INTERNEFT" · Suyultirilgan gaz · propan-butan texnicheskiy')
    // The stored title (the source's Russian product label) never shows.
    expect(sudden('2026-11-16')).not.toContain('Сжиженный')
  })

  it('names an episode’s product with the catalogue’s Uzbek label when it has one, else the dataset’s own (web9)', () => {
    const dataset = DATASETS[0]
    const key = dataset.products[0].product_key
    const own = dataset.products[0].label
    expect(seriesLabel(dataset, key, null, 'Shakar · TS-2')).toBe('Shakar · TS-2')
    expect(seriesLabel(dataset, key, null)).toBe(own)
    expect(seriesLabel(dataset, key, null, undefined)).toBe(own)
  })
})
