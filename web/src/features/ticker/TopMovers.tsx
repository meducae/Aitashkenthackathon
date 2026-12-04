/**
 * Top movers (directive 11 §9, the user's order of 2026-12-03): the largest comparable rises and falls in the market read
 * model, in the market's up and down colours. Every change is the server's (decision 66); this view only ranks them.
 * Observed rows come first; a synthetic or demo group is labelled and never ranked together with observed rows.
 *
 * Two mounts: `TerminalTopMovers` follows and writes the terminal state (/grafik); `MonitoringTopMovers` reads the
 * curated default and links into the terminal, because /monitoring keeps URL keys of its own.
 */
import { useMemo } from 'react'
import { Link } from 'react-router'
import { formatDate } from '../../lib/format'
import { useTerminalState } from '../../workspace/terminal'
import {
  changeText,
  directionOf,
  intervalText,
  priceText,
  TICKER_REGISTRY,
  tickerGroups,
  tickerQuery,
  unitText,
  useMarketWatch,
  type TickerGroup,
} from './api'
import { rankMovers, type Mover } from './movers'
import styles from './TopMovers.module.css'
import type { MarketWatchQuery } from './types'

/** The group the strip ranks: observed if present, else the first one (labelled by the view). */
function pickGroup(groups: TickerGroup[]): TickerGroup | null {
  return groups.find((g) => g.group.group === 'observed') ?? groups[0] ?? null
}

function MoverBody({ m }: { m: Mover }) {
  const dir = directionOf(m.change)
  return (
    <>
      <span className={styles.name}>{m.row.product_label}</span>
      <span className={styles.price}>
        {priceText(m.row.latest)} <span className={styles.unit}>{unitText(m.row)}</span>
      </span>
      <span className={styles.change} data-direction={dir ?? undefined}>
        <span aria-hidden="true">{dir === 'up' ? '▲' : dir === 'down' ? '▼' : '•'}</span> {changeText(m.change)}
      </span>
      <span className={styles.interval}>{intervalText(m.change)}</span>
    </>
  )
}

interface ViewProps {
  query: MarketWatchQuery
  datasetId?: string | null
  renderItem: (m: Mover) => React.ReactNode
}

function TopMoversView({ query, datasetId, renderItem }: ViewProps) {
  const watch = useMarketWatch(query)
  if (watch.isPending) return <div className={styles.strip} aria-busy="true" aria-label="Eng ko‘p o‘zgarganlar yuklanmoqda" />
  // The ticker beside it states the read model's errors; a body without groups is not a market watch.
  if (watch.isError || !Array.isArray(watch.data?.groups)) return null
  const group = pickGroup(tickerGroups(watch.data, datasetId))
  const ranked = group ? rankMovers(group.rows) : { rises: [], falls: [], window: null, leftOut: 0 }
  if (!group || (!ranked.rises.length && !ranked.falls.length)) {
    return <p className={styles.empty}>Tanlangan doirada taqqoslanadigan narx o‘zgarishi yo‘q.</p>
  }
  const observed = group.group.group === 'observed'
  return (
    <section className={styles.strip} aria-label="Eng ko‘p o‘zgarganlar">
      {!observed && <p className={styles.groupNote}>{group.group.label}</p>}
      {ranked.window && (
        // One window for every ranked change (narx06 W2); rows measured over another one are counted, not ranked.
        <p className={styles.groupNote}>
          {ranked.window.from ? `${formatDate(ranked.window.from)}–${formatDate(ranked.window.to)}` : formatDate(ranked.window.to)} oralig‘idagi
          o‘zgarishlar
          {ranked.leftOut > 0 ? ` · boshqa oraliqdagi ${ranked.leftOut} ta qator reytingga kiritilmadi` : ''}
        </p>
      )}
      {(
        [
          ['up', 'Eng ko‘p oshgan', ranked.rises],
          ['down', 'Eng ko‘p tushgan', ranked.falls],
        ] as const
      ).map(([dir, title, list]) =>
        list.length ? (
          <div key={dir} className={styles.side} data-direction={dir}>
            <h3 className={styles.title}>{title}</h3>
            <ul className={styles.list}>
              {list.map((m) => (
                <li key={m.row.row_id}>{renderItem(m)}</li>
              ))}
            </ul>
          </div>
        ) : null,
      )}
    </section>
  )
}

/** /grafik: ranks the terminal's selection scope; a click selects the product in the terminal state. */
export default function TerminalTopMovers() {
  const [state, update] = useTerminalState()
  const query = useMemo(() => tickerQuery(state), [state])
  return (
    <TopMoversView
      query={query}
      datasetId={state.dataset_id}
      renderItem={(m) => (
        <button
          type="button"
          className={styles.item}
          aria-current={state.product_key === m.row.product_key || undefined}
          onClick={() =>
            update({
              product_id: m.row.product_id,
              product_key: m.row.product_key,
              dataset_id: m.row.dataset_id,
              price_type: m.row.price_type,
            })
          }
        >
          <MoverBody m={m} />
        </button>
      )}
    />
  )
}

const MONITORING_QUERY: MarketWatchQuery = { registry: TICKER_REGISTRY }

/** /monitoring: the curated default's movers, each a link into the price terminal. */
export function MonitoringTopMovers() {
  return (
    <TopMoversView
      query={MONITORING_QUERY}
      renderItem={(m) => (
        <Link
          className={styles.item}
          to={`/grafik?${new URLSearchParams({
            product_id: m.row.product_id,
            product_key: m.row.product_key,
            dataset_id: m.row.dataset_id,
            price_type: m.row.price_type,
          }).toString()}`}
        >
          <MoverBody m={m} />
        </Link>
      )}
    />
  )
}
