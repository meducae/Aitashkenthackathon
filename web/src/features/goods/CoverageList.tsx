/**
 * Datasets that cover a registry entry in the active mode, as short source tags (decision 56): one tag per source and
 * data class ("narx.stat.uz", "SIAT", "uzex.uz ×2"), its class shown by the tag's icon and tone; the full dataset names
 * and class are the tag's title and its accessible text. Classes are never merged into one tag.
 */
import { Badge, VisuallyHidden } from '../../design-system/components'
import { DATA_CLASS_ICON, DATA_CLASS_LABELS_UZ, DATA_CLASS_TONE, isDataClass } from '../shared/dataClass'
import { coverageTags, type EntryCoverage } from './model'
import styles from './GoodsPage.module.css'

export function CoverageList({ items, empty = 'Kuzatuv yo‘q' }: { items: readonly EntryCoverage[]; empty?: string }) {
  if (!items.length) return <span className={styles.muted}>{empty}</span>
  return (
    <ul className={styles.coverage}>
      {coverageTags(items).map((tag) => {
        const cls = isDataClass(tag.dataClass) ? tag.dataClass : null
        const full = `${tag.labels.join('; ')}${cls ? ` (${DATA_CLASS_LABELS_UZ[cls]})` : ''}`
        return (
          <li key={`${tag.source}:${tag.dataClass}`} title={full}>
            <Badge size="sm" tone={cls ? DATA_CLASS_TONE[cls] : 'neutral'} icon={cls ? DATA_CLASS_ICON[cls] : undefined}>
              <span aria-hidden="true">
                {tag.source}
                {tag.labels.length > 1 ? ` ×${tag.labels.length}` : ''}
              </span>
              <VisuallyHidden>{full}</VisuallyHidden>
            </Badge>
          </li>
        )
      })}
    </ul>
  )
}
