import type { ReactNode } from 'react';

import { DemoBadge } from '../components/DemoBadge';
import { Skeleton } from '../components/Skeleton';
import { cx } from '../cx';
import { Icon } from '../icons/Icon';
import styles from './workspace.module.css';

export interface KpiStripProps {
  /** Accessible name of the strip ("Bozor holati"). */
  label: string;
  children: ReactNode;
  className?: string;
}

/**
 * A compact strip of key figures across the top of a screen: alerts, trend states, data freshness, macro context.
 * Cells share hairlines, not boxes. Each value is passed in by the caller from an analytics service; the strip holds
 * no numbers of its own.
 */
export function KpiStrip({ label, children, className }: KpiStripProps) {
  return (
    <dl className={cx(styles.kpiStrip, className)} aria-label={label}>
      {children}
    </dl>
  );
}

/** Direction is drawn as an arrow and said in words; tone only adds colour (never the only carrier of meaning). */
export interface KpiTrend {
  direction: 'up' | 'down' | 'flat';
  text: ReactNode;
  tone?: 'positive' | 'negative' | 'caution' | 'neutral';
}

export interface KpiProps {
  label: ReactNode;
  value?: ReactNode;
  unit?: ReactNode;
  trend?: KpiTrend;
  /** One line under the value: as-of date, source, basis. */
  meta?: ReactNode;
  /** loading: a skeleton in place of the value; unavailable: the reason in place of the value, never a made-up one. */
  status?: 'ready' | 'loading' | 'unavailable';
  /** Shown when unavailable ("Joriy snapshotda yo‘q"). */
  unavailableText?: ReactNode;
  /** Alert cell: a red rule on its leading edge. Only for genuine alerts (README decision 29). */
  alert?: boolean;
  /** A figure computed from labelled synthetic demo data (README decision 53): the "Namuna maʼlumot" badge under it. */
  demo?: boolean;
}

const TREND_ICON = { up: 'arrow-up', down: 'arrow-down', flat: 'minus' } as const;

export function Kpi({ label, value, unit, trend, meta, status = 'ready', unavailableText = 'Maʼlumot yo‘q', alert = false, demo = false }: KpiProps) {
  return (
    <div className={styles.kpi} data-alert={alert ? '' : undefined} aria-busy={status === 'loading' || undefined}>
      <dt className={styles.kpiLabel}>{label}</dt>
      {status === 'loading' ? (
        <dd className={styles.kpiValue}>
          <Skeleton width="5rem" height="1.75rem" shape="block" />
        </dd>
      ) : status === 'unavailable' ? (
        <dd className={styles.kpiUnavailable}>{unavailableText}</dd>
      ) : (
        <dd className={styles.kpiValue}>
          {value}
          {unit != null && <span className={styles.kpiUnit}>{unit}</span>}
        </dd>
      )}
      {status === 'ready' && trend && (
        <dd className={styles.kpiTrend} data-tone={trend.tone ?? 'neutral'}>
          <Icon name={TREND_ICON[trend.direction]} size={12} />
          {trend.text}
        </dd>
      )}
      {meta != null && <dd className={styles.kpiMeta}>{meta}</dd>}
      {demo && (
        <dd className={styles.kpiMeta}>
          <DemoBadge />
        </dd>
      )}
    </div>
  );
}
