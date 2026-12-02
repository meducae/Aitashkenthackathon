import type { ReactNode } from 'react';

import { cx } from '../../cx';
import styles from './StatePanel.module.css';

export interface StatePanelProps {
  tone?: 'neutral' | 'critical' | 'locked';
  /** An icon or a small schematic, decorative. */
  visual: ReactNode;
  title: ReactNode;
  /** 1 only when the state is the whole page (a 404): the title is then the page's h1 and takes route focus. */
  headingLevel?: 1 | 2 | 3;
  children?: ReactNode;
  actions?: ReactNode;
  role?: 'alert' | 'status';
  className?: string;
}

/** Shared frame of EmptyState, ErrorState, PermissionDenied and NotFoundState: one quiet, ruled block. */
export function StatePanel({ tone = 'neutral', visual, title, headingLevel = 2, children, actions, role, className }: StatePanelProps) {
  const Heading = `h${headingLevel}` as const;
  return (
    <div role={role} className={cx(styles.panel, className)} data-tone={tone} data-level={headingLevel}>
      <div className={styles.visual} aria-hidden="true">
        {visual}
      </div>
      <div className={styles.body}>
        <Heading className={styles.title} tabIndex={headingLevel === 1 ? -1 : undefined}>
          {title}
        </Heading>
        {children ? <div className={styles.content}>{children}</div> : null}
        {actions ? <div className={styles.actions}>{actions}</div> : null}
      </div>
    </div>
  );
}
