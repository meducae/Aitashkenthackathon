import { Badge, type BadgeTone, Notice } from '../../design-system/components'
import {
  DATA_CLASS_ICON,
  DATA_CLASS_LABELS_UZ,
  NON_OBSERVED,
  SYNTHETIC_REGISTRY_LABEL,
  isDataClass,
  type DataClass,
} from './dataClass'

const TONE: Record<DataClass, BadgeTone> = {
  observed_public: 'primary',
  observed_authorized: 'primary',
  aggregated_observations: 'primary',
  estimated_parameters: 'neutral',
  synthetic_evaluation: 'warning',
  simulation_output: 'warning',
}

/** The data class of a record, result or screen: a glyph and the Uzbek label, never colour alone. */
export function DataClassBadge({ value, size = 'md' }: { value: string | null | undefined; size?: 'md' | 'sm' }) {
  if (!isDataClass(value)) return null
  return (
    <Badge tone={TONE[value]} icon={DATA_CLASS_ICON[value]} size={size}>
      {DATA_CLASS_LABELS_UZ[value]}
    </Badge>
  )
}

/**
 * Persistent label for data that is not an observation of the real market. Synthetic evaluation data (the organizer's
 * sample registry) is never a market or retail price, and its sellers are codes.
 */
export function NonObservedNotice({ value, datasetLabel }: { value: string | null | undefined; datasetLabel?: string }) {
  if (!isDataClass(value) || !NON_OBSERVED.has(value)) return null
  if (value === 'synthetic_evaluation') {
    return (
      <Notice tone="warning" live="off" title={SYNTHETIC_REGISTRY_LABEL}>
        {datasetLabel ? `${datasetLabel}: ` : ''}
        barcha yozuvlar o‘ylab topilgan. Narxlar bozor yoki chakana narx emas, sotuvchilar faqat kod bilan
        ko‘rsatiladi. Bu rejim faqat usullarni baholash uchun.
      </Notice>
    )
  }
  return (
    <Notice tone="warning" live="off" title="Simulyatsiya natijasi">
      Bu kuzatuv emas: model hisoblagan holatlar. Kuzatilgan ma’lumot bilan bir tahlilda aralashtirilmaydi.
    </Notice>
  )
}

/** Attribution link a source's terms require (uzex.uz: every surface that uses its data links to www.uzex.uz). */
export function SourceLink({ url, label = 'Manba' }: { url: string | null | undefined; label?: string }) {
  if (!url) return null
  let host = url
  try {
    host = new URL(url).host
  } catch {
    /* not an absolute URL: show it as given */
  }
  return (
    <span>
      {label}:{' '}
      <a href={url} target="_blank" rel="noreferrer noopener">
        {host}
      </a>
    </span>
  )
}
