import { describe, expect, it } from 'vitest'
import { PHASE_LABELS, runPhase, toolPhase } from './activity'
import { type LiveRun, type ToolRow, startRun } from './model'

const run = (patch: Partial<LiveRun>): LiveRun => ({ ...startRun('Savol', 'standard'), runId: 'r', status: 'running', ...patch })
const step = (tool: string, status: ToolRow['status']): ToolRow => ({
  callId: `${tool}-${status}`,
  seq: 1,
  tool,
  label: tool,
  status,
  durationMs: null,
  rowCount: null,
  resultIds: [],
  message: null,
})

describe('the analyst’s activity phases (directive 15 §18)', () => {
  it('names each tool by what its service does', () => {
    expect(PHASE_LABELS[toolPhase('get_observed_price_series')]).toBe('Ma’lumot olinmoqda')
    expect(PHASE_LABELS[toolPhase('detect_price_anomalies')]).toBe('Narxlar hisoblanmoqda')
    expect(PHASE_LABELS[toolPhase('explain_price_change')]).toBe('Iqtisodiy omillar tekshirilmoqda')
    expect(PHASE_LABELS[toolPhase('compare_simulation_runs')]).toBe('Ssenariy hisoblanmoqda')
    expect(toolPhase('a_tool_added_later')).toBe('data')
  })

  it('derives the run’s phase from its real events only', () => {
    expect(runPhase(run({ status: 'connecting' }))).toBeNull() // the request is on its way
    expect(runPhase(run({}))).toBeNull() // no tool yet
    expect(runPhase(run({ tools: [step('get_economic_factor_series', 'running')] }))).toBe('factors')
    expect(runPhase(run({ tools: [step('list_available_datasets', 'succeeded'), step('detect_price_anomalies', 'running')] }))).toBe('prices')
    expect(runPhase(run({ tools: [step('get_observed_price_series', 'succeeded')] }))).toBe('results') // composing the answer
    const block = { seq: 1, block: { type: 'summary' as const, text: 'Xulosa' } }
    expect(runPhase(run({ tools: [step('get_observed_price_series', 'succeeded')], blocks: [block] }))).toBe('evidence') // each block checked
    expect(runPhase(run({ status: 'succeeded', tools: [step('get_observed_price_series', 'succeeded')] }))).toBeNull()
  })
})
