/**
 * The week strip under the Monitoring map (agreed with web): one stop per week the service lists for the product (the
 * `periods` table of GET /observations/regions for the newest week: every answer lists all weeks, and this query's key
 * never changes with the chosen week, so choosing one never reloads or hides the strip), oldest first.
 * - With a region chosen, each stop carries that region's own weekly value from its series (GET /observations/series,
 *   the region's entity `narxstat:<SOATO>`), in the unit the service states.
 * - With none, each stop carries the week's coverage («14/14 hudud»), never a computed national price: the source
 *   publishes no republic row.
 * A stop writes `frame` (scrubbing replaces the history entry); with no `frame` the newest week is marked. Keyboard:
 * arrows, Home and End (a radio group). Default export for lazy import; no props.
 */
import { useEffect, useRef, type KeyboardEvent } from 'react'
import { Skeleton } from '../../../design-system/components'
import { useTerminalState } from '../../../workspace/terminal'
import { useRegionObservations, useRegionPriceType, useRegionSeries } from '../api'
import { formatDayMonthUz, formatPrice } from '../format'
import { regionPeriods, seriesValues } from '../model'
import { regionBySoato } from '../regions'
import { revealScrollLeft } from '../stripScroll'
import { useMapProduct } from './mapProduct'
import styles from './WeekStrip.module.css'

export default function WeekStrip() {
  const [state, update] = useTerminalState()
  const chosen = useMapProduct()
  const dataset = chosen.status === 'ready' ? chosen.dataset : null
  const productKey = chosen.status === 'ready' ? chosen.productKey : null
  const { priceType } = useRegionPriceType(dataset, productKey)
  const region = state.region ? regionBySoato(state.region) : null
  const weeks = useRegionObservations(dataset?.dataset_id ?? null, productKey, priceType, null)
  const own = useRegionSeries(dataset?.dataset_id ?? null, productKey, priceType, region?.soato ?? null)
  const periods = regionPeriods(weeks.data?.result)
  const units = (weeks.data?.result.quality?.coverage as { units?: number } | undefined)?.units ?? null
  const values = seriesValues(own.data)
  const selected = state.frame && periods.some((p) => p.period === state.frame) ? state.frame : (periods.at(-1)?.period ?? null)
  const refs = useRef(new Map<string, HTMLButtonElement>())
  const trackRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const track = trackRef.current
    const stop = selected ? refs.current.get(selected) : undefined
    if (!track || !stop) return
    track.scrollLeft = revealScrollLeft(track.scrollLeft, track.clientWidth, stop.offsetLeft, stop.offsetWidth)
  }, [selected, periods.length])

  if (chosen.status !== 'ready' || !priceType) return null
  if (weeks.isPending) return <Skeleton shape="block" height="4.5rem" />
  if (!periods.length) return null

  const go = (period: string | undefined) => {
    if (!period) return
    update({ frame: period })
    refs.current.get(period)?.focus()
  }
  const at = (period: string | null) => (period ? periods.findIndex((p) => p.period === period) : periods.length - 1)
  const onKeyDown = (event: KeyboardEvent) => {
    const i = at(selected)
    const moves: Record<string, () => string | undefined> = {
      ArrowLeft: () => periods[Math.max(0, i - 1)]?.period,
      ArrowUp: () => periods[Math.max(0, i - 1)]?.period,
      ArrowRight: () => periods[Math.min(periods.length - 1, i + 1)]?.period,
      ArrowDown: () => periods[Math.min(periods.length - 1, i + 1)]?.period,
      Home: () => periods[0]?.period,
      End: () => periods.at(-1)?.period,
    }
    const move = moves[event.key]
    if (!move) return
    event.preventDefault()
    go(move())
  }

  return (
    <div className={styles.strip}>
      <div ref={trackRef} role="radiogroup" aria-label="Kuzatilgan haftalar" className={styles.track} onKeyDown={onKeyDown}>
        {periods.map((p) => {
          const checked = p.period === selected
          const value = region ? values.get(p.period) : undefined
          return (
            <button
              key={p.period}
              ref={(el) => {
                if (el) refs.current.set(p.period, el)
                else refs.current.delete(p.period)
              }}
              type="button"
              role="radio"
              aria-checked={checked}
              tabIndex={checked ? 0 : -1}
              className={styles.stop}
              data-selected={checked || undefined}
              onClick={() => go(p.period)}
            >
              <span className={styles.day}>{formatDayMonthUz(p.sourceDay ?? p.period)}</span>
              <span className={styles.value}>
                {region
                  ? value
                    ? `${formatPrice(value.value)} ${value.unit ?? ''}`.trim()
                    : own.isPending
                      ? '…'
                      : 'kuzatuv yo‘q'
                  : `${p.unitsWithData ?? 0}${units ? `/${units}` : ''} hudud`}
              </span>
            </button>
          )
        })}
      </div>
      <p className={styles.note}>
        {region
          ? `${region.statName}: haftalik qiymat, manbaning o‘z hudud qatoridan. Faqat kuzatilgan haftalar.`
          : 'Har bir hafta: nechta hududda kuzatuv bor. Respublika narxi hisoblanmaydi. Faqat kuzatilgan haftalar.'}
      </p>
    </div>
  )
}
