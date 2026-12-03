/** Small presentation helpers shared by the surveillance screens (formatting only; no figure is computed here). */
import type { BadgeTone } from '../../design-system/components'
import { formatDate, formatNumber } from '../../lib/format'
import type { CellFlag, SurveillanceSignal } from './types'

/** `line:<n>` lineage ids to "12, 13, 15–18". */
export function formatLines(ids: readonly string[]): string {
  const lines = ids
    .map((id) => /^line:(\d+)$/.exec(id)?.[1])
    .filter((v): v is string => v !== undefined)
    .map(Number)
    .sort((a, b) => a - b)
  if (!lines.length) return ids.join(', ')
  const parts: string[] = []
  let start = lines[0]
  let prev = lines[0]
  for (const n of [...lines.slice(1), Number.NaN]) {
    if (n === prev + 1) {
      prev = n
      continue
    }
    parts.push(start === prev ? String(start) : `${start}–${prev}`)
    start = n
    prev = n
  }
  return parts.join(', ')
}


export const PRIORITY: Record<SurveillanceSignal['priority_tier'], { label: string; tone: BadgeTone }> = {
  high: { label: 'Yuqori ustuvorlik', tone: 'critical' },
  medium: { label: 'O‘rta ustuvorlik', tone: 'warning' },
  low: { label: 'Past ustuvorlik', tone: 'info' },
  info: { label: 'Maʼlumot uchun', tone: 'neutral' },
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/

const DECIMAL = /^-?\d+(\.\d+)?$/

const formatMeasure = (n: number) => formatNumber(n, Number.isInteger(n) ? 0 : Math.abs(n) < 10 ? 3 : 2)

export function formatValue(value: number | string | null | undefined): string {
  if (value === null || value === undefined) return '–'
  if (typeof value === 'number') return formatMeasure(value)
  // The API sends decimals as strings ("12860000.0000"); they are shown as numbers, like every other figure.
  if (DECIMAL.test(value)) return formatMeasure(Number(value))
  if (ISO_DATE.test(value)) return formatDate(value)
  return value
}

/** Signal kinds of surveillance/detectors.py, named as in their titles. */
export const SIGNAL_KIND_LABEL: Record<string, string> = {
  sudden_price_increase: 'Keskin narx o‘sishi',
  persistent_price_increase: 'Barqaror narx o‘sishi',
  abnormal_market_deviation: 'Bozordan og‘ish',
  sharp_price_swing: 'Narxlarning keskin o‘zgarishi',
  structural_price_change: 'Tuzilmaviy narx o‘zgarishi',
  offered_supply_reduction: 'Taklif hajmining qisqarishi',
  unusual_auction_premium: 'G‘ayrioddiy auksion ustamasi',
  insufficient_data: 'Ma’lumot cheklovi',
}

export const signalKindLabel = (kind: string): string => SIGNAL_KIND_LABEL[kind] ?? kind

/**
 * The keys detectors.py writes into a signal's observed values, threshold, baseline and data quality. A key missing
 * here is shown as its code, so nothing is hidden.
 */
export const SIGNAL_FIELD_LABEL: Record<string, string> = {
  as_of: 'Holati',
  base_rate_effective_from: 'Asosiy stavka amal qilgan sana',
  base_rate_pct: 'Asosiy stavka, %',
  before_date: 'Oldingi sana',
  before_price: 'Oldingi narx',
  benchmark: 'Taqqoslash asosi',
  benchmark_median_pct: 'Taqqoslash medianasi, %',
  benchmark_series: 'Taqqoslash qatorlari',
  benchmark_series_keys: 'Taqqoslash qatorlari kalitlari',
  break_date: 'Uzilish sanasi',
  calendar: 'Savdo kalendari',
  calendar_basis: 'Savdo kalendari asosi',
  calendar_days: 'Kalendar kunlari',
  change_abs: 'O‘zgarish, mutlaq',
  change_pct: 'O‘zgarish, %',
  conflict_days: 'Ziddiyatli kunlar',
  cumulative_pct: 'Jami o‘sish R, %',
  dates: 'Sanalar',
  deals_flagged: 'Belgilangan bitimlar',
  deviation_pp: 'Og‘ish, foiz punkti',
  end_date: 'Oxirgi sana',
  end_price: 'Oxirgi narx',
  entities: 'Korxonalar',
  episode_cumulative_pct: 'Epizod o‘sishi R, %',
  episode_mode: 'Epizod rejimi',
  episode_number: 'Epizod raqami',
  episode_rule: 'Epizod qoidasi',
  evaluated_on: 'Baholangan sana',
  excluded_rows_in_series: 'Qatordan chiqarilgan yozuvlar',
  first_day_prices: 'Birinchi kundagi narxlar',
  first_flagged_date: 'Birinchi belgilangan sana',
  flagged_days: 'Belgilangan kunlar',
  increases: 'O‘sishlar soni',
  largest_gap_in_episode: 'Epizoddagi eng uzun bo‘shliq, savdo kuni',
  legal_basis: 'Huquqiy asos',
  level_after: 'Keyingi daraja',
  level_before: 'Oldingi daraja',
  market_type: 'Bozor turi',
  max_gap_trading_days: 'Ruxsat etilgan bo‘shliq, savdo kuni',
  max_flat_run: 'Ketma-ket tekis kunlar chegarasi',
  max_reference_lag_days: 'Ma’lumot kechikishi chegarasi, kun',
  max_window_days: 'Eng uzun oyna, kun',
  min_move_pct: 'Eng kichik harakat, %',
  missing_between: 'Oradagi kuzatilmagan savdo kunlari',
  mode: 'Epizod rejimi',
  method: 'Usul',
  threshold: 'Chegara',
  max_missing_share: 'Kuzatuvsiz kunlar ulushi, eng ko‘pi',
  max_premium_pct: 'Eng katta ustama, %',
  max_ratio: 'Eng katta nisbat',
  max_rise_date: 'Eng katta o‘sish sanasi',
  max_rise_pct: 'Eng katta o‘sish, %',
  max_rise_pct_unchecked: 'Eng katta o‘sish (stavka bilan solishtirilmagan), %',
  max_robust_z: 'Eng katta robust z',
  median_abs_change_pct_prior_20: 'Oldingi 20 o‘zgarish moduli medianasi, %',
  min_active_days: 'Eng kam faol kunlar',
  min_benchmark_series: 'Eng kam taqqoslash qatorlari',
  min_change_pct: 'Eng kam o‘zgarish, %',
  min_cumulative_pct: 'Eng kam jami o‘sish R, %',
  min_deals: 'Eng kam bitimlar',
  min_deviation_pp: 'Eng kam og‘ish, foiz punkti',
  min_increases: 'Eng kam o‘sishlar soni',
  min_observations: 'Eng kam kuzatuvlar',
  min_observed_days: 'Eng kam kuzatilgan kunlar',
  min_premium_pct: 'Eng kam ustama, %',
  min_reduction_pct: 'Eng kam qisqarish, %',
  min_segment_obs: 'Bo‘lakdagi eng kam kuzatuvlar',
  min_shift_pct: 'Eng kam siljish, %',
  missing_trading_days: 'Kuzatuvsiz savdo kunlari',
  missing_trading_days_in_episode: 'Epizoddagi kuzatuvsiz savdo kunlari',
  observed_days: 'Kuzatilgan kunlar',
  penalty: 'PELT jarimasi',
  points_without_rate: 'Stavkasiz nuqtalar',
  prev_date: 'Oldingi sana',
  prev_price: 'Oldingi narx',
  previous_date: 'Oldingi sana',
  previous_observed_date: 'Oldingi kuzatuv sanasi',
  previous_observed_price: 'Oldingi kuzatuv narxi',
  previous_price: 'Oldingi narx',
  price: 'Narx',
  price_at_max: 'Eng yuqori nuqtadagi narx',
  price_unit: 'Narx birligi',
  prior_changes: 'Oldingi o‘zgarishlar',
  prior_offered: 'Oldingi taklif hajmi',
  prior_window_days_with_rows: 'Oldingi oynada yozuvli kunlar',
  prior_window_offered: 'Oldingi oynadagi taklif',
  product_deals: 'Tovar bitimlari',
  product_median_premium_pct: 'Tovar ustamasi medianasi, %',
  product_robust_scale_pp: 'Tovar ustamasi tarqoqligi, foiz punkti',
  ratio: 'Nisbat',
  recent_offered: 'So‘nggi taklif hajmi',
  recent_window_days_with_rows: 'So‘nggi oynada yozuvli kunlar',
  reduction_pct: 'Qisqarish, %',
  reference: 'Taqqoslash nuqtasi',
  reference_date: 'Taqqoslash sanasi',
  reference_price: 'Taqqoslash narxi',
  repeated_episodes_in_series: 'Qatordagi epizodlar soni',
  required: 'Talab',
  robust_z: 'Robust z chegarasi',
  rule: 'Qoida',
  segment_after_end: 'Keyingi bo‘lak oxiri',
  segment_before_start: 'Oldingi bo‘lak boshi',
  series_affected: 'Ta’sirlangan qatorlar',
  series_insufficient: 'Ma’lumoti yetarli bo‘lmagan qatorlar',
  series_total: 'Jami qatorlar',
  shift_pct: 'Siljish, %',
  sigma: 'Sigma',
  status: 'Holat',
  stored_rates: 'Saqlangan stavkalar',
  trading_days: 'Savdo kunlari',
  unit: 'Birlik',
  window_days: 'Oyna, kun',
}

/** Coded values detectors.py writes, by key: episode status and mode, the calendar basis, the market type. */
const SIGNAL_VALUE_LABEL: Record<string, Record<string, string>> = {
  status: { ongoing: 'Davom etmoqda', closed: 'Yopilgan' },
  episode_mode: { strict: 'Qat’iy', non_decreasing: 'Kamaymaydigan', flat_interrupted: 'Tekis uzilishli' },
  mode: { strict: 'Qat’iy', non_decreasing: 'Kamaymaydigan', flat_interrupted: 'Tekis uzilishli' },
  calendar_basis: { weekday_rule: 'dushanba–juma va kuzatilgan kunlar' },
  calendar: { weekday_rule: 'dushanba–juma va kuzatilgan kunlar' },
  market_type: { exchange: 'Birja' },
}

export const signalFieldLabel = (key: string): string => SIGNAL_FIELD_LABEL[key] ?? key

export function formatSignalValue(key: string, value: number | string | null | undefined): string {
  if (typeof value === 'string') {
    const label = SIGNAL_VALUE_LABEL[key]?.[value]
    if (label) return label
  }
  return formatValue(value)
}

/** The day flags of the series and the matrix, named as in the API's legend (surveillance/rules.py legend()). */
export const FLAG_LABEL: Record<CellFlag, string> = {
  increase: 'Narx oshdi',
  decrease: 'Narx pasaydi',
  unchanged: 'Narx o‘zgarmadi',
  below_min_move: 'Ahamiyatsiz o‘zgarish',
  episode_start: 'O‘sish epizodi boshlandi',
  episode: 'O‘sish epizodi ichida',
  consecutive_increase: 'Ketma-ket o‘sishlar',
  sudden_increase: 'Keskin o‘sish',
  sharp_price_swing: 'Narxlarning keskin o‘zgarishi',
  scale_break: 'Narx miqyosi uzilishi',
  data_conflict: 'Ma’lumot ziddiyati',
}

export const flagLabels = (flags: readonly CellFlag[] | null | undefined): string =>
  (flags ?? []).map((f) => FLAG_LABEL[f] ?? f).join(', ') || '–'

