// @vitest-environment jsdom
import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { AnalystMascot } from './AnalystMascot'
import { type AnalystMezonInput, analystMezon, evidenceState } from './mascotState'
import { type Block, type LiveRun, type ToolRow, startRun } from './model'

const ANSWER: Block[] = [{ type: 'summary', text: 'Xulosa', refs: [{ result_id: 'r1' }] }]
const run = (patch: Partial<LiveRun>): LiveRun => ({ ...startRun('Savol', 'standard'), runId: 'run-1', ...patch })
const step = (callId: string, status: ToolRow['status']): ToolRow => ({
  callId,
  seq: 1,
  tool: 'get_observed_price_series',
  label: 'Tarixiy kuzatuvlar olinmoqda',
  status,
  durationMs: null,
  rowCount: null,
  resultIds: [],
  message: null,
})
const at = (patch: Partial<AnalystMezonInput>) =>
  analystMezon({ configured: true, run: null, blocks: [], evidence: 'none', inspected: null, ...patch })

describe('Mezon in the AI analyst (directive 15 §20, decision 74)', () => {
  it('maps the analyst’s real states to the instrument’s three', () => {
    expect(at({})).toEqual({ state: 'kutish' }) // idle
    expect(at({ run: run({ status: 'connecting', runId: null }) })).toEqual({ state: 'tanlash', selectionKey: 'run:connecting' })
    expect(at({ run: run({ status: 'running' }) })).toEqual({ state: 'tanlash', selectionKey: 'run:run-1' }) // data retrieval
    // analytics execution: each real step turns the ring once, the key holds between steps
    expect(at({ run: run({ status: 'running', tools: [step('c1', 'running')] }) }).selectionKey).toBe('step:c1')
    expect(at({ run: run({ status: 'running', tools: [step('c1', 'succeeded')] }) }).selectionKey).toBe('step:c1')
    expect(at({ run: run({ status: 'running', tools: [step('c1', 'succeeded'), step('c2', 'running')] }) }).selectionKey).toBe('step:c2')
    // evidence evaluation: one turn when blocks start arriving, not one per block
    const streaming = run({ status: 'running', tools: [step('c1', 'succeeded')], blocks: [{ seq: 1, block: ANSWER[0] }] })
    expect(at({ run: streaming })).toEqual({ state: 'tanlash', selectionKey: 'blocks:run-1' })
    expect(at({ run: { ...streaming, blocks: [...streaming.blocks, { seq: 2, block: ANSWER[0] }] } }).selectionKey).toBe('blocks:run-1')
    // result presentation: only with every cited result loaded with rows
    expect(at({ run: run({ status: 'succeeded' }), blocks: ANSWER, evidence: 'ready' })).toEqual({ state: 'dalil_tayyor' })
    expect(at({ blocks: ANSWER, evidence: 'ready' }).state).toBe('dalil_tayyor') // a saved answer
    expect(at({ blocks: ANSWER, evidence: 'loading' }).state).toBe('kutish')
    // insufficient information and recoverable errors: never dalil_tayyor
    expect(at({ blocks: ANSWER, evidence: 'empty' }).state).toBe('kutish')
    expect(at({ blocks: ANSWER, evidence: 'error' }).state).toBe('kutish')
    expect(at({ blocks: [{ type: 'summary', text: 'Ma’lumot yo‘q.' }], evidence: 'none' }).state).toBe('kutish') // a refusal
    expect(at({ blocks: [...ANSWER, { type: 'limitation', text: 'Yetarli emas', severity: 'blocking' }], evidence: 'ready' }).state).toBe('kutish')
    expect(at({ blocks: [...ANSWER, { type: 'limitation', text: 'Qisman', severity: 'material' }], evidence: 'ready' }).state).toBe('dalil_tayyor')
    expect(at({ run: run({ status: 'cancelled', cancelReason: 'limit' }), blocks: ANSWER, evidence: 'ready' }).state).toBe('kutish')
    expect(at({ run: run({ status: 'failed' }), blocks: ANSWER, evidence: 'ready' }).state).toBe('kutish')
    expect(at({ configured: false, blocks: ANSWER, evidence: 'ready' }).state).toBe('kutish')
    // a block opened in the inspector
    expect(at({ blocks: ANSWER, evidence: 'ready', inspected: 0 })).toEqual({ state: 'tanlash', selectionKey: 'block:0' })
  })

  it('counts evidence as ready only when every cited result loaded with rows', () => {
    const ok = { isError: false, isPending: false, data: { row_count: 7 } }
    expect(evidenceState([])).toBe('none')
    expect(evidenceState([ok, { isError: false, isPending: true }])).toBe('loading')
    expect(evidenceState([ok, { isError: true, isPending: false }])).toBe('error')
    expect(evidenceState([ok, { isError: false, isPending: false, data: { row_count: 0 } }])).toBe('empty')
    expect(evidenceState([ok, ok])).toBe('ready')
  })

  it('offers «Dalilni ochish» only in dalil_tayyor and opens the evidence with it', () => {
    const open = vi.fn()
    const { container, rerender } = render(
      <AnalystMascot configured run={run({ status: 'running' })} blocks={[]} evidence="none" inspected={null} onOpenEvidence={open} />,
    )
    expect(container.querySelector('[data-mezon-state]')?.getAttribute('data-mezon-state')).toBe('tanlash')
    expect(screen.queryByRole('button', { name: /Dalilni ochish/ })).toBeNull()
    rerender(<AnalystMascot configured run={null} blocks={ANSWER} evidence="ready" inspected={null} onOpenEvidence={open} />)
    expect(container.querySelector('[data-mezon-state]')?.getAttribute('data-mezon-state')).toBe('dalil_tayyor')
    fireEvent.click(screen.getByRole('button', { name: /Dalilni ochish/ }))
    expect(open).toHaveBeenCalledTimes(1)
  })
})
