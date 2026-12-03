/**
 * The dashboard's 3D map of Uzbekistan (user order 13:12; directive 11 §7). Every region is extruded by |price change|
 * of the newest week: linear from zero, never negative, with the colour showing the sign. The values are the stat
 * agency's own region rows (`GET /observations/regions`, observed, never filled in).
 * - Each region has its own label (name and change); overlapping ones give way to a dot.
 * - Hover shows the value with its unit, the change, the period and the source.
 * - A click flies to the region and opens /hududlar on it.
 * - Pitch 45°, rotation, a camera reset and fullscreen.
 * Without WebGL it shows the 2D choropleth (MonitoringMapPanel). No props: mount it lazily, inside Suspense, as
 * `LazyMonitoringMap3D`.
 */
import { lazy, Suspense, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { Link, useNavigate } from 'react-router'
import { ApiProblem, problemMessage } from '../../../api/client'
import type { ObservationDatasetOut } from '../../../api/generated/contracts'
import { EmptyState, IconButton, Notice, Select, Skeleton } from '../../../design-system/components'
import { DataClassBadge } from '../../shared/DataClassBadge'
import { useTerminalState } from '../../../workspace/terminal'
import { DEFAULT_PRODUCT_ID, mapDataset, regionPriceType, useAllDatasets, useProductDatasets, useRegionObservations } from '../api'
import { DIRECTION_MARK } from '../format'
import { formatPercent } from '../../../lib/format'
import { MapBoundary } from '../mapSupport'
import { regionBySoato, UZBEKISTAN_REGIONS } from '../regions'
import { webglAvailable } from '../webgl'
import { weekName } from './layers/data'
import { hududlarHref } from './links'
import MonitoringMapPanel from './MonitoringMapPanel'
import { regions3D } from './regions3d'
import styles from './Map3D.module.css'

const Map3DCanvas = lazy(() => import('./Map3DCanvas'))

export default function Map3D() {
  const [state] = useTerminalState()
  const all = useAllDatasets()
  const defaults = useProductDatasets(DEFAULT_PRODUCT_ID)
  const [chosen, setChosen] = useState<string | null>(null)
  const dataset = mapDataset(all.data)
  if (all.isPending || defaults.isPending) return <Skeleton shape="block" height="28rem" />
  if (!dataset) {
    return <EmptyState icon="location" title="Hudud narxlari to‘plami yo‘q" description="Xarita uchun kuzatuv to‘plami topilmadi." />
  }
  const own = state.product_key && dataset.product_keys.some((k) => k.product_key === state.product_key) ? state.product_key : null
  const productKey =
    chosen ??
    own ??
    defaults.data?.find((d) => d.dataset_id === dataset.dataset_id)?.product_keys[0]?.product_key ??
    dataset.product_keys[0]?.product_key ??
    null
  if (!productKey) return <EmptyState icon="location" title="Bu to‘plamda mahsulot yo‘q" description="Kuzatuvlar so‘ralmadi." />
  // Without WebGL: the 2D choropleth with its ranked table (it shows the table alone when WebGL fails as well).
  if (!webglAvailable()) return <MonitoringMapPanel />
  return <Map3DView dataset={dataset} productKey={productKey} onProduct={setChosen} selected={state.region} />
}

interface Map3DViewProps {
  dataset: ObservationDatasetOut
  productKey: string
  onProduct: (key: string) => void
  selected: string | null
}

interface Hover {
  soato: string
  x: number
  y: number
  /** The frame's size when the pointer moved (the tooltip opens toward its centre). */
  width: number
  height: number
}

function Map3DView({ dataset, productKey, onProduct, selected }: Map3DViewProps) {
  const navigate = useNavigate()
  const priceType = regionPriceType(dataset)
  const result = useRegionObservations(dataset.dataset_id, productKey, priceType, null)
  const rows = useMemo(() => result.data?.rows ?? [], [result.data])
  const { regions, bound, unit } = useMemo(() => regions3D(rows), [rows])
  const maxAbs = bound ?? 0
  const [failure, setFailure] = useState<string | null>(null)
  const [hover, setHover] = useState<Hover | null>(null)
  const [resetKey, setResetKey] = useState(0)
  const [full, setFull] = useState(false)
  const frame = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const changed = () => setFull(document.fullscreenElement === frame.current && frame.current !== null)
    document.addEventListener('fullscreenchange', changed)
    return () => document.removeEventListener('fullscreenchange', changed)
  }, [])

  const product = dataset.product_keys.find((k) => k.product_key === productKey)
  const short = product?.label.split(' · ')[0] ?? productKey
  const period = result.data ? weekName(rows, result.data.period) : null
  const districtOnly = !priceType || (result.error instanceof ApiProblem && result.error.code === 'unknown_series')
  const hovered = hover ? regions.get(hover.soato) : undefined
  const hoveredKey = hover ? regionBySoato(hover.soato) : null

  if (failure) {
    return (
      <>
        <Notice tone="info" title="3D xarita ko‘rsatilmadi" live="off">
          {failure} Quyida xuddi shu qiymatlar ikki o‘lchamda.
        </Notice>
        <MonitoringMapPanel />
      </>
    )
  }

  const toggleFull = () => {
    const el = frame.current
    if (!el) return
    if (document.fullscreenElement) void document.exitFullscreen()
    else void el.requestFullscreen?.()
  }

  return (
    <section className={styles.panel} aria-label={`${short}: hududlar bo‘yicha narx o‘zgarishi, 3D xarita`}>
      <div className={styles.toolbar}>
        <Select
          label="Mahsulot"
          options={dataset.product_keys.map((k) => ({ id: k.product_key, label: k.label }))}
          selectedKey={productKey}
          onSelectionChange={(key) => onProduct(String(key))}
        />
        <DataClassBadge value={dataset.data_class} size="sm" />
        <span className={styles.meta}>
          {dataset.label}
          {period ? ` · ${period}` : ''}
        </span>
      </div>
      {result.isError ? (
        <Notice tone="info" live="off" title={districtOnly ? 'Hudud qatorlari yo‘q' : 'Hudud qatorlari yuklanmadi'}>
          {districtOnly ? 'Manba bu mahsulotni faqat tumanlar bo‘yicha e’lon qiladi: xaritada balandlik yo‘q.' : problemMessage(result.error)}
        </Notice>
      ) : null}
      <div className={styles.frame} ref={frame}>
        <MapBoundary onError={() => setFailure('Xarita moduli yuklanmadi.')}>
          <Suspense fallback={<Skeleton shape="block" height="100%" />}>
            <Map3DCanvas
              regions={regions}
              selected={selected}
              resetKey={resetKey}
              onOpen={(soato) => navigate(hududlarHref(productKey, soato))}
              onHover={(soato, point) => {
                const el = frame.current
                setHover(soato && point && el ? { soato, ...point, width: el.clientWidth, height: el.clientHeight } : null)
              }}
              onFailure={setFailure}
            />
          </Suspense>
        </MapBoundary>
        <div className={styles.controls}>
          <IconButton label="Kamerani qayta joylash" icon="crosshair" size="sm" onPress={() => setResetKey((k) => k + 1)} />
          <IconButton label={full ? 'To‘liq ekrandan chiqish' : 'To‘liq ekran'} icon={full ? 'collapse' : 'fullscreen'} size="sm" onPress={toggleFull} />
        </div>
        {hover && hoveredKey ? (
          <div className={styles.tooltip} style={tooltipAt(hover)} aria-hidden="true">
            <strong>{hoveredKey.statName}</strong>
            <span>{hovered ? hovered.valueText : 'kuzatuv yo‘q'}</span>
            {hovered?.changeText && hovered.sign !== 'none' ? (
              <span className={styles.change} data-direction={hovered.sign}>
                {DIRECTION_MARK[hovered.sign]} {hovered.changeText}
              </span>
            ) : null}
            <span className={styles.meta}>
              {period ?? '–'} · {dataset.label}
            </span>
          </div>
        ) : null}
      </div>
      <div className={styles.legend}>
        <div className={styles.keys}>
          <strong>Narxning haftalik o‘zgarishi, %</strong>
          <span className={styles.key}>
            <i className={styles.swatch} style={{ background: 'var(--tz-color-up)' }} /> o‘sish
          </span>
          <span className={styles.key}>
            <i className={styles.swatch} style={{ background: 'var(--tz-color-down)' }} /> pasayish
          </span>
          <span className={styles.key}>
            <i className={styles.swatch} style={{ background: 'var(--tz-chart-flat)' }} /> o‘zgarmagan
          </span>
          <span className={styles.key}>
            <i className={styles.swatch} style={{ background: 'var(--tz-color-surface)' }} /> kuzatuv yo‘q: balandliksiz
          </span>
        </div>
        <p>Usul: manbaning o‘z hudud qatoridagi o‘zgarish, % (oldingi kuzatilgan haftaga nisbatan); bu yerda hisoblanmaydi va to‘ldirilmaydi.</p>
        <p>
          Balandlik: |o‘zgarish| noldan chiziqli, eng baland ustun = {maxAbs > 0 ? formatPercent(maxAbs, 2, false) : '0%'}; manfiy balandlik yo‘q, yo‘nalishni rang
          ko‘rsatadi. Shkala faqat shu hafta bo‘yicha.
        </p>
        <p>
          Manba: {dataset.label}
          {period ? `, ${period}` : ''}
          {unit ? `; yorliqdagi narx: ${unit}` : ''}. Hudud ustiga bosing: tumanlar bo‘yicha batafsil.
        </p>
      </div>
      <nav className={styles.srOnly} aria-label="Hududlar">
        <ul>
          {UZBEKISTAN_REGIONS.map((key) => (
            <li key={key.soato}>
              <Link to={hududlarHref(productKey, key.soato)}>
                {key.statName}: {regions.get(key.soato)?.spoken ?? 'kuzatuv yo‘q'}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
    </section>
  )
}

const TOOLTIP_GAP = 12

function tooltipAt({ x, y, width, height }: Hover): CSSProperties {
  return {
    ...(x > width / 2 ? { right: width - x + TOOLTIP_GAP } : { left: x + TOOLTIP_GAP }),
    ...(y > height / 2 ? { bottom: height - y + TOOLTIP_GAP } : { top: y + TOOLTIP_GAP }),
  }
}
