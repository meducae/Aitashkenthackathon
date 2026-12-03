import type { HTMLAttributes } from 'react';

import { cx } from '../cx';
import styles from './layout.module.css';
import { space, type LayoutElement, type SpaceStep, type StyleWithVars } from './space';

export interface StackProps extends HTMLAttributes<HTMLElement> {
  as?: LayoutElement;
  gap?: SpaceStep;
  align?: 'start' | 'center' | 'end' | 'stretch';
  /** Hairline rules between children: grouping by rules, not by boxes. */
  divided?: boolean;
}

/** Vertical rhythm: children in a column with one gap from the spacing scale. */
export function Stack({ as: Element = 'div', gap = 4, align = 'stretch', divided = false, className, style, ...rest }: StackProps) {
  const vars: StyleWithVars = { ...style, '--tz-layout-gap': space(gap) };
  return (
    <Element
      className={cx(styles.stack, divided && styles.divided, className)}
      data-align={align}
      style={vars}
      {...rest}
    />
  );
}
