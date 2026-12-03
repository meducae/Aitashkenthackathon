// @vitest-environment jsdom
import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import '../../design-system/testing/render'
import { AnalystMascot } from './AnalystMascot'
import { analystMascotState } from './mascotState'
import { type Block, type LiveRun, startRun } from './model'

const ANSWER: Block[] = [{ type: 'summary', text: 'Xulosa', refs: [] }]
const run = (patch: Partial<LiveRun>): LiveRun => ({ ...startRun('Savol', 'standard'), ...patch })

describe('Mezon in the AI analyst (GAPS 08.MAS)', () => {
  it('follows the analyst: idle, thinking, presenting, warning, error', () => {
    const at = (configured: boolean, live: LiveRun | null, blocks: readonly Block[] = []) =>
      analystMascotState({ configured, run: live, blocks })
    expect(at(true, null)).toBe('idle') // the start screen
    expect(at(true, run({ status: 'connecting' }))).toBe('thinking')
    expect(at(true, run({ status: 'running' }))).toBe('thinking') // tools working, no block yet
    expect(at(true, run({ status: 'running', blocks: [{ seq: 1, block: ANSWER[0] }] }))).toBe('presenting') // streaming
    expect(at(true, run({ status: 'succeeded' }), ANSWER)).toBe('presenting')
    expect(at(true, null, ANSWER)).toBe('presenting') // a saved answer
    expect(at(true, run({ status: 'cancelled', cancelReason: 'limit' }))).toBe('warning')
    expect(at(true, run({ status: 'cancelled', cancelReason: 'user' }))).toBe('idle')
    expect(at(true, null, [...ANSWER, { type: 'limitation', text: 'Qisman', severity: 'material' }])).toBe('warning')
    expect(at(true, null, [...ANSWER, { type: 'limitation', text: 'Eslatma', severity: 'info' }])).toBe('presenting')
    expect(at(true, run({ status: 'failed' }))).toBe('error')
    expect(at(false, null)).toBe('error') // not configured
  })

  it('renders Mezon in the mapped state, decorative', () => {
    const { container } = render(<AnalystMascot configured run={run({ status: 'running' })} blocks={[]} />)
    const mezon = container.querySelector('[data-mascot-state]')
    expect(mezon?.getAttribute('data-mascot-state')).toBe('thinking')
    expect(mezon?.getAttribute('aria-hidden')).toBe('true')
  })
})
