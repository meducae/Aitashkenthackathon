/**
 * City-level context for the same product from a monthly source (SIAT 3780). It is shown beside the weekly district
 * values, never merged with them: the panel states the mismatch of periods (monthly against weekly) and of the latest
 * covered period, and its own class, unit and source.
 */
import { Skeleton } from '../../design-system/components'
import { formatMonth } from '../../lib/format'
import { DataClassBadge, SourceLink } from '../shared/DataClassBadge'
import { cityDataset, primaryPriceType, useProductDatasets, useSeries } from './api'
import { formatDayUz, formatPrice } from './format'
import { productIdOf } from './model'
import styles from './Local.module.css'

function monthsBefore(iso: string, months: number): string {
  const d = new Date(`${iso}T00:00:00Z`)
  d.setUTCMonth(d.getUTCMonth() - months, 1)
  return d.toISOString().slice(0, 10)
}

export interface CityContextProps {
  productKey: string | null
  /** The selected district period (its start) and the day the source published it. */
  districtPeriod: string | null
  districtDay: string | null
  districtFreq: string | null
}

export function CityContext({ productKey, districtPeriod, districtDay, districtFreq }: CityContextProps) {
  const productId = productIdOf(productKey)
  const datasets = useProductDatasets(productId)
  const city = cityDataset(datasets.data)
  const cityKey = city?.product_keys[0]?.product_key ?? null
  const series = useSeries(city?.dataset_id ?? null, cityKey, primaryPriceType(city ?? undefined), districtPeriod ? monthsBefore(districtPeriod, 6) : null)

  if (!productId) return null
  if (datasets.isPending) return <Skeleton shape="block" height="5rem" />
  if (!city) {
    return <p className={styles.muted}>Bu mahsulot uchun shahar miqyosidagi oylik manba yo‘q.</p>
  }
  const table = series.data?.tables?.find((t) => t.name === 'series') ?? series.data?.tables?.[0]
  const valueIndex = table?.columns.findIndex((c) => c.name === 'value') ?? -1
  const unit = valueIndex >= 0 ? (table?.columns[valueIndex].unit ?? city.price_unit_label) : city.price_unit_label
  const rows = (table?.rows ?? []).filter((r) => valueIndex >= 0 && r[valueIndex] !== null).slice(-3)
  const lastMonth = rows.at(-1)?.[0] as string | undefined

  return (
    <section className={styles.context} aria-labelledby="city-context-title">
      <header className={styles.contextHeader}>
        <h3 id="city-context-title" className={styles.contextTitle}>
          Shahar miqyosi: {city.label}
        </h3>
        <DataClassBadge value={city.data_class} size="sm" />
      </header>
      <p className={styles.mismatch}>
        Davrlar mos emas: bu manba oylik ({lastMonth ? `oxirgi oy ${formatMonth(lastMonth)}` : 'oxirgi oy noma’lum'}), tuman narxlari{' '}
        {districtFreq === 'week' ? 'haftalik' : (districtFreq ?? '')}
        {districtDay ? ` (tanlangan kuzatuv: ${formatDayUz(districtDay)})` : ''}. Ular bitta songa birlashtirilmaydi va bir-biridan
        hisoblanmaydi.
      </p>
      {series.isPending ? (
        <Skeleton shape="text" lines={3} />
      ) : rows.length ? (
        <table className={styles.contextTable}>
          <caption className={styles.visuallyHidden}>{city.label}: oxirgi oylar</caption>
          <tbody>
            {rows.map((r) => (
              <tr key={String(r[0])}>
                <th scope="row">{formatMonth(String(r[0]))}</th>
                <td className={styles.num}>
                  {formatPrice(String(r[valueIndex]))} <span className={styles.unit}>{unit ?? 'birlik ko‘rsatilmagan'}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className={styles.muted}>Oxirgi olti oyda qiymat yo‘q.</p>
      )}
      <SourceLink url={city.source_url} />
    </section>
  )
}
