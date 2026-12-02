import { describe, expect, it } from 'vitest'
import { explanation, MATRIX, oe, ROWS, row } from './fixtures.test-helpers'
import { assessmentCounts, decompositionOf, eventMarkers, eventSourceOf, filterRows, movementOf, supportedTogether } from './model'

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

describe('case signals as events', () => {
  it('maps the producing engine to the event origin', () => {
    expect(eventSourceOf({ signal_id: 's', engine: 'surveillance' } as never)).toEqual({ origin: 'surveillance_signal', signal_id: 's' })
    expect(eventSourceOf({ signal_id: 's', engine: 'screening' } as never)).toEqual({ origin: 'screening_signal', signal_id: 's' })
  })
})
