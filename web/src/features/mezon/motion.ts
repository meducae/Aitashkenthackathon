/**
 * Mezon's three states and their motion (decision 74; the user's order of 4 Dec: the motion quality of the team's
 * earlier mascot, KUBI in UZEX-final, without its code). Pure and renderer-free: the engine calls `enter` when the host
 * sets a state, then `advance` each frame until `busy` is false, and then draws nothing at all.
 *
 * The craft, as in KUBI: damped springs for every pose value (an underdamped spring overshoots and settles), velocity
 * kicks for anticipation (a wind-up before the ring turns, a lean back before it throws forward), secondary motion
 * (the body squashes and leans as the ring moves), and eyes that look and focus (the focus points scan the price trace
 * and lock on). Nothing loops: each state's motion ends.
 *   kutish        a breath, then the focus points scan along the trace once and blink, then rest;
 *   tanlash       a wind-up, one ring turn with overshoot, and the focus points lock on (held);
 *   dalil_tayyor  the lens clears with a short pulse, the evidence point lights, the focus points look at it.
 */
import { EYES, MARK, TRACE, traceY } from './shape'

export const MEZON_STATES = ['kutish', 'tanlash', 'dalil_tayyor'] as const
export type MezonState = (typeof MEZON_STATES)[number]

/** The spring-driven values, in the order the engine reads them. */
export const SPRING_KEYS = ['squash', 'lean', 'ring', 'gazeX', 'gazeY', 'spread', 'focus', 'clarity', 'trace', 'mark'] as const
type SpringKey = (typeof SPRING_KEYS)[number]

/** What the engine applies to the model. */
export interface MezonPose extends Record<SpringKey, number> {
  /** 0 at rest, 1 at the top of the breath. */
  breath: number
  /** 0 open, 1 the focus points squeezed shut. */
  blink: number
  /** 0 to 1, the lens's short flash as it clears. */
  pulse: number
}

/** Stiffness (1/s²) and damping ratio; below 1 overshoots. */
const SPRINGS: Record<SpringKey, { k: number; zeta: number }> = {
  squash: { k: 190, zeta: 0.32 },
  lean: { k: 70, zeta: 0.45 },
  ring: { k: 42, zeta: 0.6 },
  gazeX: { k: 170, zeta: 0.72 },
  gazeY: { k: 170, zeta: 0.72 },
  spread: { k: 120, zeta: 0.7 },
  focus: { k: 150, zeta: 0.45 },
  clarity: { k: 50, zeta: 0.95 },
  trace: { k: 30, zeta: 1 },
  mark: { k: 170, zeta: 0.38 },
}

export const BREATH_MS = 2200
export const BLINK_MS = 170
export const PULSE_MS = 520
/** A gap longer than this (off screen, a hidden tab) is not simulated: the motion jumps to where it would be. */
export const GAP_MS = 600
const SUBSTEP_S = 1 / 240
const EPSILON = 1e-3
const TAU = Math.PI * 2

const REST_TARGETS: Record<SpringKey, number> = {
  squash: 0,
  lean: 0,
  ring: 0,
  gazeX: 0,
  gazeY: 0,
  spread: 0,
  focus: 1,
  clarity: 0,
  trace: 1,
  mark: 0,
}

/** The gaze offset of the focus points when they look at a point of the visor (they move a third of the way). */
export function lookAt(x: number, y: number): { gazeX: number; gazeY: number } {
  const clamp = (v: number) => Math.max(-0.11, Math.min(0.11, v))
  return { gazeX: clamp(x * 0.32), gazeY: clamp((y - EYES.y) * 0.32) }
}

/** Where each state comes to rest: the still renderer's pose (reduced motion, posters) and the springs' targets. */
function stateTargets(state: MezonState): Record<SpringKey, number> {
  if (state === 'tanlash') return { ...REST_TARGETS, focus: 0.74, spread: -0.035, gazeY: -0.01 }
  if (state === 'dalil_tayyor') return { ...REST_TARGETS, ...lookAt(MARK.x, MARK.y), clarity: 1, trace: 0.28, mark: 1, focus: 0.95 }
  return { ...REST_TARGETS }
}

export function stillPose(state: MezonState): MezonPose {
  return { ...stateTargets(state), breath: 0, blink: 0, pulse: 0 }
}

/** The scan's stops along the trace, left to right (the step is the third). */
const SCAN_XS = [TRACE[0]![0] + 0.04, -0.1, MARK.x, TRACE[TRACE.length - 1]![0] - 0.04]
const SCAN_START_MS = 850
const SCAN_STEP_MS = 360

interface Scheduled {
  at: number
  /** Runs at its own time `at`. */
  run: (at: number) => void
}

export class MezonMotion {
  private readonly value = { ...REST_TARGETS }
  private readonly velocity = Object.fromEntries(SPRING_KEYS.map((k) => [k, 0])) as Record<SpringKey, number>
  private readonly target = { ...REST_TARGETS }
  private events: Scheduled[] = []
  private state: MezonState | null = null
  private key: unknown = undefined
  private clock: number | null = null
  private breathStart: number | null = null
  private blinkStart: number | null = null
  private pulseStart: number | null = null

  /** The host set a state (and a selection). Repeating the same state and key changes nothing. */
  enter(state: MezonState, now: number, selectionKey?: unknown): void {
    const first = this.state === null
    const changed = state !== this.state
    const newSelection = !first && state === 'tanlash' && !changed && selectionKey !== this.key
    if (!changed && !newSelection) return
    this.advance(now)
    this.state = state
    this.key = selectionKey
    this.events = []
    const targets = stateTargets(state)
    const at = (delay: number, run: (time: number) => void) => this.events.push({ at: now + delay, run })
    const set = (values: Partial<Record<SpringKey, number>>) => Object.assign(this.target, values)
    const kick = (values: Partial<Record<SpringKey, number>>) => {
      for (const [k, v] of Object.entries(values) as [SpringKey, number][]) this.velocity[k] += v
    }
    const ringRest = Math.round(this.target.ring / TAU) * TAU

    if (state === 'kutish') {
      set({ ...targets, ring: ringRest })
      this.breathStart = now
      SCAN_XS.forEach((x, i) => at(SCAN_START_MS + i * SCAN_STEP_MS, () => set(lookAt(x, traceY(x)))))
      const back = SCAN_START_MS + SCAN_XS.length * SCAN_STEP_MS
      at(back, () => set({ gazeX: 0, gazeY: 0 }))
      at(back + 140, (time) => {
        this.blinkStart = time
      })
    } else if (state === 'tanlash') {
      // Anticipation: the ring winds back, the body leans back and the points widen, then the turn throws it forward.
      set({ clarity: 0, trace: 1, mark: 0, focus: 1.18, spread: 0, gazeX: 0, gazeY: 0 })
      kick({ ring: -2.4, lean: 1.3, squash: -1.1 })
      at(170, () => {
        set({ ring: ringRest + TAU })
        kick({ lean: -2.2, squash: 1.6 })
      })
      at(560, () => {
        set({ focus: targets.focus, spread: targets.spread, gazeY: targets.gazeY })
        kick({ squash: -0.6 })
      })
    } else {
      // The lens clears with a pulse, then the evidence point pops on and the focus points turn to it.
      set({ clarity: 1, trace: targets.trace, focus: targets.focus, spread: 0, ring: ringRest })
      kick({ squash: 1.9 })
      this.pulseStart = now
      at(220, () => {
        set({ mark: 1, gazeX: targets.gazeX, gazeY: targets.gazeY })
        kick({ focus: 1.6 })
      })
    }
  }

  /** Moves the motion on to `now` and returns the pose there. */
  advance(now: number): MezonPose {
    if (this.clock === null || now - this.clock > GAP_MS) {
      // First call, or back after a long gap: everything due has happened and the springs have settled.
      for (const event of this.due(now)) event.run(event.at)
      if (this.clock !== null) this.settleAll()
    } else {
      let t = this.clock
      while (t < now - 1e-9) {
        for (const event of this.due(t)) event.run(event.at)
        const h = Math.min(SUBSTEP_S * 1000, now - t)
        this.step(h / 1000)
        t += h
      }
      for (const event of this.due(now)) event.run(event.at)
    }
    this.clock = now
    this.finishTimers(now)
    this.normaliseRing()
    return this.pose(now)
  }

  /** Whether anything still moves; when not, the engine stops drawing. */
  busy(): boolean {
    if (this.events.length || this.breathStart !== null || this.blinkStart !== null || this.pulseStart !== null) return true
    return SPRING_KEYS.some((k) => !this.settled(k))
  }

  private due(t: number): Scheduled[] {
    const ready = this.events.filter((e) => e.at <= t)
    if (ready.length) this.events = this.events.filter((e) => e.at > t)
    return ready.sort((a, b) => a.at - b.at)
  }

  private step(dt: number): void {
    for (const k of SPRING_KEYS) {
      if (this.settled(k)) {
        this.value[k] = this.target[k]
        this.velocity[k] = 0
        continue
      }
      const { k: stiffness, zeta } = SPRINGS[k]
      const damping = 2 * zeta * Math.sqrt(stiffness)
      this.velocity[k] += (stiffness * (this.target[k] - this.value[k]) - damping * this.velocity[k]) * dt
      this.value[k] += this.velocity[k] * dt
    }
  }

  private settled(k: SpringKey): boolean {
    return Math.abs(this.target[k] - this.value[k]) < EPSILON && Math.abs(this.velocity[k]) < EPSILON
  }

  private settleAll(): void {
    for (const k of SPRING_KEYS) {
      this.value[k] = this.target[k]
      this.velocity[k] = 0
    }
  }

  private finishTimers(now: number): void {
    if (this.breathStart !== null && now - this.breathStart >= BREATH_MS) this.breathStart = null
    if (this.blinkStart !== null && now - this.blinkStart >= BLINK_MS) this.blinkStart = null
    if (this.pulseStart !== null && now - this.pulseStart >= PULSE_MS) this.pulseStart = null
  }

  /** A finished turn ends a whole turn on: the same place, so the angle starts again from it. */
  private normaliseRing(): void {
    if (!this.settled('ring') || this.target.ring === 0) return
    this.target.ring = this.value.ring = 0
    this.velocity.ring = 0
  }

  private pose(now: number): MezonPose {
    const since = (start: number | null) => (start === null ? null : now - start)
    const b = since(this.breathStart)
    const k = since(this.blinkStart)
    const p = since(this.pulseStart)
    const blinkT = k === null ? 0 : k / BLINK_MS
    return {
      ...this.value,
      breath: b === null ? 0 : Math.sin((Math.PI * b) / BREATH_MS) ** 2,
      blink: k === null ? 0 : blinkT < 0.4 ? blinkT / 0.4 : 1 - (blinkT - 0.4) / 0.6,
      pulse: p === null ? 0 : (1 - p / PULSE_MS) ** 2,
    }
  }
}
