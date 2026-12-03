/**
 * Bozor kuzatuvi (directive 11 §8, row 11.WATCH): data's market read model (GET /observations/market-watch) with
 * its providers' cells, among them intl's benchmark deviation. Filters: search (local), registry, market and region
 * (sent to the server). Groups stay apart (observed, synthetic, demo), each with its data-class label; demo rows carry
 * the DemoBadge (decision 53). Every figure is the server's; the panel only filters and formats.
 */
import { useDeferredValue, useState } from 'react'
import { problemMessage } from '../../api/client'
import {
  Button,
  DemoBadge,
  EmptyState,
  ErrorState,
  Select,
  Skeleton,
  TextField,
} from '../../design-system/components'
import { Panel } from '../../design-system/layout'
import { formatDate, formatDecimalString, formatPercent } from '../../lib/format'
import { UZBEKISTAN_REGIONS, regionBySoato } from '../local/regions'
import { DataClassBadge } from '../shared/DataClassBadge'
import { useMarketWatch } from '../ticker/api'
import type { MarketWatchGroup, MarketWatchRow } from '../ticker/types'
import {
  DEFAULT_FILTERS,
  MARKET_OPTIONS,
  MARKET_TYPE_LABEL,
  REGISTRY_OPTIONS,
  type MarketChoice,
  type RegistryChoice,
  type WatchFilters,
  firstChange,
  hasBenchmark,
  matchesSearch,
  watchQuery,
} from './model'
import styles from './MarketWatchPanel.module.css'

const NATIONAL = 'national'
const REGION_OPTIONS = [
  { id: NATIONAL, label: 'Respublika' },
  ...UZBEKISTAN_REGIONS.map((r) => ({ id: r.soato, label: r.label })),
]

export interface MarketWatchViewProps {
  /** Called with a row's registry product id when its product is chosen (the terminal's product_id key). */
  onSelectProduct?: (productId: string) => void
}

/** The panel's body, without a frame: for the terminal's watch slot. */
export function MarketWatchView({ onSelectProduct }: MarketWatchViewProps) {
  const [filters, setFilters] = useState<WatchFilters>(DEFAULT_FILTERS)
  const search = useDeferredValue(filters.search)
  const query = useMarketWatch(watchQuery(filters))
  const set = (patch: Partial<WatchFilters>) => setFilters((f) => ({ ...f, ...patch }))

  return (
    <div>
      <div className={styles.controls}>
        <TextField
          label="Qidiruv"
          placeholder="Tovar nomi"
          value={filters.search}
          onChange={(search) => set({ search })}
          className={styles.control}
        />
        <Select
          label="Reyestr"
          options={REGISTRY_OPTIONS}
          selectedKey={filters.registry}
          onSelectionChange={(k) => k !== null && set({ registry: String(k) as RegistryChoice })}
          className={styles.control}
        />
        <Select
          label="Bozor"
          options={MARKET_OPTIONS}
          selectedKey={filters.market}
          onSelectionChange={(k) => k !== null && set({ market: String(k) as MarketChoice })}
          className={styles.control}
        />
        <Select
          label="Hudud"
          options={REGION_OPTIONS}
          selectedKey={filters.region || NATIONAL}
          onSelectionChange={(k) => k !== null && set({ region: String(k) === NATIONAL ? '' : String(k) })}
          className={styles.control}
        />
      </div>

      {query.isPending ? (
        <Skeleton shape="block" height="12rem" />
      ) : query.isError ? (
        <ErrorState
          title="Bozor kuzatuvi ochilmadi"
          description={problemMessage(query.error)}
          onRetry={() => void query.refetch()}
          isRetrying={query.isFetching}
        />
      ) : (
        <Groups groups={query.data.groups} search={search} onSelectProduct={onSelectProduct} />
      )}
      {query.data && (
        <p className={styles.foot}>
          Snapshot {query.data.snapshot_id} · {query.data.method.method_id} · hisoblangan {formatDate(query.data.computed_at)}
        </p>
      )}
    </div>
  )
}

function Groups({
  groups,
  search,
  onSelectProduct,
}: {
  groups: MarketWatchGroup[]
  search: string
  onSelectProduct?: (productId: string) => void
}) {
  const shown = groups
    .map((group) => ({ group, rows: group.rows.filter((r) => matchesSearch(r, search)) }))
    .filter((g) => g.rows.length > 0)
  if (shown.length === 0) {
    return (
      <EmptyState
        icon="search"
        title="Mos qator topilmadi"
        description="Tanlangan reyestr, bozor, hudud va qidiruvga mos tovar qatori yo‘q. Filtrni kengaytirib ko‘ring."
      />
    )
  }
  return (
    <>
      {shown.map(({ group, rows }) => (
        <section key={group.group} className={styles.group} aria-label={group.label}>
          <div className={styles.groupHead}>
            <h3 className={styles.groupTitle}>{group.label}</h3>
            {group.data_classes.map((c) => (
              <DataClassBadge key={c} value={c} size="sm" />
            ))}
            {group.demo && <DemoBadge />}
          </div>
          <RowsTable rows={rows} onSelectProduct={onSelectProduct} />
        </section>
      ))}
    </>
  )
}

function RowsTable({ rows, onSelectProduct }: { rows: MarketWatchRow[]; onSelectProduct?: (productId: string) => void }) {
  const benchmark = hasBenchmark(rows)
  return (
    <div className={styles.scroll}>
      <table className={styles.table}>
        <thead>
          <tr>
            <th scope="col">Tovar</th>
            <th scope="col">Bozor</th>
            <th scope="col">Hudud</th>
            <th scope="col" className={styles.num}>
              Narx
            </th>
            <th scope="col" className={styles.num}>
              O‘zgarish
            </th>
            {benchmark && (
              <th scope="col" className={styles.num}>
                Xalqaro farq
              </th>
            )}
            <th scope="col">Manba</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <Row key={row.row_id} row={row} benchmark={benchmark} onSelectProduct={onSelectProduct} />
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Row({
  row,
  benchmark,
  onSelectProduct,
}: {
  row: MarketWatchRow
  benchmark: boolean
  onSelectProduct?: (productId: string) => void
}) {
  const change = firstChange(row)
  const place = row.geography === 'national' || !row.region ? 'Respublika' : (regionBySoato(row.region)?.label ?? row.region)
  const latest = row.latest
  const price =
    latest.value != null
      ? formatDecimalString(latest.value)
      : latest.value_min != null && latest.value_max != null
        ? `${formatDecimalString(latest.value_min)} – ${formatDecimalString(latest.value_max)}`
        : '—'
  const b = row.benchmark
  return (
    <tr>
      <td>
        {onSelectProduct ? (
          <Button variant="tertiary" size="sm" onPress={() => onSelectProduct(row.product_id)}>
            {row.product_label}
          </Button>
        ) : (
          row.product_label
        )}
        {row.spec_label && <span className={styles.sub}>{row.spec_label}</span>}
      </td>
      <td>
        {MARKET_TYPE_LABEL[row.market_type]}
        <span className={styles.sub}>{row.price_type_label}</span>
      </td>
      <td>{place}</td>
      <td className={styles.num}>
        {price}
        <span className={styles.sub}>
          {row.price_unit_label ?? row.currency} · {formatDate(latest.period)}
        </span>
      </td>
      <td className={styles.num}>
        {change ? formatPercent(change.pct) : '—'}
        {change && <span className={styles.sub}>{change.label}</span>}
      </td>
      {benchmark && (
        <td className={styles.num} title={b?.note ?? undefined}>
          {b && b.deviation_pct !== null && b.deviation_pct !== undefined ? formatPercent(b.deviation_pct) : '—'}
          {b && <span className={styles.sub}>{b.label}</span>}
        </td>
      )}
      <td>
        <DataClassBadge value={row.data_class} size="sm" />
        <span className={styles.sub}>{row.dataset_label}</span>
      </td>
    </tr>
  )
}

/** The framed panel, for a page grid (the monitoring page until the terminal route is mounted). */
export default function MarketWatchPanel(props: MarketWatchViewProps) {
  return (
    <Panel
      title="Bozor kuzatuvi"
      meta="Muhim tovarlar narxi, o‘zgarishi va xalqaro farq: guruhlar alohida, har biri o‘z ma’lumot sinfi bilan"
    >
      <MarketWatchView {...props} />
    </Panel>
  )
}
