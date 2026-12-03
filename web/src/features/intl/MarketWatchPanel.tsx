/**
 * Bozor kuzatuvi (directive 11 §8, row 11.WATCH): data's market read model (GET /observations/market-watch) with
 * its providers' cells, among them intl's benchmark deviation. Filters: search (local), registry, market and region
 * (sent to the server). Groups stay apart (observed, synthetic, demo), each with its data-class label; demo rows carry
 * the DemoBadge (decision 53). Every figure is the server's; the panel only filters and formats.
 */
import { useDeferredValue, useState } from 'react'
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
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { getJson, problemMessage } from '../../api/client'
import { MARKET_WATCH_PATH } from '../ticker/api'
import type { MarketWatchOut, MarketWatchQuery } from '../ticker/types'
import type { MarketWatchGroup, MarketWatchRow } from '../ticker/types'
import {
  DEFAULT_FILTERS,
  MARKET_OPTIONS,
  MARKET_TYPE_LABEL,
  REGISTRY_OPTIONS,
  type MarketChoice,
  type RegistryChoice,
  type WatchFilters,
  direction,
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

/** What the body needs from its host: the filters, the selection and what a row does. */
export interface MarketWatchBodyProps {
  filters: WatchFilters
  onFilters: (patch: Partial<WatchFilters>) => void
  /** Extra read-model parameters of the host (the terminal's data origin). */
  extraQuery?: MarketWatchQuery
  /** The product key of the selected row (highlighted). */
  selectedKey?: string | null
  /** The product key hovered in another view (highlighted lightly). */
  hoveredKey?: string | null
  onSelectRow?: (row: MarketWatchRow) => void
  onHoverRow?: (row: MarketWatchRow | null) => void
}

/** The panel's body, without a frame: the controls, the groups and the source line. */
export function MarketWatchBody({ filters, onFilters, extraQuery, ...rowProps }: MarketWatchBodyProps) {
  const search = useDeferredValue(filters.search)
  const query = useWatch({ ...watchQuery(filters), ...extraQuery })
  const set = onFilters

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
        <Groups groups={query.data.groups} search={search} {...rowProps} />
      )}
      {query.data && (
        <p className={styles.foot}>
          Snapshot {query.data.snapshot_id} · {query.data.method.method_id} · hisoblangan {formatDate(query.data.computed_at)}
        </p>
      )}
    </div>
  )
}

/**
 * The read model under the ticker's cache key (one request per view), keeping the previous rows on screen while a new
 * filter or selection is fetched, so the list never flashes empty.
 */
function useWatch(query: MarketWatchQuery) {
  return useQuery({
    queryKey: ['observations', 'market-watch', query],
    queryFn: () => getJson<MarketWatchOut>(MARKET_WATCH_PATH, { ...query }),
    staleTime: 60_000,
    placeholderData: keepPreviousData,
  })
}

/** The body with its own filters (a page outside the terminal): a row's product goes to `onSelectProduct`. */
export function MarketWatchView({ onSelectProduct }: MarketWatchViewProps) {
  const [filters, setFilters] = useState<WatchFilters>(DEFAULT_FILTERS)
  const [selected, setSelected] = useState<string | null>(null)
  return (
    <MarketWatchBody
      filters={filters}
      onFilters={(patch) => setFilters((f) => ({ ...f, ...patch }))}
      selectedKey={selected}
      onSelectRow={
        onSelectProduct
          ? (row) => {
              setSelected(row.product_key)
              onSelectProduct(row.product_id)
            }
          : undefined
      }
    />
  )
}

type RowProps = Pick<MarketWatchBodyProps, 'selectedKey' | 'hoveredKey' | 'onSelectRow' | 'onHoverRow'>

function Groups({ groups, search, ...rowProps }: { groups: MarketWatchGroup[]; search: string } & RowProps) {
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
          <div className={styles.groupHead} data-group={group.group}>
            <h3 className={styles.groupTitle}>{group.label}</h3>
            {group.data_classes.map((c) => (
              <DataClassBadge key={c} value={c} size="sm" />
            ))}
            {group.demo && <DemoBadge />}
          </div>
          <RowsTable rows={rows} {...rowProps} />
        </section>
      ))}
    </>
  )
}

function RowsTable({ rows, ...rowProps }: { rows: MarketWatchRow[] } & RowProps) {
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
            <Row key={row.row_id} row={row} benchmark={benchmark} {...rowProps} />
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Row({
  row,
  benchmark,
  selectedKey,
  hoveredKey,
  onSelectRow,
  onHoverRow,
}: { row: MarketWatchRow; benchmark: boolean } & RowProps) {
  const selected = selectedKey != null && selectedKey === row.product_key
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
    <tr
      className={selected ? styles.selected : hoveredKey === row.product_key ? styles.hovered : undefined}
      aria-current={selected ? 'true' : undefined}
      onMouseEnter={onHoverRow ? () => onHoverRow(row) : undefined}
      onMouseLeave={onHoverRow ? () => onHoverRow(null) : undefined}
    >
      <td>
        {onSelectRow ? (
          <Button variant="tertiary" size="sm" onPress={() => onSelectRow(row)}>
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
        {change ? (
          <span className={styles.change} data-direction={direction(change.pct)}>
            {formatPercent(change.pct)}
          </span>
        ) : (
          '—'
        )}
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
