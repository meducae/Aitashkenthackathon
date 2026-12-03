import type { CSSProperties } from 'react';

/** Steps of the 4 px spacing scale that exist as --tz-space-* tokens. */
export type SpaceStep = 0 | 1 | 2 | 3 | 4 | 5 | 6 | 8 | 10 | 12 | 16 | 20;

export function space(step: SpaceStep): string {
  return step === 0 ? '0' : `var(--tz-space-${step})`;
}

/** Inline style carrying component-scoped custom properties (never raw colours). */
export type StyleWithVars = CSSProperties & Record<`--${string}`, string | number | undefined>;

/** Elements a layout primitive may render as, so landmarks and lists keep their semantics. */
export type LayoutElement =
  | 'div'
  | 'section'
  | 'article'
  | 'aside'
  | 'header'
  | 'footer'
  | 'main'
  | 'nav'
  | 'ul'
  | 'ol'
  | 'li'
  | 'dl'
  | 'form'
  | 'fieldset';
