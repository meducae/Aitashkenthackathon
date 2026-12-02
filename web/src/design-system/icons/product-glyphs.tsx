import type { ReactNode } from 'react';

import styles from './ProductIcon.module.css';

/**
 * Custom product glyphs on a 24-unit grid, drawn to sit beside Remix Icon: 2-unit strokes, square joins, geometric
 * construction, no fills except in the filled (selected) variant. Remix's licence forbids using its icons as brand
 * identity, so these carry the product's own concepts.
 */

export type ProductIconName = 'bor' | 'kerak' | 'vakil' | 'vakolat' | 'guard' | 'tarozi';

/** Strokes drawn in the surface colour cut through a filled shape. */
const cutout = { stroke: 'var(--tz-color-surface)' } as const;
const solid = (filled: boolean) => (filled ? 'currentColor' : 'none');

function crate(filled: boolean): ReactNode {
  return <path d="M3 11h18v10H3z" fill={solid(filled)} />;
}

export const PRODUCT_GLYPHS: Record<ProductIconName, (filled: boolean) => ReactNode> = {
  /** BOR, supply: goods with an arrow leaving. */
  bor: (filled) => (
    <>
      {crate(filled)}
      <path d="M12 8V2M8.5 5.5 12 2l3.5 3.5" />
    </>
  ),
  /** KERAK, demand: goods with an arrow arriving. Mirror of BOR, not a retail cart. */
  kerak: (filled) => (
    <>
      {crate(filled)}
      <path d="M12 2v6M8.5 4.5 12 8l3.5-3.5" />
    </>
  ),
  /** Vakil: the left half of the mark. An agent acting for one side, not a robot or a sparkle. */
  vakil: (filled) => (
    <path d="M3 3h3l14 18h-4L9 12v9H3z" fill={solid(filled)} />
  ),
  /** Vakolat: a document with a cut corner and a seal. Bounded, signed authority. */
  vakolat: (filled) => (
    <>
      <path d="M12 21H4V3h10l5 5v3" />
      <path d="M14 3v5h5" />
      <path d="M13 13h8v8h-8z" fill={solid(filled)} />
      <path d="M8 9h2M8 13h2" style={filled ? cutout : undefined} />
    </>
  ),
  /** Guard (Market Steward): an open frame with the seam through it. A deterministic rule check. */
  guard: (filled) => (
    <>
      <path d="M3 3h18v14l-4 4H3z" fill={solid(filled)} />
      <path d="M7 7l10 10" style={filled ? cutout : undefined} />
    </>
  ),
  /** Tarozi: the balance. The beam and pans move independently so the scale can tilt or weigh. */
  tarozi: (filled) => (
    <>
      <path d="M12 6v15M7 21h10" />
      <g className={styles.beam}>
        <path d="M3 6h18" />
      </g>
      <g className={styles.panLeft}>
        <path d="M5 6 2 14M5 6l3 8" />
        <path d="M1 14h8v1a4 3 0 0 1-8 0z" fill={solid(filled)} />
      </g>
      <g className={styles.panRight}>
        <path d="M19 6l-3 8M19 6l3 8" />
        <path d="M15 14h8v1a4 3 0 0 1-8 0z" fill={solid(filled)} />
      </g>
    </>
  ),
};

export function isProductIcon(name: string): name is ProductIconName {
  return name in PRODUCT_GLYPHS;
}
