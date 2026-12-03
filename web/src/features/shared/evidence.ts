/**
 * Workspace evidence for one headline figure, in the shape of the public evidence model (PublicEvidence, session
 * landing): the sources with URL, retrieval time, sha256 and bytes; the rows used with their file line, date, value and
 * role; the formula; the method and its version; the figure as shown; limitations. Built only from API values: the
 * episode (surveillance) and each row's lineage (GET /sources/lineage).
 */
import { formatDate } from '../../lib/format'
import type { LineageOut } from './sourcesApi'

export interface EvidenceSource {
  file_name: string
  sha256: string
  bytes: number
  rows: number
  /** The source page the rows were taken from (the row's own link when it has one). */
  url: string | null
  /** When the ingestion run that stored the file finished. */
  retrieved_at: string | null
}

export type EvidenceRole = 'before' | 'step' | 'end'

export interface EvidenceRow {
  observation_id: string
  date: string
  value: string | null
  unit: string | null
  role: EvidenceRole
  file_sha256: string | null
  line: number | null
  raw: Record<string, string> | null
  /** The stored date and value against the raw row's: 'mismatch' is shown, never hidden. */
  check: 'match' | 'mismatch' | 'unchecked'
  raw_value: string | null
  raw_date: string | null
}

export interface Evidence {
  sources: EvidenceSource[]
  rows: EvidenceRow[]
  formula: string
  method: { id: string; version: string }
  shown: { value: number; precision: number; text: string }
  limitations: string[]
}

/** Raw columns that hold the row's price in the stored source files (CSV v1 and the uzex.uz monitoring file). */
const RAW_PRICE_KEYS = ['narx', 'price', 'value']
const RAW_URL_KEYS = ['manba', 'source_url', 'url']
const RAW_DATE_KEYS = ['sana', 'date']

function rawPrice(raw: Record<string, string> | null): string | null {
  if (!raw) return null
  for (const key of RAW_PRICE_KEYS) if (raw[key]) return raw[key]
  return null
}

function rawDate(raw: Record<string, string> | null): string | null {
  if (!raw) return null
  for (const key of RAW_DATE_KEYS) if (raw[key]) return raw[key]
  return null
}

/** Whether the stored date and value equal the raw row's (a raw row of another day is a mismatch whatever its price). */
export function checkRow(date: string, value: string | null, raw: Record<string, string> | null): EvidenceRow['check'] {
  const day = rawDate(raw)
  if (day !== null && day !== date) return 'mismatch'
  return checkValue(value, rawPrice(raw))
}

/** Whether the stored value equals the raw row's price (both as decimals; formatting differences do not count). */
export function checkValue(value: string | null, raw: string | null): EvidenceRow['check'] {
  if (value === null || raw === null) return 'unchecked'
  const a = Number(value)
  const b = Number(raw.replace(/\s/g, '').replace(',', '.'))
  if (!Number.isFinite(a) || !Number.isFinite(b)) return 'unchecked'
  return Math.abs(a - b) < 0.005 ? 'match' : 'mismatch'
}

export function evidenceRow(lineage: LineageOut, role: EvidenceRole): EvidenceRow {
  const raw = lineage.raw ?? null
  const rawValue = rawPrice(raw)
  return {
    observation_id: lineage.observation_id,
    date: lineage.obs_date,
    value: lineage.value,
    unit: lineage.unit_label,
    role,
    file_sha256: lineage.file?.sha256 ?? null,
    line: lineage.file ? lineage.line : null,
    raw,
    check: checkRow(lineage.obs_date, lineage.value, raw),
    raw_value: rawValue,
    raw_date: rawDate(raw),
  }
}

/** One source entry per stored file, with the latest finished ingestion run as its retrieval time. */
export function evidenceSources(lineages: readonly LineageOut[], fallbackUrl: string | null): EvidenceSource[] {
  const byFile = new Map<string, EvidenceSource>()
  for (const l of lineages) {
    if (!l.file || byFile.has(l.file.sha256)) continue
    const finished = l.ingestion_runs.map((r) => r.finished_at).filter((t): t is string => Boolean(t)).sort()
    const rowUrl = RAW_URL_KEYS.map((k) => l.raw?.[k]).find((v) => v && /^https?:\/\//.test(v))
    byFile.set(l.file.sha256, {
      file_name: l.file.name,
      sha256: l.file.sha256,
      bytes: l.file.bytes,
      rows: l.file.rows,
      url: rowUrl ?? fallbackUrl,
      retrieved_at: finished.at(-1) ?? null,
    })
  }
  return [...byFile.values()]
}

/** The version number of a method version ('market_dna/1.1.0' → '1.1.0'); the full id stays in a tooltip. */
export const versionNumber = (version: string): string => version.split('/').pop() || version

/** The role of an episode row: the price before the episode, a step, or the last price. */
export function episodeRole(date: string, episode: { before_date: string; end_date: string }): EvidenceRole {
  if (date === episode.before_date) return 'before'
  if (date === episode.end_date) return 'end'
  return 'step'
}

/** The figures of an episode that its evidence needs (structural, so any surveillance episode type fits). */
export interface EpisodeFigures {
  before_date: string
  end_date: string
  before_price: string
  end_price: string
  cumulative_pct: number
  rule_version: string
}

/** Evidence for an episode's R from its rows' lineage, rows in date order. */
export function episodeEvidence(
  episode: EpisodeFigures,
  lineages: readonly LineageOut[],
  sourceUrl: string | null,
  format: { price: (v: string) => string; percent: (v: number) => string },
  limitations: string[] = [],
): Evidence {
  return {
    sources: evidenceSources(lineages, sourceUrl),
    rows: lineages.map((l) => evidenceRow(l, episodeRole(l.obs_date, episode))).sort((a, b) => a.date.localeCompare(b.date)),
    // R is the episode's total, from the price before it to its last price; the page's one-day move is shown apart.
    formula: `Epizod jami R, ${formatDate(episode.before_date)} → ${formatDate(episode.end_date)}: R = 100 × (${format.price(episode.end_price)} / ${format.price(episode.before_price)} − 1) = ${format.percent(episode.cumulative_pct)}`,
    method: { id: 'price_episode', version: episode.rule_version },
    shown: { value: episode.cumulative_pct, precision: 2, text: format.percent(episode.cumulative_pct) },
    limitations,
  }
}
