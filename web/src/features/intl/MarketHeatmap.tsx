/**
 * Bozor issiqlik xaritasi (directive 09 §15, directive 11 §12): one equal tile per product of data's market read model
 * (GET /observations/market-watch, the watch panel's cache). Tiles are never sized by a weight: none is defensible.
 * Colour: the direction of the server's first comparable change, green for a rise and red for a fall, its depth relative
 * to the largest change on screen; neutral when no change is comparable. The sign is printed, never colour alone.
 * Groups stay apart with their data-class labels; synthetic demo rows are never requested (model.watchQuery). A tile
 * opens /grafik with its product. The framed default is the /monitoring panel; `MarketHeatmapBody` is the unframed
 * body for a host's own slot, with the request and an optional note (TerminalMarketHeatmap, the /issiqlik canvas).
 */
import { Link } from 'react-router'
import { problemMessage } from '../../api/client'
import { DemoBadge, EmptyState, ErrorState, Skeleton } from '../../design-system/components'
import { Panel } from '../../design-system/layout'
import { formatDate } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import type { MarketWatchQuery, MarketWatchRow } from '../ticker/types'
import { useWatch } from './api'
import { DEFAULT_FILTERS, direction, firstChange, formatChange, heatStep, oneRowPerProduct, tileHref, watchQuery } from './model'
import styles from './MarketHeatmap.module.css'

export interface MarketHeatmapProps {
  /** The read-model request; by default the watch panel's default filters (essential goods, national, observed). */
  query?: MarketWatchQuery
  /** One line above the tiles, e.g. why the map stays on observed prices. */
  note?: string
}

/** The tiles without a frame, for a host's own slot. */
export function MarketHeatmapBody({ query: request, note }: MarketHeatmapProps) {
  const query = useWatch(request ?? watchQuery(DEFAULT_FILTERS))
  return (
    <div>
      {note && <p className={styles.note}>{note}</p>}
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
    </div>
  )
}

/** The framed panel of the /monitoring grid. */
export default function MarketHeatmap(props: MarketHeatmapProps) {
  return (
    <Panel title="Bozor issiqlik xaritasi" meta="Har bir tovar bitta teng katak: rang oxirgi o‘zgarish yo‘nalishi va kuchi">
      <MarketHeatmapBody {...props} />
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
        aria-label={`${row.product_label}: ${change ? `${formatChange(change.pct)} ${change.label}` : 'o‘zgarish hisoblanmagan'}, ${formatDate(row.latest.period)}`}
      >
        <span className={styles.name}>{row.product_label}</span>
        <span className={styles.pct}>{change ? formatChange(change.pct) : '—'}</span>
        <span className={styles.period}>
          {change ? `${change.label} · ` : ''}
          {formatDate(row.latest.period)}
        </span>
      </Link>
    </li>
  )
}
