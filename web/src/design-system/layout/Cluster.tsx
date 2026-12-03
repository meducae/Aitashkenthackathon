import type { HTMLAttributes } from 'react';

import { cx } from '../cx';
import styles from './layout.module.css';
import { space, type LayoutElement, type SpaceStep, type StyleWithVars } from './space';

export interface ClusterProps extends HTMLAttributes<HTMLElement> {
  as?: LayoutElement;
  gap?: SpaceStep;
  align?: 'start' | 'center' | 'end' | 'baseline' | 'stretch';
  justify?: 'start' | 'center' | 'end' | 'between';
  /** Off keeps children on one line (they shrink instead). */
  wrap?: boolean;
}

/** Inline group that wraps: actions, tags, metadata. */
export function Cluster({
  as: Element = 'div',
  gap = 3,
  align = 'center',
  justify = 'start',
  wrap = true,
  className,
  style,
  ...rest
}: ClusterProps) {
  const vars: StyleWithVars = { ...style, '--tz-layout-gap': space(gap) };
  return (
    <Element
      className={cx(styles.cluster, className)}
      data-align={align}
      data-justify={justify}
      data-wrap={wrap}
      style={vars}
      {...rest}
    />
  );
}
