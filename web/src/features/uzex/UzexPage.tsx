/**
 * UZEX kuzatuvi (/uzex): the analysts' daily spreadsheet as a surveillance matrix, plus the CSV verification panel.
 * All state is in the URL; every figure comes from the surveillance API.
 */
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useLocation, useNavigate, useSearchParams } from 'react-router'
import { problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import {
  Button,
  DemoBadge,
  Drawer,
  EmptyState,
  ErrorState,
  Notice,
  PageHeader,
  Pagination,
  SegmentedControl,
  Skeleton,
  Tabs,
  useToast,
} from '../../design-system/components'
import { Enter } from '../../design-system/motionPrimitives'
import { formatDate, formatNumber } from '../../lib/format'
import { DataClassBadge, NonObservedNotice, SourceLink } from '../shared/DataClassBadge'
import { downloadFile } from '../shared/download'
import { isNoSnapshot, matrixExportHref, useDatasets, useMatrix } from './api'
import { CellInspector } from './CellInspector'
import {
  EPISODE_MODES,
  PAGE_SIZE,
  SORTS,
  activeFilterCount,
  surveillancePool,
  parseFilters,
  seriesSearch,
  toMatrixQuery,
  toSearchParams,
  withFilters,
  type CellView,
  type MatrixFilters,
} from './filters'
import { MatrixGrid, type GridPosition } from './MatrixGrid'
import { MatrixLegend } from './MatrixLegend'
import { ActiveFilterChips, MatrixFiltersForm } from './MatrixFilters'
import { alignCells, episodeSpans, legendMap } from './matrixModel'
import type { MatrixRow } from './types'
import { UploadPanel } from './UploadPanel'
import { AsOf, StaleNotice } from '../shared/AsOf'
import { freshnessOf, useFreshness } from '../shared/sourcesApi'
import styles from './UzexPage.module.css'
import { useObservationCatalogue } from '../monitoring/api'
import { productLabelOf } from '../monitoring/model'

const VIEWS: { id: CellView; label: string }[] = [
  { id: 'both', label: 'Narx va o‘zgarish' },
  { id: 'price', label: 'Narx' },
  { id: 'change', label: 'O‘zgarish' },
]

export default function UzexPage() {
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const location = useLocation()
  const { can } = useAuth()
  const toast = useToast()
  const filters = useMemo(() => parseFilters(params), [params])
  const tab = params.get('tab') === 'csv' ? 'csv' : 'matrix'

  const datasetsQ = useDatasets()
  // Observed data; without any (or with eval=1) the organizer's sample, labelled as demo data (README decision 53).
  const { pool: eligible, demo } = useMemo(() => surveillancePool(datasetsQ.data ?? [], filters.synthetic), [datasetsQ.data, filters.synthetic])
  const requested = filters.dataset ? datasetsQ.data?.find((d) => d.dataset_id === filters.dataset) : undefined
  const blocked = Boolean(requested && !eligible.includes(requested))
  const dataset = blocked ? undefined : (requested ?? eligible[0])
  // The catalogue's Uzbek product names (the queue's own); the exchange's Russian spec stays in the titles only.
  const productLabel = productLabelOf(useObservationCatalogue().data, dataset?.dataset_id ?? '')
  // The source's freshness (GET /sources/freshness): figures from a stale source are flagged with their date.
  const freshnessQ = useFreshness()
  const freshness = freshnessOf(freshnessQ.data, dataset?.dataset_id)

  const query = useMemo(
    () => (dataset ? toMatrixQuery({ ...filters, dataset: dataset.dataset_id }) : null),
    [filters, dataset],
  )
  const matrixQ = useMatrix(query)
  const data = matrixQ.data
  const queryKey = JSON.stringify(query)

  const [active, setActive] = useState<{ key: string; pos: GridPosition } | null>(null)
  const activePos = active?.key === queryKey ? active.pos : null
  const onActiveChange = useCallback((pos: GridPosition) => setActive({ key: queryKey, pos }), [queryKey])

  const [filtersOpen, setFiltersOpen] = useState(false)
  const [exporting, setExporting] = useState(false)

  const update = useCallback(
    (change: Partial<MatrixFilters>) => {
      const next = toSearchParams(withFilters(filters, change))
      if (tab === 'csv') next.set('tab', 'csv')
      setParams(next, { replace: true })
    },
    [filters, tab, setParams],
  )

  // A tab chosen after the first render fades in; the tab the page opened on does not (no entrance on load).
  const [shownTab, setShownTab] = useState(tab)
  const [tabSwitched, setTabSwitched] = useState(false)
  if (tab !== shownTab) {
    setShownTab(tab)
    setTabSwitched(true)
  }

  const setTab = (key: string) => {
    const next = new URLSearchParams(params)
    if (key === 'csv') next.set('tab', 'csv')
    else next.delete('tab')
    setParams(next, { replace: true })
  }

  useEffect(() => {
    document.title = 'UZEX kuzatuvi'
  }, [])

  const openSeries = useCallback(
    (row: MatrixRow, date: string | null) => {
      if (!dataset) return
      // The sample opens in its own mode on the series page too (eval=1), whether chosen or standing in.
      navigate(`/uzex/${encodeURIComponent(row.entity_id)}?${seriesSearch(row, dataset.dataset_id, demo, date)}`, {
        state: { back: `${location.pathname}${location.search}` },
      })
    },
    [dataset, demo, navigate, location.pathname, location.search],
  )
  const onOpenEpisode = useCallback((row: MatrixRow, date: string | null) => openSeries(row, date), [openSeries])
  const onOpenSeries = useCallback((row: MatrixRow) => openSeries(row, null), [openSeries])

  const doExport = async () => {
    if (!query) return
    setExporting(true)
    try {
      const name = await downloadFile(matrixExportHref(query), `uzex-matritsa-${query.dataset_id}.xlsx`)
      toast.show({ tone: 'success', title: 'Eksport tayyor', description: name })
    } catch (error) {
      toast.show({ tone: 'critical', title: 'Eksport qilinmadi', description: problemMessage(error) })
    } finally {
      setExporting(false)
    }
  }

  const legend = useMemo(() => legendMap(data?.legend ?? []), [data?.legend])
  const activeRow = activePos && data ? data.rows[activePos.row] : undefined
  const activeDate = activePos && data && activePos.col >= 1 && activePos.col <= data.dates.length ? data.dates[activePos.col - 1] : null
  const activeCells = useMemo(() => (activeRow && data ? alignCells(activeRow, data.dates) : []), [activeRow, data])
  const activeCell = activeDate && data ? activeCells[data.dates.indexOf(activeDate)] : undefined
  const activeInEpisode = activeDate && data ? episodeSpans(activeCells)[data.dates.indexOf(activeDate)] !== null : false

  const filterCount = activeFilterCount(filters)
  const mode = EPISODE_MODES.find((m) => m.id === filters.mode)
  const sortLabel = SORTS.find((s) => s.id === filters.sort)?.label

  const header = (
    <PageHeader
      title="UZEX kuzatuvi"
      description="Korxona × sana matritsasi: kunlik narx, o‘zgarish va o‘sish epizodlari."
      details={<p>Yashil — o‘sish, ko‘k — pasayish (faqat yo‘nalish). Qizil faqat hujjatlashtirilgan shartni bildiradi: ketma-ket o‘sish, keskin o‘sish yoki Nizom mezoni.</p>}
      meta={
        dataset ? (
          <span className={styles.headerMeta}>
            <DataClassBadge value={dataset.data_class} />
            {demo && <DemoBadge />}
            <span>
              {dataset.label} · {formatDate(dataset.coverage_start)} – {formatDate(dataset.coverage_end)} ·{' '}
              {formatNumber(dataset.series_count)} narx qatori
            </span>
            <AsOf date={dataset.coverage_end} freshness={freshness} />
            <SourceLink url={dataset.source_url} />
          </span>
        ) : undefined
      }
      actions={
        tab === 'matrix' && can('market.export') && query ? (
          <Button iconStart="download" onPress={doExport} isLoading={exporting} isDisabled={!data || data.total_rows === 0}>
            Excel (.xlsx)
          </Button>
        ) : undefined
      }
    />
  )
  const staleNotice = dataset ? <StaleNotice freshness={freshness} label={dataset.label} /> : null

  let matrixBody: React.ReactNode
  if (datasetsQ.isPending) {
    matrixBody = <MatrixSkeleton />
  } else if (datasetsQ.isError && isNoSnapshot(datasetsQ.error)) {
    matrixBody = (
      <EmptyState
        icon="layer"
        title="Tahliliy snapshot hali qurilmagan"
        description={`${problemMessage(datasetsQ.error)} Matritsa snapshot qurilgach ochiladi. CSV tekshiruvi snapshotsiz ishlaydi: fayl qatorlaridan hisoblaydi.`}
        action={<Button onPress={() => setTab('csv')}>CSV tekshiruviga o‘tish</Button>}
      />
    )
  } else if (datasetsQ.isError) {
    matrixBody = (
      <ErrorState
        title="Ma’lumotlar to‘plamlari yuklanmadi"
        description={problemMessage(datasetsQ.error)}
        onRetry={() => datasetsQ.refetch()}
        isRetrying={datasetsQ.isFetching}
      />
    )
  } else if (blocked) {
    matrixBody = (
      <Notice
        tone="warning"
        title="Bu to‘plam boshqa rejimda ochiladi"
        action={
          <Button size="sm" onPress={() => update({ synthetic: !filters.synthetic })}>
            {filters.synthetic ? 'Kuzatilgan ma’lumotlarga qaytish' : 'Sintetik baholash rejimini yoqish'}
          </Button>
        }
      >
        {requested?.label}: {requested?.data_class === 'synthetic_evaluation' ? 'sintetik baholash maʼlumoti faqat o‘z rejimida ko‘rsatiladi.' : 'kuzatilgan maʼlumot sintetik rejimda ko‘rsatilmaydi.'}
      </Notice>
    )
  } else if (!dataset) {
    matrixBody = (
      <EmptyState
        icon="layer"
        title={filters.synthetic ? 'Sintetik baholash to‘plami yo‘q' : 'Kunlik narx qatorlari hali yuklanmagan'}
        description={
          filters.synthetic
            ? 'Joriy snapshotda sintetik baholash maʼlumotlari yo‘q.'
            : 'Joriy snapshotda kunlik narx qatori bor maʼlumotlar to‘plami topilmadi. Manbalar yuklangach matritsa shu yerda ochiladi.'
        }
      />
    )
  } else if (matrixQ.isPending) {
    matrixBody = <MatrixSkeleton />
  } else if (matrixQ.isError && !data) {
    matrixBody = (
      <ErrorState
        title="Matritsa yuklanmadi"
        description={problemMessage(matrixQ.error)}
        onRetry={() => matrixQ.refetch()}
        isRetrying={matrixQ.isFetching}
      />
    )
  } else if (data && data.rows.length === 0) {
    matrixBody = (
      <EmptyState
        icon="filter"
        title="Filtrlarga mos qator yo‘q"
        description="Tanlangan tovar, korxona yoki sana oralig‘ida kunlik narx kuzatuvi topilmadi."
        action={
          filterCount > 0 ? (
            <Button onPress={() => update({ registry: null, products: [], entities: [], from: null, to: null, minMove: 0 })}>
              Filtrlarni tozalash
            </Button>
          ) : undefined
        }
      />
    )
  } else if (data) {
    const first = data.offset + 1
    const last = data.offset + data.rows.length
    matrixBody = (
      <>
        {matrixQ.isError && (
          <Notice tone="critical" title="Yangilab bo‘lmadi">
            {problemMessage(matrixQ.error)} Oldingi natija ko‘rsatilmoqda.
          </Notice>
        )}
        <div className={styles.matrixBar}>
          <p className={styles.summary} aria-live="polite">
            {formatNumber(first)}–{formatNumber(last)} / {formatNumber(data.total_rows)} qator ·{' '}
            {formatDate(data.dates[0])} – {formatDate(data.dates.at(-1))} · {mode?.label} rejim
            {filters.minMove > 0 ? ` · ≥ ${formatNumber(filters.minMove, 1)}%` : ''} · saralash: {sortLabel}
            {matrixQ.isFetching ? ' · yangilanmoqda…' : ''}
          </p>
          <SegmentedControl label="Katakda" options={VIEWS} value={filters.view} onChange={(view) => update({ view })} size="sm" />
        </div>
        <div className={styles.matrixLayout}>
          <MatrixGrid
            data={data}
            view={filters.view}
            sort={filters.sort}
            onSortChange={(sort) => update({ sort })}
            active={activePos}
            onActiveChange={onActiveChange}
            onOpenEpisode={onOpenEpisode}
            onOpenSeries={onOpenSeries}
            caption={`Narx matritsasi: ${data.context.dataset_label}`}
            isUpdating={matrixQ.isFetching}
            productLabel={productLabel}
          />
          <CellInspector
            row={activeRow}
            date={activeDate}
            cell={activeCell}
            inEpisode={activeInEpisode}
            legend={legend}
            priceTypeLabel={dataset?.price_types.find((p) => p.price_type === activeRow?.price_type)?.label_uz}
            productLabel={productLabel}
            onOpenEpisode={onOpenEpisode}
            onOpenSeries={onOpenSeries}
          />
        </div>
        <Pagination
          hasPrevious={filters.page > 0}
          hasNext={last < data.total_rows}
          onPrevious={() => update({ page: filters.page - 1 })}
          onNext={() => update({ page: filters.page + 1 })}
          summary={`${formatNumber(first)}–${formatNumber(last)} / ${formatNumber(data.total_rows)}`}
          label="Matritsa sahifalari"
        />
        <MatrixLegend legend={data.legend} rules={data.rules} limitations={data.limitations} />
        {dataset?.source_url && (
          <p className={styles.footnote}>
            <SourceLink url={dataset.source_url} />
          </p>
        )}
        <p className={styles.footnote}>
          r = 100 × (P<sub>t</sub> / P<sub>t−1</sub> − 1) ketma-ket kuzatilgan savdo kunlari orasida; epizod R = 100 × (P
          <sub>oxirgi</sub> / P<sub>oldingi</sub> − 1), kunlik foizlar yig‘indisi emas. Kuzatuvsiz savdo kuni o‘zgarmagan narx
          hisoblanmaydi va oldingi narx bilan to‘ldirilmaydi. Har bir sahifada {PAGE_SIZE} tagacha qator.
        </p>
      </>
    )
  }

  const filterForm = (
    <MatrixFiltersForm filters={filters} datasets={eligible} dataset={dataset} onChange={update} demo={demo} />
  )

  const matrixTab = (
    <div className={styles.stack}>
      <NonObservedNotice value={dataset?.data_class} datasetLabel={dataset?.label} />
      <section className={styles.filterPanel} aria-label="Filtrlar">
        <div className={styles.filtersInline}>{filterForm}</div>
        <div className={styles.filtersDrawer}>
          <Drawer
            title="Filtrlar"
            isOpen={filtersOpen}
            onOpenChange={setFiltersOpen}
            trigger={
              <Button iconStart="sliders">
                {filterCount ? `Filtrlar (${filterCount})` : 'Filtrlar'}
              </Button>
            }
          >
            {filterForm}
          </Drawer>
        </div>
        <ActiveFilterChips filters={filters} dataset={dataset} onChange={update} />
      </section>
      {matrixBody}
    </div>
  )

  return (
    <div className={styles.page}>
      {header}
      {staleNotice}
      <Tabs
        label="UZEX kuzatuvi bo‘limlari"
        selectedKey={tab}
        onSelectionChange={setTab}
        items={[
          { id: 'matrix', label: 'Matritsa', content: <Enter animate={tabSwitched}>{matrixTab}</Enter> },
          { id: 'csv', label: 'CSV tekshiruvi', content: <Enter animate={tabSwitched}><UploadPanel /></Enter> },
        ]}
      />
    </div>
  )
}

function MatrixSkeleton() {
  return (
    <div className={styles.skeleton} role="status" aria-label="Matritsa yuklanmoqda">
      <Skeleton shape="block" height="2.75rem" />
      <Skeleton shape="block" height="22rem" />
    </div>
  )
}
