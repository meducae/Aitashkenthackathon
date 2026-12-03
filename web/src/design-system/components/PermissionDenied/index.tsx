import type { ReactNode } from 'react';

import { useTranslations } from '../../i18n';
import { Icon } from '../../icons/Icon';
import { Link } from '../Link';
import { StatePanel } from '../StatePanel';
import styles from './PermissionDenied.module.css';

export interface PermissionDeniedProps {
  title?: ReactNode;
  /** What the person cannot do here, in one sentence. */
  description?: ReactNode;
  /** The role or scope that allows it ("Tashkilot administratori"). */
  requiredRole?: string;
  /** Who grants it ("Tashkilotingiz administratori"). */
  grantedBy?: string;
  /** Where to ask for access, e.g. "/settings?tab=delegates". */
  requestAccessHref?: string;
  requestAccessLabel?: ReactNode;
  homeHref?: string;
  /** 1 when the state is the whole page (a record route), so the page keeps one h1. */
  headingLevel?: 1 | 2 | 3;
  className?: string;
}

/**
 * A 403. Shows a number-free schematic, never blurred or partial record content: nothing of the record renders.
 */
export function PermissionDenied({
  title,
  description,
  requiredRole,
  grantedBy,
  requestAccessHref,
  requestAccessLabel,
  homeHref = '/',
  headingLevel = 2,
  className,
}: PermissionDeniedProps) {
  const t = useTranslations('ds.permissionDenied');
  const visual = (
    <span className={styles.schematic}>
      <span className={styles.bar} data-width="short" />
      <span className={styles.bar} />
      <span className={styles.bar} data-width="mid" />
      <span className={styles.lock}>
        <Icon name="lock" size={24} />
      </span>
    </span>
  );
  return (
    <StatePanel
      tone="locked"
      visual={visual}
      title={title ?? t('title')}
      headingLevel={headingLevel}
      className={className}
      actions={
        <>
          {requestAccessHref && requestAccessLabel ? (
            <Link href={requestAccessHref} variant="standalone">
              {requestAccessLabel}
            </Link>
          ) : null}
          <Link href={homeHref} variant="standalone">
            {t('home')}
          </Link>
        </>
      }
    >
      {description ? <p>{description}</p> : null}
      {requiredRole ? <p>{t('requiredRole', { role: requiredRole })}</p> : null}
      {grantedBy ? <p>{t('grantedBy', { grantor: grantedBy })}</p> : null}
    </StatePanel>
  );
}
