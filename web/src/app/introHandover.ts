/**
 * The hand-over from the intro into the application (directive 10 §05, decision 60). The intro page navigates with
 * FROM_INTRO as the location state, and the sign-in page carries it on to the workspace after sign-in, so the first
 * workspace screen knows the visitor came straight from the intro (and can play the spine's entrance once).
 *
 * The state is tied to this page load: a browser keeps history state across a reload, so without the tag every reload
 * after the intro would count as a hand-over. A link, a new tab or a reload therefore reads as not from the intro.
 */
const PAGE_LOAD = typeof performance === 'undefined' ? 0 : performance.timeOrigin

export const FROM_INTRO = Object.freeze({ from: 'intro' as const, load: PAGE_LOAD })

export type FromIntro = typeof FROM_INTRO

/** Whether a location state is this page load's intro hand-over; read it as `cameFromIntro(useLocation().state)`. */
export function cameFromIntro(state: unknown): state is FromIntro {
  if (typeof state !== 'object' || state === null) return false
  const { from, load } = state as { from?: unknown; load?: unknown }
  return from === 'intro' && load === PAGE_LOAD
}
