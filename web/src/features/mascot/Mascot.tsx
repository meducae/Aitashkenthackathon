/**
 * Mezon, the AI analyst companion (directive 08): `<Mascot state size label? />`. This wrapper is light: it reserves
 * the exact square box and shows the static picture at once; three.js and the scene arrive in a lazy chunk only when
 * the size is md or lg, the viewport is at least 640 px wide, motion is allowed and WebGL exists, and only after the
 * page is idle. Without a label it is decorative (aria-hidden); with one it is an image with that name. It takes no
 * pointer or keyboard input and never shows text or numbers. Not for dense operational screens. docs/design/MASCOT.md.
 */
import { Component, lazy, Suspense, useCallback, useEffect, useState, useSyncExternalStore, type CSSProperties, type ReactNode } from 'react'
import { useReducedMotionPreference } from '../../design-system/hooks/useReducedMotionPreference'
import styles from './Mascot.module.css'
import { MascotStatic } from './MascotStatic'
import { MASCOT_SIZE_PX, WIDE_QUERY, type MascotSize } from './sizes'
import type { MascotState } from './stateMachine'
import { acquireEngineSlot, matchesMedia, supportsWebGL, watchMedia } from './webgl'

const MascotCanvas = lazy(() => import('./MascotCanvas'))

class CanvasBoundary extends Component<{ onError: () => void; children: ReactNode }, { failed: boolean }> {
  override state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  override componentDidCatch() {
    this.props.onError()
  }
  override render() {
    return this.state.failed ? null : this.props.children
  }
}

function useWide(): boolean {
  return useSyncExternalStore(
    (onChange) => watchMedia(WIDE_QUERY, onChange),
    () => matchesMedia(WIDE_QUERY),
    () => false,
  )
}

type Renderer = 'static' | 'webgl' | 'lost'

export function Mascot({ state, size = 'md', label }: { state: MascotState; size?: MascotSize; label?: string }) {
  const reducedMotion = useReducedMotionPreference()
  const wide = useWide()
  // Every size runs in 3D on a wide screen; phones and reduced motion keep the static picture.
  const allow3d = wide && !reducedMotion
  const [webgl, setWebgl] = useState(false)
  const [failed, setFailed] = useState(false)
  const [renderer, setRenderer] = useState<Renderer>('static')

  // Creating a test context can take a while on a software GPU, so it waits until the page is idle. Only a few engines
  // run at once (MAX_LIVE_ENGINES); a mascot without a slot keeps its static picture.
  useEffect(() => {
    if (!allow3d) return
    let release: (() => void) | null = null
    const begin = () => {
      release = supportsWebGL() ? acquireEngineSlot() : null
      setWebgl(release !== null)
    }
    let cancel: () => void
    if (typeof window.requestIdleCallback === 'function') {
      const id = window.requestIdleCallback(begin, { timeout: 900 })
      cancel = () => window.cancelIdleCallback(id)
    } else {
      const timer = window.setTimeout(begin, 200)
      cancel = () => window.clearTimeout(timer)
    }
    return () => {
      cancel()
      release?.()
      setWebgl(false)
    }
  }, [allow3d])

  const run3d = allow3d && webgl && !failed
  const shown: Renderer = run3d ? renderer : 'static'

  const onReady = useCallback(() => setRenderer('webgl'), [])
  const onLost = useCallback(() => setRenderer('lost'), [])
  const onStopped = useCallback(() => setRenderer('static'), [])
  const onFailed = useCallback(() => setFailed(true), [])
  const onFatal = useCallback(() => {
    setFailed(true)
    setRenderer('static')
  }, [])

  const a11y = label ? { role: 'img', 'aria-label': label } : { 'aria-hidden': true as const }
  return (
    <div
      className={styles.mascot}
      style={{ '--mz-size': `${MASCOT_SIZE_PX[size]}px` } as CSSProperties}
      data-size={size}
      data-mascot-state={state}
      data-renderer={shown}
      data-testid="mascot"
      {...a11y}
    >
      <MascotStatic state={state} hidden={shown === 'webgl'} />
      {run3d && (
        <CanvasBoundary onError={onFailed}>
          <Suspense fallback={null}>
            <MascotCanvas state={state} reducedMotion={reducedMotion} onReady={onReady} onContextLost={onLost} onStopped={onStopped} onFatal={onFatal} />
          </Suspense>
        </CanvasBoundary>
      )}
    </div>
  )
}
