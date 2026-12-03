/**
 * /grafik: the price terminal (directive 11, 11.SHELL and 11.SYNC). One URL-backed terminal state drives every panel:
 * the product list (watch) and the toolbar write dataset_id, product_key and price_type; the chart writes its interval
 * (range) and kind (chart); the replay frame and the data origin come from the same state; the DNA inspector reads it
 * all. Every selection is a history entry, so Back and Forward restore it. One data origin per analysis: observed
 * datasets by default, the organizer's synthetic sample only under origin=synthetic, simulations never.
 */
import { lazy, Suspense, useEffect, useEffectEvent } from 'react'
import { problemMessage } from '../../api/client'
import { PriceChart } from '../../charts/PriceChart'
import { Disclosure, EmptyState, ErrorState, Select, Skeleton } from '../../design-system/components'
import { TerminalLayout, useTerminalState, type TerminalState } from '../../workspace/terminal'
import { MarketDnaPanel } from '../dna/pages'
import { useObservationSeries } from '../goods/api'
import { FREQ, MARKET_TYPE, seriesRequest, seriesUnit } from '../goods/model'
import { useObservationCatalogue } from '../monitoring/api'
import { DataClassBadge, SourceLink } from '../shared/DataClassBadge'
import { ResultLimitations } from '../shared/ResultLimitations'
import { priceRange, priceSeries } from '../shared/seriesChart'
import styles from './ChartsTerminal.module.css'
import { datasetsForOrigin, resolveSelection } from './model'

// Panels of other areas, each in its own chunk, reading and writing the same terminal state.
const TerminalMarketWatch = lazy(() => import('../intl/TerminalMarketWatch'))
const TerminalMapPanel = lazy(() => import('../local/spatial/TerminalMapPanel'))
const TerminalTopMovers = lazy(() => import('../ticker/TopMovers'))

export default function ChartsTerminalPage() {
  const [state, update] = useTerminalState()
  const catalogueQ = useObservationCatalogue()
  const pool = datasetsForOrigin(catalogueQ.data ?? [], state.origin)
  const shown = resolveSelection(pool, state)
  const dataset = shown?.dataset
  const key = shown?.key
  const priceType = shown?.priceType

  useEffect(() => {
    document.title = 'Narx terminali'
  }, [])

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
          height={360}
        />
        <div className={styles.dock}>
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
        <Suspense fallback={<Skeleton shape="block" height="16rem" />}>
          <TerminalMarketWatch />
        </Suspense>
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
      canvas={{
        title: 'Narx grafigi',
        subject: key && dataset ? <span title={`${key.label} · ${dataset.label}`}>{`${key.label} · ${dataset.label}`}</span> : undefined,
        content: (
          <>
            <Suspense fallback={null}>
              <TerminalTopMovers />
            </Suspense>
            {canvas}
          </>
        ),
      }}
      dock={{
        title: 'Hududlar xaritasi',
        content: (
          <Suspense fallback={<Skeleton shape="block" height="14rem" />}>
            <TerminalMapPanel />
          </Suspense>
        ),
      }}
      inspector={{ title: 'Bozor DNKsi', content: <MarketDnaPanel /> }}
    />
  )
}
