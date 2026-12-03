export type MascotSize = 'sm' | 'md' | 'lg'

/** The square box each size reserves, in CSS pixels. sm is always the static picture. */
export const MASCOT_SIZE_PX: Record<MascotSize, number> = { sm: 72, md: 160, lg: 280 }

/** Below this width the mascot is the static picture only. */
export const WIDE_QUERY = '(min-width: 640px)'
