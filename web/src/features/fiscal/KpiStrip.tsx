/**
 * The selected path's (or the synthetic sample's) figures in one compact strip: receipts, lines, merchant codes, receipts that enter analytics,
 * open integrity signals and the period. Counts come from GET /fiscal/sources and the integrity summary's facts.
 */
import { Badge } from '../../design-system/components'
import { formatDate, formatNumber } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import type { AnalyticResult, FiscalSourceOut } from './api'
import styles from './FiscalPage.module.css'

function Stat({ label, value, tone, size }: { label: string; value: string; tone?: 'caution'; size?: 'sm' }) {
  return (
    <div className={styles.stat} data-tone={tone} data-size={size}>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  )
}

export function KpiStrip({
  source,
  integrity,
  integrityFailed,
}: {
  source: FiscalSourceOut
  integrity: AnalyticResult | undefined
  integrityFailed: boolean
}) {
  const openSignals = integrity?.facts?.find((f) => f.name === 'open_signals')?.value
  const signals = typeof openSignals === 'number' ? openSignals : null
  const span = source.first_purchase_at
    ? `${formatDate(source.first_purchase_at)} – ${formatDate(source.last_purchase_at)}`
    : '—'
  return (
    <div className={styles.strip}>
      <div className={styles.stripClass}>
        <DataClassBadge value={source.provenance} size="sm" />
        {source.path === 'demo' ? (
          <Badge tone="warning" icon="magic" size="sm">
            Namuna ma’lumot
          </Badge>
        ) : source.path === 'authorized_export' ? (
          <Badge tone="warning" icon="hourglass" size="sm">
            Ruxsat etilgan eksport: kirish kutilmoqda
          </Badge>
        ) : (
          <Badge tone="info" icon="edit" size="sm">
            Tahlilchi kiritgan namuna, to‘liq qamrov emas
          </Badge>
        )}
      </div>
      <dl className={styles.stats} aria-label={`${source.label_uz}: ko‘rsatkichlar`}>
        <Stat label="Cheklar" value={formatNumber(source.receipts)} />
        <Stat label="Satrlar" value={formatNumber(source.lines)} />
        <Stat label="Sotuvchi kodlari" value={formatNumber(source.merchants)} />
        <Stat label="Tahlilga kiradi" value={formatNumber(source.eligible_receipts)} />
        <Stat
          label="Ochiq signallar"
          value={signals !== null ? formatNumber(signals) : integrityFailed ? '—' : '…'}
          tone={signals ? 'caution' : undefined}
        />
        <Stat label="Davr" value={span} size="sm" />
      </dl>
    </div>
  )
}
