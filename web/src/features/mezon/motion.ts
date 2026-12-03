/**
 * Mezon's three states and their motion as pure functions of time (decision 74, directive 12 §4), testable without a
 * renderer. Every motion runs once and ends: there is no loop, so at rest the engine draws nothing.
 *   kutish        one short, calm breath on arrival, then rest; the lens smoked;
 *   tanlash       the focus ring turns once about the optical axis on arrival, and again for each new selection;
 *   dalil_tayyor  the lens clears and the focus points brighten. The host sets it only after real data has loaded.
 */

export const MEZON_STATES = ['kutish', 'tanlash', 'dalil_tayyor'] as const
export type MezonState = (typeof MEZON_STATES)[number]

export const BREATH_MS = 2400
export const TURN_MS = 1100
export const CLEAR_MS = 600
export const CLOUD_MS = 400

/** What the engine applies to the model: all zero is the rest pose with a smoked lens. */
export interface MezonPose {
  /** 0 at rest, 1 at the top of the breath. */
  breath: number
  /** The ring's angle about the optical axis, in radians; 0 is its rest place on the right side. */
  ring: number
  /** 0 smoked, 1 clear. */
  clarity: number
}

export const REST_POSE: MezonPose = { breath: 0, ring: 0, clarity: 0 }

const TAU = Math.PI * 2
const clamp01 = (x: number) => Math.min(1, Math.max(0, x))
export const easeInOutCubic = (x: number) => (x < 0.5 ? 4 * x * x * x : 1 - (-2 * x + 2) ** 3 / 2)
export const easeOutCubic = (x: number) => 1 - (1 - x) ** 3

/** One breath: rises and settles smoothly, zero at both ends. */
export function breathAt(elapsed: number): number {
  if (elapsed <= 0 || elapsed >= BREATH_MS) return 0
  return Math.sin((Math.PI * elapsed) / BREATH_MS) ** 2
}

interface Turn {
  start: number
  from: number
  to: number
}

interface Fade {
  start: number
  from: number
  to: number
  duration: number
}

/** The final pose of a state, for the still renderer (reduced motion, posters). */
export function stillPose(state: MezonState): MezonPose {
  return { ...REST_POSE, clarity: state === 'dalil_tayyor' ? 1 : 0 }
}

/**
 * The motion timeline. `enter` is called with every state (and selection) the host sets; repeating the same state
 * and key changes nothing. Times are milliseconds on any monotonic clock (performance.now in the browser).
 */
export class MezonMotion {
  private state: MezonState | null = null
  private key: unknown = undefined
  private breathStart: number | null = null
  private turn: Turn | null = null
  private fade: Fade | null = null

  enter(state: MezonState, now: number, selectionKey?: unknown): void {
    const first = this.state === null
    const changed = state !== this.state
    const newSelection = !first && state === 'tanlash' && !changed && selectionKey !== this.key
    if (!changed && !newSelection) return
    const pose = this.poseAt(now)
    this.state = state
    this.key = selectionKey
    if (state === 'kutish' && changed) this.breathStart = now
    if (state === 'tanlash') this.startTurn(now, pose.ring)
    const clarity = state === 'dalil_tayyor' ? 1 : 0
    if (clarity !== pose.clarity || this.fade) {
      this.fade = { start: now, from: pose.clarity, to: clarity, duration: clarity ? CLEAR_MS : CLOUD_MS }
    }
  }

  private startTurn(now: number, angle: number): void {
    // One whole turn that ends where the ring rests; a turn interrupted midway goes on to the next rest instead of
    // jumping back.
    const from = ((angle % TAU) + TAU) % TAU
    this.turn = { start: now, from, to: from < Math.PI ? TAU : 2 * TAU }
  }

  poseAt(now: number): MezonPose {
    const breath = this.breathStart === null ? 0 : breathAt(now - this.breathStart)
    let ring = 0
    if (this.turn) {
      const p = clamp01((now - this.turn.start) / TURN_MS)
      ring = p >= 1 ? 0 : this.turn.from + (this.turn.to - this.turn.from) * easeInOutCubic(p)
    }
    let clarity = this.state === 'dalil_tayyor' ? 1 : 0
    if (this.fade) {
      const p = clamp01((now - this.fade.start) / this.fade.duration)
      clarity = this.fade.from + (this.fade.to - this.fade.from) * easeOutCubic(p)
    }
    return { breath, ring, clarity }
  }

  /** Whether anything still moves at this time; when not, the engine stops drawing. */
  busyAt(now: number): boolean {
    const breathing = this.breathStart !== null && now - this.breathStart < BREATH_MS
    const turning = this.turn !== null && now - this.turn.start < TURN_MS
    const fading = this.fade !== null && now - this.fade.start < this.fade.duration
    if (!breathing) this.breathStart = null
    if (!turning) this.turn = null
    if (!fading) this.fade = null
    return breathing || turning || fading
  }
}
