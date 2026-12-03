/** Mezon's files, served same-origin from public/mezon (no CDN, no decoder). Built by scripts/build-mezon*.mjs. */
import type { MezonState } from './motion'

const asset = (name: string) => `${import.meta.env.BASE_URL}mezon/${name}`

export const MEZON_GLB_URL = asset('mezon.glb')

/** The posters rendered from the model: the smoked lens (kutish, tanlash) and the clear lens (dalil_tayyor). */
export const MEZON_POSTERS = {
  smoked: asset('poster-kutish.webp'),
  clear: asset('poster-dalil.webp'),
} as const

export const posterKind = (state: MezonState): keyof typeof MEZON_POSTERS => (state === 'dalil_tayyor' ? 'clear' : 'smoked')

export type MezonSize = 'compact' | 'md' | 'lg'

/** The model's square box per size, in CSS pixels: compact fits a 64 px header row. */
export const MEZON_SIZE_PX: Record<MezonSize, number> = { compact: 64, md: 120, lg: 200 }

/** Below this width Mezon is the poster only (phones). */
export const WIDE_QUERY = '(min-width: 640px)'
