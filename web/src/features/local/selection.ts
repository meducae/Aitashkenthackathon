/**
 * Period rules of the local markets workspace. The selection itself is the terminal state (directive 11, decision 62:
 * `useTerminalState`): `product_key`, `region`, `district`, `frame` (an observed period's first day), `origin` and
 * `dataset_id`, in the URL, so every view reads the same value and a copied link reopens the same observation. The
 * level shown follows from it (`levels.ts`).
 */

/** The requested period when it was observed, else the latest observed period. */
export function resolvePeriod(requested: string | null, periods: readonly string[]): string | null {
  if (requested && periods.includes(requested)) return requested
  return periods.at(-1) ?? null
}

/** The observed period `delta` steps away (clamped); unobserved days are never stepped into. */
export function stepPeriod(periods: readonly string[], current: string | null, delta: number): string | null {
  if (periods.length === 0) return null
  const index = current ? periods.indexOf(current) : periods.length - 1
  const from = index < 0 ? periods.length - 1 : index
  return periods[Math.max(0, Math.min(periods.length - 1, from + delta))]
}
