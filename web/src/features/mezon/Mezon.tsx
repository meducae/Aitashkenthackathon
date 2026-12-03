/**
 * Mezon, the optical instrument (decision 74, directive 12 §4): `<Mezon state onOpenEvidence? selectionKey? size? />`.
 *
 * - kutish: one calm breath, then rest. Use it at the start, while loading, after an error or an empty result.
 * - tanlash: held; the focus ring turns once on arrival and once more whenever `selectionKey` changes.
 * - dalil_tayyor: the lens clears and «Dalilni ochish» appears beside the model, calling `onOpenEvidence`. The host
 *   sets it only after real data has loaded, never on an error or an empty result.
 *
 * The wrapper is light. It shows the poster rendered from the model at once; three.js and the GLB come in a lazy chunk
 * only on a wide screen with motion allowed and WebGL present, after the page has loaded and is idle. Without WebGL,
 * under reduced motion, on a phone or after a failure it stays the poster, and the button works the same. The model is
 * decorative; the button and a short status are what assistive technology reads. No sound, no text in the model.
 */
import {
  Component,
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useState,
  useSyncExternalStore,
  type CSSProperties,
  type ReactNode,
} from 'react'
import { Button } from '../../design-system/components'
import { useReducedMotionPreference } from '../../design-system/hooks/useReducedMotionPreference'
import { MEZON_GLB_URL, MEZON_POSTERS, MEZON_SIZE_PX, posterKind, WIDE_QUERY, type MezonSize } from './assets'
import type { MezonState } from './motion'
import styles from './Mezon.module.css'
import { acquireEngineSlot, afterPageIdle, matchesMedia, supportsWebGL, watchMedia } from './webgl'

const MezonCanvas = lazy(() => import('./MezonCanvas'))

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

export interface MezonProps {
  state: MezonState
  /** Opens the evidence; without it there is no button. */
  onOpenEvidence?: () => void
  /** The chosen district, signal or block: a new key in tanlash turns the ring once more. */
  selectionKey?: string | number
  size?: MezonSize
}

export function Mezon({ state, onOpenEvidence, selectionKey, size = 'md' }: MezonProps) {
  const reducedMotion = useReducedMotionPreference()
  const wide = useWide()
  const allow3d = wide && !reducedMotion
  const [webgl, setWebgl] = useState(false)
  const [failed, setFailed] = useState(false)
  const [drawn, setDrawn] = useState(false)

  useEffect(() => {
    if (!allow3d) return
    let release: (() => void) | null = null
    const cancel = afterPageIdle(() => {
      release = supportsWebGL() ? acquireEngineSlot() : null
      setWebgl(release !== null)
    })
    return () => {
      cancel()
      release?.()
      setWebgl(false)
      setDrawn(false)
    }
  }, [allow3d])

  const onReady = useCallback(() => setDrawn(true), [])
  const onContextLost = useCallback(() => setDrawn(false), [])
  const onFatal = useCallback(() => {
    setFailed(true)
    setDrawn(false)
  }, [])

  const run3d = allow3d && webgl && !failed
  const renderer = run3d && drawn ? 'webgl' : 'poster'
  const poster = posterKind(state)
  const px = MEZON_SIZE_PX[size]

  return (
    <div
      className={styles.mezon}
      style={{ '--mezon-size': `${px}px` } as CSSProperties}
      data-size={size}
      data-mezon-state={state}
      data-renderer={renderer}
      data-testid="mezon"
    >
      <div className={styles.model} aria-hidden="true">
        {(['smoked', 'clear'] as const).map((kind) => (
          <img
            key={kind}
            className={styles.poster}
            src={MEZON_POSTERS[kind]}
            alt=""
            width={px}
            height={px}
            decoding="async"
            fetchPriority="low"
            draggable={false}
            data-poster={kind}
            data-hidden={renderer === 'webgl' || kind !== poster ? true : undefined}
          />
        ))}
        {run3d && (
          <CanvasBoundary onError={onFatal}>
            <Suspense fallback={null}>
              <MezonCanvas
                url={MEZON_GLB_URL}
                state={state}
                selectionKey={selectionKey}
                onReady={onReady}
                onContextLost={onContextLost}
                onFatal={onFatal}
              />
            </Suspense>
          </CanvasBoundary>
        )}
      </div>
      <span role="status" className={styles.status}>
        {state === 'dalil_tayyor' ? 'Dalil tayyor' : ''}
      </span>
      {state === 'dalil_tayyor' && onOpenEvidence && (
        <Button variant="primary" size="sm" iconStart="document" onPress={onOpenEvidence} className={styles.action}>
          Dalilni ochish
        </Button>
      )}
    </div>
  )
}
