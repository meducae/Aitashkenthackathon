/**
 * Mezon's three states and their motion (decision 74; the user's orders of 4 Dec: the motion quality of the team's
 * earlier mascot, KUBI in UZEX-final, without its code, and "a real animated 3D mascot, not a still picture in one
 * pose"). Pure and renderer-free: the engine calls `enter` when the host sets a state and `advance` every frame
 * while the model is on screen.
 *
 * Two layers. The idle loop never stops: the body floats and breathes, looks slowly around by a few degrees, the ring
 * sweeps, the focus points blink and a glint crosses the lens now and then, and on a desktop the gaze follows the
 * pointer, eased. Over it each state plays its own motion on damped springs (an underdamped spring overshoots and
 * settles), with velocity kicks for anticipation and secondary motion; `busy` is true until that motion has settled.
 *   kutish        a breath, then the focus points scan along the trace and blink; entered from tanlash (the host's
 *                 error or empty result), first a small "hmm" tilt;
 *   tanlash       turns toward the selection (where the pointer was), a wind-up, one ring turn with overshoot, and
 *                 the focus points lock on (held), the look-around calmer;
 *   dalil_tayyor  the lens clears with a short pulse, the evidence point lights and the points look at it, a nod and
 *                 a lean toward «Dalilni ochish».
 * Both layers are continuous in time, so a change of state blends and never snaps.
 */
import { EYES, MARK, TRACE, traceY } from './shape'

export const MEZON_STATES = ['kutish', 'tanlash', 'dalil_tayyor'] as const
export type MezonState = (typeof MEZON_STATES)[number]

/** The spring-driven values, in the order the engine reads them. */
export const SPRING_KEYS = ['squash', 'lean', 'ring', 'gazeX', 'gazeY', 'spread', 'focus', 'clarity', 'trace', 'mark'] as const
type SpringKey = (typeof SPRING_KEYS)[number]

/** The idle loop and the turns toward things, added to the state's pose. Zero in the still pose. */
export interface IdlePose {
  /** The float: the body's height offset, in model units. */
  bob: number
  /** 0 to 1, the loop's breath. */
  breath: number
  /** The look-around, the pointer and the turns toward a selection or the button, in radians: about the vertical axis
   * (positive turns the front to the right), the horizontal one (positive looks down) and the view axis (the tilt). */
  yaw: number
  pitch: number
  roll: number
  /** The body's shift toward what it leans to, in model units. */
  shift: number
  /** The ring's sweep, in radians. */
  spin: number
  /** 0 to 1: a blink of the loop, a glint across the lens. */
  blink: number
  glint: number
  /** The focus points' share of the look, added to gazeX and gazeY. */
  eyeX: number
  eyeY: number
}

/** What the engine applies to the model. */
export interface MezonPose extends Record<SpringKey, number> {
  /** 0 at rest, 1 at the top of the breath. */
  breath: number
  /** 0 open, 1 the focus points squeezed shut. */
  blink: number
  /** 0 to 1, the lens's short flash as it clears. */
  pulse: number
  idle: IdlePose
}

/** A direction from the model's centre on screen, each axis in -1..1 (x to the right, y down). */
export interface Cue {
  x: number
  y: number
}

/** The turns and the calm of the idle loop, on springs too, so they blend. Not part of the still pose. */
const TURN_KEYS = ['turnX', 'turnY', 'tilt', 'lookX', 'lookY', 'calm'] as const
type TurnKey = (typeof TURN_KEYS)[number]
type AnyKey = SpringKey | TurnKey
const ALL_KEYS: readonly AnyKey[] = [...SPRING_KEYS, ...TURN_KEYS]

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

const TURN_SPRINGS: Record<TurnKey, { k: number; zeta: number }> = {
  turnX: { k: 26, zeta: 0.62 },
  turnY: { k: 26, zeta: 0.62 },
  tilt: { k: 30, zeta: 0.5 },
  lookX: { k: 14, zeta: 0.9 },
  lookY: { k: 14, zeta: 0.9 },
  calm: { k: 12, zeta: 1 },
}

/** The idle loop's shape: periods in seconds, amplitudes in radians or model units. */
const FLOAT_S = 3.6
const FLOAT_UNITS = 0.035
const LOOK_YAW = 0.09
const LOOK_PITCH = 0.045
const SWEEP_RAD = 0.32
/** The pointer and the turns at full strength, in radians (a few degrees). */
const POINTER_YAW = 0.12
const POINTER_PITCH = 0.07
const TURN_YAW = 0.26
const TURN_PITCH = 0.14
/** Blinks within a 17.3 s cycle (one double), and a glint every 7.9 s. */
const BLINK_CYCLE_S = 17.3
const BLINKS_S = [2.1, 6.4, 6.75, 11.8, 15.2]
const GLINT_CYCLE_S = 7.9
const GLINT_AT_S = 4
const GLINT_S = 0.7
/** How fully the loop looks around in each state: calmer while it locks on to a selection. */
const CALM: Record<MezonState, number> = { kutish: 1, tanlash: 0.35, dalil_tayyor: 0.6 }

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

const TURN_REST: Record<TurnKey, number> = { turnX: 0, turnY: 0, tilt: 0, lookX: 0, lookY: 0, calm: 1 }

const clampCue = (v: number) => Math.max(-1, Math.min(1, v))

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

const STILL_IDLE: IdlePose = { bob: 0, breath: 0, yaw: 0, pitch: 0, roll: 0, shift: 0, spin: 0, blink: 0, glint: 0, eyeX: 0, eyeY: 0 }

export function stillPose(state: MezonState): MezonPose {
  return { ...stateTargets(state), breath: 0, blink: 0, pulse: 0, idle: { ...STILL_IDLE } }
}

/** A blink's lid: shut fast, open slower. `t` is 0 to 1 through the blink. */
const lid = (t: number) => (t < 0.4 ? t / 0.4 : 1 - (t - 0.4) / 0.6)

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
  private readonly value: Record<AnyKey, number> = { ...REST_TARGETS, ...TURN_REST }
  private readonly velocity = Object.fromEntries(ALL_KEYS.map((k) => [k, 0])) as Record<AnyKey, number>
  private readonly target: Record<AnyKey, number> = { ...REST_TARGETS, ...TURN_REST }
  private pointer: Cue | null = null
  private events: Scheduled[] = []
  private state: MezonState | null = null
  private key: unknown = undefined
  private clock: number | null = null
  private breathStart: number | null = null
  private blinkStart: number | null = null
  private pulseStart: number | null = null

  /** The pointer moved (a direction from the model's centre), or left the page (null): the gaze follows, eased. */
  setPointer(cue: Cue | null): void {
    this.pointer = cue && { x: clampCue(cue.x), y: clampCue(cue.y) }
    this.target.lookX = this.pointer?.x ?? 0
    this.target.lookY = this.pointer?.y ?? 0
  }

  /**
   * The host set a state (and a selection). Repeating the same state and key changes nothing. `toward` is where the
   * state's subject is: for dalil_tayyor the «Dalilni ochish» button; for tanlash the selection, by default the
   * pointer's place (where the row was chosen).
   */
  enter(state: MezonState, now: number, selectionKey?: unknown, toward?: Cue | null): void {
    const first = this.state === null
    const changed = state !== this.state
    const newSelection = !first && state === 'tanlash' && !changed && selectionKey !== this.key
    if (!changed && !newSelection) return
    this.advance(now)
    const previous = this.state
    this.state = state
    this.key = selectionKey
    this.events = []
    const targets = stateTargets(state)
    const at = (delay: number, run: (time: number) => void) => this.events.push({ at: now + delay, run })
    const set = (values: Partial<Record<AnyKey, number>>) => Object.assign(this.target, values)
    const kick = (values: Partial<Record<AnyKey, number>>) => {
      for (const [k, v] of Object.entries(values) as [AnyKey, number][]) this.velocity[k] += v
    }
    const ringRest = Math.round(this.target.ring / TAU) * TAU
    set({ calm: CALM[state], turnX: 0, turnY: 0, tilt: 0 })

    if (state === 'kutish') {
      set({ ...targets, ring: ringRest })
      if (previous === 'tanlash') {
        // The host's error or empty result: a small "hmm", the head tilted and lifted a little, then back.
        set({ tilt: 0.15, turnY: -0.45 })
        kick({ squash: -0.5 })
        at(1100, () => set({ tilt: 0, turnY: 0 }))
      }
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
      // It turns toward the selection, then settles to a smaller turn while it holds.
      const cue = toward ?? this.pointer
      if (cue) {
        set({ turnX: 0.9 * clampCue(cue.x), turnY: 0.5 * clampCue(cue.y) })
        at(1500, () => set({ turnX: 0.35 * clampCue(cue.x), turnY: 0.2 * clampCue(cue.y) }))
      }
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
      // A nod, then a lean toward the button (to its side, the top tipped a little that way).
      at(300, () => kick({ lean: 1.7, squash: -0.8 }))
      if (toward) at(520, () => set({ turnX: 0.75 * clampCue(toward.x), turnY: 0.4 * clampCue(toward.y), tilt: -0.06 * Math.sign(toward.x) }))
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
    return ALL_KEYS.some((k) => !this.settled(k))
  }

  private due(t: number): Scheduled[] {
    const ready = this.events.filter((e) => e.at <= t)
    if (ready.length) this.events = this.events.filter((e) => e.at > t)
    return ready.sort((a, b) => a.at - b.at)
  }

  private step(dt: number): void {
    for (const k of ALL_KEYS) {
      if (this.settled(k)) {
        this.value[k] = this.target[k]
        this.velocity[k] = 0
        continue
      }
      const { k: stiffness, zeta } = k in SPRINGS ? SPRINGS[k as SpringKey] : TURN_SPRINGS[k as TurnKey]
      const damping = 2 * zeta * Math.sqrt(stiffness)
      this.velocity[k] += (stiffness * (this.target[k] - this.value[k]) - damping * this.velocity[k]) * dt
      this.value[k] += this.velocity[k] * dt
    }
  }

  private settled(k: AnyKey): boolean {
    return Math.abs(this.target[k] - this.value[k]) < EPSILON && Math.abs(this.velocity[k]) < EPSILON
  }

  private settleAll(): void {
    for (const k of ALL_KEYS) {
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
    const state = Object.fromEntries(SPRING_KEYS.map((key) => [key, this.value[key]])) as Record<SpringKey, number>
    return {
      ...state,
      breath: b === null ? 0 : Math.sin((Math.PI * b) / BREATH_MS) ** 2,
      blink: k === null ? 0 : lid(k / BLINK_MS),
      pulse: p === null ? 0 : (1 - p / PULSE_MS) ** 2,
      idle: this.idle(now),
    }
  }

  /** The loop at `now`: a function of time and of the turn springs only, so it never jumps. */
  private idle(now: number): IdlePose {
    const s = now / 1000
    const wave = (period: number, phase = 0) => Math.sin((TAU * s) / period + phase)
    const { turnX, turnY, tilt, lookX, lookY, calm } = this.value
    const inCycle = s - Math.floor(s / BLINK_CYCLE_S) * BLINK_CYCLE_S
    const blinking = BLINKS_S.map((at) => (inCycle - at) * 1000).find((ms) => ms >= 0 && ms < BLINK_MS)
    const glintMs = (s - Math.floor(s / GLINT_CYCLE_S) * GLINT_CYCLE_S - GLINT_AT_S) * 1000
    return {
      bob: FLOAT_UNITS * wave(FLOAT_S),
      breath: 0.5 + 0.5 * wave(FLOAT_S, -0.6),
      yaw: calm * (LOOK_YAW * wave(8.3) + 0.4 * LOOK_YAW * wave(3.7, 1.1)) + POINTER_YAW * lookX + TURN_YAW * turnX,
      pitch: calm * LOOK_PITCH * wave(6.1, 0.4) + POINTER_PITCH * lookY + TURN_PITCH * turnY,
      roll: calm * 0.02 * wave(9.7, 2) + tilt,
      shift: 0.05 * turnX,
      spin: calm * SWEEP_RAD * wave(6.7, 0.8),
      blink: blinking === undefined ? 0 : lid(blinking / BLINK_MS),
      glint: glintMs >= 0 && glintMs < GLINT_S * 1000 ? Math.sin((Math.PI * glintMs) / (GLINT_S * 1000)) ** 2 : 0,
      eyeX: 0.04 * lookX + 0.03 * turnX,
      eyeY: 0.025 * lookY + 0.015 * turnY,
    }
  }
}
