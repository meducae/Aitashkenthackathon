import { describe, expect, it } from 'vitest'
import { buildOption } from '../../charts/buildOption'
import { BASELINE_RUN, REC, SCENARIO_RUN } from './fixtures.test-helpers'
import {
  observedSourceOf,
  pointsOf,
  agentPathTable,
  cellOf,
  currentCalibratedRun,
  DASHBOARD_PRODUCT,
  isEvaluationRun,
  pairDescriptor,
  formatCell,
  pairRuns,
  parameterLabel,
  parameterSetOf,
  parseVariant,
  periodsOf,
  rowAt,
  shocksActiveIn,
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
})

describe('shocksActiveIn', () => {
  // Start Monday 2026-11-02; a shock on days 2..4 is Wednesday to Friday of the first week.
  const shocks = [{ start_day: 2, end_day: 4 }, { start_day: 10, end_day: null }]
  it('counts a mid-week shock in the Monday-labelled week it overlaps, and in no other week', () => {
    expect(shocksActiveIn(shocks, '2026-11-02', '2026-11-02', 'week')).toEqual([shocks[0]])
    expect(shocksActiveIn(shocks, '2026-11-02', '2026-11-09', 'week')).toEqual([shocks[1]])
    expect(shocksActiveIn(shocks, '2026-11-02', '2026-10-26', 'week')).toEqual([])
  })
  it('counts a shock on a day only from its first to its last day', () => {
    expect(shocksActiveIn(shocks, '2026-11-02', '2026-11-03', 'day')).toEqual([])
    expect(shocksActiveIn(shocks, '2026-11-02', '2026-11-04', 'day')).toEqual([shocks[0]])
    expect(shocksActiveIn(shocks, '2026-11-02', '2026-11-06', 'day')).toEqual([shocks[0]])
    expect(shocksActiveIn(shocks, '2026-11-02', '2026-11-07', 'day')).toEqual([])
    expect(shocksActiveIn(shocks, '2026-11-02', '2027-01-01', 'day')).toEqual([shocks[1]])
  })
})

describe('current calibrated run (directive 09 §12)', () => {
  const runs = REC.runsCalibrated.items
  const active = REC.parameters // the recorded active set: the showcase's calibration produced it

  it('is the newest finished analyst pair on the active set, when that set came from a calibration', () => {
    const state = currentCalibratedRun(runs, active, DASHBOARD_PRODUCT)
    expect(state.kind).toBe('current')
    expect(state.kind === 'current' && state.pair.scenario.id).toBe(SCENARIO_RUN)
    expect(state.kind === 'current' && state.pair.baseline?.id).toBe(BASELINE_RUN)
    expect(parameterSetOf(runs.find((r) => r.id === SCENARIO_RUN)!)).toBe(active.id)
  })

  it('is none when the active set is the registry defaults, keeping the newest run only as a link', () => {
    const state = currentCalibratedRun(runs, { id: null, calibration_run_id: null }, DASHBOARD_PRODUCT)
    expect(state).toEqual({ kind: 'not_calibrated', latest: expect.objectContaining({ scenario: expect.objectContaining({ id: SCENARIO_RUN }) }) })
    expect(currentCalibratedRun(runs, { id: active.id, calibration_run_id: null }, DASHBOARD_PRODUCT).kind).toBe('not_calibrated')
  })

  it('is none when the newest pair used another set, and says whether every run was searched', () => {
    const other = { id: 'set-activated-later', calibration_run_id: 'calibration-later' }
    expect(currentCalibratedRun(runs, other, DASHBOARD_PRODUCT)).toMatchObject({ kind: 'superseded', searched: runs.length, complete: true })
    expect(currentCalibratedRun(runs, other, DASHBOARD_PRODUCT, false)).toMatchObject({ kind: 'superseded', complete: false })
    expect(currentCalibratedRun([], other, DASHBOARD_PRODUCT)).toEqual({ kind: 'no_run', searched: 0, complete: true })
    expect(currentCalibratedRun(runs, active, 'sugar').kind).toBe('no_run')
  })

  it('never takes a detector-evaluation run for the current run, even on the active set', () => {
    const evaluation = REC.runs.items.filter(isEvaluationRun)
    expect(evaluation.length).toBeGreaterThan(0)
    const set = parameterSetOf(evaluation[0])
    expect(currentCalibratedRun(evaluation, { id: set, calibration_run_id: 'any' }, DASHBOARD_PRODUCT).kind).toBe('no_run')
  })
})

describe('sideBySide', () => {
  const measure = [{ name: 'price_wavg', lo: 'price_wavg_lo', hi: 'price_wavg_hi' }]
  const s = tableOf(REC.resultsWeekScenario, 'price_paths')!
  const b = tableOf(REC.resultsWeekBaseline, 'price_paths')!

  it('draws the scenario path on the scenario role (dashed) beside the baseline, each with its own band', () => {
    const joined = sideBySide(b, s, DASHBOARD_PRODUCT, measure)
    const descriptor = pairDescriptor(joined, 'price_wavg', { title: 't', yLabel: 'y', lo: 'price_wavg_lo', hi: 'price_wavg_hi' })
    expect(descriptor.series.map((x) => [x.y_column, x.role, x.band])).toEqual([
      ['price_wavg_b', 'control', ['price_wavg_lo_b', 'price_wavg_hi_b']],
      ['price_wavg_s', 'scenario', ['price_wavg_lo_s', 'price_wavg_hi_s']],
    ])
    const probe = {
      font: '', text: '', textMuted: '', grid: '', axis: '', crosshair: '', background: '', tooltipBg: '', tooltipText: '', tooltipBorder: '',
      categorical: ['#111', '#222'], roles: { primary: '#111', group: '', control: '', benchmark: '', muted: '' },
      up: '', down: '', critical: '', warning: '', sequential: ['', ''] as [string, string],
    }
    const option = buildOption(descriptor, joined, probe, {}) as { series: { id: string; lineStyle?: { type: string } }[] }
    expect(option.series.find((x) => x.id.startsWith('price_wavg_s:'))?.lineStyle?.type).toBe('dashed')
  })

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

describe('observed against simulated (directive 11 §16)', () => {
  const run = REC.runs.items.find((r) => r.id === SCENARIO_RUN)!
  const calibration = REC.calibrations.items[0]
  // The server keeps price-level targets under targets.levels (calibration/service.py).
  const withLevel = { ...calibration, targets: { ...calibration.targets, levels: [{ name: 'price_level:sugar~62e875a1', dataset_ids: ['siat_3780'] }] } }

  it('takes the observed series from the calibration’s price-level target, never guessing one', () => {
    expect(observedSourceOf(run, withLevel as typeof calibration)).toEqual({ dataset_id: 'siat_3780', product_key: 'sugar~62e875a1', price_type: 'average_market' })
    expect(observedSourceOf(run, calibration)).toBeNull()
    expect(observedSourceOf(run, null)).toBeNull()
  })

  it('reads a column as dated points, keeping gaps and leaving other products out', () => {
    const table = { name: 't', columns: [{ name: 'period' }, { name: 'product_key' }, { name: 'v' }], rows: [['2026-11-02', 'shakar', '12.5'], ['2026-11-09', 'shakar', null], ['2026-11-02', 'un', 3]] }
    expect(pointsOf(table as never, 'period', 'v', 'shakar')).toEqual([
      { time: '2026-11-02', value: 12.5 },
      { time: '2026-11-09', value: null },
    ])
  })
})
