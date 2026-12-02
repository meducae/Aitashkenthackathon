/**
 * Functional motion primitives for the workspace (directive 02 §3 and §6). Durations come from the motion tokens.
 *
 * - <Swap>: content replaced by other content (another tab, another inspected cell, another page) fades in over the
 *   panel duration. There is no exit animation and no waiting, so a new result is readable at once. The first render
 *   never animates and an unchanged key never replays: ordinary updates (refetches, filters) do not restart it.
 * - <Enter>: the same for content that mounts in place of other content (a tab panel), when asked to.
 * - <SlidingValue>: a displayed figure that changes slides the new text in and the old one out. Only the two real
 *   values are ever on screen; nothing is interpolated, so no figure appears that the data does not contain.
 * - Reduced motion (useReducedMotion in motion.ts: the OS setting or html[data-reduced-motion="true"]): every
 *   primitive renders plain, static markup; <WorkspaceMotion> makes Motion follow the same setting (MotionConfig
 *   alone reads only the OS media query).
 */
import { AnimatePresence, MotionConfig, motion, useIsPresent } from 'motion/react'
import { useState, type ReactNode } from 'react'
import { EASE_EXIT, EASE_STANDARD, motionS, useReducedMotion, type MotionToken } from './motion'
import styles from './motionPrimitives.module.css'

/** Motion follows the app's reduced-motion setting as well as the OS one. */
export function WorkspaceMotion({ children }: { children: ReactNode }) {
  const reduced = useReducedMotion()
  return <MotionConfig reducedMotion={reduced ? 'always' : 'user'}>{children}</MotionConfig>
}

/** True once the key has changed at least once: the first content never enters with an animation. */
function useHasSwapped(swapKey: string): boolean {
  // Previous key in state (React's pattern for reacting to a changed prop during render).
  const [last, setLast] = useState(swapKey)
  const [swapped, setSwapped] = useState(false)
  if (swapKey !== last) {
    setLast(swapKey)
    setSwapped(true)
  }
  return swapped || swapKey !== last
}

export interface SwapProps {
  /** Identity of the content. A new key fades the new content in; the same key never replays. */
  swapKey: string
  children: ReactNode
  className?: string
  /** Duration token: `panel` for tabs and pages, `control` for content that changes often (an inspector). */
  token?: MotionToken
  /** Rise in px; 0 for a fade only. */
  distance?: number
}

export function Swap({ swapKey, children, className, token = 'panel', distance = 4 }: SwapProps) {
  const reduced = useReducedMotion()
  const swapped = useHasSwapped(swapKey)
  if (reduced) return <div className={className}>{children}</div>
  return (
    <motion.div
      key={swapKey}
      className={className}
      initial={swapped ? { opacity: 0, y: distance } : false}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: motionS(token), ease: EASE_STANDARD }}
    >
      {children}
    </motion.div>
  )
}

export interface EnterProps {
  /** Animate this mount. False for content that is there from the start (the first tab, the first page). */
  animate: boolean
  children: ReactNode
  className?: string
}

/** Content that mounts in place of other content (a tab panel): fades in when `animate`, never on later renders. */
export function Enter({ animate, children, className }: EnterProps) {
  const reduced = useReducedMotion()
  if (reduced) return <div className={className}>{children}</div>
  return (
    <motion.div
      className={className}
      initial={animate ? { opacity: 0, y: 4 } : false}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: motionS('panel'), ease: EASE_STANDARD }}
    >
      {children}
    </motion.div>
  )
}

function SlidingText({ text, direction }: { text: string; direction: 1 | -1 | 0 }) {
  // The leaving copy is hidden from assistive technology: only the current value is ever read.
  const present = useIsPresent()
  const offset = direction === 0 ? '40%' : `${direction * 60}%`
  return (
    <motion.span
      className={styles.slideText}
      aria-hidden={present ? undefined : true}
      initial={{ y: offset, opacity: 0 }}
      animate={{ y: 0, opacity: 1, transition: { duration: motionS('control'), ease: EASE_STANDARD } }}
      exit={{ y: direction === 0 ? '-40%' : `${-direction * 60}%`, opacity: 0, transition: { duration: motionS('control'), ease: EASE_EXIT } }}
    >
      {text}
    </motion.span>
  )
}

export interface SlidingValueProps {
  /** The formatted value as displayed. */
  text: string
  /** The number behind it, when there is one: a larger value enters from below, a smaller one from above. */
  value?: number | null
  className?: string
}

export function SlidingValue({ text, value, className }: SlidingValueProps) {
  const reduced = useReducedMotion()
  // The direction of the last change, derived during render from the previous value kept in state.
  const [previous, setPrevious] = useState(value)
  const [direction, setDirection] = useState<1 | -1 | 0>(0)
  if (value !== previous) {
    setPrevious(value)
    setDirection(value == null || previous == null ? 0 : value > previous ? 1 : -1)
  }
  if (reduced) return <span className={className}>{text}</span>
  return (
    <span className={className ? `${styles.slide} ${className}` : styles.slide}>
      {/* Both copies share one grid cell (CSS), so the swap never shifts the surrounding text. */}
      <AnimatePresence initial={false}>
        <SlidingText key={text} text={text} direction={direction} />
      </AnimatePresence>
    </span>
  )
}
