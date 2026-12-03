import { afterEach, describe, expect, it, vi } from 'vitest'
import { INITIAL_MACHINE, MASCOT_STATES, MascotStateMachine, STATE_DURATION_MS, stateForOutcome, transition, type MascotEvent, type MascotMachine } from './stateMachine'

// Ported from KUBI's stateMachine.test.ts (UZEX-final): the same guarantees for Mezon's five states.
const run = (events: MascotEvent[], from: MascotMachine = INITIAL_MACHINE) => events.reduce(transition, from)

describe('thinking is tied to a real request', () => {
  const thinking = run([{ type: 'REQUEST_START' }])

  it('starts only on a request', () => {
    expect(INITIAL_MACHINE.state).toBe('idle')
    expect(thinking).toEqual({ state: 'thinking', pending: true })
  })

  it('is not ended by a stray settle timer', () => {
    expect(run([{ type: 'SETTLE' }], thinking).state).toBe('thinking')
  })

  it('repeated submissions stay pending until a result', () => {
    expect(run([{ type: 'REQUEST_START' }], thinking)).toEqual({ state: 'thinking', pending: true })
  })
})

describe('results map one to one from the outcome', () => {
  it('each outcome has a defined meaning: confirmed presents, caveats warn', () => {
    expect(stateForOutcome('confirmed')).toBe('presenting')
    expect(stateForOutcome('qualified')).toBe('warning')
    expect(stateForOutcome('insufficient')).toBe('warning')
  })

  it.each(['confirmed', 'qualified', 'insufficient'] as const)('%s ends the request', (outcome) => {
    const next = run([{ type: 'REQUEST_START' }, { type: 'RESULT', outcome }])
    expect(next.pending).toBe(false)
    expect(next.state).not.toBe('thinking')
  })

  it('a failure is error, never a warning', () => {
    expect(run([{ type: 'REQUEST_START' }, { type: 'FAILED' }]).state).toBe('error')
  })

  it('result states settle back to rest', () => {
    for (const event of [{ type: 'RESULT', outcome: 'confirmed' }, { type: 'RESULT', outcome: 'qualified' }, { type: 'FAILED' }] as MascotEvent[]) {
      expect(run([{ type: 'REQUEST_START' }, event, { type: 'SETTLE' }]).state).toBe('idle')
    }
  })

  it('a late result after cancel is ignored', () => {
    const state = run([{ type: 'REQUEST_START' }, { type: 'CANCELLED' }, { type: 'RESULT', outcome: 'confirmed' }, { type: 'FAILED' }])
    expect(state).toEqual(INITIAL_MACHINE)
  })

  it('results without a request do nothing', () => {
    expect(run([{ type: 'RESULT', outcome: 'confirmed' }])).toBe(INITIAL_MACHINE)
    expect(run([{ type: 'FAILED' }, { type: 'CANCELLED' }, { type: 'SETTLE' }])).toBe(INITIAL_MACHINE)
  })

  it('every state is reachable', () => {
    const reached = new Set([
      INITIAL_MACHINE.state,
      run([{ type: 'REQUEST_START' }]).state,
      run([{ type: 'REQUEST_START' }, { type: 'RESULT', outcome: 'confirmed' }]).state,
      run([{ type: 'REQUEST_START' }, { type: 'RESULT', outcome: 'insufficient' }]).state,
      run([{ type: 'REQUEST_START' }, { type: 'FAILED' }]).state,
    ])
    expect([...reached].sort()).toEqual([...MASCOT_STATES].sort())
  })
})

describe('the machine with its timer', () => {
  afterEach(() => vi.useRealTimers())

  it('settles a result state after its duration and notifies on every change', () => {
    vi.useFakeTimers()
    const machine = new MascotStateMachine()
    const seen: string[] = []
    machine.subscribe(() => seen.push(machine.getState().state))
    machine.dispatch({ type: 'REQUEST_START' })
    machine.dispatch({ type: 'RESULT', outcome: 'confirmed' })
    vi.advanceTimersByTime((STATE_DURATION_MS.presenting ?? 0) - 1)
    expect(machine.getState().state).toBe('presenting')
    vi.advanceTimersByTime(1)
    expect(seen).toEqual(['thinking', 'presenting', 'idle'])
  })

  it('a new request cancels the pending settle', () => {
    vi.useFakeTimers()
    const machine = new MascotStateMachine()
    machine.dispatch({ type: 'REQUEST_START' })
    machine.dispatch({ type: 'FAILED' })
    machine.dispatch({ type: 'REQUEST_START' })
    vi.advanceTimersByTime(60_000)
    expect(machine.getState().state).toBe('thinking')
    machine.dispose()
    machine.dispose()
  })
})
