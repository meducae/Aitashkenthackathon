/**
 * The lazy chunk's entry: mounts the plain three.js engine into a host element and feeds it the current state. The
 * wrapper (Mascot.tsx) shows the static picture until onReady and again after a lost context.
 */
import { useEffect, useRef } from 'react'
import { MascotEngine, type EngineStats } from './engine'
import styles from './Mascot.module.css'
import type { MascotState } from './stateMachine'

export default function MascotCanvas({
  state,
  reducedMotion,
  onReady,
  onContextLost,
  onStopped,
  onFatal,
}: {
  state: MascotState
  reducedMotion: boolean
  onReady: () => void
  onContextLost: () => void
  onStopped: () => void
  onFatal: () => void
}) {
  const host = useRef<HTMLDivElement>(null)
  const current = useRef(state)
  const engine = useRef<MascotEngine | null>(null)

  useEffect(() => {
    current.current = state
    engine.current?.wake()
  }, [state])

  useEffect(() => {
    const element = host.current
    if (!element) return
    const made = new MascotEngine(element, {
      reducedMotion,
      getState: () => current.current,
      onReady,
      onContextLost,
      onContextRestored: () => undefined, // onReady follows the first frame after the restore
      onFatal,
    })
    engine.current = made
    // Development only: the live engines' counters, read by the lab page and the performance measurement.
    const debug = window as unknown as { __mascotStats?: Set<EngineStats> }
    if (import.meta.env.DEV) (debug.__mascotStats ??= new Set()).add(made.stats)
    return () => {
      debug.__mascotStats?.delete(made.stats)
      made.dispose()
      engine.current = null
      onStopped() // the wrapper shows the static picture again until a new engine has drawn
    }
  }, [reducedMotion, onReady, onContextLost, onStopped, onFatal])

  return <div ref={host} className={styles.canvas} aria-hidden="true" />
}
