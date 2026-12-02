/** Datasets that cover a registry entry in the active mode, each with its data class (never mixed in one list). */
import { DataClassBadge } from '../shared/DataClassBadge'
import type { EntryCoverage } from './model'
import styles from './GoodsPage.module.css'

export function CoverageList({ items, empty = 'Kuzatuv yo‘q' }: { items: readonly EntryCoverage[]; empty?: string }) {
  if (!items.length) return <span className={styles.muted}>{empty}</span>
  return (
    <ul className={styles.coverage}>
      {items.map((c) => (
        <li key={`${c.dataset_id}:${c.data_class}`}>
          <span>{c.label}</span>
          <DataClassBadge value={c.data_class} size="sm" />
        </li>
      ))}
    </ul>
  )
}
