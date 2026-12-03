/**
 * The snapshot sections of /chakana: price and availability history (with the Market DNA link per branch or
 * catalogue), promotion episodes, availability events, and the collection runs per retailer. Each reads one retail
 * analytics result; the client only formats and groups.
 */
import { useState } from 'react'
import { Chart } from '../../../charts/Chart'
import { Link, Select } from '../../../design-system/components'
import { DataClassBadge } from '../../shared/DataClassBadge'
import { ResultLimitations } from '../../shared/ResultLimitations'
import { queryState } from '../QueryState'
import { DEMO_DATASET, type RetailDataset, useRetailResult } from './api'
import { historyOption, MAX_ENTITIES } from './charts'
import { entitiesOf, factOf, gapDays, historyPoints, productChoices, tableOf } from './model'
import { RetailTable } from './RetailTable'
import styles from './RetailPage.module.css'

/** Market DNA's decision history of one branch or catalogue; the sample opens in DNA's synthetic evaluation mode. */
function dnaHref(dataset: RetailDataset, entity: string, key: string): string {
  const q = new URLSearchParams({ dataset, product: key, ...(dataset === DEMO_DATASET ? { eval: '1' } : {}) })
  return `/korxonalar/${encodeURIComponent(entity)}?${q.toString()}`
}

export function HistorySection({ dataset }: { dataset: RetailDataset }) {
  const productsQ = useRetailResult('products', { dataset_id: dataset })
  const products = tableOf(productsQ.data, 'products')
  const choices = products ? productChoices(products) : []
  const [picked, setPicked] = useState<string | null>(null)
  const key = picked !== null && choices.some((c) => c.key === picked) ? picked : (choices[0]?.key ?? null)
  const historyQ = useRetailResult('history', { dataset_id: dataset, product_key: key ?? undefined }, key !== null)
  const blocked = queryState(productsQ, 'Mahsulotlar', 'market.read')
  if (blocked) return blocked
  if (!choices.length) {
    return <p className={styles.muted}>Narx qatoriga kirgan mahsulot yo‘q: identifikatsiya tasdiqlanmagan.</p>
  }
  const history = tableOf(historyQ.data, 'history')
  const points = history ? historyPoints(history) : []
  const entities = entitiesOf(points)
  const drawn = entities.slice(0, MAX_ENTITIES)
  const unit = history?.columns.find((c) => c.name === 'unit_price')?.unit ?? 'so‘m'
  const gaps = gapDays(points)
  const productKey = factOf(historyQ.data, 'product_key')
  return (
    <div className={styles.stack}>
      <div className={styles.toolbar}>
        <Select
          label="Mahsulot"
          options={choices.map((c) => ({ id: c.key, label: c.label }))}
          selectedKey={key}
          onSelectionChange={(k) => setPicked(k === null ? null : String(k))}
          className={styles.filter}
        />
        <DataClassBadge value={historyQ.data?.context?.provenance} size="sm" />
      </div>
      {queryState(historyQ, 'Tarix', 'market.read') ?? (
        <>
          <Chart
            height={300}
            ariaLabel={`Birlik javon narxi, ${unit}, ${drawn.length} filial yoki katalog bo‘yicha; ${gaps.length} kun ma’lumotsiz (yig‘ish muvaffaqiyatsiz yoki qisman ro‘yxat).`}
            deps={[points, drawn, gaps, unit]}
            build={(theme, base) => historyOption(points, drawn, gaps, unit, theme, base)}
          />
          <p className={styles.muted}>
            Bo‘yalgan kunlar — ma’lumot yo‘q (yig‘ish muvaffaqiyatsiz yoki ro‘yxat qisman): mahsulot yo‘qligi emas. Bo‘sh
            doiralar — aksiya kunlari.
          </p>
          {typeof productKey === 'string' && (
            <nav aria-label="Market DNA" className={styles.links}>
              <span className={styles.muted}>Market DNA:</span>
              {entities.map((e) => (
                <Link key={e} href={dnaHref(dataset, e, productKey)}>
                  {e}
                </Link>
              ))}
            </nav>
          )}
          {history && (
            <RetailTable
              key={key}
              table={history}
              rows={[...(history.rows as unknown[][])].reverse()}
              hide={['source_product_id', 'observation_id']}
            />
          )}
          <ResultLimitations result={historyQ.data} />
        </>
      )}
    </div>
  )
}

export function PromotionsSection({ dataset }: { dataset: RetailDataset }) {
  const q = useRetailResult('promotions', { dataset_id: dataset })
  const episodes = tableOf(q.data, 'episodes')
  const changes = tableOf(q.data, 'regular_changes')
  return (
    queryState(q, 'Aksiyalar', 'market.read') ?? (
      <div className={styles.stack}>
        <p className={styles.lead}>
          Aksiya tugagach narx oldingi darajaga qaytdimi yoki yangi darajada qoldimi; ko‘rsatilgan chegirma 30 kunlik
          kuzatilgan o‘rtachaga nisbatan ham beriladi. Signallar — ko‘rib chiqish uchun ishora, huquqiy xulosa emas.
        </p>
        {episodes && episodes.rows.length ? (
          <RetailTable table={episodes} hide={['source_product_id', 'product_id']} />
        ) : (
          <p className={styles.muted}>Aksiya epizodi yo‘q.</p>
        )}
        {changes && changes.rows.length > 0 && (
          <>
            <h3 className={styles.subTitle}>Odatiy narx o‘zgarishlari</h3>
            <RetailTable table={changes} hide={['source_product_id', 'product_id']} />
          </>
        )}
        <ResultLimitations result={q.data} />
      </div>
    )
  )
}

export function AvailabilitySection({ dataset }: { dataset: RetailDataset }) {
  const q = useRetailResult('availability', { dataset_id: dataset })
  const events = tableOf(q.data, 'events')
  const states = tableOf(q.data, 'states')
  return (
    queryState(q, 'Mavjudlik', 'market.read') ?? (
      <div className={styles.stack}>
        <p className={styles.lead}>
          Holat o‘zgarishlari faqat dalil holatlari orasida hisoblanadi. Yig‘ish muvaffaqiyatsiz bo‘lgan yoki ro‘yxat
          qisman bo‘lgan kunlar alohida sanaladi va hech qachon “mavjud emas” deb ko‘rsatilmaydi.
        </p>
        {events && events.rows.length ? (
          <RetailTable table={events} hide={['source_product_id', 'product_id']} />
        ) : (
          <p className={styles.muted}>Holat o‘zgarishi yo‘q.</p>
        )}
        {states && (
          <>
            <h3 className={styles.subTitle}>Holatlar soni</h3>
            <RetailTable table={states} hide={['source_product_id', 'product_id']} />
          </>
        )}
        <ResultLimitations result={q.data} />
      </div>
    )
  )
}

export function RetailersSection({ dataset }: { dataset: RetailDataset }) {
  const q = useRetailResult('overview', { dataset_id: dataset })
  const retailers = tableOf(q.data, 'retailers')
  return (
    queryState(q, 'Tarmoqlar', 'market.read') ??
    (retailers ? <RetailTable table={retailers} /> : <p className={styles.muted}>Tarmoq yo‘q.</p>)
  )
}
