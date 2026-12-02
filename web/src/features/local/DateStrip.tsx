/**
 * The date strip: one stop per observed period, nothing in between. A missing week is a visible gap with its count;
 * it is never a stop and never animated as a price. Keyboard: ← → move and select, Home and End jump (radio group).
 */
import { useRef, type KeyboardEvent } from 'react'
import { formatDate } from '../../lib/format'
import { formatDayMonthUz } from './format'
import { weeksBetween } from './model'
import { stepPeriod } from './selection'
import styles from './Local.module.css'

export interface DateStripProps {
  periods: readonly string[]
  /** The day the source published for each period, when every row of the period agrees on it. */
  sourceDates: ReadonlyMap<string, string>
  selected: string | null
  freq: string | null
  onSelect: (period: string) => void
}

export function DateStrip({ periods, sourceDates, selected, freq, onSelect }: DateStripProps) {
  const refs = useRef(new Map<string, HTMLButtonElement>())
  const go = (period: string | null) => {
    if (!period) return
    onSelect(period)
    refs.current.get(period)?.focus()
  }
  const onKeyDown = (event: KeyboardEvent) => {
    const moves: Record<string, () => string | null> = {
      ArrowLeft: () => stepPeriod(periods, selected, -1),
      ArrowUp: () => stepPeriod(periods, selected, -1),
      ArrowRight: () => stepPeriod(periods, selected, 1),
      ArrowDown: () => stepPeriod(periods, selected, 1),
      Home: () => periods[0] ?? null,
      End: () => periods.at(-1) ?? null,
    }
    const move = moves[event.key]
    if (!move) return
    event.preventDefault()
    go(move())
  }

  return (
    <div className={styles.strip}>
      <div role="radiogroup" aria-label="Kuzatuv sanasi" className={styles.stripTrack} onKeyDown={onKeyDown}>
        {periods.map((period, i) => {
          const gap = freq === 'week' && i > 0 ? weeksBetween(periods[i - 1], period) - 1 : 0
          const day = sourceDates.get(period) ?? period
          const checked = period === selected
          return (
            <span key={period} className={styles.stripItem}>
              {gap > 0 && (
                <span className={styles.stripGap} aria-hidden="true">
                  {gap} hafta kuzatilmagan
                </span>
              )}
              <button
                ref={(el) => {
                  if (el) refs.current.set(period, el)
                  else refs.current.delete(period)
                }}
                type="button"
                role="radio"
                aria-checked={checked}
                tabIndex={checked || (!selected && i === periods.length - 1) ? 0 : -1}
                className={styles.stripStop}
                data-selected={checked || undefined}
                onClick={() => go(period)}
              >
                <span className={styles.stripDay}>{formatDayMonthUz(day)}</span>
                <span className={styles.stripYear}>{day.slice(0, 4)}</span>
                <span className={styles.visuallyHidden}>
                  {freq === 'week' ? `, hafta ${formatDate(period)} dan` : ''}
                  {gap > 0 ? `; undan oldin ${gap} hafta kuzatilmagan` : ''}
                </span>
              </button>
            </span>
          )
        })}
      </div>
      <p className={styles.stripNote}>
        Faqat kuzatilgan {freq === 'week' ? 'haftalar' : freq === 'month' ? 'oylar' : 'sanalar'}. Oradagi kunlar narx sifatida
        ko‘rsatilmaydi.
      </p>
    </div>
  )
}
