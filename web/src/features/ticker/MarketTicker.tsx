import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { problemMessage } from '../../api/client'
import { Badge, Button, DemoBadge, IconButton, Skeleton, VisuallyHidden } from '../../design-system/components'
import { Icon } from '../../design-system/icons/Icon'
import { prefersReducedMotion, useReducedMotion } from '../../design-system/motion'
import { useTerminalState } from '../../workspace/terminal'
import {
  changeText,
  dateText,
  describeRow,
  directionOf,
  FREQ_LABEL,
  FRESHNESS_LABEL,
  intervalText,
  isStale,
  latestChange,
  MARKET_LABEL,
  priceText,
  sparkShapes,
  specOf,
  TICKER_REGISTRY,
  tickerGroups,
  tickerQuery,
  unitText,
  useMarketWatch,
  type Direction,
  type TickerGroup,
} from './api'
import styles from './MarketTicker.module.css'
import type { MarketWatchOut, MarketWatchPoint, MarketWatchQuery, MarketWatchRow } from './types'

/** The terminal state's product selection (decision 62), as far as the ticker reads it. */
export interface TickerSelection {
  product_id?: string | null
  product_key?: string | null
}

const LABEL = 'Bozor tikeri'

/**
 * The market ticker (directive 11 §8): the latest observed price of each monitored product from data's market read
 * model, with its unit, the latest comparable change and the two observations it compares, the observation date and
 * frequency, a sparkline where there is history, the market type and the source's status. Observed, synthetic and demo
 * rows stay in separate labelled groups. Scrolled by hand or with the arrows, never by itself; an item's price
 * transitions only when its latest observations change (`latest.ref`), never for a reload or a new snapshot.
 */
export function MarketTicker() {
  const [state, update] = useTerminalState()
  const query = useMemo(() => tickerQuery(state), [state])
  return (
    <TickerOver
      query={query}
      selected={state}
      // Selecting an item selects its product everywhere: the chart, the map and the watch follow (decision 62).
      onSelect={(row) => update({ product_id: row.product_id, product_key: row.product_key })}
    />
  )
}

const DEFAULT_QUERY: MarketWatchQuery = { registry: TICKER_REGISTRY }

/**
 * The ticker outside the terminal (the monitoring page): the curated default, read only. It neither reads nor writes
 * the terminal state, so the page's own query keys (product, dataset, eval) are never rewritten as legacy keys.
 */
/** Where the strip sits: in the page, or in the shell's top bar (/monitoring, the user's order), one compact line. */
export type TickerPlacement = 'page' | 'topbar'

export function MarketTickerStandalone({ placement = 'page' }: { placement?: TickerPlacement }) {
  return <TickerOver query={DEFAULT_QUERY} placement={placement} />
}

function TickerOver({
  query,
  selected,
  onSelect,
  placement = 'page',
}: {
  query: MarketWatchQuery
  selected?: TickerSelection
  onSelect?: (row: MarketWatchRow) => void
  placement?: TickerPlacement
}) {
  const q = useMarketWatch(query)
  if (q.isPending) {
    return (
      <section className={styles.ticker} aria-label={LABEL} aria-busy="true" data-placement={placement}>
        <div className={styles.track}>
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} width="12rem" height="2.75rem" shape="block" />
          ))}
        </div>
      </section>
    )
  }
  if (q.isError) {
    return (
      <section className={styles.ticker} aria-label={LABEL}>
        <p className={styles.message} role="alert">
          <Icon name="warning" size={16} />
          Bozor narxlari yuklanmadi: {problemMessage(q.error)}
          <Button variant="tertiary" size="sm" onPress={() => q.refetch()} isDisabled={q.isFetching}>
            Qayta urinish
          </Button>
        </p>
      </section>
    )
  }
  return (
    <MarketTickerView
      placement={placement}
      data={q.data}
      datasetId={query.dataset_id}
      selected={selected}
      onSelect={onSelect}
    />
  )
}

export interface MarketTickerViewProps {
  data: MarketWatchOut
  datasetId?: string | null
  selected?: TickerSelection
  onSelect?: (row: MarketWatchRow) => void
  placement?: TickerPlacement
}

/** The ticker over one read-model response. */
export function MarketTickerView({ data, datasetId, selected, onSelect, placement = 'page' }: MarketTickerViewProps) {
  const groups = useMemo(() => tickerGroups(data, datasetId), [data, datasetId])
  const fresh = useNewObservations(data)
  const track = useRef<HTMLDivElement>(null)
  const [edges, setEdges] = useState({ start: true, end: true })

  const measure = useCallback(() => {
    const el = track.current
    if (!el) return
    setEdges({ start: el.scrollLeft <= 1, end: el.scrollLeft + el.clientWidth >= el.scrollWidth - 1 })
  }, [])
  useEffect(() => {
    measure()
    const el = track.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    return () => observer.disconnect()
  }, [measure, groups])

  const scroll = (direction: 1 | -1) => {
    const el = track.current
    if (el) el.scrollBy({ left: direction * el.clientWidth * 0.8, behavior: prefersReducedMotion() ? 'auto' : 'smooth' })
  }

  const showGroupLabels = groups.length > 1 || groups.some((g) => g.group.group !== 'observed')
  const empty = groups.length === 0 && data.unavailable.length === 0

  // The strip moves on its own (the user's order): a seamless loop of two identical copies, the second hidden from
  // assistive technology and the keyboard. It pauses on hover, on focus inside and with its button (WCAG 2.2.2);
  // under reduced motion the strip stays still with its arrows, as before.
  const reduced = useReducedMotion()
  const [paused, setPaused] = useState(false)
  const loop = useRef<HTMLDivElement>(null)
  const [duration, setDuration] = useState(60)
  useEffect(() => {
    const el = loop.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(() => setDuration(Math.max(20, Math.round(el.scrollWidth / MARQUEE_PX_PER_S))))
    observer.observe(el)
    return () => observer.disconnect()
  }, [groups, reduced])

  const items = (
    <>
      {groups.map((g) => (
        <Group key={g.group.group} entry={g} showLabel={showGroupLabels}>
          {g.rows.map((row) => (
            <TickerItem key={row.row_id} row={row} isNew={fresh.has(row.row_id)} isSelected={isSelected(row, selected)} onSelect={onSelect} />
          ))}
        </Group>
      ))}
      {data.unavailable.length > 0 && (
        <div className={styles.group} role="group" aria-label="Narx yo‘q">
          <ul className={styles.list}>
            {data.unavailable.map((gap) => (
              <li key={gap.product_id} className={styles.gap} title={gap.reason}>
                <span className={styles.product}>{gap.product_label}</span>
                <span className={styles.meta}>narx yo‘q</span>
                <VisuallyHidden>: {gap.reason}</VisuallyHidden>
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  )

  if (!reduced && !empty) {
    return (
      <section className={styles.ticker} aria-label={LABEL} data-marquee="" data-placement={placement}>
        <div className={styles.viewport}>
          <div className={styles.marquee} data-paused={paused || undefined} style={{ '--marquee-duration': `${duration}s` } as CSSProperties}>
            <div ref={loop} className={styles.copy}>
              {items}
            </div>
            <div className={styles.copy} aria-hidden="true" inert>
              {items}
            </div>
          </div>
        </div>
        <IconButton
          label={paused ? 'Lentani davom ettirish' : 'Lentani to‘xtatish'}
          icon={paused ? 'play' : 'pause'}
          size="sm"
          aria-pressed={paused}
          onPress={() => setPaused(!paused)}
        />
      </section>
    )
  }

  return (
    <section className={styles.ticker} aria-label={LABEL} data-placement={placement}>
      <IconButton label="Oldingi mahsulotlar" icon="chevron-left" size="sm" isDisabled={edges.start} onPress={() => scroll(-1)} />
      <div ref={track} className={styles.track} onScroll={measure}>
        {empty && <p className={styles.message}>Tanlangan doirada kuzatilgan narx yo‘q.</p>}
        {items}
      </div>
      <IconButton label="Keyingi mahsulotlar" icon="chevron-right" size="sm" isDisabled={edges.end} onPress={() => scroll(1)} />
    </section>
  )
}

function isSelected(row: MarketWatchRow, selected?: TickerSelection): boolean {
  if (!selected?.product_id || selected.product_id !== row.product_id) return false
  return !selected.product_key || selected.product_key === row.product_key
}

/**
 * Rows whose latest observations changed since the response this ticker showed before (`latest.ref`). Empty on the
 * first response, for rows it had not shown, and for a new snapshot that carries the same observations.
 */
function useNewObservations(data: MarketWatchOut): ReadonlySet<string> {
  const [seen, setSeen] = useState(() => ({ data, refs: refsOf(data), fresh: new Set<string>() as ReadonlySet<string> }))
  if (seen.data === data) return seen.fresh
  const fresh = new Set<string>()
  for (const g of data.groups) {
    for (const r of g.rows) {
      const before = seen.refs.get(r.row_id)
      if (before !== undefined && before !== r.latest.ref) fresh.add(r.row_id)
    }
  }
  setSeen({ data, refs: refsOf(data), fresh })
  return fresh
}

function refsOf(data: MarketWatchOut): Map<string, string> {
  return new Map(data.groups.flatMap((g) => g.rows.map((r) => [r.row_id, r.latest.ref] as const)))
}

function Group({ entry, showLabel, children }: { entry: TickerGroup; showLabel: boolean; children: ReactNode }) {
  const { group } = entry
  return (
    <div className={styles.group} role="group" aria-label={group.label}>
      {showLabel && (
        <span className={styles.groupLabel}>
          {group.demo ? (
            <DemoBadge />
          ) : group.group === 'synthetic' ? (
            <Badge tone="neutral" icon="flask" size="sm">
              {group.label}
            </Badge>
          ) : (
            group.label
          )}
        </span>
      )}
      <ul className={styles.list}>{children}</ul>
    </div>
  )
}

function hostOf(url: string | null): string | null {
  if (!url) return null
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return null
  }
}

function TickerItem({
  row,
  isNew,
  isSelected,
  onSelect,
}: {
  row: MarketWatchRow
  isNew: boolean
  isSelected: boolean
  onSelect?: (row: MarketWatchRow) => void
}) {
  const change = latestChange(row)
  const direction = change ? directionOf(change) : null
  const spec = specOf(row)
  const description = describeRow(row)
  const source = hostOf(row.source.url) ?? row.source.attribution ?? row.source.label
  const content = (
    <>
      <span className={styles.name} aria-hidden="true">
        <span className={styles.product}>{row.product_label}</span>
        {spec && <span className={styles.spec}>{spec}</span>}
      </span>
      <span className={styles.figures} aria-hidden="true">
        {/* Keyed by the observations: a new observation mounts a new element, and only then does it transition. */}
        <span key={row.latest.ref} className={styles.price} data-new={isNew || undefined}>
          {priceText(row.latest)}
          <span className={styles.unit}> {unitText(row)}</span>
        </span>
        {change && direction ? (
          <span className={styles.change} data-direction={direction}>
            <Icon name={direction === 'up' ? 'arrow-up' : direction === 'down' ? 'arrow-down' : 'minus'} size={12} />
            {changeText(change)}
            <span className={styles.interval}>{intervalText(change)}</span>
          </span>
        ) : (
          <span className={styles.change}>–</span>
        )}
      </span>
      <span className={styles.meta} aria-hidden="true">
        {MARKET_LABEL[row.market_type]} · {FREQ_LABEL[row.freq]} · {dateText(row)} · {source} ({FRESHNESS_LABEL[row.source.freshness]})
        {isStale(row) && <span className={styles.staleNote}>eskirgan</span>}
        {row.quality.open_reviews > 0 && <Icon name="warning" size={12} className={styles.review} />}
      </span>
      <Sparkline points={row.sparkline} direction={direction} />
      <VisuallyHidden>
        {description}
        {row.quality.open_reviews > 0 ? ` Ko‘rib chiqilayotgan yozuvlar: ${row.quality.open_reviews}.` : ''}
      </VisuallyHidden>
    </>
  )
  return (
    <li className={styles.item} data-selected={isSelected || undefined} data-stale={isStale(row) || undefined}>
      {onSelect ? (
        <button type="button" className={styles.body} title={description} aria-pressed={isSelected} onClick={() => onSelect(row)}>
          {content}
        </button>
      ) : (
        <div className={styles.body} title={description}>
          {content}
        </div>
      )}
    </li>
  )
}

/** The loop's speed: about 50 px a second, whatever the strip's length. */
const MARQUEE_PX_PER_S = 50

const SPARK_W = 56
const SPARK_H = 20

/** Coloured by the latest comparable change's direction (the arrow and sign beside it carry the meaning). */
function Sparkline({ points, direction }: { points: MarketWatchPoint[]; direction?: Direction | null }) {
  const shapes = useMemo(() => sparkShapes(points, SPARK_W, SPARK_H), [points])
  if (!shapes) return null
  return (
    <svg className={styles.spark} data-sparkline="" data-direction={direction ?? undefined} width={SPARK_W} height={SPARK_H} viewBox={`0 0 ${SPARK_W} ${SPARK_H}`} aria-hidden="true">
      {shapes.band && <path className={styles.band} d={shapes.band} />}
      {shapes.line && <path className={styles.line} d={shapes.line} pathLength={1} />}
    </svg>
  )
}
