/**
 * The enterprise × date surveillance matrix (directive 04, frontend: "UZEX monitoring interface").
 *
 * - One scroll region with a sticky date header, a sticky enterprise column and, from 960 px, sticky summary metrics on
 *   the right next to the latest dates. Rows and date columns are virtualised (@tanstack/react-virtual).
 * - Keyboard: the grid takes focus once (Tab) and moves an active cell with the arrows, Home/End, Ctrl+Home/End and
 *   PageUp/PageDown (aria-activedescendant, so virtualised cells never steal focus). Enter opens the episode or
 *   series of the active cell.
 * - Highlighting comes only from the API's flags; red marks the documented conditions (sudden increase, sharp price
 *   swing) and always carries the critical glyph, and every cell is named by the legend's text.
 */
import { useVirtualizer } from '@tanstack/react-virtual'
import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { cx } from '../../design-system/cx'
import { Icon } from '../../design-system/icons/Icon'
import { formatDate, formatMonth, formatNumber, formatPercent } from '../../lib/format'
import type { CellView, MatrixSort } from './filters'
import {
  alignCells,
  cellDirection,
  cellTone,
  describeCell,
  episodeSpans,
  fitDayWidth,
  formatPrice,
  legendMap,
  sparkSegments,
  type LegendMap,
} from './matrixModel'
import type { MatrixCell, MatrixResponse, MatrixRow } from './types'
import styles from './MatrixGrid.module.css'

export interface GridPosition {
  row: number
  col: number
}

export interface MatrixGridProps {
  data: MatrixResponse
  view: CellView
  sort: MatrixSort
  onSortChange: (sort: MatrixSort) => void
  active: GridPosition | null
  onActiveChange: (position: GridPosition) => void
  /** Open the analytical detail of the episode that contains `date` (or the row's current episode). */
  onOpenEpisode: (row: MatrixRow, date: string | null) => void
  /** Open the enterprise's series page. */
  onOpenSeries: (row: MatrixRow) => void
  caption: string
  isUpdating?: boolean
  /** The catalogue's Uzbek product name by product key; the exchange's own spec then stays in the title. */
  productLabel?: (productKey: string) => string | undefined
}

/** Directive 08.S2 density: a fine pointer gets the compact 36 px header and 38 px two-line rows; touch keeps 44 px for
 * the header's sort targets and the rows. */
function coarsePointer(): boolean {
  return typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    ? window.matchMedia('(pointer: coarse)').matches
    : false
}
const WEEKDAYS = ['Ya', 'Du', 'Se', 'Ch', 'Pa', 'Ju', 'Sh']
const METRICS = [
  { id: 'spark', label: 'Dinamika', width: 72, sort: null },
  { id: 'last', label: 'Oxirgi', width: 84, sort: 'last_change_desc' },
  { id: 'consecutive', label: 'Ketma-ket', width: 80, sort: 'consecutive_desc' },
  { id: 'episode', label: 'Epizod R', width: 84, sort: 'cumulative_desc' },
] as const satisfies readonly { id: string; label: string; width: number; sort: MatrixSort | null }[]
const METRICS_W = METRICS.reduce((sum, m) => sum + m.width, 0)
/** Non-trading days stay on the axis (calendar awareness) as narrow columns, so trading days get the width. */
const OFF_W = 20

function weekday(date: string): string {
  return WEEKDAYS[new Date(`${date}T00:00:00Z`).getUTCDay()]
}

function useElementWidth(ref: React.RefObject<HTMLElement | null>): number {
  const [width, setWidth] = useState(1200)
  useLayoutEffect(() => {
    const node = ref.current
    if (!node) return
    const update = () => setWidth(node.clientWidth || 1200)
    update()
    const observer = new ResizeObserver(update)
    observer.observe(node)
    return () => observer.disconnect()
  }, [ref])
  return width
}

export function MatrixGrid({
  data,
  view,
  sort,
  onSortChange,
  active,
  onActiveChange,
  onOpenEpisode,
  onOpenSeries,
  caption,
  isUpdating = false,
  productLabel,
}: MatrixGridProps) {
  const gridId = useId()
  const scrollRef = useRef<HTMLDivElement>(null)
  const width = useElementWidth(scrollRef)
  const narrow = width < 640
  const stickyMetrics = width >= 960
  const entityW = narrow ? 140 : 208
  const coarse = coarsePointer()
  const HEADER_H = coarse ? 44 : 36
  const rowH = view === 'both' ? (coarse ? 44 : 38) : 32

  const { dates, rows } = data
  // Trading days share the visible date area so the latest ones fill it exactly: the grid opens on the latest dates
  // with no column half hidden under the sticky seller column (metrics stick on the right from 960 px).
  const tradingDays = useMemo(() => dates.map((d) => data.calendar[d] !== false), [dates, data.calendar])
  const visibleDatesW = width - entityW - (stickyMetrics ? METRICS_W : 0)
  const colW = useMemo(
    () => fitDayWidth(tradingDays, view === 'change' ? 72 : 92, OFF_W, visibleDatesW),
    [tradingDays, view, visibleDatesW],
  )
  const legend = useMemo(() => legendMap(data.legend), [data.legend])
  const aligned = useMemo(() => rows.map((row) => alignCells(row, dates)), [rows, dates])
  const spans = useMemo(() => aligned.map(episodeSpans), [aligned])
  const monthStarts = useMemo(
    () => new Set(dates.filter((d, i) => i === 0 || d.slice(0, 7) !== dates[i - 1].slice(0, 7))),
    [dates],
  )

  const lastDateCol = dates.length // columns: 0 entity, 1..D dates, D+1..D+4 metrics
  const colCount = 1 + dates.length + METRICS.length

  // The project does not run the React Compiler; the virtualizer's unmemoisable API is expected here.
  // oxlint-disable-next-line react/incompatible-library
  const rowV = useVirtualizer({
    count: rows.length,
    getScrollElement: () => scrollRef.current,
    estimateSize: () => rowH,
    overscan: 8,
    scrollMargin: HEADER_H,
    scrollPaddingStart: HEADER_H,
    initialRect: { width: 1200, height: 640 },
  })
  const colV = useVirtualizer({
    horizontal: true,
    count: dates.length,
    getScrollElement: () => scrollRef.current,
    estimateSize: (i) => (data.calendar[dates[i]] === false ? OFF_W : colW),
    overscan: 4,
    scrollMargin: entityW,
    scrollPaddingStart: entityW,
    scrollPaddingEnd: stickyMetrics ? METRICS_W : 0,
    initialRect: { width: 1200, height: 640 },
  })

  useEffect(() => {
    rowV.measure()
  }, [rowH, rowV])
  useEffect(() => {
    colV.measure()
  }, [colW, entityW, colV, data.calendar, dates])

  const datesW = colV.getTotalSize()
  // A new date axis opens at the latest dates, where the analyst works; so does a new day width (a resize or another
  // view), once the virtualizer has measured it (datesW), so the fitted columns line up with the sticky column.
  const datesKey = `${dates[0] ?? ''}:${dates.at(-1) ?? ''}:${dates.length}`
  // Where the metrics scroll with the dates (narrow screens), stop at the latest date instead of the metrics. The
  // target is the laid-out width, not scrollWidth: a cell's outline may overflow the canvas by a pixel.
  useLayoutEffect(() => {
    const node = scrollRef.current
    if (node) node.scrollLeft = entityW + datesW + METRICS_W - node.clientWidth - (stickyMetrics ? 0 : METRICS_W)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [datesKey, datesW])

  const totalW = entityW + datesW + METRICS_W
  const totalH = rows.length * rowH

  const cellId = (r: number, c: number) => `${gridId}-r${r}-c${c}`
  const activeId = active && active.row < rows.length && active.col < colCount ? cellId(active.row, active.col) : undefined

  const moveTo = useCallback(
    (row: number, col: number) => {
      const r = Math.max(0, Math.min(rows.length - 1, row))
      const c = Math.max(0, Math.min(colCount - 1, col))
      onActiveChange({ row: r, col: c })
      rowV.scrollToIndex(r, { align: 'auto' })
      if (c >= 1 && c <= lastDateCol) colV.scrollToIndex(c - 1, { align: 'auto' })
      else if (c === 0) scrollRef.current?.scrollTo({ left: 0 })
      else if (!stickyMetrics) scrollRef.current?.scrollTo({ left: scrollRef.current.scrollWidth })
    },
    [rows.length, colCount, onActiveChange, rowV, colV, lastDateCol, stickyMetrics],
  )

  const openAt = useCallback(
    (r: number, c: number) => {
      const row = rows[r]
      if (!row) return
      if (c === 0) return onOpenSeries(row)
      if (c >= 1 && c <= lastDateCol) {
        const date = dates[c - 1]
        const inSpan = spans[r][c - 1] !== null
        return inSpan ? onOpenEpisode(row, date) : onOpenSeries(row)
      }
      if (row.current_episode) return onOpenEpisode(row, row.current_episode.end_date)
      return onOpenSeries(row)
    },
    [rows, dates, spans, lastDateCol, onOpenEpisode, onOpenSeries],
  )

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (!rows.length) return
    const pos = active ?? { row: 0, col: lastDateCol }
    const page = Math.max(1, Math.floor(((scrollRef.current?.clientHeight ?? 400) - HEADER_H) / rowH) - 1)
    const keys: Record<string, () => void> = {
      ArrowRight: () => moveTo(pos.row, pos.col + 1),
      ArrowLeft: () => moveTo(pos.row, pos.col - 1),
      ArrowDown: () => moveTo(pos.row + 1, pos.col),
      ArrowUp: () => moveTo(pos.row - 1, pos.col),
      PageDown: () => moveTo(pos.row + page, pos.col),
      PageUp: () => moveTo(pos.row - page, pos.col),
      Home: () => (event.ctrlKey || event.metaKey ? moveTo(0, 0) : moveTo(pos.row, 0)),
      End: () => (event.ctrlKey || event.metaKey ? moveTo(rows.length - 1, lastDateCol) : moveTo(pos.row, lastDateCol)),
      Enter: () => openAt(pos.row, pos.col),
    }
    const handler = keys[event.key]
    if (!handler) return
    event.preventDefault()
    handler()
  }

  const onFocus = () => {
    if (!active && rows.length) moveTo(0, lastDateCol)
  }

  const sortButton = (label: string, target: MatrixSort | null, extraClass?: string) => {
    if (!target) return <span className={cx(styles.headLabel, extraClass)}>{label}</span>
    const current = sort === target
    return (
      <button
        type="button"
        className={cx(styles.sortButton, current && styles.sortCurrent, extraClass)}
        onClick={() => onSortChange(target)}
        tabIndex={-1}
        aria-label={current ? `${label}, saralangan` : `${label} bo‘yicha saralash`}
      >
        <span>{label}</span>
        <Icon name={current ? (target === 'entity' ? 'arrow-up' : 'arrow-down') : 'sort'} size={12} />
      </button>
    )
  }

  const visibleCols = colV.getVirtualItems()

  return (
    <div className={styles.frame} data-updating={isUpdating || undefined}>
      <div
        ref={scrollRef}
        id={gridId}
        className={styles.scroller}
        role="grid"
        aria-label={caption}
        aria-rowcount={data.total_rows + 1}
        aria-colcount={colCount}
        aria-activedescendant={activeId}
        aria-busy={isUpdating || undefined}
        tabIndex={0}
        onKeyDown={onKeyDown}
        onFocus={onFocus}
        style={{ height: HEADER_H + totalH + 14 }}
        data-sticky-metrics={stickyMetrics || undefined}
      >
        <div className={styles.canvas} style={{ width: totalW }}>
          <div role="rowgroup" className={styles.head} style={{ height: HEADER_H }}>
            <div role="row" aria-rowindex={1} className={styles.row} style={{ height: HEADER_H }}>
              <div role="columnheader" aria-colindex={1} className={cx(styles.entity, styles.headCell)} style={{ width: entityW }}
                aria-sort={sort === 'entity' ? 'ascending' : undefined}>
                {sortButton('Korxona · tovar', 'entity')}
              </div>
              <div className={styles.dates} style={{ width: datesW }}>
                {visibleCols.map((vc) => {
                  const date = dates[vc.index]
                  const trading = data.calendar[date] !== false
                  const monthStart = monthStarts.has(date)
                  return (
                    <div
                      key={date}
                      role="columnheader"
                      aria-colindex={vc.index + 2}
                      aria-label={`${formatDate(date)}${trading ? '' : ', savdo kuni emas'}`}
                      className={cx(styles.dateHead, !trading && styles.nonTrading, monthStart && styles.monthStart)}
                      style={{ width: vc.size, transform: `translateX(${vc.start - entityW}px)` }}
                      title={trading ? undefined : `${formatDate(date)}: savdo kuni emas`}
                    >
                      {trading ? (
                        <>
                          <span className={styles.dateTop} aria-hidden="true">
                            {monthStart ? formatMonth(date) : weekday(date)}
                          </span>
                          <span className={styles.dateMain} aria-hidden="true">
                            {date.slice(8, 10)}.{date.slice(5, 7)}
                          </span>
                        </>
                      ) : null}
                    </div>
                  )
                })}
              </div>
              <div className={styles.metrics}>
                {METRICS.map((m, i) => (
                  <div
                    key={m.id}
                    role="columnheader"
                    aria-colindex={dates.length + 2 + i}
                    aria-sort={m.sort && sort === m.sort ? 'descending' : undefined}
                    className={cx(styles.metricHead, styles.headCell)}
                    style={{ width: m.width }}
                  >
                    {sortButton(m.label, m.sort, styles.alignEnd)}
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div role="rowgroup" className={styles.body} style={{ height: totalH }}>
            {rowV.getVirtualItems().map((vr) => {
              const r = vr.index
              const row = rows[r]
              const cells = aligned[r]
              const rowSpans = spans[r]
              const rowActive = active?.row === r
              return (
                <div
                  key={row.series_key}
                  role="row"
                  aria-rowindex={data.offset + r + 2}
                  aria-selected={rowActive}
                  className={cx(styles.row, styles.bodyRow, rowActive && styles.rowActive)}
                  style={{ height: rowH, transform: `translateY(${vr.start - HEADER_H}px)` }}
                >
                  <div
                    role="rowheader"
                    id={cellId(r, 0)}
                    aria-colindex={1}
                    className={cx(styles.entity, styles.entityCell, active?.row === r && active.col === 0 && styles.active)}
                    style={{ width: entityW }}
                    onClick={() => moveTo(r, 0)}
                    onDoubleClick={() => onOpenSeries(row)}
                    title={rowTitle(row, productLabel?.(row.product_key))}
                  >
                    <span className={styles.entityLabel}>{row.entity_label}</span>
                    {view === 'both' && (
                      <span className={styles.entityMeta}>{productLabel?.(row.product_key) ?? row.spec_label}</span>
                    )}
                  </div>
                  <div className={styles.dates} style={{ width: datesW }}>
                    {visibleCols.map((vc) => {
                      const c = vc.index + 1
                      const date = dates[vc.index]
                      const cell = cells[vc.index]
                      return (
                        <MatrixCellView
                          key={date}
                          id={cellId(r, c)}
                          colIndex={vc.index + 2}
                          cell={cell}
                          span={rowSpans[vc.index]}
                          row={row}
                          date={date}
                          legend={legend}
                          view={view}
                          isActive={active?.row === r && active.col === c}
                          left={vc.start - entityW}
                          width={vc.size}
                          onSelect={() => moveTo(r, c)}
                          onOpen={() => openAt(r, c)}
                        />
                      )
                    })}
                  </div>
                  <div className={styles.metrics}>
                    <MetricCells row={row} cells={cells} r={r} cellId={cellId} firstCol={lastDateCol + 1}
                      active={active} onSelect={(c) => moveTo(r, c)} onOpen={(c) => openAt(r, c)} colIndexBase={dates.length + 2} />
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      </div>
    </div>
  )
}

interface CellViewProps {
  id: string
  colIndex: number
  cell: MatrixCell | undefined
  span: ReturnType<typeof episodeSpans>[number]
  row: MatrixRow
  date: string
  legend: LegendMap
  view: CellView
  isActive: boolean
  left: number
  width: number
  onSelect: () => void
  onOpen: () => void
}

const DIRECTION_ICON = { up: 'tick-up', down: 'tick-down' } as const

function MatrixCellView({ id, colIndex, cell, span, row, date, legend, view, isActive, left, width, onSelect, onOpen }: CellViewProps) {
  const status = cell?.status ?? 'missing'
  const tone = cellTone(cell, legend)
  const direction = cellDirection(cell)
  const label = describeCell(row, date, cell, legend)
  let body: React.ReactNode
  if (!cell || status === 'missing') body = <span className={styles.gapText}>yo‘q</span>
  else if (status === 'non_trading') body = null
  else {
    const change =
      cell.change_pct === null || cell.change_pct === undefined ? (
        <span className={styles.changeNone}>–</span>
      ) : (
        <span className={styles.change} data-direction={direction ?? undefined}>
          {direction === 'up' || direction === 'down' ? <Icon name={DIRECTION_ICON[direction]} size={12} /> : null}
          {direction === 'small' ? <span aria-hidden="true">≈</span> : null}
          {formatPercent(cell.change_pct, 1)}
        </span>
      )
    body = (
      <>
        {view !== 'change' && <span className={styles.price}>{formatPrice(cell.price)}</span>}
        {view !== 'price' && change}
      </>
    )
  }
  return (
    <div
      role="gridcell"
      id={id}
      aria-colindex={colIndex}
      aria-label={label}
      className={cx(styles.cell, isActive && styles.active)}
      data-status={status}
      data-tone={tone ?? undefined}
      data-span={span ?? undefined}
      data-view={view}
      style={{ width, transform: `translateX(${left}px)` }}
      onClick={onSelect}
      onDoubleClick={onOpen}
    >
      {body}
      {tone === 'critical' && <Icon name="critical" size={12} className={styles.flagIcon} />}
    </div>
  )
}

interface MetricCellsProps {
  row: MatrixRow
  cells: (MatrixCell | undefined)[]
  r: number
  cellId: (r: number, c: number) => string
  firstCol: number
  colIndexBase: number
  active: GridPosition | null
  onSelect: (col: number) => void
  onOpen: (col: number) => void
}

function MetricCells({ row, cells, r, cellId, firstCol, colIndexBase, active, onSelect, onOpen }: MetricCellsProps) {
  const isActive = (i: number) => active?.row === r && active.col === firstCol + i
  const observed = cells.filter((c) => c?.status === 'observed').length
  // The as-of date of the last change: the row's latest observation in the window.
  const lastDate = cells.findLast((c) => c?.status === 'observed')?.date
  const ep = row.current_episode
  const common = (i: number) => ({
    role: 'gridcell' as const,
    id: cellId(r, firstCol + i),
    'aria-colindex': colIndexBase + i,
    onClick: () => onSelect(firstCol + i),
    onDoubleClick: () => onOpen(firstCol + i),
    style: { width: METRICS[i].width },
  })
  return (
    <>
      <div {...common(0)} className={cx(styles.metric, isActive(0) && styles.active)}
        aria-label={`Narx chizig‘i, oynada ${observed} kuzatuv`}>
        <Sparkline cells={cells} />
      </div>
      <div {...common(1)} className={cx(styles.metric, styles.num, styles.lastMetric, isActive(1) && styles.active)}
        aria-label={`Oxirgi o‘zgarish ${formatPercent(row.last_change_pct, 2)}${lastDate ? `, holati ${formatDate(lastDate)}` : ''}`}>
        <span>{formatPercent(row.last_change_pct, 1)}</span>
        {lastDate && <span className={styles.lastDate}>{formatDate(lastDate)}</span>}
      </div>
      <div {...common(2)} className={cx(styles.metric, styles.num, isActive(2) && styles.active)}
        aria-label={`Ketma-ket o‘sishlar: ${row.consecutive_increases}`}>
        {formatNumber(row.consecutive_increases)}
      </div>
      <div {...common(3)} className={cx(styles.metric, styles.num, styles.episodeMetric, isActive(3) && styles.active)}
        data-ongoing={ep?.status === 'ongoing' || undefined}
        aria-label={
          ep
            ? `Joriy epizod: R ${formatPercent(ep.cumulative_pct, 2)}, ${ep.increases} o‘sish, ${formatDate(ep.start_date)} dan, ${ep.status === 'ongoing' ? 'davom etmoqda' : 'yopilgan'}. Enter: epizod tahlili`
            : 'Joriy epizod yo‘q'
        }>
        {ep ? (
          <>
            {ep.status === 'ongoing' && <Icon name="hourglass" size={12} />}
            <span>{formatPercent(ep.cumulative_pct, 1)}</span>
          </>
        ) : (
          <span className={styles.changeNone}>–</span>
        )}
      </div>
    </>
  )
}

const SPARK_W = 60
const SPARK_H = 22

/** Observed prices in the window as one neutral line; gaps stay gaps (nothing is interpolated). */
function Sparkline({ cells }: { cells: (MatrixCell | undefined)[] }) {
  const segments = useMemo(() => sparkSegments(cells, SPARK_W, SPARK_H), [cells])
  if (!segments.length) return <span className={styles.changeNone}>–</span>
  return (
    <svg width={SPARK_W} height={SPARK_H} viewBox={`0 0 ${SPARK_W} ${SPARK_H}`} aria-hidden="true" className={styles.spark}>
      {segments.map((s, i) => (
        <path key={i} d={s.d} />
      ))}
    </svg>
  )
}

/** A row's title: the seller and the product's Uzbek name, the exchange's own wording kept as «Manba matni». */
function rowTitle(row: MatrixRow, uzbek: string | undefined): string {
  return uzbek ? `${row.entity_label} · ${uzbek} · Manba matni: ${row.spec_label}` : `${row.entity_label} · ${row.spec_label}`
}
