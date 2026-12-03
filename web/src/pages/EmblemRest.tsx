import { useEffect, useRef, useState } from 'react'
import { prefersReducedMotion } from '../design-system/motion'
import type { IntroEngine } from '../intro/engine/IntroEngine'
import { readIntroEnvironment } from '../intro/introPolicy'
import styles from './EmblemRest.module.css'

/** The intro's pre-rendered final frame (the WebGL-unavailable still). */
export const EMBLEM_STILL = '/emblem/emblem-still-1024.webp'

/** The live emblem needs WebGL2 and is skipped for Save-Data and reduced motion, which keep the still. */
function restUsesEngine(): boolean {
  const env = readIntroEnvironment()
  return env.webgl && !env.saveData && !env.reducedMotion && !prefersReducedMotion()
}

/**
 * The State Emblem at rest beside the sign-in form (decision 55): the intro's engine shows its final frame and sweeps the
 * light slowly across the relief (engine.rest), so the sequence's last frame carries on into the sign-in page. The still
 * shows first and stays under reduced motion, Save-Data, without WebGL or after any engine failure. National context
 * only, decorative: hidden from assistive technology. The engine's code loads only here, in its own chunk.
 */
export function EmblemRest({ className }: { className?: string }) {
  const stage = useRef<HTMLDivElement>(null)
  const slot = useRef<HTMLDivElement>(null)
  const [renderer, setRenderer] = useState<'still' | 'gl'>('still')

  useEffect(() => {
    const container = stage.current
    const target = slot.current
    if (!container || !target || !restUsesEngine()) return
    const ac = new AbortController()
    let engine: IntroEngine | null = null
    const fallBack = () => {
      engine?.dispose()
      engine = null
      if (!ac.signal.aborted) setRenderer('still')
    }
    import('../intro/engine/IntroEngine')
      .then(({ createIntroEngine }) =>
        ac.signal.aborted
          ? null
          : createIntroEngine({ container, host: container, slot: target, quality: 'medium', onFailure: fallBack }, ac.signal),
      )
      .then((created) => {
        if (!created) return
        if (ac.signal.aborted) {
          created.dispose()
          return
        }
        engine = created
        created.finish()
        created.rest()
        if (engine) setRenderer('gl') // a failure during the first frames has already fallen back
      })
      .catch(() => {
        if (!ac.signal.aborted) setRenderer('still')
      })
    return () => {
      ac.abort()
      engine?.dispose()
      engine = null
    }
  }, [])

  return (
    <div ref={stage} className={[styles.stage, className].filter(Boolean).join(' ')} data-renderer={renderer} data-testid="emblem-rest" aria-hidden="true">
      <div ref={slot} className={styles.slot}>
        <img className={styles.still} src={EMBLEM_STILL} alt="" width={1024} height={1024} decoding="async" />
      </div>
    </div>
  )
}
