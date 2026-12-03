import type { HTMLAttributes } from 'react';

import { cx } from '../cx';
import styles from './layout.module.css';
import type { LayoutElement } from './space';

export interface ContainerProps extends HTMLAttributes<HTMLElement> {
  as?: LayoutElement;
  /** Content width per environment: participant ~960 px, pro 1440 px, operator 1680 px; prose ~40 rem. */
  width?: 'participant' | 'pro' | 'operator' | 'prose';
}

/** Centered content column with the responsive side gutter (16 px on phones). */
export function Container({ as: Element = 'div', width = 'participant', className, ...rest }: ContainerProps) {
  return <Element className={cx(styles.container, className)} data-width={width} {...rest} />;
}
