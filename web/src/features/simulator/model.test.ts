import { describe, expect, it } from 'vitest'
import { BASELINE_RUN, REC, SCENARIO_RUN } from './fixtures.test-helpers'
import {
  agentPathTable,
  calibratedSetIds,
  cellOf,
  DASHBOARD_PRODUCT,
  formatCell,
  latestCalibratedRun,
  pairRuns,
  parameterLabel,
  parseVariant,
  periodsOf,
  rowAt,
  sideBySide,
  tableOf,
  targetLabel,
  variantName,
  whereEq,
} from './model'

describe('run pairs', () => {
  it('pairs the recorded scenario run with its matched baseline', () => {
    const pair = pairRuns(REC.runs.items).find((p) => p.scenario.id === SCENARIO_RUN)
    expect(pair?.baseline?.id).toBe(BASELINE_RUN)
    expect(pairRuns(REC.runs.items).every((p) => p.scenario.role === 'scenario')).toBe(true)
  })

  it('finds the latest calibrated sugar-market run only when a calibration produced its parameter set', () => {
    const pair = latestCalibratedRun(REC.runsCalibrated.items, REC.calibrations.items, DASHBOARD_PRODUCT)
    expect(pair?.scenario.id).toBe(SCENARIO_RUN)
    expect(calibratedSetIds(REC.calibrations.items).has(String(pair?.scenario.summary?.parameter_set_id))).toBe(true)
    // The server's filter is not trusted alone: without the calibration record the run is not called calibrated.
    expect(latestCalibratedRun(REC.runsCalibrated.items, [], DASHBOARD_PRODUCT)).toBeNull()
    expect(latestCalibratedRun(REC.runsCalibrated.items, REC.calibrations.items, 'sugar')).toBeNull()
  })
})

describe('sideBySide', () => {
  const measure = [{ name: 'price_wavg', lo: 'price_wavg_lo', hi: 'price_wavg_hi' }]
  const s = tableOf(REC.resultsWeekScenario, 'price_paths')!
  const b = tableOf(REC.resultsWeekBaseline, 'price_paths')!

  it('keeps each run in its own columns and copies the cells unchanged', () => {
    const joined = sideBySide(b, s, DASHBOARD_PRODUCT, measure)
    expect(joined.columns.map((c) => c.name)).toEqual([
      'period',
      'price_wavg_b',
      'price_wavg_lo_b',
      'price_wavg_hi_b',
      'price_wavg_s',
      'price_wavg_lo_s',
      'price_wavg_hi_s',
    ])
    expect(joined.row_count).toBe(joined.rows.length)
    for (const period of periodsOf(s, DASHBOARD_PRODUCT)) {
      const row = rowAt(joined, period)!
      expect(cellOf(joined, row, 'price_wavg_s')).toBe(cellOf(s, rowAt(s, period, DASHBOARD_PRODUCT)!, 'price_wavg'))
      expect(cellOf(joined, row, 'price_wavg_b')).toBe(cellOf(b, rowAt(b, period, DASHBOARD_PRODUCT)!, 'price_wavg'))
    }
    expect(joined.columns.find((c) => c.name === 'price_wavg_b')?.label_uz).toMatch(/bazaviy/)
  })

  it('has no baseline columns when the run has no matched baseline', () => {
    const alone = sideBySide(null, s, DASHBOARD_PRODUCT, measure)
    expect(alone.columns.some((c) => c.name.endsWith('_b'))).toBe(false)
    expect(alone.rows).toHaveLength(periodsOf(s, DASHBOARD_PRODUCT).length)
  })

  it('restricts a region table to one virtual region', () => {
    const regions = tableOf(REC.resultsWeekScenario, 'region_paths')!
    const one = whereEq(regions, 'region_id', 'virtual_1')
    expect(one.rows.length).toBeGreaterThan(0)
    expect(one.rows.every((r) => cellOf(one, r, 'region_id') === 'virtual_1')).toBe(true)
    expect(one.row_count).toBe(one.rows.length)
  })
})

describe('agentPathTable', () => {
  it('joins one agent’s stored observations of both runs by date, leaving unrecorded days empty', () => {
    const s = REC.observationsScenario.items
    const b = REC.observationsBaseline.items
    const table = agentPathTable(b, s)
    const dates = [...new Set([...s, ...b].map((o) => o.obs_date))].sort()
    expect(table.rows.map((r) => r[0])).toEqual(dates)
    const first = s[0]
    expect(table.rows.find((r) => r[0] === first.obs_date)?.[2]).toBe(first.price_value)
    expect(table.columns[1].unit).toBe(first.price_unit_label)
    expect(agentPathTable([], [s[0]]).rows).toEqual([[s[0].obs_date, null, s[0].price_value]])
  })
})

describe('labels', () => {
  it('names calibration targets and parameters, including price levels', () => {
    expect(targetLabel('monthly_price_growth')).toBe('Oylik narx o‘sishi')
    expect(targetLabel('price_level:sugar~62e875a1')).toBe('Narx darajasi (sugar~62e875a1)')
    expect(parameterLabel('price_level:shakar')).toBe('Narx darajasi: shakar')
    expect(parameterLabel('unknown_parameter')).toBe('unknown_parameter')
  })

  it('round-trips sensitivity variant names within the 160-character limit', () => {
    expect(parseVariant(variantName('Shakar bozori', 'markup', 0.15))).toEqual({ base: 'Shakar bozori', param: 'markup', value: 0.15 })
    expect(parseVariant(variantName('S', 'elasticity', -0.5))?.value).toBe(-0.5)
    expect(variantName('x'.repeat(200), 'adjustment_speed', 0.9).length).toBeLessThanOrEqual(160)
    expect(parseVariant('Shakar bozori')).toBeNull()
  })

  it('shows a missing value as a dash, never as zero', () => {
    expect(formatCell(null, undefined)).toBe('–')
    expect(formatCell(Number.NaN, undefined)).toBe('–')
  })
})
