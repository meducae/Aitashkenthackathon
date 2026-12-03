/**
 * Mezon's states and the pure reducer that derives them from real application events, testable without a renderer.
 * Ported from the team's earlier KUBI mascot (UZEX-final, features/mascot/stateMachine.ts): the same rules (thinking
 * exists only while a request is pending; a late answer after a cancel is ignored; result states settle back to rest on
 * a timer), reduced to the five states of the analyst companion. See docs/design/MASCOT.md.
 */

export const MASCOT_STATES = ['idle', 'thinking', 'presenting', 'warning', 'error'] as const
export type MascotState = (typeof MASCOT_STATES)[number]

/**
 * How an analysis came out, as the host reports it. `confirmed` is a result shown with its evidence; `qualified` and
 * `insufficient` carry caveats or missing evidence and are a warning, never a failure; a failure is the FAILED event.
 */
export type MascotOutcome = 'confirmed' | 'qualified' | 'insufficient'

export interface MascotMachine {
  state: MascotState
  /** Whether a real request is in flight. Only then may the state be thinking. */
  pending: boolean
}

export type MascotEvent =
  | { type: 'REQUEST_START' }
  | { type: 'RESULT'; outcome: MascotOutcome }
  | { type: 'FAILED' }
  | { type: 'CANCELLED' }
  | { type: 'SETTLE' }

export const INITIAL_MACHINE: MascotMachine = { state: 'idle', pending: false }

const TIMED: ReadonlySet<MascotState> = new Set(['presenting', 'warning', 'error'])

export function stateForOutcome(outcome: MascotOutcome): MascotState {
  return outcome === 'confirmed' ? 'presenting' : 'warning'
}

export function transition(machine: MascotMachine, event: MascotEvent): MascotMachine {
  switch (event.type) {
    case 'REQUEST_START':
      return { state: 'thinking', pending: true }
    case 'RESULT':
      return machine.pending ? { state: stateForOutcome(event.outcome), pending: false } : machine
    case 'FAILED':
      return machine.pending ? { state: 'error', pending: false } : machine
    case 'CANCELLED':
      return machine.pending ? { state: 'idle', pending: false } : machine
    case 'SETTLE':
      return TIMED.has(machine.state) ? { ...machine, state: 'idle' } : machine
  }
}

/** How long a result state lasts before SETTLE: long enough to be seen, short enough never to linger over the answer. */
export const STATE_DURATION_MS: Partial<Record<MascotState, number>> = {
  presenting: 3200,
  warning: 4200,
  error: 3000,
}

/**
 * The reducer with its settle timer, outside React. Hosts that drive `<Mascot state>` themselves do not need it; hosts
 * that only know events dispatch here and pass `getState().state` down.
 */
export class MascotStateMachine {
  private machine: MascotMachine = INITIAL_MACHINE
  private readonly listeners = new Set<() => void>()
  private timer: ReturnType<typeof setTimeout> | undefined

  getState = (): MascotMachine => this.machine

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener)
    return () => {
      this.listeners.delete(listener)
    }
  }

  dispatch = (event: MascotEvent): void => {
    const next = transition(this.machine, event)
    if (next === this.machine) return
    const changed = next.state !== this.machine.state
    this.machine = next
    if (changed) {
      clearTimeout(this.timer)
      const duration = STATE_DURATION_MS[next.state]
      this.timer = duration === undefined ? undefined : setTimeout(() => this.dispatch({ type: 'SETTLE' }), duration)
    }
    for (const listener of this.listeners) listener()
  }

  /** Stops the timer. Safe to call more than once and during React's StrictMode remount. */
  dispose = (): void => {
    clearTimeout(this.timer)
    this.timer = undefined
  }
}
