import { useCallback, useEffect, useRef, useState, type CSSProperties, type TransitionEvent } from 'react'
import { useNavigate } from 'react-router'
import { useAuth } from '../app/auth'
import { FROM_INTRO } from '../app/introHandover'
import { PRODUCT_NAME, footer } from '../content'
import { prefersReducedMotion } from '../design-system/motion'
import { IntroExperience } from '../intro/IntroExperience'
import { decideIntro, readIntroEnvironment } from '../intro/introPolicy'
import { SkipGlyph } from '../intro/SkipGlyph'
import { DURATION, sampleTimeline } from '../intro/timeline'
import { homeFor } from '../workspace/nav'
import styles from './IntroPage.module.css'

/**
 * `/`: the State Emblem intro, shown on every load to every visitor, signed in or not (decision 55; it is never hidden).
 * When the sequence ends, is skipped or gives up, the stage fades into the sign-in page's canvas and the router moves on:
 * to /kirish, or to a signed-in visitor's home. Under reduced motion, Save-Data, without WebGL or with ?intro=off the
 * intro shows its static final composition instead, which stays on screen until the visitor continues ("Davom etish").
 *
 * The intro (web/src/intro) needs only a host and a slot: the slot is centred at the size the sequence already ends at,
 * so its closing travel into the slot leaves the emblem where it is.
 */
export const SIGN_IN_PATH = '/kirish'
const EMBLEM_SOURCE = 'https://commons.wikimedia.org/wiki/File:Emblem_of_Uzbekistan.svg'

/** The emblem's scale when the travel starts (the timeline holds it from then on); the slot matches it. */
const FINAL_ZOOM = sampleTimeline(DURATION).zoom

/** Longest the hand-over waits for its transition to end (an interrupted or throttled transition sends no event). */
export const LEAVE_FALLBACK_MS = 1200

/** An end this soon after the visitor's input is their skip (button, Esc, scroll or Tab), not a give-up. */
export const ASKED_WINDOW_MS = 150
/** A sequence that played at least this long (wall clock; a hidden tab only adds) ran to its end. */
const RAN_FULL_MS = DURATION * 1000 - 300
const INPUTS = ['pointerdown', 'click', 'keydown', 'keyup', 'wheel', 'touchmove'] as const

export function IntroPage() {
  const { user, can } = useAuth()
  const navigate = useNavigate()
  // The same pure decision IntroExperience makes from the same environment in this render: the two always agree.
  const [decision] = useState(() => decideIntro(readIntroEnvironment()))
  // At rest: the composition stays with a continue action (static decision, or the sequence gave up before it began).
  const [resting, setResting] = useState(decision.mode === 'static')
  const [host, setHost] = useState<HTMLElement | null>(null)
  const [slot, setSlot] = useState<HTMLElement | null>(null)
  const [leaving, setLeaving] = useState(false)
  const left = useRef(false)
  // Read when leaving, so a session that resolves during the sequence still decides where the visitor goes.
  const destination = user ? homeFor(can) : SIGN_IN_PATH

  useEffect(() => {
    document.title = `${PRODUCT_NAME} · Raqobat tahlili`
  }, [])

  const leave = useCallback(() => {
    if (left.current) return
    left.current = true
    navigate(destination, { replace: true, state: FROM_INTRO })
  }, [navigate, destination])

  // IntroExperience marks <html data-intro> 'loading', then 'playing', and removes the mark when the sequence ends, is
  // skipped or gives up (load budget, engine failure). The page hands over when the visitor asked (an input just before
  // the end) or the sequence ran its full length. Any other end is a give-up: the emblem stays at rest with the continue
  // action, so a slow network or a failing GPU never hides it. The mark is read when the observer fires, not from the
  // records: React's StrictMode remount in development removes and restores it within one task.
  useEffect(() => {
    if (decision.mode !== 'full') return
    const root = document.documentElement
    let playingSince = root.dataset.intro === 'playing' ? performance.now() : null
    let lastInput = -Infinity
    const onInput = () => {
      lastInput = performance.now()
    }
    const observer = new MutationObserver(() => {
      const now = performance.now()
      if (root.dataset.intro === 'playing') playingSince ??= now
      else if (root.dataset.intro === undefined) {
        const asked = now - lastInput < ASKED_WINDOW_MS
        const ranFull = playingSince !== null && now - playingSince >= RAN_FULL_MS
        if (asked || ranFull) setLeaving(true)
        else setResting(true)
      }
    })
    observer.observe(root, { attributes: true, attributeFilter: ['data-intro'] })
    for (const type of INPUTS) window.addEventListener(type, onInput, { capture: true, passive: true })
    return () => {
      observer.disconnect()
      for (const type of INPUTS) window.removeEventListener(type, onInput, { capture: true })
    }
  }, [decision.mode])

  useEffect(() => {
    if (!leaving) return
    if (prefersReducedMotion()) {
      leave()
      return
    }
    const timer = window.setTimeout(leave, LEAVE_FALLBACK_MS)
    return () => window.clearTimeout(timer)
  }, [leaving, leave])

  const onTransitionEnd = (event: TransitionEvent<HTMLElement>) => {
    if (leaving && event.target === event.currentTarget && event.propertyName === 'background-color') leave()
  }

  return (
    <main
      ref={setHost}
      className={styles.page}
      data-leaving={leaving || undefined}
      data-intro-mode={decision.mode}
      data-resting={resting || undefined}
      style={{ '--intro-final-zoom': FINAL_ZOOM } as CSSProperties}
      onTransitionEnd={onTransitionEnd}
    >
      <h1 className={styles.title} tabIndex={-1}>
        {PRODUCT_NAME}
      </h1>
      <div ref={setSlot} className={styles.slot} data-testid="intro-slot" />
      <IntroExperience host={host} slot={slot} />
      <div className={styles.foot}>
        {/* Revealed as the emblem comes to rest (the timeline's nav reveal), clear of the HUD telemetry it would cross. */}
        <p className={`${styles.disclaimer} reveal-item`} style={{ '--r': 'var(--reveal-nav, 1)' } as CSSProperties}>
          <span>
            {footer.disclaimer} {footer.emblemCredit}{' '}
            <a href={EMBLEM_SOURCE} rel="noreferrer" target="_blank">
              Manba
            </a>
          </span>
        </p>
        {resting && (
          // The static composition is an accessibility fallback, not a way round the intro: it stays until asked.
          <button type="button" className={styles.continue} onClick={() => setLeaving(true)} disabled={leaving}>
            Davom etish
            <SkipGlyph size={20} />
          </button>
        )}
      </div>
    </main>
  )
}
