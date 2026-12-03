import type { ReactNode } from 'react';

import { cx } from '../../cx';
import { useTranslations } from '../../i18n';
import { Button } from '../Button';
import styles from './Pagination.module.css';

export interface PaginationProps {
  /** The API pages by cursor: pass whether a previous or next page exists. */
  hasPrevious: boolean;
  hasNext: boolean;
  onPrevious: () => void;
  onNext: () => void;
  /** The page being fetched: its button shows progress. */
  loading?: 'previous' | 'next';
  /** Where the person is, e.g. "21–40" (from the backend's counts, never estimated). */
  summary?: ReactNode;
  label?: string;
  className?: string;
}

/** Cursor pagination. A direction that does not exist is absent, not a dead button. */
export function Pagination({ hasPrevious, hasNext, onPrevious, onNext, loading, summary, label, className }: PaginationProps) {
  const t = useTranslations('ds.pagination');
  if (!hasPrevious && !hasNext) return null;
  return (
    <nav aria-label={label ?? t('label')} className={cx(styles.pagination, className)}>
      {hasPrevious ? (
        <Button iconStart="chevron-left" isLoading={loading === 'previous'} isDisabled={loading === 'next'} onPress={onPrevious}>
          {t('previous')}
        </Button>
      ) : (
        <span />
      )}
      {summary ? <p className={styles.summary}>{summary}</p> : null}
      {hasNext ? (
        <Button iconEnd="chevron-right" isLoading={loading === 'next'} isDisabled={loading === 'previous'} onPress={onNext}>
          {t('next')}
        </Button>
      ) : (
        <span />
      )}
    </nav>
  );
}
