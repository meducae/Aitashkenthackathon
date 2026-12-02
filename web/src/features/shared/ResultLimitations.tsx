/**
 * A result's limitations and warnings (quality.limitations, quality.warnings), shown under its chart. They carry the
 * caveats a reader needs to read the figure right (e.g. that published min/max bounds are not deal or offer prices,
 * the calendar basis, medians across entities, an unknown unit), so they are always visible, never collapsed.
 */
import type { AnalyticResult } from '../../api/generated/contracts'
import styles from './ResultLimitations.module.css'

export function ResultLimitations({ result }: { result: Pick<AnalyticResult, 'quality'> | undefined }) {
  return <LimitationsList warnings={result?.quality?.warnings ?? []} limitations={result?.quality?.limitations ?? []} />
}

/** The same lists for results that carry them outside `quality` (an uploaded file's verification). */
export function LimitationsList({ warnings = [], limitations = [] }: { warnings?: readonly string[]; limitations?: readonly string[] }) {
  if (warnings.length === 0 && limitations.length === 0) return null
  return (
    <div className={styles.block}>
      {warnings.length > 0 && (
        <ul className={styles.list} aria-label="Ogohlantirishlar">
          {warnings.map((text) => (
            <li key={text} className={styles.warning}>
              {text}
            </li>
          ))}
        </ul>
      )}
      {limitations.length > 0 && (
        <ul className={styles.list} aria-label="Cheklovlar">
          {limitations.map((text) => (
            <li key={text}>{text}</li>
          ))}
        </ul>
      )}
    </div>
  )
}
