/**
 * Turns the current state into one frame of values for the rig: spring-driven pose values plus a few deterministic
 * motions (the slow float, the idle glances, the visor scan while a tool runs, the orbit ring). No randomness, so the
 * same event always looks the same. It also decides how soon the next frame is needed: the loop is frame-rate capped
 * and, under reduced motion, stops once the pose has settled. Ported in structure from KUBI's controller (UZEX-final,
 * features/mascot/kubiController.ts); KUBI's hops, waves, blinks and caret following are not part of Mezon.
 */
import { POSE_KEYS, POSES, SPRINGS, clamp, stepSpring, type Pose, type PoseKey } from './pose'
import type { MascotState } from './stateMachine'

/** Frame budget: an active state at most 30 frames per second, a resting one 20. */
export const ACTIVE_FRAME_MS = 33
export const IDLE_FRAME_MS = 50
const FLOAT_HZ = 0.22
const SCAN_HZ = 0.55
/** Idle glances: [seconds to hold, yaw offset, pitch offset], a fixed pattern rather than random noise. */
const GLANCES: readonly (readonly [number, number, number])[] = [
  [4.2, 0, 0],
  [2.6, -0.16, 0.05],
  [3.4, 0, 0],
  [2.2, 0.1, -0.03],
]
const GLANCE_CYCLE_S = GLANCES.reduce((sum, [s]) => sum + s, 0)
const SETTLED = 1e-3

export interface Frame extends Pose {
  /** Vertical offset of the body this frame, the float included, in model units. */
  y: number
  /** The orbit ring's angle, in radians. */
  ringAngle: number
  /** Where the scan highlight sits along the visor, -1 (left) to 1 (right). */
  scanAt: number
}

export class MascotController {
  private readonly reducedMotion: boolean
  private readonly values = {} as Pose
  private readonly velocities = {} as Pose
  private time = 0
  private ringAngle = 0
  private state: MascotState = 'idle'
  readonly frame = {} as Frame

  constructor(options: { reducedMotion: boolean; initial?: MascotState }) {
    this.reducedMotion = options.reducedMotion
    this.state = options.initial ?? 'idle'
    const start = POSES[this.state]
    for (const key of POSE_KEYS) {
      this.values[key] = start[key]
      this.velocities[key] = 0
    }
    this.write()
  }

  /** Advances by dt seconds towards the pose of `state`. Reduced motion jumps straight to the pose, without motion. */
  step(dt: number, state: MascotState): Frame {
    this.state = state
    const h = clamp(dt, 0, 0.25)
    this.time += h
    const target = this.target(state)
    for (const key of POSE_KEYS) {
      if (this.reducedMotion) {
        this.values[key] = target[key]
        this.velocities[key] = 0
      } else {
        const [x, v] = stepSpring(this.values[key], this.velocities[key], target[key], SPRINGS[key], h)
        this.values[key] = x
        this.velocities[key] = v
      }
    }
    if (!this.reducedMotion) this.ringAngle = (this.ringAngle + this.values.ringSpeed * h) % (Math.PI * 2)
    this.write()
    return this.frame
  }

  /** The tab was hidden or the mascot off screen: time moves on without replaying the motion in between. */
  skipTime(seconds: number): void {
    this.time += Math.max(0, seconds)
  }

  /** Milliseconds until the next frame is needed, or null when nothing will change until the state does. */
  nextFrameDelay(): number | null {
    if (this.reducedMotion) return null
    return this.state === 'idle' && this.settled() ? IDLE_FRAME_MS : ACTIVE_FRAME_MS
  }

  /** Whether every value has reached its target (the float and the ring keep moving regardless). */
  settled(): boolean {
    const target = POSES[this.state]
    return POSE_KEYS.every(
      (key: PoseKey) =>
        key === 'headYaw' || key === 'headPitch'
          ? Math.abs(this.velocities[key]) < SETTLED
          : Math.abs(this.values[key] - target[key]) < SETTLED && Math.abs(this.velocities[key]) < SETTLED,
    )
  }

  private target(state: MascotState): Pose {
    const pose = POSES[state]
    if (state !== 'idle' || this.reducedMotion) return pose
    let t = this.time % GLANCE_CYCLE_S
    for (const [seconds, yaw, pitch] of GLANCES) {
      if (t < seconds) return { ...pose, headYaw: pose.headYaw + yaw, headPitch: pose.headPitch + pitch }
      t -= seconds
    }
    return pose
  }

  private write(): void {
    const f = this.frame
    for (const key of POSE_KEYS) f[key] = this.values[key]
    const float = this.reducedMotion ? 0 : Math.sin(this.time * Math.PI * 2 * FLOAT_HZ) * this.values.breathe
    f.y = this.values.hover + float
    f.ringAngle = this.ringAngle
    // The scan sweeps the visor back and forth; its brightness is the `scan` value, so it fades in and out smoothly.
    f.scanAt = this.reducedMotion ? 0 : Math.sin(this.time * Math.PI * 2 * SCAN_HZ)
  }
}
