/**
 * Receipt-line prices in the current analytical snapshot (GET /fiscal/series, /fiscal/sampling, /fiscal/impact): the
 * daily median per branch of one SKU, with the day's min and max in the tooltip, the coverage of the sample and the
 * effect of excluded receipts. Only lines mapped to a registry good enter. When the snapshot holds no receipt series,
 * the band is one line with the reason; no empty axes are drawn.
 */
import { useState } from 'react'
import { problemMessage } from '../../api/client'
import { Chart } from '../../charts/Chart'
import { Select, Skeleton } from '../../design-system/components'
import { formatNumber } from '../../lib/format'
import { DataClassBadge } from '../shared/DataClassBadge'
import { ResultLimitations } from '../shared/ResultLimitations'
import { useFiscalResult, type AnalyticResult } from './api'
import { branchesByLines, MAX_BRANCHES, seriesOption, seriesPoints, seriesSkus, seriesUnit } from './charts'
import { tableOf } from './model'
import { ResultTable } from './ResultTable'
import styles from './FiscalPage.module.css'

function SeriesView({ result }: { result: AnalyticResult }) {
  const daily = tableOf(result, 'daily')
  const skus = daily ? seriesSkus(daily) : []
  const [sku, setSku] = useState<string | null>(null)
  // A choice that is no longer in the result (new snapshot) falls back to the first SKU, never to an empty chart.
  const selected = sku !== null && skus.some(([id]) => id === sku) ? sku : (skus[0]?.[0] ?? null)
  if (!daily || selected === null) return <p className={styles.muted}>Narx qatorlari hozir yo‘q: SKU qatori yo‘q.</p>
  const points = seriesPoints(daily, selected)
  const branches = branchesByLines(points)
  const shown = branches.slice(0, MAX_BRANCHES)
  const unit = seriesUnit(daily, selected)
  return (
    <div className={styles.stack}>
      <div className={styles.toolbar}>
        <Select
          label="Tovar (SKU)"
          options={skus.map(([id, label]) => ({ id, label }))}
          selectedKey={selected}
          onSelectionChange={(key) => setSku(key === null ? null : String(key))}
          className={styles.filter}
        />
        <DataClassBadge value={result.context?.provenance} size="sm" />
      </div>
      <Chart
        height={280}
        ariaLabel={`Chek satrlaridan kunlik median narx, ${unit}, filiallar bo‘yicha: ${shown.length} filial, ${points.length} kun-filial nuqtasi.`}
        deps={[points, shown, unit]}
        build={(theme, base) => seriesOption(points, shown, unit, theme, base)}
      />
      {branches.length > MAX_BRANCHES && (
        <p className={styles.muted}>{`Eng ko‘p satrli ${MAX_BRANCHES} filial ko‘rsatildi (jami ${branches.length}).`}</p>
      )}
      {daily.truncated && (
        <p className={styles.muted}>Natija server chegarasida qisqartirilgan: ba’zi kun va filiallar grafikda yo‘q.</p>
      )}
    </div>
  )
}

function Facts({ result }: { result: AnalyticResult }) {
  const facts = result.facts ?? []
  if (facts.length === 0) return <p className={styles.muted}>Qamrov ko‘rsatkichi yo‘q.</p>
  return (
    <dl className={styles.facts}>
      {facts.map((f) => (
        <div key={f.name} className={styles.fact}>
          <dt>{f.label_uz}</dt>
          <dd>{typeof f.value === 'number' ? formatNumber(f.value) : String(f.value ?? '—')}</dd>
        </div>
      ))}
    </dl>
  )
}

/** One reason line for a side query that failed or is still loading; null when its data is there. */
function sideState(query: { isPending: boolean; isError: boolean; error: unknown }, what: string) {
  if (query.isPending) return <Skeleton shape="text" lines={2} />
  if (query.isError) return <p className={styles.muted}>{`${what} hozir yo‘q: ${problemMessage(query.error)}`}</p>
  return null
}

export function PriceBand({ datasetId }: { datasetId: string }) {
  const seriesQ = useFiscalResult('series', datasetId)
  const eligible = seriesQ.data?.eligibility?.eligible === true
  const samplingQ = useFiscalResult('sampling', datasetId, eligible)
  const impactQ = useFiscalResult('impact', datasetId, eligible)
  const impact = tableOf(impactQ.data, 'impact')
  let body
  if (seriesQ.isPending) body = <Skeleton shape="block" height="6rem" />
  else if (seriesQ.isError) body = <p className={styles.muted}>{`Narx qatorlari hozir yo‘q: ${problemMessage(seriesQ.error)}`}</p>
  else if (!eligible) {
    const reasons = seriesQ.data?.eligibility?.reasons ?? []
    body = (
      <p className={styles.muted}>
        {`Narx qatorlari hozir yo‘q: ${reasons.length ? reasons.join(' ') : 'joriy snapshotda chek satrlari yo‘q.'}`}
      </p>
    )
  } else {
    body = (
      <div className={styles.bandGrid}>
        <div className={styles.bandMain}>{seriesQ.data && <SeriesView key={datasetId} result={seriesQ.data} />}</div>
        <div className={styles.bandSide}>
          <h3 className={styles.subTitle}>Namuna qamrovi</h3>
          {sideState(samplingQ, 'Qamrov') ?? (samplingQ.data && <Facts result={samplingQ.data} />)}
          <h3 className={styles.subTitle}>Chiqarilgan cheklar ta’siri</h3>
          {sideState(impactQ, 'Ta’sir') ??
            (impact ? <ResultTable table={impact} /> : <p className={styles.muted}>Ta’sir jadvali yo‘q.</p>)}
          {samplingQ.data && <ResultLimitations result={samplingQ.data} />}
        </div>
      </div>
    )
  }
  return (
    <section className={styles.band} aria-labelledby="price-title">
      <div className={styles.regionHead}>
        <h2 id="price-title" className={styles.regionTitle}>
          Chek narxlari
        </h2>
        <span className={styles.muted}>Reyestr tovariga bog‘langan satrlar, kunlik, filial bo‘yicha</span>
      </div>
      {body}
    </section>
  )
}
