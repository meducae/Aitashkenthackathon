import type { ReactNode } from 'react';

import { cx } from '../../cx';
import { useTranslations } from '../../i18n';
import { Icon } from '../../icons/Icon';
import { STATUS_ICON, type StatusTone } from '../../icons/statusIcons';
import { VisuallyHidden } from '../VisuallyHidden';
import styles from './Notice.module.css';

export interface NoticeProps {
  tone?: StatusTone;
  title?: ReactNode;
  children?: ReactNode;
  /** One real next step (a Button or Link). */
  action?: ReactNode;
  /**
   * "auto": critical notices are role="alert", the others role="status", so a notice that appears after an
   * action is announced. "off": a static note rendered with the page, no live region.
   */
  live?: 'auto' | 'off';
  className?: string;
}

/** Inline message about the current view: shape, tone word and colour together. Never hides behind hover. */
export function Notice({ tone = 'info', title, children, action, live = 'auto', className }: NoticeProps) {
  const t = useTranslations('ds.notice');
  const role = live === 'off' ? undefined : tone === 'critical' ? 'alert' : 'status';
  return (
    <div role={role} className={cx(styles.notice, className)} data-tone={tone}>
      <Icon name={STATUS_ICON[tone]} size={20} className={styles.icon} />
      <div className={styles.body}>
        {title ? (
          <p className={styles.title}>
            <VisuallyHidden>{`${t(tone)}: `}</VisuallyHidden>
            {title}
          </p>
        ) : (
          <VisuallyHidden>{`${t(tone)}: `}</VisuallyHidden>
        )}
        {children ? <div className={styles.content}>{children}</div> : null}
      </div>
      {action ? <div className={styles.action}>{action}</div> : null}
    </div>
  );
}
