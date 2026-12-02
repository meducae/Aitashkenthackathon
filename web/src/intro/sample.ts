/**
 * Illustrative sample shown in the intro's product layer. It is labelled NAMUNA (sample) on
 * screen and is not market data. Its numbers follow the detector rules on /metodologiya, and
 * every figure on screen is computed here rather than typed in, so the story stays consistent:
 * three independent owners move the same SKU by more than 3% on the same day, within a 2 pp
 * spread, while the control group stays flat (d = group median − control median ≥ 3).
 */
export interface SampleSeller {
  id: string
  /** Daily prices (so'm), oldest first; the last two days are the "before" and "after" rows. */
  prices: readonly number[]
  control: boolean
}

export const SAMPLE_SKU = 'SKU-0417'
// Relative day labels, not calendar dates: nothing here should read as a real recent week.
export const SAMPLE_DAYS = ['1-kun', '2-kun', '3-kun', '4-kun', '5-kun', '6-kun', '7-kun'] as const

export const SAMPLE_SELLERS: readonly SampleSeller[] = [
  { id: 'SOTUVCHI A', prices: [12400, 12400, 12350, 12400, 12400, 12400, 13100], control: false },
  { id: 'SOTUVCHI B', prices: [12450, 12450, 12450, 12500, 12450, 12450, 13150], control: false },
  { id: 'SOTUVCHI C', prices: [12380, 12400, 12380, 12380, 12380, 12380, 13090], control: false },
  { id: 'NAZORAT 1', prices: [12420, 12420, 12400, 12420, 12420, 12420, 12430], control: true },
  { id: 'NAZORAT 2', prices: [12500, 12480, 12500, 12500, 12500, 12500, 12490], control: true },
]

/** Day-over-day change on the last observed day, in percent. */
export function lastChange(s: SampleSeller) {
  const n = s.prices.length
  return ((s.prices[n - 1] - s.prices[n - 2]) / s.prices[n - 2]) * 100
}

export function median(values: readonly number[]) {
  const v = [...values].sort((a, b) => a - b)
  const m = v.length >> 1
  return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2
}

const group = SAMPLE_SELLERS.filter((s) => !s.control)
const control = SAMPLE_SELLERS.filter((s) => s.control)

export const SAMPLE_SIGNAL = (() => {
  const changes = group.map(lastChange)
  const groupMedian = median(changes)
  const controlMedian = median(control.map(lastChange))
  return {
    owners: group.length,
    groupMedian,
    controlMedian,
    spread: Math.max(...changes) - Math.min(...changes),
    d: groupMedian - controlMedian,
  }
})()

/** Observation rows as they are digitised: the day before, then the signal day. */
export const SAMPLE_ROWS = [SAMPLE_DAYS.length - 2, SAMPLE_DAYS.length - 1].flatMap((day) =>
  SAMPLE_SELLERS.map((s) => ({ day: SAMPLE_DAYS[day], seller: s, price: s.prices[day], signalDay: day === SAMPLE_DAYS.length - 1 })),
)

/** Uzbek number formatting: thin-space thousands, decimal comma. */
export const fmtPrice = (v: number) => String(Math.round(v)).replace(/\B(?=(\d{3})+(?!\d))/g, ' ')
export const fmtPct = (v: number, digits = 1) => `${v > 0.05 ? '+' : v < -0.05 ? '−' : ''}${Math.abs(v).toFixed(digits).replace('.', ',')}%`
export const fmtPp = (v: number) => `${v.toFixed(1).replace('.', ',')} f.p.`
