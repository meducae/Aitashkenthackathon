import type { HTMLAttributes } from 'react';

import { cx } from '../../cx';
import styles from './VisuallyHidden.module.css';

export interface VisuallyHiddenProps extends HTMLAttributes<HTMLElement> {
  as?: 'span' | 'div' | 'p' | 'h2' | 'h3' | 'a';
  /** Becomes visible while focused (skip links). */
  focusable?: boolean;
  href?: string;
}

/** Text for assistive technology only: still read, never seen. Do not hide confidential values with it. */
export function VisuallyHidden({ as: Element = 'span', focusable = false, className, ...rest }: VisuallyHiddenProps) {
  return <Element className={cx(focusable ? styles.focusable : styles.hidden, className)} {...rest} />;
}
