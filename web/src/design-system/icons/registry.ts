import type { ReactNode } from 'react';

import { ICONSAX } from './iconsax';

/**
 * The interface icon family: Iconsax-style glyphs from the Figma community file "7000 FREE UI ICONS" (see
 * iconsax.tsx). `line` is the default glyph, `fill` the selected or active form of the same icon. Product concepts
 * that have no general icon (BOR, KERAK, Vakil, Vakolat, Tarozi) live in product-glyphs.tsx.
 */
export interface IconPair {
  line: ReactNode;
  fill?: ReactNode;
}

export const ICONS = ICONSAX satisfies Record<string, IconPair>;

export type IconName = keyof typeof ICONS;
