import { describe, expect, it } from 'vitest'
import { seriesResult } from '../goods/fixtures.test-helpers'
import { DATASETS, episode, signal } from '../uzex/fixtures.test-helpers'
import type { SurveillanceRunOut } from '../uzex/types'
import {
  daysBefore,
  episodeHref,
  lastObservation,
  latestRun,
  parseMonitoringParams,
  seriesLabel,
  signalHref,
  toMonitoringParams,
} from './model'

function run(id: string, finished: string | null, started: string | null = null): SurveillanceRunOut {
  return { id, dataset_id: 'uzex_sugar', status: 'succeeded', snapshot_id: 's', rule_versions: {}, counts: {}, started_at: started, finished_at: finished }
}

describe('monitoring model', () => {
  it('keeps the dataset and mode in the URL and rejects odd ids', () => {
    const p = parseMonitoringParams(new URLSearchParams('dataset=uzex_sugar&eval=1'))
    expect(p).toEqual({ dataset: 'uzex_sugar', synthetic: true })
    expect(toMonitoringParams(p).toString()).toBe('dataset=uzex_sugar&eval=1')
    expect(parseMonitoringParams(new URLSearchParams('dataset=a%20b%3Cx'))).toEqual({ dataset: null, synthetic: false })
  })

  it('links episodes and signals to their analysis on /uzex', () => {
    expect(episodeHref(episode(), false)).toBe('/uzex/E1?dataset=uzex_sugar&product=sugar&price_type=range_min&episode=E1%3A2024-01-03')
    expect(signalHref(signal(), 'uzex_sugar', true)).toBe('/uzex/E1?dataset=uzex_sugar&product=sugar&price_type=range_min&date=2024-01-05&eval=1')
    expect(signalHref(signal({ entity_id: null }), 'uzex_sugar', false)).toBeNull()
  })

  it('picks the newest run by finish or start time', () => {
    expect(latestRun([run('a', '2024-01-02T10:00:00Z'), run('b', '2024-01-03T10:00:00Z'), run('c', null, '2024-01-03T09:00:00Z')])?.id).toBe('b')
    expect(latestRun([run('c', null, '2024-01-04T09:00:00Z'), run('b', '2024-01-03T10:00:00Z')])?.id).toBe('c')
    expect(latestRun([])).toBeUndefined()
    expect(latestRun(undefined)).toBeUndefined()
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
})
