// The lab's frame strips (development only): the pose a given time after a state was set.
import { MezonMotion, type MezonPose, type MezonState } from '../motion'

const FRAME = 1000 / 60

/**
 * The pose `at` ms after `state` was set, coming from a rested `from` state (null: on first arrival): the motion
 * simulated frame by frame at 60 Hz, as the engine would draw it.
 */
export function poseAfter(state: MezonState, at: number, from: MezonState | null = 'kutish'): MezonPose {
  const motion = new MezonMotion()
  if (from) motion.enter(from, 0)
  let t = 0
  while (motion.busy() && t < 8000) {
    t += FRAME
    motion.advance(t)
  }
  const start = t + 100
  motion.enter(state, start, 'strip')
  for (let s = start + FRAME; s < start + at; s += FRAME) motion.advance(s)
  return motion.advance(start + at)
}
