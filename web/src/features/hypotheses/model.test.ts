import { describe, expect, it } from 'vitest'
import { CASE, explanation, MATRIX, oe, ROWS, row } from './fixtures.test-helpers'
import { isMarketId } from './marketId'
import { assessmentCounts, decompositionOf, eventMarkers, eventSourceOf, filterRows, movementOf, scopeEventOf, supportedTogether } from './model'

describe('observed against expected', () => {
  it('compares the explanation’s observed change with its expected interval over the same window', () => {
    expect(movementOf(oe(true), explanation(true))).toEqual({ observed_pct: 12, expected_pct: 2, low_pct: -1, high_pct: 5, level: 0.95, residual_pct: 9.8 })
  })

  it('has nothing to compare without a fitted model, or before the explanation is known', () => {
    expect(movementOf(oe(false), explanation(true))).toBeNull()
    expect(movementOf(oe(true), undefined)).toBeNull()
  })

  it('reads the API’s event markers', () => {
    expect(eventMarkers(oe(true))).toEqual([{ date: '2026-11-03', kind: 'start', label: 'Boshlanish' }])
  })
})

describe('decomposition', () => {
  it('is drawn only when the engine marks it valid', () => {
    expect(decompositionOf(explanation(false))).toBeNull()
  })

  it('uses additive log points that sum with the residual to the observed change', () => {
    const d = decompositionOf(explanation(true))
    expect(d).not.toBeNull()
    expect(d?.contributions).toEqual([{ factor: 'wholesale_price', label: 'Ulgurji narx', log_points: expect.closeTo(1.98, 10), pct: 2 }])
    // 100 × ln(1.12) and 100 × ln(1.098): exact unit conversions of the API's percents.
    expect(d?.total_log_points).toBeCloseTo(11.333, 3)
    expect(d?.unexplained_log_points).toBeCloseTo(9.349, 3)
  })

  it('leaves out factors the engine did not evaluate', () => {
    const ex = explanation(true)
    ex.factors = [{ ...ex.factors[0], evidence_state: 'not_evaluated' }]
    expect(decompositionOf(ex)).toBeNull()
  })
})

describe('matrix filters', () => {
  it('filters by assessment, by unresolved and by evidence availability', () => {
    expect(filterRows(ROWS, 'SUPPORTING_EVIDENCE', 'all').map((r) => r.hypothesis_id)).toEqual(['H01', 'H02'])
    expect(filterRows(ROWS, 'unresolved', 'all').map((r) => r.hypothesis_id)).toEqual(['H03', 'H11'])
    expect(filterRows(ROWS, 'no_assessment', 'all').map((r) => r.hypothesis_id)).toEqual(['H03', 'H14'])
    expect(filterRows(ROWS, 'all', 'missing').map((r) => r.hypothesis_id)).toEqual(['H03'])
    expect(filterRows(ROWS, 'all', 'complete')).toHaveLength(4)
  })

  it('counts assessments only among evaluated hypotheses', () => {
    expect(assessmentCounts(ROWS)).toEqual({ all: 5, unresolved: 2, no_assessment: 2, SUPPORTING_EVIDENCE: 2, INCONCLUSIVE: 1 })
  })

  it('names every supported hypothesis instead of picking one', () => {
    expect(supportedTogether(MATRIX)).toEqual(['H01', 'H02'])
    expect(supportedTogether({ ...MATRIX, rows: [row({ evidence_assessment: 'MIXED_EVIDENCE' })] })).toEqual([])
  })
})

describe('case scope as an event', () => {
  const scoped = { ...CASE, signals: [], dataset_id: 'narxstat_weekly', product_key: 'shakar', period_start: '2026-11-16', period_end: '2026-11-23' }

  it('turns a district scope into an analyst interval on the district series', () => {
    expect(scopeEventOf({ ...scoped, data_classes: ['aggregated_observations'], entity_ids: ['narxstat:1726290'] })).toEqual({
      origin: 'analyst_interval',
      dataset_id: 'narxstat_weekly',
      product_key: 'shakar',
      observation_start: '2026-11-16',
      observation_end: '2026-11-23',
      entity_ids: ['narxstat:1726290'],
      mode: 'observed',
    })
  })

  it('keeps a synthetic case in evaluation mode, and needs a series and a period', () => {
    expect(scopeEventOf({ ...scoped, data_classes: ['synthetic_evaluation'] })?.mode).toBe('synthetic_evaluation')
    expect(scopeEventOf({ ...scoped, data_classes: ['simulation_output'] })).toBeNull()
    expect(scopeEventOf({ ...scoped, period_end: null })).toBeNull()
    expect(scopeEventOf(CASE)).toBeNull()
  })

  it('accepts only the pinned market ids', () => {
    expect(['district:toshkent_shahri:1726290', 'region:toshkent_shahri:1726', 'exchange:uzex'].every(isMarketId)).toBe(true)
    expect(['toshkent-shahri.yashnobod', 'district:toshkent_shahri:yashnobod', 'market:x'].some(isMarketId)).toBe(false)
  })
})

describe('case signals as events', () => {
  it('maps the producing engine to the event origin', () => {
    expect(eventSourceOf({ signal_id: 's', engine: 'surveillance' } as never)).toEqual({ origin: 'surveillance_signal', signal_id: 's' })
    expect(eventSourceOf({ signal_id: 's', engine: 'screening' } as never)).toEqual({ origin: 'screening_signal', signal_id: 's' })
  })
})
