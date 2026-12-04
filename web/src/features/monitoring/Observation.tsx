/**
 * The main observation (directive 12 §3; the phone order is selection, main observation, map, queue): the chosen
 * product in the chosen region for the latest observed week, as GET /observations/regions serves it. With no region,
 * the regions' range and how many report. While another product loads, a skeleton stands in, so the previous
 * product's value never shows under the new name (12 §5.2). The value that changed is marked once, without motion
 * under reduced motion.
 */
import { Skeleton } from '../../design-system/components'
import { formatDate } from '../../lib/format'
import { useTerminalState } from '../../workspace/terminal'
import { FREQ } from '../goods/model'
import { useRegionPriceType } from '../local/api'
import { regionBySoato, UZBEKISTAN_REGIONS } from '../local/regions'
import { SourceLink } from '../shared/DataClassBadge'
import { useObservationCatalogue, useRegions } from './api'
import { shortDay } from './model'
import { pickProductKey, regionalSource, regionView } from './regions'
import styles from './MonitoringPage.module.css'

export function Observation() {
  const [state] = useTerminalState()
  const catalogueQ = useObservationCatalogue()
  const source = regionalSource(catalogueQ.data ?? [])
  const key = source ? pickProductKey(source.dataset, state.product_key) : undefined
  // The product's own region price type (its own dataset listing): a product published by district only (the
  // narx.stat.uz fuels) is never asked for region rows, so nothing answers 422 (directive 14 §10).
  const own = useRegionPriceType(source?.dataset, key?.product_key ?? null)
  const regionsQ = useRegions(
    source && key && own.priceType ? { dataset_id: source.dataset.dataset_id, product_key: key.product_key, price_type: own.priceType } : null,
  )
  // The market panels below state why there is nothing to show (no catalogue, no regional dataset, a failed request).
  if (!source || !key || regionsQ.isError) return null
  if (!own.pending && !own.priceType) {
    return (
      <section className={styles.observation} aria-label="Asosiy kuzatuv">
        <p className={styles.observationHead}>
          <span className={styles.observationProduct}>{key.label}</span> · faqat tuman darajasida
        </p>
        <p>Manba bu mahsulotni hududlar bo‘yicha emas, faqat tumanlar bo‘yicha e’lon qiladi: hudud narxi yo‘q.</p>
      </section>
    )
  }
  if (own.pending || regionsQ.isPending || regionsQ.isPlaceholderData) {
    return (
      // The card's own frame and rows while it loads, so nothing under it moves when the figure arrives.
      <div className={styles.kpi} role="status" aria-busy="true" aria-label={`${key.label}: kuzatuv yuklanmoqda`}>
        <Skeleton shape="text" width="10rem" />
        <Skeleton shape="block" width="16rem" height="1.75rem" />
        <Skeleton shape="text" width="14rem" />
      </div>
    )
  }
  const view = regionView(regionsQ.data)
  const region = regionBySoato(state.region)
  const place = region ? region.statName : 'Respublika'
  const entry = region ? view.values.get(region.soato) : undefined
  const reported = [...view.values.values()].map((v) => v.value)
  const range = reported.length ? { low: Math.min(...reported), high: Math.max(...reported) } : null
  const lowText = range ? [...view.values.values()].find((v) => v.value === range.low)?.text : undefined
  const highText = range ? [...view.values.values()].find((v) => v.value === range.high)?.text : undefined
  // The value shown, as the key that marks it once when it changes (a new product, region or week).
  const shownKey = `${key.product_key}|${state.region ?? ''}|${view.period ?? ''}`

  const unit = view.unit || 'birlik ko‘rsatilmagan'
  const value = region ? entry?.text : range ? `${lowText}–${highText}` : undefined
  return (
    // A compact KPI card: the product and place, the figure (the strongest thing on it, not the page), its unit and
    // change, and the coverage and source as small chips (F2h, the user's order).
    <section className={styles.kpi} aria-label="Asosiy kuzatuv">
      <p className={styles.kpiLabel}>
        <span className={styles.kpiProduct}>{key.label}</span> · {place}
      </p>
      {value ? (
        <p className={styles.kpiFigure}>
          <span key={shownKey} className={styles.kpiValue} data-fresh>
            {value} <span className={styles.kpiUnit}>{unit}</span>
          </span>
          {region && entry?.changeText && (
            <span className={styles.kpiChange} data-direction={entry.direction}>
              {entry.changeText}
            </span>
          )}
        </p>
      ) : (
        <p className={styles.kpiEmpty}>{region ? 'Bu hududda shu hafta kuzatuv yo‘q.' : 'Shu hafta hech bir hududda kuzatuv yo‘q.'}</p>
      )}
      <p className={styles.kpiChips}>
        {region ? (
          entry?.changeText && view.previousPeriod ? <span className={styles.chip}>{formatDate(view.previousPeriod)} ga nisbatan</span> : null
        ) : (
          // The coverage, short; the source publishes no republic price, which the chip's title says.
          <span className={styles.chip} title="Respublika narxi manbada yo‘q: hududlar bo‘yicha oraliq ko‘rsatilgan">
            {view.values.size}/{UZBEKISTAN_REGIONS.length} hudud
          </span>
        )}
        <span className={styles.chip}>
          {FREQ[source.dataset.freq]}
          {view.period ? ` · ${shortDay(view.period)}` : ''} · <SourceLink url={source.dataset.source_url} />
        </span>
      </p>
    </section>
  )
}
