import type { ReactNode } from 'react';

import { useTranslations } from '../../i18n';
import { Icon } from '../../icons/Icon';
import { Button } from '../Button';
import { CopyButton } from '../CopyButton';
import { Link } from '../Link';
import { StatePanel } from '../StatePanel';
import styles from './ErrorState.module.css';

export interface ErrorStateProps {
  title?: ReactNode;
  /** The plain-language message for the error's message_key. Defaults to a generic "nothing changed" text. */
  description?: ReactNode;
  /** The backend trace id ("tr_8F2K"): shown in mono with a copy button so support can find the request. */
  traceId?: string;
  /** Only when the backend marked the error retryable. */
  onRetry?: () => void;
  isRetrying?: boolean;
  /** Support route carrying the trace id, e.g. "/support/new?context=trace:tr_8F2K". */
  supportHref?: string;
  /** 1 when the state is the whole page (a record route), so the page keeps one h1. */
  headingLevel?: 1 | 2 | 3;
  className?: string;
}

/** A failed region (other regions keep working). Announced as an alert; offers retry, the trace id and support. */
export function ErrorState({
  title,
  description,
  traceId,
  onRetry,
  isRetrying = false,
  supportHref,
  headingLevel = 2,
  className,
}: ErrorStateProps) {
  const t = useTranslations('ds.errorState');
  const actions =
    onRetry || supportHref ? (
      <>
        {onRetry ? (
          <Button variant="primary" isLoading={isRetrying} onPress={onRetry}>
            {t('retry')}
          </Button>
        ) : null}
        {supportHref ? (
          <Link href={supportHref} variant="standalone">
            {t('support')}
          </Link>
        ) : null}
      </>
    ) : undefined;

  return (
    <StatePanel
      role="alert"
      tone="critical"
      visual={<Icon name="critical" size={40} />}
      title={title ?? t('title')}
      headingLevel={headingLevel}
      actions={actions}
      className={className}
    >
      <p>{description ?? t('description')}</p>
      {traceId ? (
        <p className={styles.trace}>
          <span>{t('traceId')}:</span>
          <code className={styles.code}>{traceId}</code>
          <CopyButton value={traceId} label={t('copyTraceId')} />
        </p>
      ) : null}
    </StatePanel>
  );
}
