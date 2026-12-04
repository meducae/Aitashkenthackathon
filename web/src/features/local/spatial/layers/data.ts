/**
 * Data's region layers (directive 11 §7, decision 65; NARX-NAZORATI §13.3) over the stat agency's own region rows,
 * `GET /observations/regions`: the price, and its change against the newest earlier period with data (the service's
 * `change_pct`, never computed here). A layer asks the same query the republic level asks, so it adds no request.
 */
import { useMemo } from 'react'
import { problemMessage } from '../../../../api/client'
import { formatPercent } from '../../../../lib/format'
import { useRegionObservations } from '../../api'
import { decimalToNumber } from '../../decimal'
import { DIRECTION_WORD, formatDayUz, formatPrice, formatWeekUz } from '../../format'
import { displayValue, publishedBasis, seriesChangeBound, type RegionObservation } from '../../model'
import type { LayerQuery, LayerValue, LayerValues, MapLayerDefinition } from './types'

/** The week's name: the source's own day when every region row agrees on one, else the week itself. */
export function weekName(rows: readonly RegionObservation[], period: string | null): string {
  const days = new Set(rows.map((r) => r.sourceDay))
  const [only] = days
  return days.size === 1 && only ? formatDayUz(only) : formatWeekUz(period)
}

const NOTHING: Omit<LayerValues, 'status'> = { values: new Map(), unit: null, period: null, dataClass: null, source: null, domain: null }

const directionOf = (pct: number): 'up' | 'down' | 'flat' => (pct > 0 ? 'up' : pct < 0 ? 'down' : 'flat')

function useRegionLayer(query: LayerQuery, kind: 'level' | 'change'): LayerValues {
  const usable = query.resolution === 'region' && Boolean(query.priceType)
  // At the region resolution, no region price type means the source publishes the product by district only.
  const unavailable =
    query.resolution === 'region'
      ? 'Manba bu mahsulotni hududlar bo‘yicha emas, faqat tumanlar bo‘yicha e’lon qiladi.'
      : 'Bu ko‘rsatkich faqat hudud darajasida.'
  const { data, error, isError, isPending } = useRegionObservations(
    query.datasetId,
    query.productKey,
    usable ? (query.priceType ?? null) : null,
    query.frame,
  )
  return useMemo((): LayerValues => {
    if (!usable) return { status: 'unavailable', reason: unavailable, ...NOTHING }
    if (isError) return { status: 'error', reason: problemMessage(error), ...NOTHING }
    if (isPending || !data) return { status: 'pending', ...NOTHING }
    const published = publishedBasis(data.rows)
    const values = new Map<string, LayerValue>()
    let unit: string | null = kind === 'change' ? '%' : null
    for (const row of data.rows) {
      const pct = row.changePct
      if (kind === 'change') {
        if (pct === null) continue
        const text = formatPercent(pct, 2)
        values.set(row.soato, { value: pct, text, spoken: `${DIRECTION_WORD[directionOf(pct)]}, ${text}` })
        continue
      }
      const shown = displayValue(row, published)
      unit = shown.unit
      const change = pct === null ? null : { text: formatPercent(pct, 2), direction: directionOf(pct) }
      values.set(row.soato, {
        value: decimalToNumber(shown.value),
        text: formatPrice(shown.value),
        spoken: `${formatPrice(shown.value)} ${shown.unit}${change ? `, ${DIRECTION_WORD[change.direction]}, ${change.text}` : ''}`,
        ...(change ? { change } : {}),
      })
    }
    const numbers = [...values.values()].map((v) => v.value)
    const bound = Math.max(0, ...numbers.map(Math.abs))
    // A change is coloured on the series' largest weekly |change| when the service states it, so its colours compare
    // from week to week (decision 65); otherwise on the shown period's, and the legend says so.
    const series = kind === 'change' ? seriesChangeBound(data.result) : null
    const domain =
      numbers.length === 0
        ? null
        : kind === 'change'
          ? series
            ? { min: -series, max: series, scope: 'series' as const }
            : { min: -bound, max: bound, scope: 'period' as const }
          : { min: Math.min(...numbers), max: Math.max(...numbers), scope: 'period' as const }
    const context = data.result.context
    return {
      status: 'ready',
      values,
      unit,
      period: weekName(data.rows, data.period),
      dataClass: context.provenance,
      demo: context.demo ?? false,
      source: { label: context.dataset_label },
      domain,
    }
  }, [usable, unavailable, isError, error, isPending, data, kind])
}

function usePriceLevel(query: LayerQuery): LayerValues {
  return useRegionLayer(query, 'level')
}

function usePriceChange(query: LayerQuery): LayerValues {
  return useRegionLayer(query, 'change')
}

export const PRICE_LEVEL_LAYER: MapLayerDefinition = {
  id: 'data.price_level',
  owner: 'data',
  title: 'Narx',
  method: 'Manbaning o‘z hudud qatori: hudud bo‘yicha o‘rtacha narx, e’lon qilinganicha; bu yerda hisoblanmaydi.',
  coverage: '14 hudud',
  resolution: ['region'],
  scale: 'sequential',
  extrusion: null,
  missing: { fill: 'none', label: 'kuzatuv yo‘q' },
  useValues: usePriceLevel,
}

export const PRICE_CHANGE_LAYER: MapLayerDefinition = {
  id: 'data.price_change',
  owner: 'data',
  title: 'O‘zgarish',
  method: 'Oldingi kuzatilgan davrga nisbatan o‘zgarish, %: manbaning o‘z hudud qatoridagi qiymati; bu yerda hisoblanmaydi.',
  coverage: '14 hudud',
  resolution: ['region'],
  scale: 'diverging',
  extrusion: null,
  missing: { fill: 'none', label: 'kuzatuv yo‘q' },
  useValues: usePriceChange,
}

export const DATA_MAP_LAYERS: readonly MapLayerDefinition[] = [PRICE_LEVEL_LAYER, PRICE_CHANGE_LAYER]
