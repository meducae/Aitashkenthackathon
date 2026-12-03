/**
 * /qayta-korish's reading of the terminal state (directive 11, decision 62): the keys the replay applies, parsed by
 * the shared rules (a value that does not parse is dropped), and the keys present that it cannot apply, named so the
 * page says so instead of substituting a value. Stands in until web's useTerminalState() and terminalHref() land;
 * the page then reads and writes through them with the same rules.
 */
import { OBSERVED_FAMILY, type DataClass } from '../shared/dataClass'

/** The terminal state's keys (directive 11's lead scope), in its order. */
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
] as const
export type TerminalKey = (typeof TERMINAL_KEYS)[number]

/** The keys the replay applies; `range` too when `from` or `to` overrides it. */
const APPLIED: ReadonlySet<TerminalKey> = new Set(['product_key', 'entity', 'from', 'to', 'dataset_id', 'price_type', 'origin', 'frame', 'event', 'case'])

export type Origin = 'observed' | 'synthetic' | 'simulated'

export interface ReplayKeys {
  dataset_id: string | null
  product_key: string | null
  price_type: string | null
  from: string | null
  to: string | null
  frame: string | null
  event: string | null
  entity: string | null
  case: string | null
  origin: Origin | null
  /** Keys present in the URL that this view does not apply. */
  unapplied: TerminalKey[]
}

/** A calendar date in ISO form, or null: "2026-02-30" and "2026-1-5" do not parse. */
export function parseIsoDate(value: string | null): string | null {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return null
  const d = new Date(`${value}T00:00:00Z`)
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === value ? value : null
}

/** The same patterns as web's terminal state (web/src/workspace/terminal/state.ts), so the swap changes nothing. */
const ID = /^[\w.:~-]{1,128}$/
const EVENT = /^(episode|signal|event):[\w.:~-]{1,128}$/
const id = (value: string | null) => (value !== null && ID.test(value) ? value : null)
/** Whether a value can travel as a terminal id (a link with one that cannot would open on missing keys). */
export const isTerminalId = (value: string) => ID.test(value)
const ORIGINS: ReadonlySet<string> = new Set<Origin>(['observed', 'synthetic', 'simulated'])

export function readReplayKeys(params: URLSearchParams): ReplayKeys {
  let from = parseIsoDate(params.get('from'))
  let to = parseIsoDate(params.get('to'))
  // A reversed period is not a period: both ends are dropped.
  if (from && to && from > to) {
    from = null
    to = null
  }
  const event = params.get('event')
  const origin = params.get('origin')
  return {
    dataset_id: id(params.get('dataset_id')),
    product_key: id(params.get('product_key')),
    price_type: id(params.get('price_type')),
    from,
    to,
    frame: parseIsoDate(params.get('frame')),
    event: event !== null && EVENT.test(event) ? event : null,
    entity: id(params.get('entity')),
    case: id(params.get('case')),
    origin: origin !== null && ORIGINS.has(origin) ? (origin as Origin) : null,
    unapplied: TERMINAL_KEYS.filter((k) => params.has(k) && !APPLIED.has(k) && !(k === 'range' && (from || to))),
  }
}

/** Whether a replay's data class is of the requested origin; one origin per analysis, never mixed. */
export function originMatches(origin: Origin, dataClass: string): boolean {
  if (origin === 'observed') return OBSERVED_FAMILY.has(dataClass as DataClass)
  if (origin === 'synthetic') return dataClass === 'synthetic_evaluation'
  return dataClass === 'simulation_output'
}

/** A link to the replay of one dataset's product and price type over a period, in the terminal state's keys. */
export function replayHref(keys: { dataset_id: string; product_key: string; price_type: string; from?: string | null; to?: string | null; case?: string | null }): string {
  const p = new URLSearchParams({ dataset_id: keys.dataset_id, product_key: keys.product_key, price_type: keys.price_type })
  if (keys.from) p.set('from', keys.from)
  if (keys.to) p.set('to', keys.to)
  if (keys.case) p.set('case', keys.case)
  return `/qayta-korish?${p.toString()}`
}
