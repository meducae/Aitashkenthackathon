/**
 * The hand-over into the application (directive 10 §05, decision 60). The intro page navigates with FROM_INTRO as the
 * location state, and the sign-in page carries it on to the workspace after sign-in, or sends FROM_SIGN_IN when the
 * visitor signed in without the intro, so the first workspace screen knows it was just entered (cameFromEntry) and
 * can play the spine's entrance once.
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

/** A sign-in on /kirish that did not come from the intro: the workspace is entered all the same (decision 60). */
export const FROM_SIGN_IN = Object.freeze({ from: 'kirish' as const, load: PAGE_LOAD })

export type FromSignIn = typeof FROM_SIGN_IN

/**
 * Whether a location state is this page load's entry into the workspace, from the intro or from a sign-in; the first
 * workspace screen reads it as `cameFromEntry(useLocation().state)` to play the spine's entrance once.
 */
export function cameFromEntry(state: unknown): state is FromIntro | FromSignIn {
  if (typeof state !== 'object' || state === null) return false
  const { from, load } = state as { from?: unknown; load?: unknown }
  return (from === 'intro' || from === 'kirish') && load === PAGE_LOAD
}
