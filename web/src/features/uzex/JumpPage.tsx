/**
 * The episode jump (/uzex/davr): one product's sellers over one period, side by side on the same dates and the same
 * price scale ("Birjada shakar · 8–10-iyul 2024"). Each panel is one seller's own series with its own rise episodes:
 * the first rise and the run of consecutive rises are marked. Panels are computed separately and stay separate: no
 * supply flow, order or cause is drawn or implied between them. Source, evidence and the Excel export are one step away.
 */
import { useEffect, useMemo, useState } from 'react'
import { useLocation, useSearchParams } from 'react-router'
import { problemMessage } from '../../api/client'
import { Chart } from '../../charts/Chart'
import { DATE_LABEL_HALF, xAxisLabelDensity } from '../../charts/axisLabels'
import {
  Breadcrumbs,
  Button,
  EmptyState,
  ErrorState,
  Link,
  Notice,
  PageHeader,
  Skeleton,
  useToast,
} from '../../design-system/components'
import { formatDate, formatNumber, formatPercent } from '../../lib/format'
import { episodeHref } from '../monitoring/model'
import { AsOf, StaleNotice } from '../shared/AsOf'
import { DataClassBadge, NonObservedNotice, SourceLink } from '../shared/DataClassBadge'
import { downloadFile } from '../shared/download'
import { freshnessOf, useFreshness } from '../shared/sourcesApi'
import { matrixExportHref, useDatasets, useEpisodes, useMatrix } from './api'
import { formatPrice } from './matrixModel'
import { explanationHref, focusEpisodes, jumpTitle, jumpWindow, latestObserved, panelSeries, sharedPriceRange } from './jumpModel'
import type { Episode, EpisodeQuery, MatrixRequest, MatrixRow } from './types'
import styles from './JumpPage.module.css'

/** Sellers shown side by side; more are counted and reachable through the matrix. */
const MAX_SELLERS = 12

export default function JumpPage() {
  const [params] = useSearchParams()
  const location = useLocation()
  const toast = useToast()
  const [exporting, setExporting] = useState(false)
  const dataset = params.get('dataset')
  const product = params.get('product')
  const priceType = params.get('price_type')
  const from = params.get('from')
  const to = params.get('to')
  const synthetic = params.get('eval') === '1'
  const valid = Boolean(dataset && product && priceType && from && to && from <= to)
  const win = valid ? jumpWindow(from!, to!) : null

  const matrixQuery: MatrixRequest | null = win
    ? {
        dataset_id: dataset!,
        product_key: [product!],
        price_type: priceType!,
        date_from: win.from,
        date_to: win.to,
        // Alphabetical: the order says nothing about who moved first.
        sort: 'entity',
        limit: MAX_SELLERS,
        offset: 0,
      }
    : null
  const episodeQuery: EpisodeQuery | null = win
    ? { dataset_id: dataset!, product_key: [product!], date_from: win.from, date_to: win.to, limit: 200 }
    : null
  const matrixQ = useMatrix(matrixQuery)
  const episodesQ = useEpisodes(episodeQuery)
  const datasetsQ = useDatasets()
  const freshnessQ = useFreshness()
  const meta = datasetsQ.data?.find((d) => d.dataset_id === dataset)
  const freshness = freshnessOf(freshnessQ.data, dataset ?? undefined)
  const productLabel = meta?.products.find((p) => p.product_key === product)?.label ?? product ?? ''
  const priceTypeLabel = meta?.price_types.find((p) => p.price_type === priceType)?.label_uz ?? priceType ?? ''
  const title = valid ? jumpTitle(productLabel, from!, to!) : 'Davr bo‘yicha sotuvchilar'
  const back = (location.state as { back?: string } | null)?.back ?? `/uzex${dataset ? `?dataset=${encodeURIComponent(dataset)}` : ''}`

  useEffect(() => {
    document.title = `${title} · UZEX kuzatuvi`
  }, [title])

  const data = matrixQ.data
  const episodes = episodesQ.data?.items
  const range = useMemo(() => (data ? sharedPriceRange(data.rows) : null), [data])
  const latest = data ? latestObserved(data.rows) : null
  // The days the source actually has inside the window (the open window can end before the padding does).
  const shown = data?.dates.length ? { from: data.dates[0], to: data.dates[data.dates.length - 1] } : win

  const doExport = async () => {
    if (!matrixQuery) return
    setExporting(true)
    try {
      const name = await downloadFile(matrixExportHref(matrixQuery), `uzex-davr-${win!.from}-${win!.to}.xlsx`)
      toast.show({ tone: 'success', title: 'Eksport tayyor', description: name })
    } catch (error) {
      toast.show({ tone: 'critical', title: 'Eksport qilinmadi', description: problemMessage(error) })
    } finally {
      setExporting(false)
    }
  }

  const crumbs = <Breadcrumbs items={[{ label: 'UZEX kuzatuvi', href: back }, { label: title }]} />

  if (!valid) {
    return (
      <div className={styles.page}>
        {crumbs}
        <EmptyState
          headingLevel={1}
          icon="chart2"
          title="Davr tanlanmagan"
          description="Bu sahifa epizod tahlilidan ochiladi: maʼlumotlar to‘plami, tovar, narx turi va davr havolada bo‘lishi kerak."
        />
      </div>
    )
  }
  if (matrixQ.isPending || episodesQ.isPending) {
    return (
      <div className={styles.page} role="status" aria-label="Sotuvchilar narxi yuklanmoqda">
        {crumbs}
        <Skeleton shape="block" height="4rem" />
        <div className={styles.panels}>
          <Skeleton shape="block" height="16rem" />
          <Skeleton shape="block" height="16rem" />
        </div>
      </div>
    )
  }
  if (matrixQ.isError || episodesQ.isError || !data || !episodes) {
    const failed = matrixQ.isError ? matrixQ : episodesQ
    return (
      <div className={styles.page}>
        {crumbs}
        <ErrorState
          title="Sotuvchilar narxi yuklanmadi"
          description={problemMessage(failed.error)}
          onRetry={() => {
            void matrixQ.refetch()
            void episodesQ.refetch()
          }}
          isRetrying={matrixQ.isFetching || episodesQ.isFetching}
        />
      </div>
    )
  }
  if (data.context.provenance === 'synthetic_evaluation' && !synthetic) {
    return (
      <div className={styles.page}>
        {crumbs}
        <Notice tone="warning" title="Sintetik baholash maʼlumoti">
          Bu davr faqat sintetik baholash rejimida ko‘rsatiladi. Matritsada rejimni yoqing.
        </Notice>
      </div>
    )
  }

  return (
    <div className={styles.page}>
      {crumbs}
      <PageHeader
        title={title}
        eyebrow={`${productLabel} · ${priceTypeLabel}`}
        description="Sotuvchilar yonma-yon: bir xil sanalar va narx o‘qi."
        details={<p>Har bir panel o‘z narx qatori bo‘yicha alohida hisoblangan; panellar o‘rtasida tovar oqimi yoki sabab bog‘liqligi ko‘rsatilmaydi.</p>}
        meta={
          <span className={styles.meta}>
            <DataClassBadge value={data.context.provenance} />
            <span>
              {data.context.dataset_label} · ko‘rsatilgan davr {formatDate(shown!.from)} – {formatDate(shown!.to)}
            </span>
            <AsOf date={latest} freshness={freshness} />
            <SourceLink url={meta?.source_url} />
          </span>
        }
        actions={
          <Button iconStart="download" onPress={doExport} isLoading={exporting} isDisabled={data.total_rows === 0}>
            Excel (.xlsx)
          </Button>
        }
      />
      <NonObservedNotice value={data.context.provenance} datasetLabel={data.context.dataset_label} />
      {meta && <StaleNotice freshness={freshness} label={meta.label} />}

      {data.rows.length === 0 ? (
        <EmptyState
          icon="chart2"
          title="Bu davrda sotuvchi narxi yo‘q"
          description={`${formatDate(win!.from)} – ${formatDate(win!.to)} oralig‘ida bu tovar va narx turi bo‘yicha kuzatuv topilmadi.`}
        />
      ) : (
        <>
          <p className={styles.legend}>
            <span className={styles.swatchFocus} aria-hidden="true" /> tanlangan kunlar ({formatDate(from!)} – {formatDate(to!)})
            <span className={styles.swatchEpisode} aria-hidden="true" /> sotuvchining o‘sish epizodi (oldingi kundan oxirigacha)
            <span className={styles.swatchFirst} aria-hidden="true" /> birinchi o‘sish
          </p>
          <ul className={styles.panels} aria-label="Sotuvchilar">
            {data.rows.map((row) => (
              <li key={row.series_key}>
                <SellerPanel
                  row={row}
                  dates={data.dates}
                  episodes={episodes}
                  focus={{ from: from!, to: to! }}
                  window={shown!}
                  range={range}
                  unit={row.price_unit_label}
                  synthetic={synthetic}
                />
              </li>
            ))}
          </ul>
          {data.total_rows > data.rows.length && (
            <p className={styles.muted}>
              {formatNumber(data.rows.length)} ta sotuvchi ko‘rsatildi, jami {formatNumber(data.total_rows)}. Qolganlari matritsada.
            </p>
          )}
        </>
      )}
    </div>
  )
}

function SellerPanel({
  row,
  dates,
  episodes: all,
  focus,
  window,
  range,
  unit,
  synthetic,
}: {
  row: MatrixRow
  dates: readonly string[]
  episodes: readonly Episode[]
  focus: { from: string; to: string }
  window: { from: string; to: string }
  range: { min: number; max: number } | null
  unit: string
  synthetic: boolean
}) {
  const series = useMemo(() => panelSeries(row, dates, all), [row, dates, all])
  const shown = focusEpisodes(series.episodes, focus)
  const headingId = `seller-${row.series_key}`
  return (
    <article className={styles.panel} aria-labelledby={headingId}>
      <header className={styles.panelHead}>
        <h2 id={headingId} className={styles.panelTitle}>
          {row.entity_label}
        </h2>
        {row.region_label && <span className={styles.muted}>{row.region_label}</span>}
      </header>
      <PanelChart row={row} series={series} focus={focus} window={window} range={range} />
      {shown.length === 0 ? (
        <p className={styles.muted}>Tanlangan kunlarda o‘sish epizodi yo‘q.</p>
      ) : (
        shown.map(({ episode, firstChangePct }) => (
          <dl key={episode.episode_key} className={styles.facts}>
            <div>
              <dt>Birinchi o‘sish</dt>
              <dd>
                {formatDate(episode.start_date)}
                {firstChangePct !== null && <span className={styles.muted}> · {formatPercent(firstChangePct, 2)}</span>}
              </dd>
            </div>
            <div>
              <dt>Ketma-ket o‘sishlar</dt>
              <dd>
                {episode.increases} ta · {formatDate(episode.start_date)} – {formatDate(episode.end_date)} ({episode.calendar_days} kun)
              </dd>
            </div>
            <div>
              <dt>Narx</dt>
              <dd>
                {formatPrice(episode.before_price)} → {formatPrice(episode.end_price, unit)}
              </dd>
            </div>
            <div>
              <dt>R</dt>
              <dd>{formatPercent(episode.cumulative_pct, 2)}</dd>
            </div>
            <div className={styles.factLink}>
              <Link href={`${episodeHref(episode, synthetic)}#dalil`}>Tahlil va manba dalillari</Link>
              {' · '}
              <Link href={explanationHref(episode)}>Narx izohi</Link>
            </div>
          </dl>
        ))
      )}
    </article>
  )
}

function PanelChart({
  row,
  series,
  focus,
  window,
  range,
}: {
  row: MatrixRow
  series: ReturnType<typeof panelSeries>
  focus: { from: string; to: string }
  window: { from: string; to: string }
  range: { min: number; max: number } | null
}) {
  const observed = series.points.filter((p) => p[1] !== null).length
  const summary = series.episodes.length
    ? series.episodes
        .map((e) => `o‘sish ${formatDate(e.episode.start_date)} – ${formatDate(e.episode.end_date)}, ${e.episode.increases} ta ketma-ket, R ${formatPercent(e.episode.cumulative_pct, 2)}`)
        .join('; ')
    : 'o‘sish epizodi yo‘q'
  return (
    <Chart
      height={200}
      ariaLabel={`${row.entity_label}: ${formatDate(window.from)} – ${formatDate(window.to)}, ${observed} ta kuzatilgan narx; ${summary}.`}
      deps={[series, focus.from, focus.to, window.from, window.to, range?.min, range?.max]}
      build={(theme, base, size) => ({
        ...base,
        grid: { left: 64, right: DATE_LABEL_HALF, top: 24, bottom: 28 },
        tooltip: {
          ...(base as { tooltip: object }).tooltip,
          trigger: 'axis',
          valueFormatter: (v: unknown) => (typeof v === 'number' ? formatNumber(v) : 'kuzatuv yo‘q'),
        },
        xAxis: {
          type: 'time',
          // Every panel spans the same days, so the panels line up.
          min: window.from,
          max: window.to,
          axisLine: { lineStyle: { color: theme.axis } },
          // About one date per 88 px of chart width, edge labels kept inside (charts/axisLabels.ts).
          splitNumber: size.labelSlots,
          axisLabel: {
            ...xAxisLabelDensity('time', 0, size.labelSlots).axisLabel,
            color: theme.textMuted,
            formatter: (v: number) => formatDate(new Date(v).toISOString().slice(0, 10)),
          },
          splitLine: { show: false },
        },
        yAxis: {
          type: 'value',
          ...(range ?? { scale: true }),
          axisLabel: { color: theme.textMuted, formatter: (v: number) => formatNumber(v) },
          splitLine: { lineStyle: { color: theme.grid } },
        },
        series: [
          {
            id: 'price',
            type: 'line',
            name: row.entity_label,
            data: series.points,
            connectNulls: false,
            showSymbol: true,
            symbolSize: 4,
            lineStyle: { color: theme.roles.primary, width: 1.5 },
            itemStyle: { color: theme.roles.primary },
            markArea: {
              silent: true,
              data: [
                [
                  { xAxis: focus.from, itemStyle: { color: theme.textMuted, opacity: 0.08 } },
                  { xAxis: focus.to },
                ],
                ...series.episodes.map(({ episode }) => [
                  {
                    xAxis: episode.before_date,
                    // The run's length, on the band itself.
                    name: `${episode.increases} ta ketma-ket o‘sish`,
                    itemStyle: { color: theme.warning, opacity: 0.16 },
                    label: { color: theme.textMuted, fontSize: 11, position: 'insideTop' },
                  },
                  { xAxis: episode.end_date },
                ]),
              ],
            },
            markPoint: {
              silent: true,
              symbol: 'circle',
              symbolSize: 9,
              itemStyle: { color: theme.warning, borderColor: theme.background, borderWidth: 1.5 },
              label: { show: false },
              data: series.episodes
                .filter((e) => e.firstPrice !== null)
                .map(({ episode, firstPrice }) => ({ name: 'birinchi o‘sish', coord: [episode.start_date, firstPrice] })),
            },
          },
        ],
      })}
    />
  )
}
