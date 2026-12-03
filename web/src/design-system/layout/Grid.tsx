import type { HTMLAttributes } from 'react';

import { cx } from '../cx';
import styles from './layout.module.css';
import { space, type LayoutElement, type SpaceStep, type StyleWithVars } from './space';

export interface GridProps extends HTMLAttributes<HTMLElement> {
  as?: LayoutElement;
  gap?: SpaceStep;
  /** Minimum column width; as many columns as fit, one column on narrow screens. Ignored when `columns` is set. */
  min?: string;
  /** Fixed column count from 768 px up; one column below. */
  columns?: 2 | 3 | 4 | 6 | 12;
}

/** Responsive grid without breakpoint props: intrinsic auto-fit columns, or a fixed count from 768 px. */
export function Grid({ as: Element = 'div', gap = 4, min = '16rem', columns, className, style, ...rest }: GridProps) {
  const vars: StyleWithVars = {
    ...style,
    '--tz-layout-gap': space(gap),
    '--tz-grid-min': min,
    '--tz-grid-columns': columns,
  };
  return <Element className={cx(styles.grid, columns && styles.fixed, className)} style={vars} {...rest} />;
}
