/**
 * Mezon's body language, free of any rendering dependency so it can be unit tested. Ported from KUBI's pose module
 * (UZEX-final, features/mascot/pose.ts): a state only names a target pose and springs carry the current values towards
 * it, so any state can interrupt any other at any moment and nothing ever jumps. The vocabulary is new: an analyst robot
 * has a visor, a chest core, an orbit ring and an evidence slate, not eyes, ears or a mouth.
 */
import type { MascotState } from './stateMachine'

export const POSE_KEYS = [
  'hover', // how far the body floats above its rest height, in model units
  'breathe', // amplitude of the slow float, in model units
  'lean', // radians; the torso tips forward when positive
  'headYaw', // radians; positive turns the visor towards the viewer's right
  'headPitch', // radians; positive looks down
  'headRoll', // radians
  'visorGlow', // 0 to 1, the visor band's emission
  'visorWidth', // 0.4 to 1, how much of the band is lit, from the centre outwards
  'scan', // 0 to 1, the scan highlight travelling along the visor while a tool runs
  'coreGlow', // 0 to 1, the chest core's emission
  'ringSpeed', // radians per second of the orbit ring
  'ringTilt', // radians
  'armRaise', // 0 to 1, the right forearm lifting the evidence slate
  'slate', // 0 to 1, the evidence slate unfolding (scale and emission)
  'amber', // 0 to 1, the accents' warning tint; only the warning state sets it
  'alarm', // 0 to 1, the accents' error tint and dimming; only the error state sets it
] as const

export type PoseKey = (typeof POSE_KEYS)[number]
export type Pose = Record<PoseKey, number>

const REST: Pose = {
  hover: 0,
  breathe: 0.035,
  lean: 0,
  headYaw: 0.14, // a three-quarter look towards the viewer
  headPitch: 0.02,
  headRoll: 0,
  visorGlow: 0.55,
  visorWidth: 0.72,
  scan: 0,
  coreGlow: 0.35,
  ringSpeed: 0.22,
  ringTilt: 0.18,
  armRaise: 0,
  slate: 0,
  amber: 0,
  alarm: 0,
}

export const POSES: Record<MascotState, Pose> = {
  idle: REST,
  thinking: {
    ...REST,
    hover: 0.05,
    breathe: 0.02,
    lean: 0.05,
    headYaw: 0.04,
    headPitch: 0.1, // reading the data in front of it
    visorGlow: 0.95,
    visorWidth: 1,
    scan: 1,
    coreGlow: 0.8,
    ringSpeed: 1.5,
    ringTilt: 0.3,
  },
  presenting: {
    ...REST,
    hover: 0.04,
    breathe: 0.025,
    headYaw: -0.3, // turns to the slate it holds out
    headPitch: 0.08,
    visorGlow: 0.85,
    visorWidth: 0.9,
    coreGlow: 0.65,
    ringSpeed: 0.45,
    armRaise: 1,
    slate: 1,
  },
  warning: {
    ...REST,
    breathe: 0.02,
    lean: -0.02,
    headYaw: 0.08,
    headPitch: 0.04,
    headRoll: 0.07, // a measured tilt, not a dramatic one
    visorGlow: 0.75,
    visorWidth: 0.6,
    coreGlow: 0.45,
    ringSpeed: 0.12,
    ringTilt: 0.1,
    amber: 1,
  },
  error: {
    ...REST,
    hover: -0.03,
    breathe: 0.01,
    lean: 0.03,
    headYaw: 0,
    headPitch: 0.2, // looks down
    visorGlow: 0.3,
    visorWidth: 0.45,
    coreGlow: 0.12,
    ringSpeed: 0,
    ringTilt: 0.04,
    alarm: 1,
  },
}

export interface SpringSpec {
  stiffness: number
  damping: number
}

/** zeta below 1 overshoots a little: precise, not bouncy. */
const spring = (stiffness: number, zeta: number): SpringSpec => ({ stiffness, damping: 2 * zeta * Math.sqrt(stiffness) })

const BODY = spring(36, 0.95)
const HEAD = spring(60, 0.88)
const ARM = spring(70, 0.82)
const LIGHT = spring(40, 1)

export const SPRINGS: Record<PoseKey, SpringSpec> = {
  hover: BODY,
  breathe: LIGHT,
  lean: BODY,
  headYaw: HEAD,
  headPitch: HEAD,
  headRoll: HEAD,
  visorGlow: LIGHT,
  visorWidth: spring(90, 0.9),
  scan: LIGHT,
  coreGlow: LIGHT,
  ringSpeed: spring(12, 1),
  ringTilt: BODY,
  armRaise: ARM,
  slate: spring(80, 0.9),
  amber: spring(26, 1),
  alarm: spring(26, 1),
}

const SUBSTEP = 1 / 120

/** Semi-implicit Euler, substepped so that stiff springs stay stable after a long frame. */
export function stepSpring(value: number, velocity: number, target: number, spec: SpringSpec, dt: number): [number, number] {
  let x = value
  let v = velocity
  let remaining = dt
  while (remaining > 1e-6) {
    const h = Math.min(remaining, SUBSTEP)
    v += (spec.stiffness * (target - x) - spec.damping * v) * h
    x += v * h
    remaining -= h
  }
  return [x, v]
}

export const clamp = (value: number, min: number, max: number) => Math.min(max, Math.max(min, value))
