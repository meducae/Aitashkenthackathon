/**
 * The dated district comparison: every district of the region in the selected period, its value, the change from its own
 * previous observed period and the source line; first, when it shares the districts' basis, the region's own row as the
 * benchmark. It carries the same selection as the map and is the whole workspace when WebGL is not available.
 */
import { formatDate } from '../../lib/format'
import type { DistrictKey } from './districtIndex'
import { DIRECTION_MARK, changeSpoken, formatChange, formatPrice } from './format'
import { displayChange, displayValue, type DisplayChange, type KeyedObservation } from './model'
import styles from './Local.module.css'

/** The region's own row in the period, on the districts' basis (`benchmarkOf`). */
export interface TableBenchmark {
  /** The region's name as the stat agency writes it ("Andijon viloyati"). */
  label: string
  value: { value: string; unit: string }
  change: DisplayChange | null
  /** The compared period: the source's day, else the period's first day. */
  previousDay: string | null
}

export interface DistrictTableProps {
  caption: string
  /** Every district of the region (the cities without an OSM boundary included). */
  districts: readonly DistrictKey[]
  observations: ReadonlyMap<string, KeyedObservation>
  benchmark?: TableBenchmark | null
  /** Whether the period's rows are shown in their published unit (one basis for the whole table). */
  published: boolean
  selected: string | null
  onSelect: (soato: string) => void
}

export function DistrictTable({ caption, districts, observations, benchmark = null, published, selected, onSelect }: DistrictTableProps) {
  const ordered = [...districts].sort(
    (a, b) => Number(observations.has(b.soato)) - Number(observations.has(a.soato)) || a.label.localeCompare(b.label, 'uz'),
  )
  return (
    <div className={styles.tableFrame}>
      <table className={styles.table}>
        <caption className={styles.tableCaption}>{caption}</caption>
        <thead>
          <tr>
            <th scope="col">Tuman</th>
            <th scope="col" className={styles.num}>
              Narx
            </th>
            <th scope="col" className={styles.num}>
              Oldingi kuzatuvdan
            </th>
            <th scope="col">Oldingi kuzatuv</th>
            <th scope="col">Manba satri</th>
          </tr>
        </thead>
        <tbody>
          {benchmark ? (
            <tr className={styles.rowBenchmark}>
              <th scope="row">
                <span className={styles.districtName}>{benchmark.label}</span> <span className={styles.muted}>· hudud satri</span>
              </th>
              <td className={styles.num}>
                {formatPrice(benchmark.value.value)} <span className={styles.unit}>{benchmark.value.unit}</span>
              </td>
              <td className={styles.num}>
                {benchmark.change ? (
                  <span className={styles.change} data-direction={benchmark.change.direction}>
                    <span aria-hidden="true">{DIRECTION_MARK[benchmark.change.direction]} </span>
                    <span aria-hidden="true">{formatChange(benchmark.change.value)}</span>
                    <span className={styles.visuallyHidden}>{changeSpoken(benchmark.change)}</span>
                  </span>
                ) : (
                  <span className={styles.muted}>–</span>
                )}
              </td>
              <td>{benchmark.previousDay ? formatDate(benchmark.previousDay) : '–'}</td>
              <td>
                <span className={styles.muted}>–</span>
              </td>
            </tr>
          ) : null}
          {ordered.map((key) => {
            const entry = observations.get(key.soato)
            const isSelected = key.soato === selected
            if (!entry) {
              return (
                <tr key={key.soato} className={styles.rowEmpty} data-selected={isSelected || undefined}>
                  <th scope="row">
                    <span className={styles.districtName}>{key.label}</span>
                  </th>
                  <td colSpan={4} className={styles.muted}>
                    Bu davrda kuzatuv yo‘q
                  </td>
                </tr>
              )
            }
            const { row } = entry
            const value = displayValue(row, published)
            const change = displayChange(row, published)
            return (
              <tr key={key.soato} data-selected={isSelected || undefined}>
                <th scope="row">
                  <button type="button" className={styles.rowButton} aria-pressed={isSelected} onClick={() => onSelect(key.soato)}>
                    {key.label}
                  </button>
                </th>
                <td className={styles.num}>
                  {formatPrice(value.value)} <span className={styles.unit}>{value.unit}</span>
                </td>
                <td className={styles.num}>
                  {change ? (
                    <span className={styles.change} data-direction={change.direction}>
                      <span aria-hidden="true">{DIRECTION_MARK[change.direction]} </span>
                      <span aria-hidden="true">{formatChange(change.value)}</span>
                      <span className={styles.visuallyHidden}>{changeSpoken(change)}</span>
                    </span>
                  ) : (
                    <span className={styles.muted}>{row.previousPeriod ? 'xizmat bermadi' : 'birinchi kuzatuv'}</span>
                  )}
                </td>
                <td>
                  {row.previousPeriod ? formatDate(row.previousSourceDate ?? row.previousPeriod) : '–'}
                  {row.missingPeriods ? <span className={styles.muted}> ({row.missingPeriods} davr oraliq)</span> : null}
                </td>
                <td>
                  {row.sourceLine !== null ? (
                    <span className={styles.mono}>{row.sourceLine}-satr</span>
                  ) : (
                    <span className={styles.muted}>hali mavjud emas</span>
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
