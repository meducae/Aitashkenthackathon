/**
 * The lazy chunk's entry: mounts the three.js engine into a host element and tells it about every state and
 * selection the wrapper receives. The wrapper (Mezon.tsx) shows the poster until onReady and again after a lost context.
 */
import { useEffect, useRef } from 'react'
import { MezonEngine, type EngineStats } from './engine'
import type { MezonPose, MezonState } from './motion'
import styles from './Mezon.module.css'

export interface MezonCanvasProps {
  url: string
  state: MezonState
  selectionKey?: unknown
  still?: boolean
  yaw?: number
  /** Lab only (see EngineOptions.fixedPose). */
  fixedPose?: MezonPose
  onReady: () => void
  onContextLost: () => void
  onFatal: () => void
}

export default function MezonCanvas({ url, state, selectionKey, still = false, yaw, fixedPose, onReady, onContextLost, onFatal }: MezonCanvasProps) {
  const host = useRef<HTMLDivElement>(null)
  const current = useRef({ state, selectionKey })
  const engine = useRef<MezonEngine | null>(null)

  useEffect(() => {
    current.current = { state, selectionKey }
    engine.current?.wake()
  }, [state, selectionKey])

  useEffect(() => {
    const element = host.current
    if (!element) return
    const made = new MezonEngine(element, {
      url,
      still,
      yaw,
      fixedPose,
      getState: () => current.current.state,
      getSelectionKey: () => current.current.selectionKey,
      onReady,
      onContextLost,
      onFatal,
    })
    engine.current = made
    // Development only: the live engines' frame counters, read by the lab page to prove the loop rests.
    const debug = window as unknown as { __mezonStats?: Set<EngineStats> }
    if (import.meta.env.DEV) (debug.__mezonStats ??= new Set()).add(made.stats)
    return () => {
      debug.__mezonStats?.delete(made.stats)
      made.dispose()
      engine.current = null
    }
  }, [url, still, yaw, fixedPose, onReady, onContextLost, onFatal])

  return <div ref={host} className={styles.canvas} aria-hidden="true" />
}
