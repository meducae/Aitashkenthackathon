/**
 * The episode jump ("Birjada shakar · 8–10-iyul 2024"): the sellers of one product over one period, side by side on the
 * same dates and price scale, each with its own rise episodes marked. Pure helpers; every value comes from the matrix
 * and episodes APIs. Nothing here links one seller's episode to another's: no flow, order or cause is inferred.
 */
import type { Episode, MatrixRow } from './types'

const MONTHS = ['yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentyabr', 'oktyabr', 'noyabr', 'dekabr']

function parts(iso: string): [number, number, number] {
  const [y, m, d] = iso.split('-').map(Number)
  return [y, m, d]
}

/** "8–10-iyul 2024", "29-iyun – 3-iyul 2024" or "30-dekabr 2024 – 2-yanvar 2025" (Uzbek Latin day ranges). */
export function formatDayRange(from: string, to: string): string {
  const [y1, m1, d1] = parts(from)
  const [y2, m2, d2] = parts(to)
  if (from === to) return `${d1}-${MONTHS[m1 - 1]} ${y1}`
  if (y1 === y2 && m1 === m2) return `${d1}–${d2}-${MONTHS[m1 - 1]} ${y1}`
  if (y1 === y2) return `${d1}-${MONTHS[m1 - 1]} – ${d2}-${MONTHS[m2 - 1]} ${y1}`
  return `${d1}-${MONTHS[m1 - 1]} ${y1} – ${d2}-${MONTHS[m2 - 1]} ${y2}`
}

/** A product label inside a sentence: "Shakar" → "shakar" (labels that start with an acronym stay as they are). */
function inSentence(label: string): string {
  return label.length > 1 && label[1] === label[1].toLowerCase() ? label[0].toLowerCase() + label.slice(1) : label
}

/** "Birjada shakar TS-2 · 8–10-iyul 2024": the product's name (its label before the first " · ") and the chosen days. */
export function jumpTitle(productLabel: string, from: string, to: string): string {
  return `Birjada ${inSentence(productLabel.split(' · ')[0])} · ${formatDayRange(from, to)}`
}

/** ISO date `days` calendar days away (UTC, so no time zone moves the day). */
export function addDays(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + days)
  return d.toISOString().slice(0, 10)
}

/** Days shown on each side of the chosen days, so the run's start and its end stand out against what came before and after. */
export const PAD_DAYS = 7

/** The days the panels show: the chosen days and a week on each side. */
export function jumpWindow(from: string, to: string): { from: string; to: string } {
  return { from: addDays(from, -PAD_DAYS), to: addDays(to, PAD_DAYS) }
}

/** The jump to an episode's days: every seller of its product and price type over the same days. */
export function jumpHref(episode: Pick<Episode, 'dataset_id' | 'product_key' | 'price_type' | 'start_date' | 'end_date'>, synthetic: boolean): string {
  const p = new URLSearchParams({
    dataset: episode.dataset_id,
    product: episode.product_key,
    price_type: episode.price_type,
    from: episode.start_date,
    to: episode.end_date,
  })
  if (synthetic) p.set('eval', '1')
  return `/uzex/davr?${p.toString()}`
}

/** GAPS 04.5: the price explanation (/narx-izohi, dna's request page) prefilled for an episode or a signal: dataset,
 * product, the enterprise, the price type and the event window; a synthetic item keeps the synthetic mode (eval=1).
 * The explanation describes the price; it is never a finding about the enterprise. */
export function explanationHref(target: {
  dataset_id: string
  product_key: string
  entity_id?: string | null
  price_type?: string | null
  start_date: string
  end_date: string
  data_class: string
}): string {
  const p = new URLSearchParams({ dataset: target.dataset_id, product: target.product_key })
  if (target.entity_id) p.set('entity', target.entity_id)
  if (target.price_type) p.set('price_type', target.price_type)
  p.set('start', target.start_date)
  p.set('end', target.end_date)
  if (target.data_class === 'synthetic_evaluation') p.set('eval', '1')
  return `/narx-izohi?${p.toString()}`
}

/** One price scale for every panel, so the sellers compare on the same axis (observed prices only, 2 % margin). */
export function sharedPriceRange(rows: readonly Pick<MatrixRow, 'cells'>[]): { min: number; max: number } | null {
  const prices = rows.flatMap((r) => r.cells.filter((c) => c.status === 'observed' && c.price != null).map((c) => Number(c.price)))
  if (!prices.length) return null
  const lo = Math.min(...prices)
  const hi = Math.max(...prices)
  const pad = Math.max((hi - lo) * 0.02, hi * 0.001, 1)
  return { min: Math.floor(lo - pad), max: Math.ceil(hi + pad) }
}

/** One of a seller's episodes in the window, with its first rise as the matrix shows it (null outside the window). */
export interface PanelEpisode {
  episode: Episode
  firstPrice: number | null
  firstChangePct: number | null
}

export interface PanelSeries {
  /** [date, observed price or null]: missing observations stay gaps; non-trading days are left out. */
  points: [string, number | null][]
  episodes: PanelEpisode[]
}

/** A seller's line and its own episodes, oldest first (matched by series key, so price types never mix). */
export function panelSeries(row: Pick<MatrixRow, 'series_key' | 'cells'>, dates: readonly string[], episodes: readonly Episode[]): PanelSeries {
  const byDate = new Map(row.cells.map((c) => [c.date, c]))
  const points: [string, number | null][] = []
  for (const d of dates) {
    const c = byDate.get(d)
    if (c?.status === 'non_trading') continue
    points.push([d, c?.status === 'observed' && c.price != null ? Number(c.price) : null])
  }
  const own = episodes.filter((e) => e.series_key === row.series_key).sort((a, b) => a.start_date.localeCompare(b.start_date))
  return {
    points,
    episodes: own.map((episode) => {
      const first = byDate.get(episode.start_date)
      const observed = first?.status === 'observed' && first.price != null
      return {
        episode,
        firstPrice: observed ? Number(first.price) : null,
        firstChangePct: observed ? (first.change_pct ?? null) : null,
      }
    }),
  }
}

/** The episodes that touch the chosen days (their rises, start to end). */
export function focusEpisodes(list: readonly PanelEpisode[], focus: { from: string; to: string }): PanelEpisode[] {
  return list.filter((e) => e.episode.start_date <= focus.to && e.episode.end_date >= focus.from)
}

/** The latest observed day over all panels (the page's "holati"), or null. */
export function latestObserved(rows: readonly Pick<MatrixRow, 'cells'>[]): string | null {
  let latest: string | null = null
  for (const r of rows) for (const c of r.cells) if (c.status === 'observed' && (latest === null || c.date > latest)) latest = c.date
  return latest
}
