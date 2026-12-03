/**
 * The signal page's summary band (directive 12 §3): who, which contract, which product, the two days compared and
 * the move of each bound on the later day, its label next to its percentage. Every figure is the server's: the
 * prices are the observations, the percentage is the point's own `change_pct` (relative to the observation before it).
 */
import { problemMessage } from '../../api/client'
import { Skeleton } from '../../design-system/components'
import { formatDate, formatPercent } from '../../lib/format'
import { formatPrice } from './matrixModel'
import { moveOn } from './seriesModel'
import styles from './SeriesPage.module.css'
import type { MatrixCell, SourcePage } from './types'

export interface BoundRow {
  priceType: string
  /** The price type's label from the dataset ("Maksimal narx"), never its code. */
  label: string
  points: readonly MatrixCell[] | undefined
  isPending: boolean
  error: unknown
}

function BoundMove({ row, day, unit, bandPrevious }: { row: BoundRow; day: string; unit: string; bandPrevious?: string }) {
  if (row.isPending) {
    return (
      <div role="status" aria-label={`${row.label} yuklanmoqda`}>
        <p className={styles.kLabel}>{row.label}</p>
        <Skeleton shape="text" width="8rem" />
      </div>
    )
  }
  if (row.error || !row.points) {
    return (
      <div>
        <p className={styles.kLabel}>{row.label}</p>
        <p className={styles.muted}>Qator yuklanmadi: {problemMessage(row.error)}</p>
      </div>
    )
  }
  const { point, previous } = moveOn(row.points, day)
  return (
    <div>
      <p className={styles.kLabel}>{row.label}</p>
      {point ? (
        <>
          <p className={styles.kValue}>{formatPercent(point.change_pct, 2)}</p>
          <p className={styles.muted}>
            {previous ? formatPrice(previous.price) : '–'} → {formatPrice(point.price, unit)}
            {/* A bound whose previous observation is another day than the band's says so. */}
            {previous && previous.date !== bandPrevious && <> (oldingi kuzatuv {formatDate(previous.date)})</>}
          </p>
        </>
      ) : (
        <p className={styles.muted}>{formatDate(day)} kuni kuzatuv yo‘q.</p>
      )}
    </div>
  )
}

export function SignalSummary({
  entityLabel,
  productLabel,
  unit,
  day,
  ownType,
  rows,
  sourcePages,
}: {
  entityLabel: string
  productLabel: string
  unit: string
  /** The day the page is about (focusDay). */
  day: string | undefined
  /** The page's own price type: its previous observation dates the band. */
  ownType: string
  /** The bounds in reading order (maximum, then minimum). */
  rows: readonly BoundRow[]
  /** The selected episode's source pages; undefined when no episode is selected. */
  sourcePages: readonly SourcePage[] | undefined
}) {
  const own = rows.find((r) => r.priceType === ownType)
  const previousDay = day && own?.points ? moveOn(own.points, day).previous?.date : undefined
  const contracts = [...new Set((sourcePages ?? []).map((p) => p.contract_id))]
  return (
    <section className={styles.analysis} aria-label="Harakat xulosasi">
      <dl className={styles.facts}>
        <div>
          <dt>Korxona</dt>
          <dd>{entityLabel}</dd>
        </div>
        <div>
          <dt>Shartnoma</dt>
          <dd>{contracts.length ? contracts.join(', ') : 'manbada ko‘rsatilmagan'}</dd>
        </div>
        <div>
          <dt>Tovar</dt>
          <dd>{productLabel || '–'}</dd>
        </div>
        <div>
          <dt>Sanalar</dt>
          <dd>{day ? `${previousDay ? formatDate(previousDay) : '–'} → ${formatDate(day)}` : '–'}</dd>
        </div>
      </dl>
      {day ? (
        <div className={styles.keyFigures}>
          {rows.map((row) => (
            <BoundMove key={row.priceType} row={row} day={day} unit={unit} bandPrevious={previousDay} />
          ))}
        </div>
      ) : (
        <p className={styles.muted}>Bu qatorda kuzatuv yo‘q.</p>
      )}
      <p className={styles.muted}>Har bir foiz — shu kunning o‘zidan oldingi kuzatuvga nisbatan o‘zgarishi.</p>
    </section>
  )
}
