/**
 * The scope line under the map (directive 12 §5.1): which exchange contracts the queue, the ranking and the counts
 * cover, «Ijtimoiy savat» (the essential-goods registry) or «Barcha birja shartnomalari», and the counts as
 * GET /surveillance/summary states them, each with its unit (events or rows), the scope's basis and its date. The old
 * unfiltered signal total is never shown as a scope's figure. While another scope loads, a skeleton stands in.
 */
import { useSearchParams } from 'react-router'
import { problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import { Skeleton } from '../../design-system/components'
import { formatDate, formatNumber } from '../../lib/format'
import type { SurveillanceDataset } from '../uzex/types'
import { useSurveillanceSummary } from './api'
import { SCOPE_LABEL, type SurveillanceScope } from './model'
import styles from './MonitoringPage.module.css'

const UNIT: Record<'event' | 'row', string> = { event: 'hodisa', row: 'qator' }
const SCOPES: readonly SurveillanceScope[] = ['social_basket', 'all']

export function ScopeLine({ dataset, scope }: { dataset: SurveillanceDataset; scope: SurveillanceScope }) {
  const [, setSearch] = useSearchParams()
  // The counts need signals.read; the administrator role reads no signals (by design), so nothing is asked for it.
  const allowed = useAuth().can('signals.read')
  const summaryQ = useSurveillanceSummary(allowed ? { dataset_id: dataset.dataset_id, scope } : null)
  const choose = (next: SurveillanceScope) =>
    setSearch(
      (prev) => {
        const out = new URLSearchParams(prev)
        if (next === 'all') out.delete('scope')
        else out.set('scope', next)
        return out
      },
      { replace: true },
    )
  const summary = summaryQ.isPlaceholderData ? undefined : summaryQ.data

  return (
    <section className={styles.scope} aria-label="Qamrov">
      <div className={styles.scopeChoice} role="group" aria-label="Qamrovni tanlash">
        {SCOPES.map((s) => (
          <button key={s} type="button" className={styles.scopeButton} aria-pressed={scope === s} onClick={() => scope !== s && choose(s)}>
            {SCOPE_LABEL[s]}
          </button>
        ))}
      </div>
      {!allowed ? (
        <p className={styles.scopeMeta}>Qamrov hisoblari Tahlilchi, Tergovchi va Nazoratchi rollari uchun.</p>
      ) : summaryQ.isError ? (
        <p className={styles.scopeMeta}>Qamrov hisoblari yuklanmadi: {problemMessage(summaryQ.error)}</p>
      ) : !summary ? (
        <div role="status" aria-label="Qamrov hisoblari yuklanmoqda">
          <Skeleton shape="text" width="24rem" />
        </div>
      ) : (
        <>
          <dl className={styles.scopeCounts}>
            {summary.counts.map((c) => (
              <div key={c.key} className={styles.scopeCount}>
                <dt>{c.label}</dt>
                <dd>
                  {formatNumber(c.value)} <span className={styles.scopeUnit}>{UNIT[c.unit]}</span>
                </dd>
              </div>
            ))}
          </dl>
          <p className={styles.scopeMeta}>
            {summary.scope_label}: {summary.scope_basis}
            {summary.as_of ? ` · ${formatDate(summary.as_of)} holatiga` : ''}
          </p>
        </>
      )}
    </section>
  )
}
