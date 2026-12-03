export type MascotSize = 'sm' | 'md' | 'lg'

/** The square box each size reserves, in CSS pixels (sm 120: clearly visible in the analyst's header, the user's order). */
export const MASCOT_SIZE_PX: Record<MascotSize, number> = { sm: 120, md: 160, lg: 280 }

/** Below this width the mascot is the static picture only. */
export const WIDE_QUERY = '(min-width: 640px)'
