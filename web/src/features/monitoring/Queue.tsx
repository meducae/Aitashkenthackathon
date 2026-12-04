/**
 * The investigation queue beside the map (directive 12 §3; f2 web item 3): the open events of the chosen product in
 * the chosen scope, from GET /surveillance/events. One event is one contract and window, its minimum and maximum
 * episodes together, each signal and rule kept. With none for the product, one line says so and the scope's top three
 * follow, labelled with the scope, so the first screen always has a signal to open. The events are exchange data
 * (uzex.uz), labelled with their class; nothing here is mixed with the retail map. Mezon sits beside the queue (decision
 * 74): it turns its ring when an event is chosen and offers «Dalilni ochish» only once that event's series has loaded
 * with real rows; its button is the queue's one evidence action.
 */
import type { CSSProperties, ReactNode } from 'react'
import { useNavigate } from 'react-router'
import { problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import { Badge, ErrorState, Link, Skeleton } from '../../design-system/components'
import { Icon } from '../../design-system/icons/Icon'
import { formatDate, formatPercent } from '../../lib/format'
import { useTerminalState } from '../../workspace/terminal'
import { productIdOf } from '../local/model'
import { Mezon, type MezonState } from '../mezon'
import { DataClassBadge } from '../shared/DataClassBadge'
import { PRIORITY } from '../uzex/present'
import { useEnterpriseSeries } from '../uzex/api'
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
  /** The chosen product's name («Shakar»), for the one-line note when it has no open event. */
  productLabel?: string
}

export function Queue({ dataset, demo, scope, scopeLabel, productLabel }: QueueProps) {
  const [state, update] = useTerminalState()
  // The events need signals.read (the administrator role reads no signals, by design): without it nothing is asked.
  const allowed = useAuth().can('signals.read')
  const productId = productIdOf(state.product_key) ?? state.product_key ?? DEFAULT_PRODUCT_ID
  const own = useSurveillanceEvents(
    allowed ? { dataset_id: dataset.dataset_id, scope, status: 'open', product_id: productId, limit: SHOWN } : null,
  )
  const none = own.isSuccess && own.data.total === 0
  // Only asked when the product has no open event: the scope's own top events.
  const top = useSurveillanceEvents(none ? { dataset_id: dataset.dataset_id, scope, status: 'open', limit: FALLBACK } : null)
  const selected = state.event?.startsWith('event:') ? state.event.slice('event:'.length) : null
  const select = (e: QueueEvent) => update({ event: `event:${e.event_key}` }, { history: 'replace' })
  const navigate = useNavigate()
  // The chosen event's evidence: its lead member's series, the data the signal page opens on (cached for it).
  const chosen = [...(own.data?.items ?? []), ...(top.data?.items ?? [])].find((e) => e.event_key === selected)
  const lead = chosen ? leadMember(chosen) : undefined
  const evidenceQ = useEnterpriseSeries(
    chosen?.entity_id,
    chosen && lead ? { dataset_id: chosen.dataset_id, product_key: chosen.product_key, price_type: lead.price_type } : null,
  )
  const evidenceHref = chosen ? eventHref(chosen, demo) : null
  const ready = Boolean(evidenceHref) && (evidenceQ.data?.points.length ?? 0) > 0
  const mezonState: MezonState = !chosen ? 'kutish' : evidenceQ.isPending ? 'tanlash' : ready ? 'dalil_tayyor' : 'kutish'

  // Mezon sits in the chosen item, right after its card, so the keyboard goes item → «Dalilni ochish» → Enter; with
  // nothing chosen it waits in the header's slot.
  const mezon = (
    <Mezon
      state={mezonState}
      selectionKey={chosen?.event_key}
      onOpenEvidence={mezonState === 'dalil_tayyor' && evidenceHref ? () => navigate(evidenceHref) : undefined}
      size="md"
    />
  )
  const count = none ? top.data?.total : own.data?.total

  let body: ReactNode
  if (!allowed) {
    return (
      <section className={styles.queue} aria-labelledby="monitoring-queue">
        <header className={styles.queueHead}>
          <h2 id="monitoring-queue" className={styles.queueTitle}>
            Tekshiruv navbati
          </h2>
        </header>
        <p className={styles.queueNote}>Signallar navbati Tahlilchi, Tergovchi va Nazoratchi rollari uchun.</p>
      </section>
    )
  } else if (own.isPending || (none && top.isPending)) {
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
        {/* One short muted line; the full explanation is its title (F2h). */}
        <p
          className={styles.qNote}
          title={`${productLabel ?? 'Tanlangan mahsulot'} bo‘yicha ochiq hodisa yo‘q (${dataset.label}). ${
            items.length > 0 ? `Quyida ${scopeLabel} bo‘yicha eng yuqori ${items.length} tasi.` : 'Bu qamrovda ham ochiq hodisa yo‘q.'
          }`}
        >
          {productLabel ?? 'Tanlangan mahsulot'} bo‘yicha ochiq hodisa yo‘q ·{' '}
          {items.length > 0 ? `${scope === 'all' ? 'barcha shartnomalar' : 'ijtimoiy savat'} ko‘rsatilmoqda` : 'bu qamrovda ham yo‘q'}
        </p>
        {items.length > 0 && <Rows items={items} selected={selected} onSelect={select} mezon={mezon} />}
      </>
    )
  } else {
    body = <Rows items={own.data?.items ?? []} selected={selected} onSelect={select} mezon={mezon} />
  }

  return (
    <section className={styles.queue} aria-labelledby="monitoring-queue">
      <header className={styles.qHeader}>
        <div className={styles.qHeaderText}>
          <h2 id="monitoring-queue" className={styles.queueTitle}>
            Tekshiruv navbati
            {typeof count === 'number' && <span className={styles.qCount}>{count}</span>}
          </h2>
          <span className={styles.queueMetaLine}>
            {scopeLabel} · <DataClassBadge value={dataset.data_class} size="sm" />
            {demo && <Badge size="sm">Namuna maʼlumot</Badge>}
          </span>
          {!chosen && <span className={styles.qHint}>Dalilni ochish uchun hodisani tanlang.</span>}
        </div>
        {!chosen && <div className={styles.qMezon}>{mezon}</div>}
      </header>
      {body}
      <Link href={demo ? '/uzex?eval=1' : '/uzex'} className={styles.queueAll}>
        Barcha mahsulotlar
      </Link>
    </section>
  )
}

/** «maks», «min», or the price type's own label: the short name a change badge carries. */
function shortType(m: QueueEvent['members'][number]): string {
  return m.price_type === 'range_max' ? 'maks' : m.price_type === 'range_min' ? 'min' : m.price_type_label
}

function Rows({
  items,
  selected,
  onSelect,
  mezon,
}: {
  items: QueueEvent[]
  selected: string | null
  onSelect: (e: QueueEvent) => void
  mezon: ReactNode
}) {
  return (
    <ol className={styles.qList}>
      {items.map((e, index) => {
        const isSelected = e.event_key === selected
        // uzex.uz labels already name a single contract («… · shartnoma 424896»); only the others are added.
        const extra = e.contract_ids.filter((id) => !e.product_label.includes(id))
        return (
          <li
            key={e.event_key}
            className={styles.qItem}
            data-selected={isSelected || undefined}
            style={{ '--i': index } as CSSProperties}
          >
            <button type="button" className={styles.qCard} aria-pressed={isSelected} onClick={() => onSelect(e)}>
              <span className={styles.qTop}>
                <span className={styles.qEntity}>{e.entity_label}</span>
                {e.priority_tier !== 'none' && (
                  <Badge size="sm" tone={PRIORITY[e.priority_tier].tone}>
                    {PRIORITY[e.priority_tier].label}
                  </Badge>
                )}
              </span>
              <span className={styles.qProduct} title={e.product_label}>
                {e.product_label}
              </span>
              <span className={styles.qChips}>
                {extra.length > 0 && <span className={styles.chip}>shartnoma {extra.join(', ')}</span>}
                <span className={styles.chip}>
                  {formatDate(e.start_date)}–{formatDate(e.end_date)}
                </span>
              </span>
              <span className={styles.qMoves}>
                {e.members.map((m) => {
                  const direction = m.cumulative_pct > 0 ? 'up' : m.cumulative_pct < 0 ? 'down' : 'flat'
                  return (
                    <span key={m.episode_key} className={styles.qMove} data-direction={direction}>
                      {shortType(m)}
                      {direction !== 'flat' && <Icon name={direction === 'up' ? 'arrow-up' : 'arrow-down'} size={12} />}
                      {formatPercent(m.cumulative_pct, 2)}
                    </span>
                  )
                })}
                {e.unit_label && <span className={styles.qUnit}>{e.unit_label}</span>}
              </span>
            </button>
            {isSelected && <div className={styles.qMezonSelected}>{mezon}</div>}
          </li>
        )
      })}
    </ol>
  )
}
