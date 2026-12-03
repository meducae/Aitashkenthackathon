/**
 * The maps' colour ramps, by design-system token: one place for the canvas fill (choropleth.ts) and the legend swatches,
 * so the two always agree:
 * - sequential (price levels): light to the brand blue, neutral: a higher price is never shown as bad (decision 65);
 * - diverging (changes): red for a fall, amber for zero, green for a rise (the app's down and up colours).
 */
import { LEVEL_CLASSES } from '../model'

export type RampScale = 'sequential' | 'diverging'

export const RAMP_TOKENS = {
  sequential: ['--tz-chart-seq-low', '--tz-chart-seq-high'],
  diverging: ['--tz-chart-down', '--tz-color-warning-fill', '--tz-chart-up'],
} as const

/** The selected area's outline. */
export const SELECTION_TOKEN = '--tz-color-focus'

/** What the canvas uses where a token cannot be read (no stylesheet, as in tests). */
export const RAMP_FALLBACKS: Readonly<Record<string, string>> = {
  '--tz-chart-seq-low': '#eaf0fc',
  '--tz-chart-seq-high': '#1f4fd0',
  '--tz-color-warning-fill': '#f2a531',
  '--tz-chart-down': '#d12c3a',
  '--tz-chart-up': '#00874f',
  '--tz-color-focus': '#1f4fd0',
}

/** A legend swatch's background for class `i`: the canvas's ramp, mixed by the browser from the same tokens. */
export function swatchBackground(scale: RampScale, i: number): string {
  if (scale === 'sequential') {
    const [low, high] = RAMP_TOKENS.sequential
    return `color-mix(in srgb, var(${high}) ${(i / (LEVEL_CLASSES - 1)) * 100}%, var(${low}))`
  }
  const middle = Math.floor(LEVEL_CLASSES / 2)
  const [neg, mid, pos] = RAMP_TOKENS.diverging
  return i <= middle
    ? `color-mix(in srgb, var(${neg}) ${((middle - i) / middle) * 100}%, var(${mid}))`
    : `color-mix(in srgb, var(${pos}) ${((i - middle) / middle) * 100}%, var(${mid}))`
}
