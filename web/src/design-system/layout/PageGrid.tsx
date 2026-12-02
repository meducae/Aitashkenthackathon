import type { HTMLAttributes } from 'react';

import { cx } from '../cx';
import { space, type LayoutElement, type SpaceStep, type StyleWithVars } from './space';
import styles from './workspace.module.css';

export interface PageGridProps extends HTMLAttributes<HTMLElement> {
  as?: LayoutElement;
  gap?: SpaceStep;
}

/**
 * The workspace page grid (directive 08): 12 columns from 1024 px, 6 from 768 px, one below. Regions take unequal
 * spans so a screen has one dominant analysis (a chart, a map, a matrix) and narrower supporting regions, instead of
 * rows of equal cards. Heights follow content; a region never stretches to its neighbour unless asked.
 */
export function PageGrid({ as: Element = 'div', gap = 4, className, style, ...rest }: PageGridProps) {
  const vars: StyleWithVars = { ...style, '--tz-layout-gap': space(gap) };
  return <Element className={cx(styles.pageGrid, className)} style={vars} {...rest} />;
}

/** Column spans on the 12-column grid (1024 px and up). */
export type RegionSpan = 3 | 4 | 5 | 6 | 7 | 8 | 9 | 12;

export interface RegionProps extends HTMLAttributes<HTMLElement> {
  as?: LayoutElement;
  /** Columns of 12 from 1024 px. Pair them to 12: 8 + 4, 9 + 3, 7 + 5. */
  span?: RegionSpan;
  /** Columns of 6 between 768 and 1023 px; full width by default. */
  spanMd?: 2 | 3 | 4 | 6;
  /** Rows the region spans from 1024 px (a tall map beside two stacked panels). */
  rows?: 1 | 2 | 3;
  /** Stretch to the row's height (a side column that should end where the dominant region ends). */
  fill?: boolean;
}

export function Region({ as: Element = 'div', span = 12, spanMd = 6, rows = 1, fill = false, className, style, ...rest }: RegionProps) {
  const vars: StyleWithVars = { ...style, '--tz-region-span': span, '--tz-region-span-md': spanMd, '--tz-region-rows': rows };
  return <Element className={cx(styles.region, className)} data-fill={fill ? '' : undefined} style={vars} {...rest} />;
}
