/**
 * The terminal state (directive 11, decision 62): one URL-backed analytical context that every workspace view reads
 * and writes, so the product, place, period, source, origin, event, case and run chosen in one view hold in the next.
 * Pure parsing and serialisation; the hook is in useTerminalState.ts.
 *
 * Rules:
 * - A value that does not parse is dropped, never replaced with a guess.
 * - A district sets its region (its SOATO prefix); a region on its own clears a district outside it.
 * - `from`/`to` override `range`.
 * - Page-local keys (`tab`, `sort`, `q`, `offset`, `page`) are not terminal state: a view keeps its own, and links to
 *   another view drop them.
 * - Legacy keys are read once, rewritten to the terminal keys and dropped.
 */

export const RANGES = ['1W', '1M', '3M', '6M', '1Y', 'ALL'] as const
export const MARKETS = ['exchange', 'retail'] as const
export const ORIGINS = ['observed', 'synthetic', 'simulated'] as const
export const CHARTS = ['line', 'area', 'baseline', 'step', 'range'] as const
export const EVENT_KINDS = ['episode', 'signal', 'event'] as const

export type Range = (typeof RANGES)[number]
export type Market = (typeof MARKETS)[number]
export type Origin = (typeof ORIGINS)[number]
export type ChartKind = (typeof CHARTS)[number]
export type EventKind = (typeof EVENT_KINDS)[number]

export interface TerminalState {
  /** Regulatory registry product id. */
  product_id: string | null
  /** Comparable product specification (observations product key). */
  product_key: string | null
  /** SOATO region code (4 digits). */
  region: string | null
  /** SOATO district code (7 digits); its region is its first four digits. */
  district: string | null
  /** Observations entity id (an enterprise). */
  entity: string | null
  /** Independent economic owner id; only where ownership is verified. */
  owner: string | null
  range: Range | null
  /** Explicit period, ISO dates; they override `range`. */
  from: string | null
  to: string | null
  dataset_id: string | null
  price_type: string | null
  market: Market | null
  /** The data origin of the analysis: one per analysis, never mixed. */
  origin: Origin | null
  chart: ChartKind | null
  /** A map layer id from atlas's registry. */
  layer: string | null
  /** Replay frame: the ISO date of a recorded observation. */
  frame: string | null
  /** `episode:<id>`, `signal:<key>` or `event:<id>`. */
  event: string | null
  case: string | null
  run: string | null
}

export type TerminalKey = keyof TerminalState
export type TerminalPatch = Partial<TerminalState>

export const TERMINAL_KEYS = [
  'product_id',
  'product_key',
  'region',
  'district',
  'entity',
  'owner',
  'range',
  'from',
  'to',
  'dataset_id',
  'price_type',
  'market',
  'origin',
  'chart',
  'layer',
  'frame',
  'event',
  'case',
  'run',
] as const satisfies readonly TerminalKey[]

export const PAGE_LOCAL_KEYS = ['tab', 'sort', 'q', 'offset', 'page'] as const

export const EMPTY_TERMINAL_STATE: TerminalState = Object.freeze(
  Object.fromEntries(TERMINAL_KEYS.map((k) => [k, null])) as unknown as TerminalState,
)

const ID = /^[\w.:~-]{1,128}$/
const REGION = /^\d{4}$/
const DISTRICT = /^\d{7}$/
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/
const LAYER = /^[a-z0-9][a-z0-9_.-]{0,63}$/
const EVENT = /^(episode|signal|event):[\w.:~-]{1,128}$/

function isoDate(value: string): string | null {
  if (!ISO_DATE.test(value)) return null
  const [y, m, d] = value.split('-').map(Number)
  const date = new Date(Date.UTC(y, m - 1, d))
  return date.getUTCFullYear() === y && date.getUTCMonth() === m - 1 && date.getUTCDate() === d ? value : null
}

function oneOf<T extends string>(values: readonly T[]) {
  return (value: string): T | null => ((values as readonly string[]).includes(value) ? (value as T) : null)
}

function matching(pattern: RegExp) {
  return (value: string): string | null => (pattern.test(value) ? value : null)
}

const PARSERS: { [K in TerminalKey]: (value: string) => TerminalState[K] } = {
  product_id: matching(ID),
  product_key: matching(ID),
  region: matching(REGION),
  district: matching(DISTRICT),
  entity: matching(ID),
  owner: matching(ID),
  range: oneOf(RANGES),
  from: isoDate,
  to: isoDate,
  dataset_id: matching(ID),
  price_type: matching(ID),
  market: oneOf(MARKETS),
  origin: oneOf(ORIGINS),
  chart: oneOf(CHARTS),
  layer: matching(LAYER),
  frame: isoDate,
  event: matching(EVENT),
  case: matching(ID),
  run: matching(ID),
}

/** The region a district belongs to: its SOATO prefix. */
export function regionOfDistrict(district: string): string {
  return district.slice(0, 4)
}

/** Keeps place and period consistent: a district implies its region; a reversed period is dropped. */
function normalise(state: TerminalState): TerminalState {
  const next = { ...state }
  if (next.district) {
    if (next.region && next.region !== regionOfDistrict(next.district)) next.district = null
    else next.region = regionOfDistrict(next.district)
  }
  if (next.from && next.to && next.from > next.to) {
    next.from = null
    next.to = null
  }
  return next
}

/** Reads the terminal keys from a URL's search parameters; anything that does not parse is left out. */
export function parseTerminalState(params: URLSearchParams): TerminalState {
  const state = { ...EMPTY_TERMINAL_STATE } as Record<TerminalKey, string | null>
  for (const key of TERMINAL_KEYS) {
    const raw = params.get(key)
    state[key] = raw == null || raw === '' ? null : PARSERS[key](raw)
  }
  return normalise(state as unknown as TerminalState)
}

/**
 * Applies a patch: a region on its own clears the district (unless the patch names the district too or it lies in the
 * new region); a district sets its region.
 */
export function applyPatch(state: TerminalState, patch: TerminalPatch): TerminalState {
  // A patch value goes through the same parser as the URL: one that does not parse clears its key.
  const parsed: Record<string, string | null> = {}
  for (const [key, value] of Object.entries(patch) as [TerminalKey, string | null | undefined][]) {
    if (!(key in PARSERS)) continue
    parsed[key] = value == null || value === '' ? null : PARSERS[key](String(value))
  }
  patch = parsed as TerminalPatch
  const next: TerminalState = { ...state, ...patch }
  if ('region' in patch && !('district' in patch) && next.district && next.region !== regionOfDistrict(next.district)) {
    next.district = null
  }
  if ('district' in patch && patch.district) next.region = regionOfDistrict(patch.district)
  return normalise(next)
}

/** Writes the terminal keys into `base` (other keys kept), in the order of TERMINAL_KEYS; empty values removed. */
export function writeTerminalState(state: TerminalState, base?: URLSearchParams): URLSearchParams {
  const out = new URLSearchParams(base)
  for (const key of TERMINAL_KEYS) out.delete(key)
  for (const key of TERMINAL_KEYS) {
    const value = state[key]
    if (value) out.set(key, value)
  }
  return out
}

/**
 * Legacy keys and what they become. `product` and `mahsulot` are a single product key (a repeated `product` is the
 * UZEX matrix's own multi-select and stays); `davr` (/hududlar's week, its first day: the observation's recorded date)
 * is a replay frame; `eval=1` is the synthetic origin.
 */
const LEGACY: Record<string, (value: string) => TerminalPatch | null> = {
  viloyat: (v) => ({ region: v }),
  tuman: (v) => ({ district: v }),
  davr: (v) => ({ frame: v }),
  product: (v) => ({ product_key: v }),
  mahsulot: (v) => ({ product_key: v }),
  dataset: (v) => ({ dataset_id: v }),
  episode: (v) => ({ event: `episode:${v}` }),
  signal_key: (v) => ({ event: `signal:${v}` }),
  eval: (v) => (v === '1' ? { origin: 'synthetic' } : null),
}

export const LEGACY_KEYS = Object.keys(LEGACY)

/**
 * Rewrites legacy keys to terminal keys. Returns null when there is nothing to rewrite. A terminal key already present
 * wins over its legacy spelling; a legacy value that does not parse is dropped like any other.
 */
export function migrateLegacyParams(params: URLSearchParams): URLSearchParams | null {
  const present = LEGACY_KEYS.filter((k) => params.has(k) && !(k === 'product' && params.getAll(k).length > 1))
  if (present.length === 0) return null
  const out = new URLSearchParams(params)
  const patch: Record<string, string> = {}
  for (const key of present) {
    const value = params.get(key) ?? ''
    out.delete(key)
    const mapped = LEGACY[key](value)
    if (!mapped) continue
    for (const [k, v] of Object.entries(mapped)) {
      if (!params.has(k) && v != null && !(k in patch)) patch[k] = String(v)
    }
  }
  for (const [k, v] of Object.entries(patch)) {
    const parsed = PARSERS[k as TerminalKey](v)
    if (parsed) out.set(k, parsed)
  }
  return out
}

/**
 * A link to another workspace view that carries the terminal state (and an optional patch) but none of this view's
 * page-local keys. `path` may carry its own query, which wins for the keys it names.
 */
export function terminalHref(path: string, state: TerminalState, patch: TerminalPatch = {}): string {
  const hashAt = path.indexOf('#')
  const hash = hashAt >= 0 ? path.slice(hashAt) : ''
  const beforeHash = hashAt >= 0 ? path.slice(0, hashAt) : path
  const queryAt = beforeHash.indexOf('?')
  const pathname = queryAt >= 0 ? beforeHash.slice(0, queryAt) : beforeHash
  const rawOwn = new URLSearchParams(queryAt >= 0 ? beforeHash.slice(queryAt + 1) : '')
  // The link's own query (legacy keys read as terminal keys) wins for the keys it names; repeated keys stay repeated.
  const own = migrateLegacyParams(rawOwn) ?? rawOwn
  const params = writeTerminalState(applyPatch(state, patch))
  for (const key of new Set(own.keys())) {
    params.delete(key)
    for (const value of own.getAll(key)) params.append(key, value)
  }
  const search = params.toString()
  return `${pathname}${search ? `?${search}` : ''}${hash}`
}

/** Whether two states are the same analysis (every key equal). */
export function sameState(a: TerminalState, b: TerminalState): boolean {
  return TERMINAL_KEYS.every((k) => a[k] === b[k])
}

/** True when a patch changes only the replay frame: scrubbing replaces the history entry instead of adding one. */
export function isScrub(patch: TerminalPatch): boolean {
  const keys = Object.keys(patch)
  return keys.length > 0 && keys.every((k) => k === 'frame')
}
