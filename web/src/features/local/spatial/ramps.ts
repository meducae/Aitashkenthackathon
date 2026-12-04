/**
 * The maps' colour ramps, by design-system token: one place for the canvas paint (choropleth.ts, the 3D map) and the
 * legend swatches, so they always agree (decision 65):
 * - sequential (price levels): light to the brand blue, neutral: a higher price is never shown as bad;
 * - diverging (changes): CHANGE_STEPS graded steps a side (scales.ts), soft to strong red for a fall and soft to strong
 *   green for a rise (the app's down and up colours), and a neutral grey for zero. The warning colour is kept for risk
 *   (directive 12 §1): an ordinary price move is never painted as one.
 */
import { token } from '../colors'
import { LEVEL_CLASSES } from '../model'
import { CHANGE_STEPS } from './scales'

export type RampScale = 'sequential' | 'diverging'

export const RAMP_TOKENS = {
  sequential: ['--tz-chart-seq-low', '--tz-chart-seq-high'],
  /** Soft and strong, a side, and zero. */
  fall: ['--tz-color-down-soft', '--tz-color-down'],
  rise: ['--tz-color-up-soft', '--tz-color-up'],
  zero: '--tz-chart-flat',
} as const

/** The selected area's outline. */
export const SELECTION_TOKEN = '--tz-color-focus'

/** The base under every region where there is no data class (the 3D map's slab, «kuzatuv yo‘q»). */
export const BASE_TOKEN = '--tz-color-surface-sunken'

/**
 * Every colour the maps paint in WebGL (MapLibre cannot read CSS variables), with what is used where its token cannot
 * be read (no stylesheet, as in tests): the one place for these fallbacks (the 2D maps, the 3D map and the ramps).
 */
export const PAINT_FALLBACKS = {
  '--tz-chart-seq-low': '#eaf0fc',
  '--tz-chart-seq-high': '#1f4fd0',
  '--tz-color-down-soft': '#fde2e5',
  '--tz-color-down': '#e5243b',
  '--tz-color-up-soft': '#dcf5e7',
  '--tz-color-up': '#0f9d58',
  '--tz-chart-flat': '#8ea6c4',
  '--tz-color-focus': '#1f4fd0',
  '--tz-color-canvas': '#eff3fa',
  '--tz-color-border-strong': '#c9ced6',
  '--tz-color-surface': '#ffffff',
  '--tz-color-surface-sunken': '#edf2fd',
} as const

export type PaintToken = keyof typeof PAINT_FALLBACKS

/** A token's colour for WebGL paint, read from the element, or its fallback. */
export function paintColor(el: Element, name: PaintToken): string {
  return token(el, name, PAINT_FALLBACKS[name])
}

/**
 * A change step's CSS background (−CHANGE_STEPS … CHANGE_STEPS; null without data), mixed by the browser from the same
 * tokens and in the same proportions as the canvas paint (colors.ts `steps`, sRGB).
 */
export function changeSwatch(step: number | null): string {
  if (step === null) return `var(${BASE_TOKEN})`
  if (step === 0) return `var(${RAMP_TOKENS.zero})`
  const [soft, strong] = step < 0 ? RAMP_TOKENS.fall : RAMP_TOKENS.rise
  const share = CHANGE_STEPS > 1 ? ((Math.min(CHANGE_STEPS, Math.abs(step)) - 1) / (CHANGE_STEPS - 1)) * 100 : 100
  return `color-mix(in srgb, var(${strong}) ${share}%, var(${soft}))`
}

/** A legend swatch's background for class `i`: the canvas's ramp, mixed by the browser from the same tokens. */
export function swatchBackground(scale: RampScale, i: number): string {
  if (scale === 'sequential') {
    const [low, high] = RAMP_TOKENS.sequential
    return `color-mix(in srgb, var(${high}) ${(i / (LEVEL_CLASSES - 1)) * 100}%, var(${low}))`
  }
  return changeSwatch(i - CHANGE_STEPS)
}
