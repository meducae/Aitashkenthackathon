/**
 * /grafik: the price terminal (directive 11, 11.SHELL and 11.SYNC). One URL-backed terminal state drives every panel:
 * the product list (watch) and the toolbar write dataset_id, product_key and price_type; the chart writes its interval
 * (range) and kind (chart); the replay frame and the data origin come from the same state; the DNA inspector reads it
 * all. Every selection is a history entry, so Back and Forward restore it. One data origin per analysis: observed
 * datasets by default, the organizer's synthetic sample only under origin=synthetic, simulations never.
 */
import { lazy, Suspense, useEffect, useEffectEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { getJson, problemMessage } from '../../api/client'
import { PriceChart } from '../../charts/PriceChart'
import { DemoBadge, Disclosure, EmptyState, ErrorState, Select, Skeleton } from '../../design-system/components'
import { Icon } from '../../design-system/icons/Icon'
import { TerminalLayout, useTerminalState, type TerminalState } from '../../workspace/terminal'
import { MarketDnaPanel } from '../dna/pages'
import { useObservationSeries } from '../goods/api'
import { FREQ, MARKET_TYPE, seriesRequest, seriesUnit } from '../goods/model'
import { useObservationCatalogue } from '../monitoring/api'
import { DataClassBadge, SourceLink } from '../shared/DataClassBadge'
import { episodeNote, useEpisodeMarkers } from '../shared/episodeMarkers'
import { ResultLimitations } from '../shared/ResultLimitations'
import { priceRange, priceSeries } from '../shared/seriesChart'
import { changeText, dateText, directionOf, intervalText, latestChange, MARKET_WATCH_PATH, priceText, TICKER_REGISTRY, tickerGroups, useMarketWatch } from '../ticker/api'
import type { MarketWatchRow } from '../ticker/types'
import type { MarketWatchOut, MarketWatchQuery } from '../ticker/types'
import styles from './ChartsTerminal.module.css'
import { datasetRows, datasetsForOrigin, largestMove, openingKey, resolveSelection, rowFor, topMovers, type Mover } from './model'

// Panels of other areas, each in its own chunk, reading and writing the same terminal state.
const TerminalMarketWatch = lazy(() => import('../intl/TerminalMarketWatch'))
const TerminalMapPanel = lazy(() => import('../local/spatial/TerminalMapPanel'))

export default function ChartsTerminalPage() {
  const [state, update] = useTerminalState()
  const catalogueQ = useObservationCatalogue()
  const pool = datasetsForOrigin(catalogueQ.data ?? [], state.origin)
  // The state's dataset (or the first exchange dataset); its product follows below, once the read model is known.
  const dataset = resolveSelection(pool, state)?.dataset

  useEffect(() => {
    document.title = 'Narx terminali'
  }, [])

  // The market read model of the dataset (the same call and cache as the market watch): every price and change below
  // is the server's, between comparable observations, with its interval stated.
  const watchQuery: MarketWatchQuery | null = dataset
    ? { dataset_id: dataset.dataset_id, origin: state.origin === 'synthetic' ? 'synthetic' : 'observed' }
    : null
  const watchQ = useQuery({
    queryKey: ['observations', 'market-watch', watchQuery],
    queryFn: () => getJson<MarketWatchOut>(MARKET_WATCH_PATH, { ...watchQuery }),
    enabled: watchQuery !== null,
    staleTime: 60_000,
  })
  const rows = datasetRows(watchQ.data, dataset?.dataset_id)
  const movers = topMovers(rows)
  // With no product named, the terminal opens on sugar, the worked example (/monitoring's product). A dataset without
  // sugar opens on its largest move, never on a flat series: it waits for the read model, and takes the first product
  // when nothing moved (or the read model failed).
  const choosing = dataset !== undefined && !state.product_key && !openingKey(dataset) && watchQ.isPending
  const shown = choosing ? null : resolveSelection(pool, state, state.product_key ? null : largestMove(movers))
  const key = shown?.key
  const priceType = shown?.priceType

  // What is shown is written to the state (replacing the entry, not adding one), so every panel reads the same
  // selection and the address can be shared.
  const settle = useEffectEvent((patch: Partial<TerminalState>) => update(patch, { history: 'replace' }))
  const want = dataset && key ? { dataset_id: dataset.dataset_id, product_key: key.product_key, price_type: priceType ?? null } : null
  useEffect(() => {
    if (!want) return
    if (want.dataset_id !== state.dataset_id || want.product_key !== state.product_key || want.price_type !== state.price_type) {
      settle(want)
    }
  }, [want?.dataset_id, want?.product_key, want?.price_type, state.dataset_id, state.product_key, state.price_type]) // eslint-disable-line react-hooks/exhaustive-deps
  const quote = rowFor(rows, key?.product_key, priceType)
  // The watch: the essential goods' curated rows across datasets (the ticker's call), compact: name, price, change.
  const marketQ = useMarketWatch({ registry: TICKER_REGISTRY, origin: state.origin === 'synthetic' ? 'synthetic' : 'observed' })
  const groups = marketQ.data?.groups ? tickerGroups(marketQ.data) : []
  const pick = (r: MarketWatchRow) =>
    update({
      product_id: r.product_id,
      product_key: r.product_key,
      dataset_id: r.dataset_id,
      price_type: r.price_type,
      origin: r.group === 'observed' ? null : 'synthetic',
    })

  // The enterprises' increase episodes of this product, as dated events; choosing one selects its enterprise (the
  // DNA inspector reads it) and the episode.
  const episodes = useEpisodeMarkers({ datasetId: dataset?.dataset_id, productKey: key?.product_key, priceType, freq: dataset?.freq })
  const episodesText = episodeNote(episodes.status, episodes.markers.length)

  const request = dataset && key && priceType ? seriesRequest(dataset.dataset_id, key.product_key, priceType) : null
  const seriesQ = useObservationSeries(request)
  const result = seriesQ.data
  const lines = result ? priceSeries(result) : null
  // A reported minimum and maximum are a band (the default view of such a series), never candles.
  const band = result ? priceRange(result) : []
  const unit = seriesUnit(result, dataset?.price_unit_label ?? null)

  const controls = (
    <div className={styles.controls}>
      <Select
        label="Ma’lumotlar to‘plami"
        options={pool.map((d) => ({ id: d.dataset_id, label: d.label, description: MARKET_TYPE[d.market_type] }))}
        selectedKey={dataset?.dataset_id ?? null}
        onSelectionChange={(k) => k !== null && update({ dataset_id: String(k), product_key: null, price_type: null })}
        isDisabled={pool.length === 0}
        className={styles.datasetSelect}
      />
      {dataset && dataset.price_types.length > 1 && (
        <Select
          label="Narx turi"
          options={dataset.price_types.map((p) => ({ id: p.price_type, label: p.primary ? `${p.label_uz} (asosiy)` : p.label_uz }))}
          selectedKey={priceType ?? null}
          onSelectionChange={(k) => k !== null && update({ price_type: String(k) })}
        />
      )}
      {dataset && <DataClassBadge value={dataset.data_class} size="sm" />}
    </div>
  )

  let canvas: React.ReactNode
  if (catalogueQ.isPending) {
    canvas = <Skeleton shape="block" height="24rem" />
  } else if (catalogueQ.isError) {
    canvas = (
      <ErrorState
        headingLevel={2}
        title="Narx to‘plamlari yuklanmadi"
        description={problemMessage(catalogueQ.error)}
        onRetry={() => catalogueQ.refetch()}
        isRetrying={catalogueQ.isFetching}
      />
    )
  } else if (choosing) {
    canvas = <Skeleton shape="block" height="24rem" />
  } else if (!shown && (state.dataset_id || state.product_key) && state.origin !== 'simulated') {
    canvas = (
      <EmptyState
        icon="info"
        title="Tanlangan narx qatori bu grafikda yo‘q"
        description="Tanlangan to‘plam yoki tovarning kuzatilgan narx qatori joriy snapshotda topilmadi. Yuqorida boshqa to‘plamni tanlang."
      />
    )
  } else if (!dataset || !key) {
    canvas = (
      <EmptyState
        icon="layer"
        title={state.origin === 'simulated' ? 'Simulyatsiya narx grafigida ko‘rsatilmaydi' : 'Bu manba turida narx qatori yo‘q'}
        description={
          state.origin === 'simulated'
            ? 'Simulyatsiya natijalari simulyator sahifasida, kuzatuvdan alohida ko‘rsatiladi.'
            : 'Joriy snapshotda tanlangan manba turidagi narx to‘plami topilmadi.'
        }
      />
    )
  } else if (seriesQ.isPending) {
    canvas = <Skeleton shape="block" height="24rem" />
  } else if (seriesQ.isError && !result) {
    canvas = (
      <ErrorState
        headingLevel={2}
        title="Narx qatori yuklanmadi"
        description={problemMessage(seriesQ.error)}
        onRetry={() => seriesQ.refetch()}
        isRetrying={seriesQ.isFetching}
      />
    )
  } else if (result && !result.eligibility.eligible) {
    canvas = (
      <EmptyState
        icon="info"
        title="Qatorni ko‘rsatib bo‘lmaydi"
        description={(result.eligibility.reasons ?? []).join(' ') || 'Tahlil shartlari bajarilmadi.'}
      />
    )
  } else if (!lines || !result) {
    canvas = <EmptyState icon="info" title="Tanlangan davrda kuzatuv yo‘q" description="Boshqa tovar yoki narx turini tanlang." />
  } else {
    canvas = (
      <div className={styles.updatable} data-updating={seriesQ.isPlaceholderData || undefined} aria-busy={seriesQ.isPlaceholderData || undefined}>
        {quote && <Quote row={quote} />}
        <PriceChart
          title={result.title_uz}
          series={lines}
          unit={unit === 'birlik ko‘rsatilmagan' ? null : (unit ?? null)}
          disclosure={{ source: result.context.dataset_label || dataset.label, frequency: FREQ[dataset.freq].toLowerCase() }}
          showTitle={false}
          range={band}
          kind={state.chart ?? (band.length > 0 ? 'range' : null)}
          onKindChange={(chart) => update({ chart })}
          interval={state.range}
          from={state.from}
          to={state.to}
          onIntervalChange={(range) => update({ range, from: null, to: null })}
          frame={state.frame}
          markers={episodes.markers}
          onMarkerSelect={(m) => {
            const e = episodes.byMarker.get(m.id)
            if (e) update({ event: m.id, entity: e.entity_id })
          }}
          height={360}
        />
        <div className={styles.dock}>
          {episodesText && <p className={styles.muted}>{episodesText}</p>}
          <ResultLimitations result={result} />
          <Disclosure title="Usul" headingLevel={3}>
            <p className={styles.muted}>{result.method.description_uz}</p>
          </Disclosure>
          <p className={styles.muted}>
            <SourceLink url={dataset.source_url} />
          </p>
        </div>
      </div>
    )
  }

  const watch = {
    title: 'Bozor kuzatuvi',
    content: (
      <div className={styles.dock}>
        {marketQ.isPending ? (
          <Skeleton shape="block" height="16rem" />
        ) : marketQ.isError ? (
          <ErrorState
            headingLevel={3}
            title="Bozor kuzatuvi yuklanmadi"
            description={problemMessage(marketQ.error)}
            onRetry={() => marketQ.refetch()}
            isRetrying={marketQ.isFetching}
          />
        ) : groups.length === 0 ? (
          <p className={styles.muted}>Joriy snapshotda muhim tovarlar narxi yo‘q.</p>
        ) : (
          groups.map((g) => (
            <section key={g.group.group} aria-label={g.group.label}>
              <h3 className={styles.watchGroup}>
                {g.group.label}
                {g.group.demo && <DemoBadge />}
              </h3>
              <ul className={styles.watch} aria-label={`${g.group.label}: narxlar`}>
                {g.rows.map((r) => (
                  <WatchRow
                    key={r.row_id}
                    row={r}
                    current={r.product_key === key?.product_key && r.dataset_id === dataset?.dataset_id}
                    onSelect={pick}
                  />
                ))}
              </ul>
            </section>
          ))
        )}
        <Disclosure title="Batafsil jadval va filtrlar" headingLevel={3}>
          <Suspense fallback={<Skeleton shape="block" height="16rem" />}>
            <TerminalMarketWatch />
          </Suspense>
        </Disclosure>
        {dataset && (
          <Disclosure title={`To‘plamdagi tovarlar (${dataset.product_keys.length})`} headingLevel={3}>
              <ul className={styles.watch} aria-label="To‘plamdagi tovarlar">
                {[...dataset.product_keys]
                  .sort((a, b) => a.label.localeCompare(b.label, 'uz'))
                  .map((k) => {
                    const current = k.product_key === key?.product_key
                    return (
                      <li key={k.product_key}>
                        <button
                          type="button"
                          className={styles.watchRow}
                          aria-current={current || undefined}
                          data-current={current || undefined}
                          onClick={() => !current && update({ product_key: k.product_key })}
                        >
                          <span className={styles.watchName} title={k.label}>
                            {k.label}
                          </span>
                          {k.spec_label && (
                            <span className={styles.watchSpec} title={k.spec_label}>
                              {k.spec_label}
                            </span>
                          )}
                        </button>
                      </li>
                    )
                  })}
              </ul>
          </Disclosure>
        )}
      </div>
    ),
  }

  return (
    <TerminalLayout
      title="Narx terminali"
      controls={controls}
      watch={watch}
      ticker={
        movers.rises.length + movers.falls.length > 0 ? (
          <MoversStrip
            movers={[...movers.rises, ...movers.falls]}
            selected={key?.product_key}
            onSelect={(m) => update({ product_key: m.row.product_key, price_type: m.row.price_type })}
          />
        ) : undefined
      }
      canvas={{
        title: 'Narx grafigi',
        subject: key && dataset ? <span title={`${key.label} · ${dataset.label}`}>{`${key.label} · ${dataset.label}`}</span> : undefined,
        content: (
          <>
            {canvas}
          </>
        ),
      }}
      dock={
        dataset && (dataset.geography === 'region' || dataset.geography === 'district')
          ? {
        title: 'Hududlar xaritasi',
        content: (
          <Suspense fallback={<Skeleton shape="block" height="14rem" />}>
            <TerminalMapPanel />
          </Suspense>
        ),
            }
          : undefined
      }
      inspector={{
        title: 'Market DNA',
        subject: state.entity ? undefined : 'korxona tanlanmagan',
        idle: !state.entity,
        content: <MarketDnaPanel />,
      }}
    />
  )
}

/** The selected series' latest price and its latest comparable change, in rise and fall colours, interval stated. */
function Quote({ row }: { row: NonNullable<ReturnType<typeof rowFor>> }) {
  const change = latestChange(row)
  const direction = change ? directionOf(change) : null
  return (
    <p className={styles.quote}>
      <span className={styles.quotePrice}>{priceText(row.latest)}</span>
      <span className={styles.quoteUnit}>{row.unit ?? 'birlik ko‘rsatilmagan'}</span>
      {change && direction && (
        <span className={styles.change} data-direction={direction}>
          <Icon name={direction === 'up' ? 'arrow-up' : direction === 'down' ? 'arrow-down' : 'minus'} size={12} />
          {changeText(change)}
        </span>
      )}
      <span className={styles.quoteMeta}>{change ? intervalText(change) : dateText(row)}</span>
    </p>
  )
}

/** The dataset's largest rises and falls; choosing one selects that product for every panel. */
function MoversStrip({ movers, selected, onSelect }: { movers: Mover[]; selected: string | undefined; onSelect: (m: Mover) => void }) {
  return (
    <ul className={styles.movers} aria-label="Eng katta o‘zgarishlar">
      {movers.map((m) => (
        <li key={m.row.row_id}>
          <button
            type="button"
            className={styles.mover}
            data-direction={m.direction}
            aria-pressed={m.row.product_key === selected}
            onClick={() => onSelect(m)}
            title={`${m.row.product_label} · ${m.row.price_type_label}`}
          >
            <span className={styles.moverName}>{m.row.product_label}</span>
            <span className={styles.change} data-direction={m.direction}>
              <Icon name={m.direction === 'up' ? 'arrow-up' : 'arrow-down'} size={12} />
              {changeText(m.change)}
            </span>
            <span className={styles.quoteMeta}>{intervalText(m.change)}</span>
          </button>
        </li>
      ))}
    </ul>
  )
}

/** One compact watch row: the product, its latest price and its latest comparable change, coloured. */
function WatchRow({ row, current, onSelect }: { row: MarketWatchRow; current: boolean; onSelect: (r: MarketWatchRow) => void }) {
  const change = latestChange(row)
  const direction = change ? directionOf(change) : null
  return (
    <li>
      <button
        type="button"
        className={styles.watchQuote}
        aria-current={current || undefined}
        data-current={current || undefined}
        onClick={() => !current && onSelect(row)}
        title={`${row.product_label} · ${row.dataset_label} · ${row.price_type_label}`}
      >
        <span className={styles.watchName}>{row.product_label}</span>
        <span className={styles.watchPrice}>{priceText(row.latest)}</span>
        {change && direction ? (
          <span className={styles.change} data-direction={direction}>
            {changeText(change)}
          </span>
        ) : (
          <span className={styles.quoteMeta}>–</span>
        )}
      </button>
    </li>
  )
}
