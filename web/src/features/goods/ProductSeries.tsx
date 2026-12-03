/**
 * One observed dataset of a product as a card: what the series is (market, geography, frequency, level, unit, class,
 * coverage, source) and its chart from GET /observations/series. One card draws exactly one series; the analyst picks
 * the product key and price type the dataset offers. Nothing is averaged across datasets, price types or classes.
 */
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { problemMessage } from '../../api/client'
import { PriceChart } from '../../charts/PriceChart'
import { ResultChart } from '../../charts/ResultChart'
import { Disclosure, ErrorState, Notice, Select, Skeleton } from '../../design-system/components'
import { formatDate } from '../../lib/format'
import type { ChartKind, Range } from '../../workspace/terminal/state'
import { episodeNote, useEpisodeMarkers } from '../shared/episodeMarkers'
import { priceRange, priceSeries } from '../shared/seriesChart'
import { episodeHref } from '../monitoring/model'
import { DataClassBadge, NonObservedNotice, SourceLink } from '../shared/DataClassBadge'
import { ResultLimitations } from '../shared/ResultLimitations'
import { HypothesisEntry } from '../hypotheses/entry'
import { useObservationSeries } from './api'
import {
  ENTITY_LEVEL,
  FREQ,
  geographyLabel,
  MARKET_TYPE,
  primaryPriceType,
  seriesChart,
  seriesRequest,
  seriesUnit,
  type ObservationDatasetOut,
} from './model'
import styles from './GoodsPage.module.css'

/**
 * `compact` (the command center): a shorter chart, and the series' figures and method behind a "Usul va ko‘rsatkichlar"
 * disclosure; its limitations stay visible, as everywhere.
 */
export function ProductSeries({ dataset, compact = false }: { dataset: ObservationDatasetOut; compact?: boolean }) {
  const [productKey, setProductKey] = useState(dataset.product_keys[0]?.product_key)
  const [priceType, setPriceType] = useState(primaryPriceType(dataset))
  // The product page's chart: its kind and interval are the reader's, for this card only.
  const [kind, setKind] = useState<ChartKind | null>(null)
  const [interval, setInterval] = useState<Range | null>(null)
  const request = productKey && priceType ? seriesRequest(dataset.dataset_id, productKey, priceType) : null
  const seriesQ = useObservationSeries(request)
  const result = seriesQ.data
  const chart = result ? seriesChart(result, `${dataset.dataset_id}:${productKey}:${priceType}`) : null
  const lines = result ? priceSeries(result) : null
  const band = result ? priceRange(result) : []
  // The enterprises' increase episodes of this product (surveillance datasets only), each opening its series on /uzex.
  const episodes = useEpisodeMarkers({ datasetId: dataset.dataset_id, productKey, priceType, freq: dataset.freq })
  const episodesText = episodeNote(episodes.status, episodes.markers.length)
  const navigate = useNavigate()
  // The unit of the series drawn (its price column); the dataset-level label is null when its keys differ in unit.
  const unit = seriesUnit(result, dataset.price_unit_label)
  // keepPreviousData: the previous series stays while the next one loads; it is dimmed and marked busy meanwhile.
  const updating = seriesQ.isPlaceholderData
  const key = dataset.product_keys.find((k) => k.product_key === productKey)
  // The period the series covers as computed (its request parameters), for an investigation's scope.
  const shownFrom = typeof result?.params?.date_from === 'string' ? result.params.date_from : null
  const shownTo = typeof result?.params?.date_to === 'string' ? result.params.date_to : null
  const titleId = `series-${dataset.dataset_id}`

  let body: React.ReactNode
  if (!request) {
    body = <p className={styles.muted}>Bu to‘plamda tovar kaliti yoki narx turi ko‘rsatilmagan.</p>
  } else if (seriesQ.isPending) {
    body = <Skeleton shape="block" height="16rem" />
  } else if (seriesQ.isError && !result) {
    body = (
      <ErrorState
        headingLevel={3}
        title="Narx qatori yuklanmadi"
        description={problemMessage(seriesQ.error)}
        onRetry={() => seriesQ.refetch()}
        isRetrying={seriesQ.isFetching}
      />
    )
  } else if (result && !result.eligibility.eligible) {
    body = (
      <Notice tone="info" title="Qatorni ko‘rsatib bo‘lmaydi">
        {(result.eligibility.reasons ?? []).join(' ') || 'Tahlil shartlari bajarilmadi.'}
      </Notice>
    )
  } else if (!chart) {
    body = <p className={styles.muted}>Tanlangan davrda kuzatuv yo‘q.</p>
  } else {
    body = (
      <div className={styles.seriesBody} data-updating={updating || undefined} aria-busy={updating || undefined}>
        {updating && <p className={styles.updating}>Tanlangan qator yuklanmoqda…</p>}
        {lines && result ? (
          <PriceChart
            title={result.title_uz}
            series={lines}
            unit={unit === 'birlik ko‘rsatilmagan' ? null : (unit ?? null)}
            disclosure={{ source: result.context.dataset_label || dataset.label, frequency: FREQ[dataset.freq].toLowerCase() }}
            range={band}
            kind={kind ?? (band.length > 0 ? 'range' : null)}
            onKindChange={setKind}
            interval={interval}
            onIntervalChange={setInterval}
            markers={episodes.markers}
            onMarkerSelect={(m) => {
              const e = episodes.byMarker.get(m.id)
              if (e) navigate(episodeHref(e, dataset.data_class === 'synthetic_evaluation'))
            }}
            height={compact ? 220 : 300}
          />
        ) : (
          <ResultChart descriptor={chart.descriptor} table={chart.table} height={compact ? 200 : 260} />
        )}
        {compact ? (
          <Disclosure title="Usul va ko‘rsatkichlar" headingLevel={4}>
            <SeriesFacts result={result} />
          </Disclosure>
        ) : (
          <SeriesFacts result={result} />
        )}
        {episodesText && <p className={styles.muted}>{episodesText}</p>}
        <ResultLimitations result={result} />
      </div>
    )
  }

  return (
    <article className={styles.card} aria-labelledby={titleId}>
      <div className={styles.seriesHead}>
        <div>
          <p className={styles.eyebrow}>
            {MARKET_TYPE[dataset.market_type]} · {geographyLabel(dataset.geography)} · {FREQ[dataset.freq]}
          </p>
          <h3 id={titleId} className={styles.cardTitle}>
            {dataset.label}
          </h3>
          <p className={styles.muted}>
            {key?.spec_label ? `${key.spec_label} · ` : ''}
            {unit !== undefined && `${unit} · `}
            {ENTITY_LEVEL[dataset.entity_level]}
          </p>
        </div>
        <div className={styles.seriesHeadSide}>
          <DataClassBadge value={dataset.data_class} size="sm" />
          {key && (
            <HypothesisEntry
              scope={{
                title: `${key.label} · ${dataset.label}`,
                summary: `${MARKET_TYPE[dataset.market_type]} · ${geographyLabel(dataset.geography)} · ${FREQ[dataset.freq]} narx qatori${
                  shownFrom && shownTo ? `, ${formatDate(shownFrom)} – ${formatDate(shownTo)}` : ''
                }.`,
                dataset_id: dataset.dataset_id,
                product_key: key.product_key,
                period_start: shownFrom,
                period_end: shownTo,
                data_class: dataset.data_class,
              }}
            />
          )}
        </div>
      </div>
      <NonObservedNotice value={dataset.data_class} datasetLabel={dataset.label} />
      {(dataset.product_keys.length > 1 || dataset.price_types.length > 1) && (
        <div className={styles.seriesControls}>
          {dataset.product_keys.length > 1 && (
            <Select
              label="Tovar"
              options={dataset.product_keys.map((k) => ({ id: k.product_key, label: k.label, description: k.spec_label ?? undefined }))}
              selectedKey={productKey ?? null}
              onSelectionChange={(k) => k !== null && setProductKey(String(k))}
            />
          )}
          {dataset.price_types.length > 1 && (
            <Select
              label="Narx turi"
              options={dataset.price_types.map((p) => ({ id: p.price_type, label: p.primary ? `${p.label_uz} (asosiy)` : p.label_uz }))}
              selectedKey={priceType ?? null}
              onSelectionChange={(k) => k !== null && setPriceType(String(k))}
            />
          )}
        </div>
      )}
      {body}
      <p className={styles.muted}>
        {dataset.coverage_start && dataset.coverage_end
          ? `Qamrov: ${formatDate(dataset.coverage_start)} – ${formatDate(dataset.coverage_end)}`
          : 'Qamrov sanalari ko‘rsatilmagan'}{' '}
        <SourceLink url={dataset.source_url} />
      </p>
    </article>
  )
}

/** The series' figures as the service returns them, and its method. */
function SeriesFacts({ result }: { result: ReturnType<typeof useObservationSeries>['data'] }) {
  if (!result) return null
  return (
    <>
      {(result.facts?.length ?? 0) > 0 && (
        <dl className={styles.facts}>
          {result.facts!.map((f) => (
            <div key={f.name}>
              <dt>{f.label_uz}</dt>
              <dd>
                {String(f.value ?? '–')}
                {f.unit ? ` ${f.unit}` : ''}
              </dd>
            </div>
          ))}
        </dl>
      )}
      <p className={styles.muted}>Usul: {result.method.description_uz}</p>
    </>
  )
}
