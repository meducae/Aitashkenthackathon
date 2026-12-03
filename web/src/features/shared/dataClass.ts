/**
 * Data classes of directive 04 as the workspace shows them. Mirrors `DATA_CLASS_LABELS_UZ` in
 * server/src/xray/core/schemas.py; the enum itself is the generated `Provenance` type, so a new class fails typecheck
 * here until it has a label.
 */
import type { Provenance } from '../../api/generated/contracts'
import type { BadgeTone } from '../../design-system/components'
import type { IconName } from '../../design-system/icons/registry'

export type DataClass = Provenance

export const DATA_CLASS_LABELS_UZ: Record<DataClass, string> = {
  observed_public: 'Kuzatilgan · ochiq manba',
  observed_authorized: 'Kuzatilgan · ruxsatli',
  aggregated_observations: 'Agregat kuzatuv',
  estimated_parameters: 'Baholangan',
  synthetic_evaluation: 'Sintetik baholash',
  simulation_output: 'Simulyatsiya',
}

/** One glyph per class so the badge never relies on colour. */
export const DATA_CLASS_ICON: Record<DataClass, IconName> = {
  observed_public: 'eye',
  observed_authorized: 'shield-check',
  aggregated_observations: 'layer',
  estimated_parameters: 'graph',
  synthetic_evaluation: 'flask',
  simulation_output: 'diagram',
}

/** Classes that are not observations of the real market: never mixed with observed data, always labelled. */
/** Badge tone of each class: observed families in the primary, synthetic and simulated in caution. */
export const DATA_CLASS_TONE: Record<DataClass, BadgeTone> = {
  observed_public: 'primary',
  observed_authorized: 'primary',
  aggregated_observations: 'primary',
  estimated_parameters: 'neutral',
  synthetic_evaluation: 'warning',
  simulation_output: 'warning',
}

export const NON_OBSERVED: ReadonlySet<DataClass> = new Set<DataClass>(['synthetic_evaluation', 'simulation_output'])

/** Observed data (published, authorized or aggregated observations): no estimates, samples or simulations. */
export const OBSERVED_FAMILY: ReadonlySet<DataClass> = new Set<DataClass>(['observed_public', 'observed_authorized', 'aggregated_observations'])

/** The persistent label of the organizer's sample registry (CONTRACTS.md, data honesty rules). */
export const SYNTHETIC_REGISTRY_LABEL = 'Sintetik baholash — tashkilotchi namunasi'

export function isDataClass(value: string | null | undefined): value is DataClass {
  return value != null && Object.hasOwn(DATA_CLASS_LABELS_UZ, value)
}

export function dataClassLabel(value: string | null | undefined): string {
  return isDataClass(value) ? DATA_CLASS_LABELS_UZ[value] : (value ?? '–')
}
