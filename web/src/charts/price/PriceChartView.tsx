/**
 * PriceChart's implementation on TradingView Lightweight Charts™ (loaded lazily through ../PriceChart).
 *
 * Attribution (Apache-2.0 NOTICE): TradingView Lightweight Charts™, Copyright (c) 2026 TradingView, Inc.,
 * https://www.tradingview.com/. The chart's own logo is off; the link is in every chart's caption instead, where it is
 * a real, focusable link.
 *
 * What it draws: the primary series as a line, area, baseline, step or (with the reported min and max) a band; other
 * series as lines; increase episodes as regions; events, signals and data-quality notes as markers; benchmark bands,
 * price levels and the replay frame. What it never does: compute a price or a change, bridge a gap, or draw candles.
 * Every chart states its source, frequency, unit and period, and carries a table of its values for keyboard and
 * screen-reader users.
 */
import {
  AreaSeries,
  BaselineSeries,
  CrosshairMode,
  LineSeries,
  LineStyle,
  LineType,
  TickMarkType,
  createChart,
  createSeriesMarkers,
  type IChartApi,
  type ISeriesApi,
  type MouseEventParams,
  type SeriesMarkerBar,
  type SeriesType,
  type Time,
} from 'lightweight-charts'
import { useEffect, useEffectEvent, useId, useMemo, useRef, useState } from 'react'
import { Disclosure, IconButton, SegmentedControl, Table, VisuallyHidden, type TableColumn } from '../../design-system/components'
import { prefersReducedMotion } from '../../design-system/motion'
import { formatDate, formatMonth, formatNumber } from '../../lib/format'
import { setTerminalHover, useTerminalHover } from '../../workspace/terminal/hover'
import type { ChartKind, Range } from '../../workspace/terminal/state'
import { readTheme, type ChartTheme } from '../theme'
import { withAlpha } from './colors'
import {
  KIND_LABELS,
  MARKER_NAMES,
  RANGE_LABELS,
  RANGE_NAMES,
  availableKinds,
  availableRanges,
  cleanPoints,
  cleanRange,
  scaleDates,
  snapDate,
  snapSpan,
  valueOn,
  visiblePeriod,
  type PriceBand,
  type PriceDisclosure,
  type PriceEpisode,
  type PriceLevel,
  type PriceMarker,
  type PriceRangePoint,
  type PriceSeries,
  type SeriesRole,
} from './model'
import { EpisodeRegions, FrameLine, PriceBands, RangeBand } from './primitives'
import styles from './PriceChart.module.css'

export interface PriceChartProps {
  /** The chart's name: its caption title and accessible name ("Shakar · birja narxi"). */
  title: string
  /** Shown above the chart; off when a surrounding panel already names it. */
  showTitle?: boolean
  /** The first series with role `primary` (else the first) takes the chosen kind; others are lines. */
  series: readonly PriceSeries[]
  /** "so‘m/t"; null when the source gives none (lot prices). */
  unit: string | null
  disclosure: PriceDisclosure
  /** The reported minimum and maximum per observation, for the `range` kind. */
  range?: readonly PriceRangePoint[]
  episodes?: readonly PriceEpisode[]
  selectedEpisode?: string | null
  markers?: readonly PriceMarker[]
  bands?: readonly PriceBand[]
  levels?: readonly PriceLevel[]
  /** The replay frame: a recorded date. */
  frame?: string | null
  kind?: ChartKind | null
  onKindChange?: (kind: ChartKind) => void
  interval?: Range | null
  from?: string | null
  to?: string | null
  onIntervalChange?: (interval: Range) => void
  onMarkerSelect?: (marker: PriceMarker) => void
  decimals?: number
  /**
   * What one point of the primary series is, for the summary ("12 ta kuzatuv"). A simulated or computed series passes
   * its own noun ("hisoblangan nuqta") so it is never called an observation.
   */
  pointNoun?: string
  height?: number
}

const ROLE_STYLE: Record<SeriesRole, { color: (t: ChartTheme) => string; dashed: boolean }> = {
  primary: { color: (t) => t.roles.primary, dashed: false },
  comparison: { color: (t) => t.categorical[1] ?? t.roles.group, dashed: false },
  benchmark: { color: (t) => t.roles.benchmark, dashed: false },
  expected: { color: (t) => t.roles.muted, dashed: true },
  scenario: { color: (t) => t.roles.scenario ?? t.roles.muted, dashed: true },
}

const MARKER_STYLE: Record<PriceMarker['kind'], { shape: SeriesMarkerBar<Time>['shape']; position: SeriesMarkerBar<Time>['position']; color: (t: ChartTheme) => string }> = {
  event: { shape: 'circle', position: 'aboveBar', color: (t) => t.text },
  signal: { shape: 'arrowDown', position: 'aboveBar', color: (t) => t.critical },
  episode: { shape: 'square', position: 'aboveBar', color: (t) => t.warning },
  data_quality: { shape: 'circle', position: 'belowBar', color: (t) => t.warning },
  shock: { shape: 'arrowUp', position: 'belowBar', color: (t) => t.roles.muted },
}

/** A series' colour: the primary its role colour; comparisons take the categorical palette by position; others their role's. */
function seriesColor(s: PriceSeries, index: number, isPrimary: boolean, theme: ChartTheme): string {
  if (isPrimary) return theme.roles.primary
  const role = s.role ?? 'comparison'
  if (role === 'comparison' && theme.categorical.length > 1) return theme.categorical[index % theme.categorical.length]
  return ROLE_STYLE[role].color(theme)
}

const pad = (n: number) => String(n).padStart(2, '0')

function toIso(time: Time): string {
  if (typeof time === 'string') return time
  if (typeof time === 'number') return new Date(time * 1000).toISOString().slice(0, 10)
  return `${time.year}-${pad(time.month)}-${pad(time.day)}`
}

export default function PriceChartView({
  title,
  showTitle = true,
  pointNoun = 'kuzatuv',
  series: rawSeries,
  unit,
  disclosure,
  range: rawRange,
  episodes = [],
  selectedEpisode = null,
  markers = [],
  bands = [],
  levels = [],
  frame = null,
  kind: wantedKind = null,
  onKindChange,
  interval = null,
  from = null,
  to = null,
  onIntervalChange,
  onMarkerSelect,
  decimals = 0,
  height = 320,
}: PriceChartProps) {
  const hoverId = useId()
  const titleId = `${hoverId}-title`
  const el = useRef<HTMLDivElement>(null)
  const chartRef = useRef<IChartApi | null>(null)
  const primaryRef = useRef<ISeriesApi<SeriesType> | null>(null)
  const [theme, setTheme] = useState<ChartTheme | null>(null)
  const [hoverDate, setHoverDate] = useState<string | null>(null)

  const series = useMemo(
    () => rawSeries.map((s) => ({ ...s, points: cleanPoints(s.points) })).filter((s) => s.points.some((p) => p.value !== null)),
    [rawSeries],
  )
  const range = useMemo(() => cleanRange(rawRange ?? []), [rawRange])
  const primary = series.find((s) => s.role === 'primary') ?? series[0]
  const kinds = availableKinds(range.length > 0)
  const kind: ChartKind = wantedKind && kinds.includes(wantedKind) ? wantedKind : 'line'
  const ranges = availableRanges(series)
  const intervalShown: Range = interval && ranges.includes(interval) ? interval : 'ALL'
  const period = useMemo(() => visiblePeriod(series, from || to ? null : intervalShown, from, to), [series, intervalShown, from, to])
  const dates = useMemo(() => scaleDates(series, kind === 'range' ? range : []), [series, range, kind])
  const unitLabel = unit ?? 'birlik ko‘rsatilmagan'
  const fmt = (v: number | null | undefined) => (v == null ? '–' : formatNumber(v, decimals))

  // What the chart cannot honour, said instead of substituted silently.
  const notes: string[] = []
  if (wantedKind && wantedKind !== kind) notes.push(`${KIND_LABELS[wantedKind]} ko‘rinishi uchun ma’lumot yo‘q: chiziq ko‘rsatilmoqda.`)
  if (interval && interval !== intervalShown && !(from || to)) notes.push(`${RANGE_NAMES[interval]} oralig‘i bu qatorga mos emas: butun davr ko‘rsatilmoqda.`)

  const onCrosshair = useEffectEvent((param: MouseEventParams<Time>) => {
    const date = param.time === undefined ? null : toIso(param.time)
    setHoverDate(date)
    // Only the analyst's own pointer is shared; a crosshair placed from another view is not echoed back.
    if (!param.sourceEvent) return
    setTerminalHover(date ? { source: hoverId, date } : null)
  })
  // The price axis and crosshair labels read as every other number here: a narrow space between thousands, a comma.
  const priceLabel = useEffectEvent((price: number) => formatNumber(price, decimals))
  const onClick = useEffectEvent((param: MouseEventParams<Time>) => {
    const id = typeof param.hoveredObjectId === 'string' ? param.hoveredObjectId : null
    const marker = id ? markers.find((m) => m.id === id) : undefined
    if (marker) onMarkerSelect?.(marker)
  })

  // The chart instance: created once, removed on unmount; it sizes itself to its box.
  useEffect(() => {
    const node = el.current
    if (!node) return
    const t = readTheme(node)
    setTheme(t)
    const reduced = prefersReducedMotion()
    const chart = createChart(node, {
      autoSize: true,
      layout: {
        background: { color: 'transparent' },
        textColor: t.textMuted,
        fontFamily: t.font,
        fontSize: 11,
        attributionLogo: false,
      },
      grid: { vertLines: { visible: false }, horzLines: { color: t.grid } },
      // A corner label that would be cut by the pane's edge is left out rather than drawn half (the clipped top tick).
      rightPriceScale: { borderVisible: false, entireTextOnly: true, scaleMargins: { top: 0.12, bottom: 0.08 } },
      timeScale: {
        borderVisible: false,
        rightOffset: 2,
        tickMarkFormatter: (time: Time, type: TickMarkType) => {
          const iso = toIso(time)
          if (type === TickMarkType.Year) return iso.slice(0, 4)
          if (type === TickMarkType.Month) return formatMonth(iso).split(' ')[0]
          return `${iso.slice(8, 10)}.${iso.slice(5, 7)}`
        },
      },
      crosshair: {
        mode: CrosshairMode.Magnet,
        vertLine: { color: t.crosshair, labelBackgroundColor: t.text },
        horzLine: { color: t.crosshair, labelBackgroundColor: t.text },
      },
      localization: {
        locale: 'uz-Latn-UZ',
        timeFormatter: (time: Time) => formatDate(toIso(time)),
        priceFormatter: (price: number) => priceLabel(price),
      },
      kineticScroll: { mouse: false, touch: !reduced },
    })
    chartRef.current = chart
    chart.subscribeCrosshairMove(onCrosshair)
    chart.subscribeClick(onClick)
    return () => {
      chart.unsubscribeCrosshairMove(onCrosshair)
      chart.unsubscribeClick(onClick)
      chart.remove()
      chartRef.current = null
      primaryRef.current = null
    }
  }, [])

  // Series, markers and primitives: rebuilt when what they show changes (cheap at these sizes, and no stale state).
  useEffect(() => {
    const chart = chartRef.current
    if (!chart || !theme || !primary) return
    const created: ISeriesApi<SeriesType>[] = []
    const priceFormat = { type: 'price' as const, precision: decimals, minMove: 1 / 10 ** decimals }
    const common = { priceFormat, priceLineVisible: false, lastValueVisible: true }
    const data = (s: PriceSeries) => s.points.map((p) => (p.value === null ? { time: p.time as Time } : { time: p.time as Time, value: p.value }))

    // The band first, so it lies under the lines: two invisible edge series put its dates on the scale and its
    // extremes into autoscale; the primitive fills between them.
    if (kind === 'range') {
      const edge = { ...common, lineVisible: false, crosshairMarkerVisible: false, lastValueVisible: false, pointMarkersVisible: false }
      const max = chart.addSeries(LineSeries, edge)
      const min = chart.addSeries(LineSeries, edge)
      max.setData(range.map((p) => ({ time: p.time as Time, value: p.max })))
      min.setData(range.map((p) => ({ time: p.time as Time, value: p.min })))
      max.attachPrimitive(new RangeBand(range, { fill: withAlpha(theme.roles.primary, 0.12), edge: withAlpha(theme.roles.primary, 0.45) }))
      created.push(max, min)
    }

    const color = theme.roles.primary
    const first = period ? primary.points.find((p) => p.time >= period.from && p.value !== null)?.value ?? null : null
    let main: ISeriesApi<SeriesType>
    if (kind === 'area') {
      main = chart.addSeries(AreaSeries, { ...common, lineColor: color, lineWidth: 2, topColor: withAlpha(color, 0.22), bottomColor: withAlpha(color, 0.02) })
    } else if (kind === 'baseline' && first !== null) {
      main = chart.addSeries(BaselineSeries, {
        ...common,
        baseValue: { type: 'price', price: first },
        topLineColor: theme.up,
        topFillColor1: withAlpha(theme.up, 0.18),
        topFillColor2: withAlpha(theme.up, 0.02),
        bottomLineColor: theme.down,
        bottomFillColor1: withAlpha(theme.down, 0.02),
        bottomFillColor2: withAlpha(theme.down, 0.18),
        lineWidth: 2,
      })
    } else {
      main = chart.addSeries(LineSeries, {
        ...common,
        color,
        lineWidth: 2,
        lineType: kind === 'step' || primary.step ? LineType.WithSteps : LineType.Simple,
        pointMarkersVisible: primary.points.length <= 60,
        pointMarkersRadius: 2,
      })
    }
    main.setData(data(primary))
    created.push(main)
    primaryRef.current = main

    for (const s of series) {
      if (s === primary) continue
      const style = ROLE_STYLE[s.role ?? 'comparison']
      const line = chart.addSeries(LineSeries, {
        ...common,
        color: seriesColor(s, series.indexOf(s), false, theme),
        lineWidth: 2,
        lineStyle: style.dashed ? LineStyle.Dashed : LineStyle.Solid,
        lineType: s.step ? LineType.WithSteps : LineType.Simple,
        lastValueVisible: false,
      })
      line.setData(data(s))
      created.push(line)
    }

    const regions = episodes
      .map((ep) => {
        const span = snapSpan(dates, ep.from, ep.to)
        return span ? { ...span, selected: ep.id === selectedEpisode } : null
      })
      .filter((r): r is NonNullable<typeof r> => r !== null)
    if (regions.length) {
      main.attachPrimitive(
        new EpisodeRegions(regions, { fill: withAlpha(theme.warning, 0.1), selected: withAlpha(theme.warning, 0.24), edge: withAlpha(theme.warning, 0.75) }),
      )
    }
    const bandShapes = bands.map((b) => {
      const span = b.from && b.to ? snapSpan(dates, b.from, b.to) : null
      return { low: b.low, high: b.high, from: span?.from ?? null, to: span?.to ?? null }
    })
    if (bandShapes.length) main.attachPrimitive(new PriceBands(bandShapes, { fill: withAlpha(theme.roles.benchmark, 0.1), edge: withAlpha(theme.roles.benchmark, 0.6) }))
    const frameDate = frame ? snapDate(dates, frame) : null
    if (frameDate) main.attachPrimitive(new FrameLine(frameDate, theme.text))
    for (const l of levels) {
      main.createPriceLine({ price: l.value, title: l.label, color: theme.textMuted, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true })
    }
    const observed = primary.points.filter((p) => p.value !== null).map((p) => p.time)
    const markerList = markers
      .map((m): SeriesMarkerBar<Time> | null => {
        const time = snapDate(observed, m.time)
        const style = MARKER_STYLE[m.kind]
        return time
          ? { id: m.id, time: time as Time, shape: style.shape, position: style.position, color: style.color(theme), text: m.label.length > 28 ? `${m.label.slice(0, 27)}…` : m.label, size: 1 }
          : null
      })
      .filter((m): m is SeriesMarkerBar<Time> => m !== null)
      .sort((a, b) => (String(a.time) < String(b.time) ? -1 : 1))
    const markerApi = markerList.length ? createSeriesMarkers(main, markerList) : null

    if (period) chart.timeScale().setVisibleRange({ from: period.from as Time, to: period.to as Time })
    return () => {
      // On unmount the chart effect's cleanup runs first and removes the chart with its series and markers; touching
      // the removed chart throws (the live crash when /korxonalar's price type changed).
      if (chartRef.current !== chart) return
      markerApi?.detach()
      for (const s of created) chart.removeSeries(s)
      primaryRef.current = null
    }
  }, [theme, series, primary, range, kind, episodes, selectedEpisode, markers, bands, levels, frame, dates, decimals, period])

  // Another view's hover (a map region's date, the replay scrubber) places this chart's crosshair; never its own.
  const hover = useTerminalHover()
  useEffect(() => {
    const chart = chartRef.current
    const main = primaryRef.current
    if (!chart || !main) return
    if (!hover?.date || hover.source === hoverId) {
      if (hover?.source !== hoverId) chart.clearCrosshairPosition()
      return
    }
    const date = snapDate(dates, hover.date)
    const value = date ? valueOn(primary, date) : null
    if (date && value !== null) chart.setCrosshairPosition(value, date as Time, main)
    else chart.clearCrosshairPosition()
  }, [hover, hoverId, dates, primary])

  const exportPng = () => {
    const chart = chartRef.current
    if (!chart) return
    const canvas = chart.takeScreenshot(true)
    const a = document.createElement('a')
    a.href = canvas.toDataURL('image/png')
    a.download = `${title.replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '').toLowerCase() || 'narx'}-${period?.to ?? 'grafik'}.png`
    a.click()
  }

  if (!primary) {
    return (
      <figure className={styles.root} aria-labelledby={titleId}>
        <figcaption id={titleId} className={styles.title}>
          {title}
        </figcaption>
        <p className={styles.empty}>Bu davrda kuzatilgan narx yo‘q.</p>
      </figure>
    )
  }

  const legendDate = hoverDate ?? period?.to ?? null
  const observedPoints = primary.points.filter((p) => p.value !== null)
  const last = observedPoints.at(-1)
  const tableDates = period ? dates.filter((d) => d >= period.from && d <= period.to) : dates
  const columns: TableColumn<string>[] = [
    { id: 'date', header: 'Sana', isRowHeader: true, cell: (d) => formatDate(d) },
    ...series.map((s) => ({ id: s.id, header: s.label, numeric: true, cell: (d: string) => fmt(valueOn(s, d)) })),
    ...(kind === 'range'
      ? [
          { id: 'min', header: 'Minimal', numeric: true, cell: (d: string) => fmt(range.find((r) => r.time === d)?.min) },
          { id: 'max', header: 'Maksimal', numeric: true, cell: (d: string) => fmt(range.find((r) => r.time === d)?.max) },
        ]
      : []),
  ]
  const markerable = onMarkerSelect && markers.length > 0

  return (
    <figure className={styles.root} aria-labelledby={titleId}>
      <div className={styles.toolbar}>
        {showTitle ? (
          <span id={titleId} className={styles.title}>
            {title}
          </span>
        ) : (
          <VisuallyHidden id={titleId}>{title}</VisuallyHidden>
        )}
        <span className={styles.controls}>
          {onIntervalChange && ranges.length > 1 && (
            <SegmentedControl
              label="Davr"
              size="sm"
              options={ranges.map((r) => ({ id: r, label: RANGE_LABELS[r] }))}
              value={intervalShown}
              onChange={onIntervalChange}
            />
          )}
          {onKindChange && (
            <SegmentedControl
              label="Ko‘rinish"
              size="sm"
              options={kinds.map((k) => ({ id: k, label: KIND_LABELS[k] }))}
              value={kind}
              onChange={onKindChange}
            />
          )}
          <IconButton size="sm" variant="tertiary" icon="download" label="Grafikni rasm sifatida yuklab olish" onPress={exportPng} />
        </span>
      </div>
      {notes.map((n) => (
        <p key={n} className={styles.note}>
          {n}
        </p>
      ))}
      <div className={styles.stage} style={{ height }}>
        <div ref={el} className={styles.surface} aria-hidden="true" data-testid="price-chart-surface" />
        <div className={styles.legend} aria-hidden="true">
          {legendDate && <span className={styles.legendDate}>{formatDate(legendDate)}</span>}
          {series.map((s) => (
            <span key={s.id} className={styles.legendItem}>
              <span className={styles.swatch} style={{ background: theme ? seriesColor(s, series.indexOf(s), s === primary, theme) : undefined }} />
              {s.label}: <strong>{legendDate ? fmt(valueOn(s, legendDate)) : '–'}</strong>
            </span>
          ))}
          {kind === 'range' && legendDate && (
            <span className={styles.legendItem}>
              Min–maks: {fmt(range.find((r) => r.time === legendDate)?.min)} – {fmt(range.find((r) => r.time === legendDate)?.max)}
            </span>
          )}
        </div>
      </div>
      <VisuallyHidden>
        {`${observedPoints.length} ta ${pointNoun}, ${formatDate(observedPoints[0]?.time)}–${formatDate(last?.time)}; oxirgi qiymat ${fmt(last?.value)} ${unitLabel}.`}
      </VisuallyHidden>
      <figcaption className={styles.caption}>
        Manba: {disclosure.source} · {disclosure.frequency} · {unitLabel}
        {period ? ` · ${formatDate(period.from)}–${formatDate(period.to)}` : ''}
        {disclosure.dataClass ? ` · ${disclosure.dataClass}` : ''} ·{' '}
        <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer" className={styles.attribution}>
          TradingView Lightweight Charts™
        </a>
      </figcaption>
      {(bands.length > 0 || levels.length > 0) && (
        <ul className={styles.keys} aria-label="Grafikdagi mezonlar">
          {bands.map((b) => (
            <li key={b.id}>
              {b.label}: {fmt(b.low)}–{fmt(b.high)} {unitLabel}
            </li>
          ))}
          {levels.map((l) => (
            <li key={l.id}>
              {l.label}: {fmt(l.value)} {unitLabel}
            </li>
          ))}
        </ul>
      )}
      {markerable && (
        <ul className={styles.events} aria-label="Grafikdagi hodisalar">
          {markers.map((m) => (
            <li key={m.id}>
              <button type="button" className={styles.event} onClick={() => onMarkerSelect(m)}>
                <span className={styles.eventKind}>{MARKER_NAMES[m.kind]}</span> {formatDate(m.time)} · {m.label}
              </button>
            </li>
          ))}
        </ul>
      )}
      <Disclosure title="Qiymatlar jadvali" headingLevel={4} className={styles.table}>
        <Table caption={`${title}: qiymatlar (${unitLabel})`} hideCaption columns={columns} rows={tableDates} getRowId={(d) => d} />
      </Disclosure>
    </figure>
  )
}
