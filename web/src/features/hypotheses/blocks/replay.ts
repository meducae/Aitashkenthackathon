/**
 * Market replay's pure part: which series are drawn, each frame's stored values and the two charts. Nothing is filled
 * in: a trading day without a stored price is a gap, a day without a session is no point at all (the line joins the
 * sessions on either side), and the axes are fixed over the whole replay so a frame never rescales them.
 */
import type { ChartTheme } from '../../../charts/theme'
import { formatDate, formatNumber } from '../../../lib/format'
import { timeLabel } from '../charts'
import type { ReplayFrameLike, ReplayLike, ReplaySeriesLike, ReplayValueLike } from './types'

export const REPLAY_LABEL = 'Tarixiy takrorlash — saqlangan kuzatuvlar'
export const FOCUS_LIMIT = 8
/** One day per step while playing. */
export const REPLAY_STEP_MS = 800

export interface ReplayView {
  /** The unit the charts are drawn in: the one most series carry (series in another unit stay in the table only). */
  unit: string
  drawn: readonly ReplaySeriesLike[]
  drawnKeys: ReadonlySet<string>
  otherUnit: number
  labels: ReadonlyMap<string, string>
  /** Each frame's stored values by series. */
  values: readonly ReadonlyMap<string, ReplayValueLike>[]
  /** The x range (first and last day) and the y range of the drawn series' stored prices, for fixed axes. */
  dates: readonly [string, string] | null
  range: readonly [number, number] | null
  units: ReadonlyMap<string, string>
}

export const seriesLabel = (s: ReplaySeriesLike) => `${s.entity_label} · ${s.spec_label}`

/** Tooltips are HTML; series labels come from uploaded files, so every text goes in escaped. */
const escapeHtml = (text: string) => text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`)

const priceOf = (v: ReplayValueLike | undefined) => {
  if (!v) return null
  const n = Number(v.price)
  return Number.isFinite(n) ? n : null
}

export function replayView(replay: ReplayLike): ReplayView {
  const counts = new Map<string, number>()
  for (const s of replay.series) counts.set(s.price_unit_label, (counts.get(s.price_unit_label) ?? 0) + 1)
  let unit = ''
  for (const [u, n] of counts) if (n > (counts.get(unit) ?? 0)) unit = u
  const drawn = replay.series.filter((s) => s.price_unit_label === unit)
  const drawnKeys = new Set(drawn.map((s) => s.series_key))
  const values = replay.frames.map((f) => new Map(f.values.map((v) => [v.series_key, v])))
  let lo = Infinity
  let hi = -Infinity
  for (const m of values)
    for (const [key, v] of m) {
      const p = drawnKeys.has(key) ? priceOf(v) : null
      if (p !== null) {
        lo = Math.min(lo, p)
        hi = Math.max(hi, p)
      }
    }
  const frames = replay.frames
  return {
    unit,
    drawn,
    drawnKeys,
    otherUnit: replay.series.length - drawn.length,
    labels: new Map(replay.series.map((s) => [s.series_key, seriesLabel(s)])),
    units: new Map(replay.series.map((s) => [s.series_key, s.price_unit_label])),
    values,
    dates: frames.length > 0 ? [frames[0].date, frames[frames.length - 1].date] : null,
    range: lo <= hi ? [lo, hi] : null,
  }
}

/** The series the timeline follows: the host's choice among the drawn ones, else the first few in the server's order. */
export function focusOf(view: ReplayView, focus?: readonly string[]): string[] {
  const chosen = (focus ?? view.drawn.map((s) => s.series_key)).filter((k) => view.drawnKeys.has(k))
  return [...new Set(chosen)].slice(0, FOCUS_LIMIT)
}

/** The series a frame marks: a signal raised or an episode open as known that day. */
export function markedOn(frame: ReplayFrameLike): Set<string> {
  return new Set([...frame.signals.map((s) => s.series_key), ...frame.episodes.filter((e) => e.status === 'ongoing').map((e) => e.series_key)])
}

/** The fixed price axis: the stored range with a margin, so the extreme values sit inside and one price is not a flat axis. */
export function axisRange(range: readonly [number, number] | null): [number, number] | null {
  if (!range) return null
  const [lo, hi] = range
  const pad = hi > lo ? (hi - lo) * 0.05 : Math.max(Math.abs(lo) * 0.01, 1)
  return [lo - pad, hi + pad]
}

const yAxisOf = (view: ReplayView, theme: ChartTheme, show = true) => ({
  type: 'value',
  min: axisRange(view.range)?.[0],
  max: axisRange(view.range)?.[1],
  scale: true,
  show,
  name: show ? view.unit : undefined,
  nameTextStyle: { color: theme.textMuted, fontSize: 12, align: 'left' },
  axisLabel: { color: theme.textMuted, formatter: (v: number) => formatNumber(v) },
  splitLine: { lineStyle: { color: theme.grid } },
})

/**
 * The followed series from the first day up to the current frame. Sessions without a stored price are null (a gap);
 * days without a session are left out unless a price is stored for them (a file may date an observation to such a
 * day), so a line spans a weekend but never a missing observation. The tooltip shows the stored strings, unrounded.
 */
export function buildReplayTimeline(replay: ReplayLike, view: ReplayView, focus: readonly string[], index: number, theme: ChartTheme, base: object): object {
  const frames = replay.frames.slice(0, index + 1)
  const frameAt = new Map(replay.frames.map((f, j) => [f.date, j]))
  const palette = theme.categorical.length > 0 ? theme.categorical : [theme.roles.primary]
  const current = replay.frames[index]
  return {
    ...base,
    animation: false,
    grid: { left: 72, right: 16, top: 32, bottom: 24 },
    legend: { top: 0, left: 72, type: 'scroll', textStyle: { color: theme.textMuted, fontSize: 12 } },
    tooltip: {
      ...(base as { tooltip: object }).tooltip,
      trigger: 'axis',
      formatter: (params: unknown) => {
        const list = (Array.isArray(params) ? params : [params]) as { seriesId?: string; seriesName?: string; marker?: string; data?: [string, number | null] }[]
        const date = list[0]?.data?.[0]
        const j = date ? frameAt.get(date) : undefined
        const rows = list.map((p) => {
          const key = String(p.seriesId ?? '').slice('replay:'.length)
          const v = j === undefined ? undefined : view.values[j].get(key)
          return `<div>${p.marker ?? ''}${escapeHtml(p.seriesName ?? key)}: <b>${v ? escapeHtml(`${v.price} ${view.unit}`) : '–'}</b></div>`
        })
        return [`<div>${escapeHtml(date ? formatDate(date) : '')}</div>`, ...rows].join('')
      },
    },
    xAxis: {
      type: 'time',
      min: view.dates?.[0],
      max: view.dates?.[1],
      axisLine: { lineStyle: { color: theme.axis } },
      axisLabel: { color: theme.textMuted, hideOverlap: true, formatter: timeLabel },
      splitLine: { show: false },
    },
    yAxis: yAxisOf(view, theme),
    series: focus.map((key, i) => ({
      id: `replay:${key}`,
      type: 'line',
      name: view.labels.get(key) ?? key,
      connectNulls: false,
      showSymbol: true,
      symbolSize: 5,
      lineStyle: { color: palette[i % palette.length], width: 2 },
      itemStyle: { color: palette[i % palette.length] },
      data: frames.flatMap((f, j) => (f.trading_day || view.values[j].has(key) ? [[f.date, priceOf(view.values[j].get(key))]] : [])),
      ...(i === 0 && current
        ? { markLine: { silent: true, symbol: 'none', lineStyle: { color: theme.textMuted, type: 'dotted' }, label: { show: false }, data: [{ xAxis: current.date }] } }
        : {}),
    })),
  }
}

/** Every drawn series' stored price on the current day, one row each; the series a signal or open episode marks that day stand out. */
export function buildReplayCrossSection(replay: ReplayLike, view: ReplayView, index: number, theme: ChartTheme, base: object): object {
  const frame = replay.frames[index]
  const marked = frame ? markedOn(frame) : new Set<string>()
  const points = view.drawn.flatMap((s, row) => {
    const p = frame ? priceOf(view.values[index].get(s.series_key)) : null
    return p === null ? [] : [{ key: s.series_key, row, price: p, raw: view.values[index].get(s.series_key)?.price ?? '' }]
  })
  const dot = (marked_: boolean) => ({
    type: 'scatter',
    name: marked_ ? 'Signal yoki ochiq epizod' : 'Saqlangan narx',
    symbolSize: marked_ ? 10 : 7,
    itemStyle: { color: marked_ ? theme.warning : theme.roles.primary, opacity: marked_ ? 1 : 0.7 },
    data: points.filter((p) => marked.has(p.key) === marked_).map((p) => ({ value: [p.price, p.row], name: view.labels.get(p.key) ?? p.key, raw: p.raw })),
  })
  return {
    ...base,
    animation: false,
    grid: { left: 72, right: 16, top: 32, bottom: 24 },
    legend: { top: 0, left: 72, textStyle: { color: theme.textMuted, fontSize: 12 } },
    tooltip: {
      ...(base as { tooltip: object }).tooltip,
      trigger: 'item',
      formatter: (p: { name?: string; data?: { raw?: string } }) => `${escapeHtml(p.name ?? '')}: <b>${escapeHtml(`${p.data?.raw ?? ''} ${view.unit}`)}</b>`,
    },
    xAxis: { ...yAxisOf(view, theme), name: view.unit, nameLocation: 'end' },
    yAxis: { type: 'value', show: false, min: -1, max: Math.max(view.drawn.length, 1) },
    series: [dot(false), dot(true)],
  }
}
