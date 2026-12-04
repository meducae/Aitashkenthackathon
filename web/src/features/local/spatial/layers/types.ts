/**
 * The map layer registry's entry type (directive 11 §7, decision 65; NARX-NAZORATI §13.3).
 *
 * A layer is a typed entry: its legend fields and a provider hook. The map draws every layer the same way from these
 * fields, so no layer brings its own colours, heights or geometry, and every legend states the same things (method,
 * unit, source, period, scale, height range, missing data, coverage, resolution).
 *
 * Owners keep their provider in their own feature folder and export their definitions; atlas lists them in the
 * registry. Rules every provider keeps:
 * - Values come from an analytics service over the current snapshot. The client computes no figures.
 * - One provenance class per response (`dataClass`). Demo rows (decision 53) are their own response with `demo: true`,
 *   never mixed with observed values on one scale.
 * - Signed values (changes, deviations) use the diverging scale and are never extruded.
 * - A unit the provider has no value for is left out of `values`: the map draws it with the layer's `missing` fill.
 *   A value withheld on purpose (a privacy minimum) goes in `withheld` with its reason.
 * - `domain` covers every period of the series at the asked resolution when the service gives it (scope `series`),
 *   so a value gets the same colour and height in every region and frame; otherwise the shown period (scope `period`),
 *   and the legend says so.
 */
import type { Provenance } from '../../../../api/generated/contracts'

/** The geographic units a layer has values for: the 14 regions, or the districts of one region. */
export type LayerResolution = 'region' | 'district'

/**
 * - sequential: levels (prices, counts that are never negative);
 * - diverging: signed values around zero (changes, deviations from a benchmark);
 * - warning: signal counts and shares of a monitoring rule.
 */
export type LayerScale = 'sequential' | 'diverging' | 'warning'

/** 3D heights: linear in the value from zero, as bars are (no truncated base). */
export interface LayerExtrusion {
  /** Height of the domain's maximum, in metres, at each resolution; a value of 0 has no height. */
  maxHeight: Record<LayerResolution, number>
}

/** What a unit without a value shows. */
export interface LayerMissing {
  /** `none`: hatched, no value for this unit and period; `neutral`: drawn quiet, no claim (not collected here). */
  fill: 'none' | 'neutral'
  /** The legend's words for it, e.g. «kuzatuv yo‘q» or «mavjud emas»; the observed-data layers say «kuzatuv yo‘q». */
  label: string
}

/** What a provider is asked: the units shown and the terminal state's fields it may read. */
export interface LayerQuery {
  resolution: LayerResolution
  /** The region (4-digit SOATO code) whose districts are asked; null at the region resolution. */
  region: string | null
  productKey: string | null
  productId: string | null
  datasetId: string | null
  /** The terminal state's `frame` (an ISO date); null: the newest period. */
  frame: string | null
  /** The observations price type the view shows (data's layers); other providers ignore it. */
  priceType?: string | null
}

export interface LayerValue {
  /** The number the scale uses (signed for a diverging layer). */
  value: number
  /** The text shown, verbatim from the service where it gives one. */
  text: string
  /** The value for assistive technology, without the unit's name, e.g. «12 419 so‘m/kg, o‘sish 83». */
  spoken: string
  change?: { text: string; direction: 'up' | 'down' | 'flat' }
}

export interface LayerDomain {
  min: number
  max: number
  /** `series`: every period of the series at this resolution (fixed across regions and frames); `period`: the shown one. */
  scope: 'series' | 'period'
}

export interface LayerValues {
  /** `unavailable`: the layer has nothing for this query (another product, resolution or region); `reason` says why. */
  status: 'pending' | 'error' | 'ready' | 'unavailable'
  /** One line in Uzbek for `error` and `unavailable`. */
  reason?: string
  /** Values by SOATO code (4 digits for regions, 7 for districts). */
  values: ReadonlyMap<string, LayerValue>
  /** Units withheld on purpose, with the reason (drawn neutral; the reason is in the tooltip and the legend). */
  withheld?: ReadonlyMap<string, string>
  unit: string | null
  /** The observation period shown, as the legend says it (e.g. «25-noyabr 2026», «2026-yil noyabr»). */
  period: string | null
  dataClass: Provenance | null
  /** Demo rows (decision 53): shown with DemoBadge, never coloured on one scale with observed values. */
  demo?: boolean
  source: { label: string; url?: string | null } | null
  domain: LayerDomain | null
  /** Limitations the legend lists, one line each. */
  notes?: readonly string[]
}

export interface MapLayerDefinition {
  /** Registry id, `domain.name` (the terminal state's `layer`): lowercase letters, digits, `_`, `.` and `-`. */
  id: string
  owner: 'data' | 'surveillance' | 'intl' | 'fiscal'
  /** One or two words, in the layer picker and the legend. */
  title: string
  /** One line: how the value is computed. */
  method: string
  /** Where values exist at all, e.g. «14 hudud», «faqat Toshkent shahri». */
  coverage: string
  resolution: readonly LayerResolution[]
  scale: LayerScale
  /** Null for signed values: they are never extruded. */
  extrusion: LayerExtrusion | null
  missing: LayerMissing
  /**
   * The provider, a React hook. The map calls it for the shown layer only, in a component keyed by the layer id and
   * the resolution, so its own hooks keep their order.
   */
  useValues: (query: LayerQuery) => LayerValues
}
