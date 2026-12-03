import type { ReactNode } from 'react';

import { cx } from '../../cx';
import { useTranslations } from '../../i18n';
import { Icon } from '../../icons/Icon';
import { VisuallyHidden } from '../VisuallyHidden';
import styles from './Timeline.module.css';

/** Matches the backend's milestone statuses (DONE, CURRENT, PENDING, BLOCKED, SKIPPED), lower-cased. */
export type TimelineStatus = 'done' | 'current' | 'pending' | 'blocked' | 'skipped';

export interface TimelineItem {
  id: string;
  title: ReactNode;
  status: TimelineStatus;
  /** A Timestamp element; absolute time with zone. */
  time?: ReactNode;
  description?: ReactNode;
  /** Secondary facts: actor, evidence link, rule reference. */
  meta?: ReactNode;
}

export interface TimelineProps {
  /** Names the list ("Yetkazib berish bosqichlari"). */
  label: string;
  items: readonly TimelineItem[];
  className?: string;
}

/**
 * Ordered events or milestones in time. Each status has its own marker (a tick, a ring with a dot, a hollow circle,
 * a cross, a dashed circle) and a spoken status, so colour is never the only cue.
 */
export function Timeline({ label, items, className }: TimelineProps) {
  const t = useTranslations('ds.timeline');
  return (
    <ol aria-label={label} className={cx(styles.timeline, className)}>
      {items.map((item) => (
        <li key={item.id} className={styles.item} data-status={item.status} aria-current={item.status === 'current' ? 'step' : undefined}>
          <span className={styles.marker} aria-hidden="true">
            {item.status === 'done' ? <Icon name="check" size={12} /> : null}
            {item.status === 'blocked' ? <Icon name="close" size={12} /> : null}
          </span>
          <div className={styles.content}>
            <p className={styles.title}>
              {item.title}
              <VisuallyHidden>{`, ${t(item.status)}`}</VisuallyHidden>
            </p>
            {item.status === 'blocked' || item.status === 'skipped' ? (
              <p className={styles.statusText} aria-hidden="true">
                {t(item.status)}
              </p>
            ) : null}
            {item.time ? <div className={styles.time}>{item.time}</div> : null}
            {item.description ? <div className={styles.description}>{item.description}</div> : null}
            {item.meta ? <div className={styles.meta}>{item.meta}</div> : null}
          </div>
        </li>
      ))}
    </ol>
  );
}
