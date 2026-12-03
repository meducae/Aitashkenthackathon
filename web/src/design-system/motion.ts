/**
 * Motion tokens, mirrored from tokens.css (--tz-motion-*). motion.test.ts fails if the two drift apart.
 *
 *   instant  press feedback            hover   hover states
 *   control  tabs, toggles, chips      panel   inspectors, drawers, dialogs
 *   layout   shared-layout moves       chart   ECharts data transitions
 *
 * Reduced motion (OS setting or html[data-reduced-motion="true"]) sets every duration to 0: CSS through the
 * tokens, Motion through <MotionConfig reducedMotion="user">, ECharts through `animation: false` in <Chart>.
 */
import { useSyncExternalStore } from 'react'

export const MOTION_MS = {
  instant: 110,
  hover: 150,
  control: 180,
  panel: 240,
  layout: 300,
  chart: 400,
} as const

export type MotionToken = keyof typeof MOTION_MS

/** Seconds, for Motion (`transition={{ duration: motionS('panel') }}`). */
export function motionS(token: MotionToken): number {
  return MOTION_MS[token] / 1000
}

/** The standard easing as a cubic-bezier tuple for Motion (same curve as --tz-ease-standard). */
export const EASE_STANDARD: [number, number, number, number] = [0.2, 0, 0, 1]
export const EASE_EXIT: [number, number, number, number] = [0.4, 0, 1, 1]

export function prefersReducedMotion(): boolean {
  if (typeof window === 'undefined') return false
  if (document.documentElement.dataset.reducedMotion === 'true') return true
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
}

function subscribeReducedMotion(onChange: () => void): () => void {
  const media = typeof window.matchMedia === 'function' ? window.matchMedia('(prefers-reduced-motion: reduce)') : null
  media?.addEventListener?.('change', onChange)
  const observer = new MutationObserver(onChange)
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-reduced-motion'] })
  return () => {
    media?.removeEventListener?.('change', onChange)
    observer.disconnect()
  }
}

/** prefersReducedMotion() as React state: re-renders when the OS setting or the app attribute changes. */
export function useReducedMotion(): boolean {
  return useSyncExternalStore(subscribeReducedMotion, prefersReducedMotion, () => false)
}
