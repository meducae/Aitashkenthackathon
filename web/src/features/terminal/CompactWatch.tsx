/**
 * The terminal's compact market watch: the essential goods' curated rows (the ticker's call), one line each with name,
 * price and the server's latest comparable change. Choosing a row selects its series for every panel; intl's full table
 * with filters folds underneath. Shared by /grafik and /issiqlik, so a narrow watch slot never clips a wide table.
 */
import { lazy, Suspense } from 'react'
import { problemMessage } from '../../api/client'
import { DemoBadge, Disclosure, ErrorState, Skeleton } from '../../design-system/components'
import { useTerminalState } from '../../workspace/terminal'
import { changeText, directionOf, latestChange, priceText, TICKER_REGISTRY, tickerGroups, useMarketWatch } from '../ticker/api'
import type { MarketWatchRow } from '../ticker/types'
import styles from './ChartsTerminal.module.css'
import { priceUnitText } from './model'

const TerminalMarketWatch = lazy(() => import('../intl/TerminalMarketWatch'))

export default function CompactWatch() {
  const [state, update] = useTerminalState()
  const marketQ = useMarketWatch({ registry: TICKER_REGISTRY, origin: state.origin === 'synthetic' ? 'synthetic' : 'observed' })
  const groups = marketQ.data?.groups ? tickerGroups(marketQ.data) : []
  const pick = (r: MarketWatchRow) =>
    update({
      product_id: r.product_id,
      product_key: r.product_key,
      dataset_id: r.dataset_id,
      price_type: r.price_type,
      origin: r.group === 'observed' ? null : 'synthetic',
    })

  return (
    <>
      {marketQ.isPending ? (
        <Skeleton shape="block" height="16rem" />
      ) : marketQ.isError ? (
        <ErrorState
          headingLevel={3}
          title="Bozor kuzatuvi yuklanmadi"
          description={problemMessage(marketQ.error)}
          onRetry={() => marketQ.refetch()}
          isRetrying={marketQ.isFetching}
        />
      ) : groups.length === 0 ? (
        <p className={styles.muted}>Joriy snapshotda muhim tovarlar narxi yo‘q.</p>
      ) : (
        groups.map((g) => (
          <section key={g.group.group} aria-label={g.group.label}>
            <h3 className={styles.watchGroup}>
              {g.group.label}
              {g.group.demo && <DemoBadge />}
            </h3>
            <ul className={styles.watch} aria-label={`${g.group.label}: narxlar`}>
              {g.rows.map((r) => (
                <WatchRow
                  key={r.row_id}
                  row={r}
                  current={r.product_key === state.product_key && r.dataset_id === state.dataset_id}
                  onSelect={pick}
                />
              ))}
            </ul>
          </section>
        ))
      )}
      <Disclosure title="Batafsil jadval va filtrlar" headingLevel={3}>
        <Suspense fallback={<Skeleton shape="block" height="16rem" />}>
          <TerminalMarketWatch />
        </Suspense>
      </Disclosure>
    </>
  )
}

function WatchRow({ row, current, onSelect }: { row: MarketWatchRow; current: boolean; onSelect: (r: MarketWatchRow) => void }) {
  const change = latestChange(row)
  const direction = change ? directionOf(change) : null
  return (
    <li>
      <button
        type="button"
        className={styles.watchQuote}
        aria-current={current || undefined}
        data-current={current || undefined}
        onClick={() => !current && onSelect(row)}
        title={[row.product_label, row.spec_label ?? row.source_label, row.dataset_label, row.price_type_label].filter(Boolean).join(' · ')}
      >
        {/* What tells rows of one product apart (a contract, a seller's specification), and the unit as the API gives
            it, never derived (narx06 W1, W3). */}
        <span className={styles.watchLabel}>
          <span className={styles.watchName}>{row.product_label}</span>
          {(row.spec_label ?? row.source_label) && <span className={styles.watchSpec}>{row.spec_label ?? row.source_label}</span>}
        </span>
        <span className={styles.watchPrice}>
          {priceText(row.latest)} <span className={styles.watchUnit}>{priceUnitText(row)}</span>
        </span>
        {change && direction ? (
          <span className={styles.change} data-direction={direction}>
            {changeText(change)}
          </span>
        ) : (
          <span className={styles.quoteMeta}>–</span>
        )}
      </button>
    </li>
  )
}
