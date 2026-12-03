/**
 * The investigation queue beside the map (directive 12 §3; f2 web item 3): the open events of the chosen product in
 * the chosen scope, from GET /surveillance/events. One event is one contract and window, its minimum and maximum
 * episodes together, each signal and rule kept. With none for the product, one line says so and the scope's top three
 * follow, labelled with the scope, so the first screen always has a signal to open. The events are exchange data
 * (uzex.uz), labelled with their class; nothing here is mixed with the retail map.
 */
import type { ReactNode } from 'react'
import { problemMessage } from '../../api/client'
import { Badge, ErrorState, Link, Skeleton } from '../../design-system/components'
import { formatDate, formatPercent } from '../../lib/format'
import { useTerminalState } from '../../workspace/terminal'
import { productIdOf } from '../local/model'
import { DataClassBadge } from '../shared/DataClassBadge'
import { PRIORITY } from '../uzex/present'
import type { SurveillanceDataset } from '../uzex/types'
import { useSurveillanceEvents } from './api'
import { eventHref, leadMember, type QueueEvent, type SurveillanceScope } from './model'
import { DEFAULT_PRODUCT_ID } from './regions'
import styles from './MonitoringPage.module.css'

const SHOWN = 5
const FALLBACK = 3

export interface QueueProps {
  dataset: SurveillanceDataset
  /** The organizer's sample standing in for missing observed data: its links stay in that mode. */
  demo: boolean
  scope: SurveillanceScope
  /** «Ijtimoiy savat» or «Barcha birja shartnomalari», as the summary states it. */
  scopeLabel: string
}

export function Queue({ dataset, demo, scope, scopeLabel }: QueueProps) {
  const [state, update] = useTerminalState()
  const productId = productIdOf(state.product_key) ?? state.product_key ?? DEFAULT_PRODUCT_ID
  const own = useSurveillanceEvents({ dataset_id: dataset.dataset_id, scope, status: 'open', product_id: productId, limit: SHOWN })
  const none = own.isSuccess && own.data.total === 0
  // Only asked when the product has no open event: the scope's own top events.
  const top = useSurveillanceEvents(none ? { dataset_id: dataset.dataset_id, scope, status: 'open', limit: FALLBACK } : null)
  const selected = state.event?.startsWith('event:') ? state.event.slice('event:'.length) : null
  const select = (e: QueueEvent) => update({ event: `event:${e.event_key}` }, { history: 'replace' })

  let body: ReactNode
  if (own.isPending || (none && top.isPending)) {
    body = (
      <div role="status" aria-label="Tekshiruv navbati yuklanmoqda">
        <Skeleton shape="text" lines={4} />
      </div>
    )
  } else if (own.isError || top.isError) {
    const failed = own.isError ? own : top
    body = (
      <ErrorState
        headingLevel={3}
        title="Tekshiruv navbati yuklanmadi"
        description={problemMessage(failed.error)}
        onRetry={() => failed.refetch()}
        isRetrying={failed.isFetching}
      />
    )
  } else if (none) {
    const items = top.data?.items ?? []
    body = (
      <>
        <p className={styles.queueNote}>Tanlangan mahsulot bo‘yicha ochiq hodisa yo‘q ({dataset.label}).</p>
        {items.length > 0 ? (
          <>
            <h3 className={styles.queueSubhead}>{scopeLabel} bo‘yicha</h3>
            <Rows items={items} selected={selected} onSelect={select} demo={demo} />
          </>
        ) : (
          <p className={styles.queueNote}>Bu qamrovda ochiq hodisa yo‘q.</p>
        )}
      </>
    )
  } else {
    body = <Rows items={own.data?.items ?? []} selected={selected} onSelect={select} demo={demo} />
  }

  return (
    <section className={styles.queue} aria-labelledby="monitoring-queue">
      <header className={styles.queueHead}>
        <h2 id="monitoring-queue" className={styles.queueTitle}>
          Tekshiruv navbati
        </h2>
        <span className={styles.queueMetaLine}>
          {scopeLabel} · <DataClassBadge value={dataset.data_class} size="sm" />
          {demo && <Badge size="sm">Namuna maʼlumot</Badge>}
        </span>
      </header>
      {body}
      <Link href={demo ? '/uzex?eval=1' : '/uzex'} className={styles.queueAll}>
        Barcha mahsulotlar
      </Link>
    </section>
  )
}

function Rows({ items, selected, onSelect, demo }: { items: QueueEvent[]; selected: string | null; onSelect: (e: QueueEvent) => void; demo: boolean }) {
  return (
    <ol className={styles.queueList}>
      {items.map((e) => {
        const isSelected = e.event_key === selected
        const lead = leadMember(e)
        const href = eventHref(e, demo)
        const contracts = e.contract_ids.length ? `shartnoma ${e.contract_ids.join(', ')}` : null
        return (
          <li key={e.event_key} className={styles.queueItem} data-selected={isSelected || undefined}>
            <button type="button" className={styles.queueRow} aria-pressed={isSelected} onClick={() => onSelect(e)}>
              <span className={styles.queueEntity}>{e.entity_label}</span>
              <span className={styles.queueMeta}>
                {[e.product_label, contracts, `${formatDate(e.start_date)}–${formatDate(e.end_date)}`].filter(Boolean).join(' · ')}
              </span>
              <span className={styles.queueFigures}>
                {e.members.map((m) => `${m.price_type_label}: R ${formatPercent(m.cumulative_pct, 2)}`).join(' · ')}
                {e.unit_label ? ` · ${e.unit_label}` : ''}
              </span>
              {e.priority_tier !== 'none' && (
                <Badge size="sm" tone={PRIORITY[e.priority_tier].tone}>
                  {PRIORITY[e.priority_tier].label}
                </Badge>
              )}
            </button>
            {isSelected && href && lead && (
              <Link href={href} className={styles.queueEvidence}>
                Dalilni ochish
              </Link>
            )}
          </li>
        )
      })}
    </ol>
  )
}
