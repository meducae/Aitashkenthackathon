import { lazy, Suspense, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Icon } from '../design-system/icons/Icon'
import type { IntroEngine, Quality } from './engine/IntroEngine'
import { decideIntro, isIntroConsumed, markIntroConsumed, readIntroEnvironment, type IntroDecision } from './introPolicy'
import { DURATION, REVEAL_ITEMS, type IntroFrame } from './timeline'

/**
 * Owns the intro lifecycle and the hero's emblem visual.
 *   full    → load the WebGL engine (lazy chunk), play the sequence once, hand off to the hero
 *   static  → same engine, final frame only (returning visitors, reduced motion, Save-Data)
 *   no WebGL or any failure → pre-rendered still of the final frame
 * The page content is never blocked for longer than LOAD_BUDGET_MS.
 */
const LOAD_BUDGET_MS = 3200
const SCROLL_GRACE_MS = 400
const FALLBACK_SRC = '/emblem/emblem-still-1024.webp'

const DebugPanel = import.meta.env.DEV ? lazy(() => import('./IntroDebugPanel')) : null

type Phase = 'loading' | 'playing' | 'done'
type Visual = 'gl' | 'fallback'

interface Props {
  /** The hero section: render area for the intro. */
  host: HTMLElement | null
  /** Layout placeholder for the emblem's final pose in the hero. */
  slot: HTMLElement | null
}

declare global {
  interface Window {
    __intro?: IntroEngine & { decision: IntroDecision }
  }
}

function pickQuality(): Quality {
  const small = window.matchMedia('(max-width: 900px)').matches
  const mem = (navigator as Navigator & { deviceMemory?: number }).deviceMemory
  const cores = navigator.hardwareConcurrency || 4
  return small || (mem !== undefined && mem <= 4) || cores <= 4 ? 'medium' : 'high'
}

function applyReveal(frame: IntroFrame) {
  const root = document.documentElement.style
  for (const item of REVEAL_ITEMS) root.setProperty(`--reveal-${item.key}`, frame.reveal[item.key].toFixed(4))
}

function clearReveal() {
  const root = document.documentElement.style
  for (const item of REVEAL_ITEMS) root.removeProperty(`--reveal-${item.key}`)
}

export function IntroExperience({ host, slot }: Props) {
  const [decision] = useState(() => decideIntro(readIntroEnvironment()))
  const animated = decision.mode !== 'static'
  const [phase, setPhase] = useState<Phase>(animated ? 'loading' : 'done')
  const [visual, setVisual] = useState<Visual>(decision.webgl ? 'gl' : 'fallback')
  const [glShown, setGlShown] = useState(false)
  const [engine, setEngine] = useState<IntroEngine | null>(null)
  const containerRef = useRef<HTMLDivElement>(null)
  // Latest phase for engine callbacks and listeners; synced in the layout effect below, before any event fires.
  const phaseRef = useRef(phase)

  // Page state lives on <html> so the header and hero both react, without React re-renders per frame.
  useLayoutEffect(() => {
    phaseRef.current = phase
    const root = document.documentElement
    if (phase === 'done') {
      delete root.dataset.intro
      root.classList.remove('intro-lock')
      clearReveal()
    } else {
      root.dataset.intro = phase
      root.classList.add('intro-lock')
      if (phase === 'loading') window.scrollTo(0, 0)
    }
  }, [phase])

  useLayoutEffect(
    () => () => {
      const root = document.documentElement
      delete root.dataset.intro
      root.classList.remove('intro-lock')
      clearReveal()
    },
    [],
  )

  const skip = useCallback(() => {
    if (phaseRef.current === 'done') return
    if (!isIntroConsumed()) markIntroConsumed()
    phaseRef.current = 'done' // stop applying reveal values from frames rendered before the commit
    // The skip button unmounts: if it had focus (click or Esc), keep keyboard users in place.
    const active = document.activeElement
    if (active instanceof Element && active.closest('.intro-skip')) {
      host?.querySelector<HTMLElement>('h1')?.focus({ preventScroll: true })
    }
    setPhase('done') // the effect below moves the engine to its final frame
  }, [host])

  // Engine lifecycle. Aborts cleanly on unmount, including React StrictMode's dev remount.
  useEffect(() => {
    if (visual !== 'gl') return
    const container = containerRef.current
    if (!container || !host || !slot) return
    const ac = new AbortController()
    let instance: IntroEngine | null = null

    const budget =
      phaseRef.current === 'loading'
        ? window.setTimeout(() => {
            if (!instance && !ac.signal.aborted) {
              // Slow network: show the page now; the emblem appears in its final pose when ready.
              markIntroConsumed()
              setPhase('done')
            }
          }, LOAD_BUDGET_MS)
        : 0

    import('./engine/IntroEngine')
      .then(({ createIntroEngine }) => {
        if (ac.signal.aborted) return null
        return createIntroEngine(
          {
            container,
            host,
            slot,
            quality: pickQuality(),
            onFrame: (f) => {
              if (phaseRef.current !== 'done') applyReveal(f)
            },
            onComplete: () => setPhase('done'),
            onFailure: () => {
              setVisual('fallback')
              setPhase('done')
            },
          },
          ac.signal,
        )
      })
      .then((e) => {
        if (!e) return
        if (ac.signal.aborted) {
          e.dispose()
          return
        }
        instance = e
        window.clearTimeout(budget)
        if (import.meta.env.DEV) window.__intro = Object.assign(e, { decision })
        if (decision.mode === 'debug') {
          const t = Number(new URLSearchParams(window.location.search).get('t'))
          e.seek(Number.isFinite(t) ? t : 0)
        } else if (decision.mode === 'full' && phaseRef.current === 'loading') {
          markIntroConsumed()
          setPhase('playing')
          e.play(0)
        } else {
          e.finish()
        }
        setEngine(e)
        setGlShown(true)
      })
      .catch((err: unknown) => {
        if (ac.signal.aborted) return
        if (import.meta.env.DEV) console.warn('[intro] falling back to the still image:', err)
        setVisual('fallback')
        setPhase('done')
      })

    return () => {
      ac.abort()
      window.clearTimeout(budget)
      instance?.dispose()
      if (import.meta.env.DEV && window.__intro === instance) delete window.__intro
      setEngine(null)
      setGlShown(false)
    }
  }, [visual, decision, host, slot])

  // Skip: jump the engine to its final frame; any page interaction counts as intent to skip.
  useEffect(() => {
    if (phase === 'done' && engine && engine.time < DURATION && decision.mode !== 'debug') engine.finish()
  }, [phase, engine, decision.mode])

  useEffect(() => {
    if (phase === 'done' || decision.mode === 'debug') return
    const onKey = (e: KeyboardEvent) => {
      if (['Escape', 'Enter', ' ', 'ArrowDown', 'PageDown', 'End'].includes(e.key)) {
        if (e.key !== 'Escape' && (e.target as HTMLElement)?.closest?.('button, a')) return
        skip()
      }
    }
    // Keyboard focus moving into the page (Tab) is intent; window/document focus from tab activation is not.
    const onFocus = (e: FocusEvent) => {
      const el = e.target
      if (!(el instanceof Element) || el === document.body || el.closest('.intro-skip')) return
      skip()
    }
    // Scroll gestures skip too, except in the first moments: trackpad inertia from the previous page
    // can still be arriving and would otherwise consume the intro for 24 h.
    const armedAt = performance.now() + SCROLL_GRACE_MS
    const onScrollIntent = () => {
      if (performance.now() >= armedAt) skip()
    }
    const opts = { passive: true } as const
    window.addEventListener('keydown', onKey)
    window.addEventListener('wheel', onScrollIntent, opts)
    window.addEventListener('touchmove', onScrollIntent, opts)
    document.addEventListener('focusin', onFocus)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('wheel', onScrollIntent)
      window.removeEventListener('touchmove', onScrollIntent)
      document.removeEventListener('focusin', onFocus)
    }
  }, [phase, decision.mode, skip])

  return (
    <>
      <div
        ref={containerRef}
        className="intro-stage"
        data-visible={glShown || undefined}
        // Instant while the sequence runs; a late-arriving engine (load budget expired) fades in instead.
        data-animated={(animated && phase !== 'done') || undefined}
        aria-hidden="true"
      />
      {visual === 'fallback' &&
        slot &&
        createPortal(
          <img
            className="hero__still"
            src={FALLBACK_SRC}
            alt=""
            decoding="async"
            onLoad={(e) => e.currentTarget.setAttribute('data-loaded', '')}
            onError={(e) => e.currentTarget.remove()}
          />,
          slot,
        )}
      {phase !== 'done' && decision.mode !== 'debug' && (
        // Icon only, without a frame (decision 49); the name is the label, Esc and any interaction still skip.
        <button type="button" className="intro-skip" onClick={skip} aria-label="O‘tkazib yuborish" title="O‘tkazib yuborish (Esc)">
          <Icon name="arrow-right" size={24} />
        </button>
      )}
      {/* The live region exists before its text, so screen readers announce the change. */}
      {decision.mode === 'full' && (
        <p className="intro-loading" role="status">
          {phase === 'loading' ? 'Yuklanmoqda' : ''}
        </p>
      )}
      {DebugPanel && decision.mode === 'debug' && engine && (
        <Suspense fallback={null}>
          <DebugPanel engine={engine} />
        </Suspense>
      )}
    </>
  )
}
