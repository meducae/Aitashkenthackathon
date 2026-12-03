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
/** One recorded date per step while playing, at 1× speed. */
export const REPLAY_STEP_MS = 800
/**
 * Playback speeds; the step time is REPLAY_STEP_MS divided by the speed. Each step replaces the URL's `frame`, and
 * browsers cap history writes (WebKit: 100 per 30 s), so the fastest step stays at 400 ms.
 */
export const REPLAY_SPEEDS = [0.5, 1, 2] as const
export type ReplaySpeed = (typeof REPLAY_SPEEDS)[number]

/** xray-surveillance's kind for a data issue on a day (a scale break, or two prices for one series): never a rise. */
export const DATA_ISSUE_KIND = 'insufficient_data'
export const isDataIssue = (s: { kind: string }) => s.kind === DATA_ISSUE_KIND

/**
 * The dates a replay frame may stand on (the terminal state's `frame`): those with at least one stored observation.
 * The server's list when it gives one, else the frames that hold a value; never a day without a recorded price.
 */
export function recordedDates(replay: ReplayLike): string[] {
  if (replay.observation_dates) {
    const inFrames = new Set(replay.frames.map((f) => f.date))
    return replay.observation_dates.filter((d) => inFrames.has(d))
  }
  return replay.frames.filter((f) => f.values.length > 0).map((f) => f.date)
}

/** The recorded date a requested date lands on: the first at or after it (when what it marks is known), else the last before. */
export function snapToRecorded(recorded: readonly string[], date: string): string | null {
  if (recorded.length === 0) return null
  return recorded.find((d) => d >= date) ?? recorded[recorded.length - 1]
}

/** A signal's title with its series, once: surveillance's titles usually name the series already. */
export const titleWithSeries = (title: string, label: string) => (title.includes(label) ? title : `${title} · ${label}`)

export interface ReplayAnnotation {
  key: string
  date: string
  kind: 'signal' | 'episode' | 'data_issue'
  label: string
}

/**
 * The replay's annotations, in date order: each signal and data issue on the day it is first known, each episode on its
 * start day; only those inside the replay's window.
 */
export function annotationsOf(replay: ReplayLike, labels: ReadonlyMap<string, string>): ReplayAnnotation[] {
  const first = replay.frames[0]?.date
  const last = replay.frames[replay.frames.length - 1]?.date
  if (!first || !last) return []
  const seen = new Set<string>()
  const out: ReplayAnnotation[] = []
  for (const f of replay.frames) {
    for (const s of f.signals) {
      const key = `signal:${s.signal_key}`
      if (seen.has(key)) continue
      seen.add(key)
      out.push({ key, date: f.date, kind: isDataIssue(s) ? 'data_issue' : 'signal', label: titleWithSeries(s.title, labels.get(s.series_key) ?? s.series_key) })
    }
    for (const e of f.episodes) {
      const key = `episode:${e.episode_key}`
      if (seen.has(key)) continue
      seen.add(key)
      if (e.start_date < first || e.start_date > last) continue
      out.push({ key, date: e.start_date, kind: 'episode', label: `Epizod boshlandi · ${labels.get(e.series_key) ?? e.series_key}` })
    }
  }
  return out.sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0))
}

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

/** The series a frame marks: a rise signal raised or an episode open as known that day (data issues are not rises). */
export function markedOn(frame: ReplayFrameLike): Set<string> {
  return new Set([...frame.signals.filter((s) => !isDataIssue(s)).map((s) => s.series_key), ...frame.episodes.filter((e) => e.status === 'ongoing').map((e) => e.series_key)])
}

/** The series with a data issue known that day (drawn apart from rises). */
export function issuesOn(frame: ReplayFrameLike): Set<string> {
  return new Set(frame.signals.filter(isDataIssue).map((s) => s.series_key))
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
  // The fixed extremes are not ticks: labelling them crowds the nearest tick.
  axisLabel: { color: theme.textMuted, formatter: (v: number) => formatNumber(v), showMinLabel: false, showMaxLabel: false },
  splitLine: { lineStyle: { color: theme.grid } },
})

/**
 * The followed series from the first day up to the current frame. Sessions without a stored price are null (a gap);
 * days without a session are left out unless a price is stored for them (a file may date an observation to such a
 * day), so a line spans a weekend but never a missing observation. The tooltip shows the stored strings, unrounded.
 */
export function buildReplayTimeline(
  replay: ReplayLike,
  view: ReplayView,
  focus: readonly string[],
  index: number,
  theme: ChartTheme,
  base: object,
  annotations: readonly ReplayAnnotation[] = [],
): object {
  const frames = replay.frames.slice(0, index + 1)
  const frameAt = new Map(replay.frames.map((f, j) => [f.date, j]))
  const palette = theme.categorical.length > 0 ? theme.categorical : [theme.roles.primary]
  const current = replay.frames[index]
  // Only what was known by the current frame is annotated: a later signal never shows early.
  const known = current ? annotations.filter((a) => a.date <= current.date) : []
  const annotationColour = { signal: theme.warning, episode: theme.roles.benchmark, data_issue: theme.textMuted }
  return {
    ...base,
    animation: false,
    // Room under the legend for the unit above the price axis.
    grid: { left: 72, right: 16, top: 48, bottom: 24 },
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
      // Dates only: a short replay never repeats one day's label at sub-day ticks.
      minInterval: 86_400_000,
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
        ? {
            markLine: {
              silent: true,
              symbol: 'none',
              lineStyle: { color: theme.textMuted, type: 'dotted' },
              label: { show: false },
              data: [
                ...known.map((a) => ({ xAxis: a.date, lineStyle: { color: annotationColour[a.kind], type: a.kind === 'data_issue' ? 'dashed' : 'solid', width: 1, opacity: 0.8 } })),
                { xAxis: current.date },
              ],
            },
          }
        : {}),
    })),
  }
}

/** Every drawn series' stored price on the current day, one row each; the series a signal or open episode marks that day stand out. */
export function buildReplayCrossSection(replay: ReplayLike, view: ReplayView, index: number, theme: ChartTheme, base: object): object {
  const frame = replay.frames[index]
  const marked = frame ? markedOn(frame) : new Set<string>()
  const issues = frame ? issuesOn(frame) : new Set<string>()
  // A data issue comes first: a value under a scale break is a data question before it is a price movement.
  const kindOf = (key: string): 'plain' | 'marked' | 'issue' => (issues.has(key) ? 'issue' : marked.has(key) ? 'marked' : 'plain')
  const points = view.drawn.flatMap((s, row) => {
    const p = frame ? priceOf(view.values[index].get(s.series_key)) : null
    return p === null ? [] : [{ key: s.series_key, row, price: p, raw: view.values[index].get(s.series_key)?.price ?? '' }]
  })
  const look = {
    plain: { name: 'Saqlangan narx', symbol: 'circle', size: 7, color: theme.roles.primary, opacity: 0.7 },
    marked: { name: 'Signal yoki ochiq epizod', symbol: 'circle', size: 10, color: theme.warning, opacity: 1 },
    issue: { name: 'Ma’lumot muammosi', symbol: 'emptyCircle', size: 10, color: theme.textMuted, opacity: 1 },
  } as const
  const dot = (kind: 'plain' | 'marked' | 'issue') => ({
    type: 'scatter',
    name: look[kind].name,
    symbol: look[kind].symbol,
    symbolSize: look[kind].size,
    itemStyle: { color: look[kind].color, opacity: look[kind].opacity },
    data: points.filter((p) => kindOf(p.key) === kind).map((p) => ({ value: [p.price, p.row], name: view.labels.get(p.key) ?? p.key, raw: p.raw })),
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
    series: [dot('plain'), dot('marked'), dot('issue')],
  }
}
