/**
 * Exchange movers (directive 12 §5.2; F2c item 2): the contracts that moved most, ranked by surveillance on one
 * comparable window, the dataset's last two trading days (GET /surveillance/movers). The window is stated, every row
 * names its seller, contract, price type and unit, and the rows left out (no observation on one of the two days) or held
 * back by the data-quality guard are counted, never ranked. A row opens that contract's series.
 */
import { problemMessage } from '../../api/client'
import type { components } from '../../api/generated/openapi'
import { ErrorState, Link, Skeleton } from '../../design-system/components'
import { formatDate, formatDecimalString, formatPercent } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import type { SurveillanceDataset } from '../uzex/types'
import { useSurveillanceMovers } from './api'
import { moverHref, SCOPE_LABEL, type SurveillanceScope } from './model'
import styles from './MonitoringPage.module.css'

type MoverRow = components['schemas']['MoverRow']

const SHOWN = 5

export function ExchangeMovers({ dataset, demo, scope }: { dataset: SurveillanceDataset; demo: boolean; scope: SurveillanceScope }) {
  const moversQ = useSurveillanceMovers({ dataset_id: dataset.dataset_id, scope, limit: SHOWN })
  const data = moversQ.data
  let body
  if (moversQ.isPending) {
    body = (
      <div role="status" aria-label="Birja reytingi yuklanmoqda">
        <Skeleton shape="text" lines={4} />
      </div>
    )
  } else if (moversQ.isError || !data) {
    body = (
      <ErrorState
        headingLevel={3}
        title="Birja reytingi yuklanmadi"
        description={problemMessage(moversQ.error)}
        onRetry={() => moversQ.refetch()}
        isRetrying={moversQ.isFetching}
      />
    )
  } else if (!data.window.from_date || !data.window.to_date) {
    body = <p className={styles.queueNote}>Ikki savdo kuni topilmadi: solishtiriladigan oyna yo‘q, reyting tuzilmadi.</p>
  } else {
    body = (
      <>
        <p className={styles.queueNote}>
          {data.window.basis}: {formatDate(data.window.from_date)}–{formatDate(data.window.to_date)} · {data.ranked} ta qator
          solishtirildi
          {data.left_out > 0 ? ` · ${data.left_out} tasida ikki kunning biri yo‘q` : ''}
          {data.guarded > 0 ? ` · ${data.guarded} tasi sifat nazorati sababli chiqarildi` : ''}
        </p>
        <div className={styles.moversColumns}>
          <MoverList title="Eng ko‘p oshgan" rows={data.rises} dataset={dataset} demo={demo} />
          <MoverList title="Eng ko‘p tushgan" rows={data.falls} dataset={dataset} demo={demo} />
        </div>
      </>
    )
  }
  return (
    <section className={styles.queue} aria-labelledby="exchange-movers">
      <header className={styles.queueHead}>
        <h3 id="exchange-movers" className={styles.queueTitle}>
          Birja shartnomalari: eng katta o‘zgarishlar
        </h3>
        <span className={styles.queueMetaLine}>
          {SCOPE_LABEL[scope]} · {dataset.label} · <DataClassBadge value={dataset.data_class} size="sm" />
        </span>
      </header>
      {body}
    </section>
  )
}

function MoverList({ title, rows, dataset, demo }: { title: string; rows: MoverRow[]; dataset: SurveillanceDataset; demo: boolean }) {
  return (
    <div className={styles.moversColumn}>
      <h4 className={styles.queueSubhead}>{title}</h4>
      {rows.length === 0 ? (
        <p className={styles.queueNote}>Bu oynada yo‘q.</p>
      ) : (
        <ol className={styles.queueList}>
          {rows.map((r) => {
            // uzex.uz labels already name a single contract; only the others are added.
            const extra = r.contract_ids.filter((id) => !r.product_label.includes(id))
            const direction = r.pct > 0 ? 'up' : r.pct < 0 ? 'down' : 'flat'
            return (
              <li key={`${r.series_key}|${r.price_type}`} className={styles.queueItem}>
                <Link href={moverHref(r, dataset.dataset_id, demo)} className={styles.queueEntity}>
                  {r.entity_label}
                </Link>
                <span className={styles.queueMeta}>
                  {[r.product_label, extra.length ? `shartnoma ${extra.join(', ')}` : null, r.price_type_label].filter(Boolean).join(' · ')}
                </span>
                <span className={styles.queueFigures}>
                  {formatDecimalString(r.from_price, 0)} → {formatDecimalString(r.to_price, 0)} {r.unit_label} ·{' '}
                  <span className={styles.observationChange} data-direction={direction}>
                    {formatPercent(r.pct, 2)}
                  </span>{' '}
                  · {formatDate(r.from_date)}–{formatDate(r.to_date)}
                </span>
              </li>
            )
          })}
        </ol>
      )}
    </div>
  )
}
