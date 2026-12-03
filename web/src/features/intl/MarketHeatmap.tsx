/**
 * Bozor issiqlik xaritasi (directive 09 §15, directive 11 §12): one equal tile per product of data's market read model
 * (GET /observations/market-watch, the watch panel's cache). Tiles are never sized by a weight: none is defensible.
 * Colour: the direction of the server's first comparable change, green for a rise and red for a fall, its depth relative
 * to the largest change on screen; neutral when no change is comparable. The sign is printed, never colour alone.
 * Groups stay apart (observed, synthetic, demo) with their data-class labels. A tile opens /grafik with its product.
 */
import { Link } from 'react-router'
import { problemMessage } from '../../api/client'
import { DemoBadge, EmptyState, ErrorState, Skeleton } from '../../design-system/components'
import { Panel } from '../../design-system/layout'
import { formatDate, formatPercent } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import type { MarketWatchRow } from '../ticker/types'
import { useWatch } from './api'
import { DEFAULT_FILTERS, direction, firstChange, heatStep, oneRowPerProduct, tileHref, watchQuery } from './model'
import styles from './MarketHeatmap.module.css'

export default function MarketHeatmap() {
  const query = useWatch(watchQuery(DEFAULT_FILTERS))
  return (
    <Panel title="Bozor issiqlik xaritasi" meta="Har bir tovar bitta teng katak: rang oxirgi o‘zgarish yo‘nalishi va kuchi">
      {query.isPending ? (
        <Skeleton shape="block" height="10rem" />
      ) : query.isError ? (
        <ErrorState
          title="Issiqlik xaritasi ochilmadi"
          description={problemMessage(query.error)}
          onRetry={() => void query.refetch()}
          isRetrying={query.isFetching}
        />
      ) : query.data.groups.every((g) => g.rows.length === 0) ? (
        <EmptyState icon="grid" title="Tovar qatori yo‘q" description="Joriy snapshotda muhim tovarlar bo‘yicha qator yo‘q." />
      ) : (
        query.data.groups
          .filter((g) => g.rows.length > 0)
          .map((group) => {
            const tiles = oneRowPerProduct(group.rows)
            const changes = tiles.map((r) => firstChange(r)?.pct ?? 0)
            const maxAbs = Math.max(0, ...changes.map(Math.abs))
            return (
              <section key={group.group} className={styles.group} aria-label={group.label}>
                <div className={styles.groupHead}>
                  <h3 className={styles.groupTitle}>{group.label}</h3>
                  {group.data_classes.map((c) => (
                    <DataClassBadge key={c} value={c} size="sm" />
                  ))}
                  {group.demo && <DemoBadge />}
                </div>
                <ul className={styles.grid}>
                  {tiles.map((row) => (
                    <Tile key={row.row_id} row={row} maxAbs={maxAbs} />
                  ))}
                </ul>
              </section>
            )
          })
      )}
    </Panel>
  )
}

function Tile({ row, maxAbs }: { row: MarketWatchRow; maxAbs: number }) {
  const change = firstChange(row)
  const dir = change ? direction(change.pct) : 'flat'
  const step = change ? heatStep(change.pct, maxAbs) : 0
  return (
    <li>
      <Link
        to={tileHref(row)}
        className={styles.tile}
        data-direction={dir}
        data-step={step}
        aria-label={`${row.product_label}: ${change ? `${formatPercent(change.pct)} ${change.label}` : 'o‘zgarish hisoblanmagan'}, ${formatDate(row.latest.period)}`}
      >
        <span className={styles.name}>{row.product_label}</span>
        <span className={styles.pct}>{change ? formatPercent(change.pct) : '—'}</span>
        <span className={styles.period}>
          {change ? `${change.label} · ` : ''}
          {formatDate(row.latest.period)}
        </span>
      </Link>
    </li>
  )
}
