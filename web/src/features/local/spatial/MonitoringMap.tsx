/**
 * The Monitoring screen's map (the user's order: the real 3D Uzbekistan is the dashboard's hero; web places it about
 * two thirds wide, above the fold). It is driven by the terminal URL state, as agreed with web:
 * - reads product_key, region and frame (the observed week); the map's own dataset is the stat agency's regional one;
 * - writes `region` on a click on a region, its label or the region list (a history entry), and shares hover in memory;
 * - owns its loading state: while a product or a week loads the map dims and the card shows no value, so an old value
 *   never reads under a new name.
 * In HTML, outside the canvas (no WebGL, reduced motion, screenshots and projectors keep them): the selected region's
 * card, the legend (graded classes on the fixed bound, the height rule, the base slab, «kuzatuv yo‘q», source and week)
 * and the list of every region. Without WebGL, the same values on the 2D map with the same classes.
 * Default export for lazy import; one prop, `height` (a CSS length for the map frame).
 */
import { lazy, Suspense, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { Link, useNavigate } from 'react-router'
import { ApiProblem, problemMessage } from '../../../api/client'
import type { ObservationDatasetOut } from '../../../api/generated/contracts'
import { EmptyState, IconButton, Notice, Skeleton } from '../../../design-system/components'
import { formatPercent } from '../../../lib/format'
import { setTerminalHover, useTerminalState } from '../../../workspace/terminal'
import { DataClassBadge } from '../../shared/DataClassBadge'
import { useRegionObservations, useRegionPriceType } from '../api'
import { seriesChangeBound } from '../model'
import { DIRECTION_MARK } from '../format'
import { MapBoundary } from '../mapSupport'
import { RegionMap, type RegionValue } from '../RegionMap'
import { regionBySoato, UZBEKISTAN_REGIONS } from '../regions'
import { webglAvailable } from '../webgl'
import { weekName } from './layers/data'
import { hududlarHref } from './links'
import { useMapProduct } from './mapProduct'
import { changeSwatch } from './ramps'
import { regions3D, type Region3D } from './regions3d'
import { CHANGE_STEPS, stepBounds } from './scales'
import styles from './MonitoringMap.module.css'

const MonitoringMapCanvas = lazy(() => import('./MonitoringMapCanvas'))

export interface MonitoringMapProps {
  /** The map frame's height (a CSS length), for web's slot. */
  height?: string
  /** One small line above the map instead of the card, when the host's own KPI card already names the product, week
   * and coverage (web's Monitoring layout): the map starts higher. The hint goes to the legend; the source stays there. */
  compactHeader?: boolean
}

export default function MonitoringMap({ height, compactHeader = false }: MonitoringMapProps) {
  const [state] = useTerminalState()
  const chosen = useMapProduct()
  if (chosen.status === 'pending') return <Skeleton shape="block" height={height ?? '28rem'} />
  if (chosen.status === 'no-dataset') {
    return <EmptyState icon="location" title="Hudud narxlari to‘plami yo‘q" description="Xarita uchun kuzatuv to‘plami topilmadi." />
  }
  if (chosen.status === 'not-listed') {
    // Another product's values are never shown in its place.
    return (
      <EmptyState
        icon="location"
        title="Bu tovar hududlar bo‘yicha kuzatilmaydi"
        description={`Tanlangan tovar «${chosen.dataset.label}» to‘plamida yo‘q, shuning uchun xaritada qiymat ko‘rsatilmaydi.`}
      />
    )
  }
  if (chosen.status === 'empty') return <EmptyState icon="location" title="Bu to‘plamda mahsulot yo‘q" description="Kuzatuvlar so‘ralmadi." />
  return <MonitoringMapView dataset={chosen.dataset} productKey={chosen.productKey} frame={state.frame} selected={state.region} height={height} compact={compactHeader} />
}

interface ViewProps {
  dataset: ObservationDatasetOut
  productKey: string
  frame: string | null
  selected: string | null
  height?: string
  compact: boolean
}

interface Hover {
  soato: string
  x: number
  y: number
  /** The frame's size when the pointer moved (the tooltip opens toward its centre). */
  width: number
  height: number
}

function MonitoringMapView({ dataset, productKey, frame, selected, height, compact }: ViewProps) {
  const navigate = useNavigate()
  const { priceType, pending } = useRegionPriceType(dataset, productKey)
  const result = useRegionObservations(dataset.dataset_id, productKey, priceType, frame)
  const loading = pending || (result.isPending && Boolean(priceType))
  const rows = useMemo(() => result.data?.rows ?? [], [result.data])
  const bound = seriesChangeBound(result.data?.result)
  const shown = useMemo(() => regions3D(rows, bound), [rows, bound])
  const [failure, setFailure] = useState<string | null>(() => (webglAvailable() ? null : 'Brauzerda WebGL yo‘q.'))
  const [hover, setHover] = useState<Hover | null>(null)
  const [resetKey, setResetKey] = useState(0)
  const [full, setFull] = useState(false)
  const frameRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const changed = () => setFull(document.fullscreenElement === frameRef.current && frameRef.current !== null)
    document.addEventListener('fullscreenchange', changed)
    return () => document.removeEventListener('fullscreenchange', changed)
  }, [])
  useEffect(() => () => setTerminalHover(null), [])

  const product = dataset.product_keys.find((k) => k.product_key === productKey)
  const short = product?.label.split(' · ')[0] ?? productKey
  const week = result.data ? weekName(rows, result.data.period) : null
  const coverage = result.data?.result.quality?.coverage as { units_with_data?: number; units?: number } | undefined
  const districtOnly = !pending && (!priceType || (result.error instanceof ApiProblem && result.error.code === 'unknown_series'))
  // A product the source publishes by district only has no region value: never «kuzatuv yo‘q» for it.
  const missing = districtOnly ? 'faqat tuman darajasida' : 'kuzatuv yo‘q'
  const selectedKey = selected ? regionBySoato(selected) : null
  // A region clicked on the map (after the camera's flight), its label or the list opens it on /hududlar, with the
  // product (its district view; a district-only product is said so there). Back returns to this page as it was. The
  // «Hudud» choice above the map stays an in-place selection (web's top row).
  const openRegion = (soato: string) => navigate(hududlarHref(productKey, soato))
  const hoverRegion = (soato: string | null) => setTerminalHover(soato ? { source: 'map', region: soato } : null)
  const regions = loading ? new Map<string, Region3D>() : shown.regions
  const hovered = hover ? regions.get(hover.soato) : undefined
  const hoveredKey = hover ? regionBySoato(hover.soato) : null

  const toggleFull = () => {
    const el = frameRef.current
    if (!el) return
    if (document.fullscreenElement) void document.exitFullscreen()
    else void el.requestFullscreen?.()
  }

  const selectedRegion = selectedKey ? regions.get(selectedKey.soato) : undefined
  // Compact (web's layout, whose KPI card names the product, week and coverage): one small line, the region's own
  // figures when one is chosen; the full source name is the line's title.
  const compactLine = (
    <p className={styles.compact} data-selected={Boolean(selectedKey) || undefined} aria-live="polite" title={dataset.label}>
      {loading ? (
        <span>{short}: hafta yuklanmoqda…</span>
      ) : selectedKey ? (
        <>
          <strong>{selectedKey.statName}</strong>
          {selectedRegion ? (
            <span className={styles.compactValue}>
              {selectedRegion.valueText}
              {selectedRegion.changeText && selectedRegion.sign !== 'none' ? (
                <span data-direction={selectedRegion.sign}>
                  {' '}
                  · {DIRECTION_MARK[selectedRegion.sign]} {selectedRegion.changeText}
                  {selectedRegion.amountText ? ` (${selectedRegion.amountText})` : ''}
                </span>
              ) : null}
            </span>
          ) : (
            <span>bu haftada kuzatuv yo‘q</span>
          )}
          <span>{week ?? '–'}</span>
          <Link to={hududlarHref(productKey, selectedKey.soato)}>Mahalliy bozorlarda ochish</Link>
        </>
      ) : (
        <>
          <strong>{short}</strong>
          <span>{week ?? '–'}</span>
          {coverage?.units ? <span>{`${coverage.units_with_data ?? 0}/${coverage.units} hudud`}</span> : null}
        </>
      )}
    </p>
  )
  const card = compact ? (
    compactLine
  ) : (
    <div className={styles.card} data-selected={Boolean(selectedKey) || undefined} aria-live="polite">
      {loading ? (
        <span className={styles.cardMeta}>{short}: hafta yuklanmoqda…</span>
      ) : selectedKey ? (
        <>
          <span className={styles.cardName}>{selectedKey.statName}</span>
          {selectedRegion ? (
            <>
              <span className={styles.cardValue}>{selectedRegion.valueText}</span>
              {selectedRegion.changeText && selectedRegion.sign !== 'none' ? (
                <span className={styles.cardValue} data-direction={selectedRegion.sign}>
                  {DIRECTION_MARK[selectedRegion.sign]} {selectedRegion.changeText}
                  {selectedRegion.amountText ? ` (${selectedRegion.amountText})` : ''}
                </span>
              ) : null}
            </>
          ) : (
            <span className={styles.cardMeta}>bu haftada kuzatuv yo‘q</span>
          )}
          <span className={styles.cardMeta}>
            {short} · {week ?? '–'} · {dataset.label}
          </span>
          <Link className={styles.cardLink} to={hududlarHref(productKey, selectedKey.soato)}>
            Mahalliy bozorlarda ochish
          </Link>
        </>
      ) : (
        <>
          <span className={styles.cardName}>O‘zbekiston · {short}</span>
          <span className={styles.cardMeta}>
            {week ?? '–'}
            {coverage?.units ? ` · ${coverage.units_with_data ?? 0}/${coverage.units} hudud kuzatilgan` : ''} · {dataset.label}
          </span>
          <span className={styles.cardMeta}>Hududni xaritada yoki quyidagi ro‘yxatda tanlang.</span>
        </>
      )}
    </div>
  )

  const values = useMemo(() => {
    const out = new Map<string, RegionValue>()
    for (const r of shown.regions.values()) {
      if (r.pct === null || r.sign === 'none') continue
      out.set(r.soato, { value: r.pct, text: r.changeText ?? '', direction: r.sign, note: r.valueText })
    }
    return out
  }, [shown.regions])

  return (
    <section className={styles.panel} aria-label={`${short}: hududlar bo‘yicha narx o‘zgarishi, 3D xarita`}>
      {card}
      {districtOnly || result.isError ? (
        <Notice tone="info" live="off" title={districtOnly ? 'Hudud qatorlari yo‘q' : 'Hudud qatorlari yuklanmadi'}>
          {districtOnly ? 'Manba bu mahsulotni faqat tumanlar bo‘yicha e’lon qiladi: xaritada balandlik yo‘q.' : problemMessage(result.error)}
        </Notice>
      ) : null}
      {failure ? (
        <>
          {/* Without WebGL the 2D map cannot draw either: its own notice and table are the one fallback. */}
          {webglAvailable() ? (
            <Notice tone="info" title="3D xarita ko‘rsatilmadi" live="off">
              {failure} Quyida xuddi shu qiymatlar va sinflar ikki o‘lchamda.
            </Notice>
          ) : null}
          <RegionMap
            values={values}
            title={`${short} · ${week ?? ''}`}
            legend={{ label: 'Narxning haftalik o‘zgarishi', unit: '%' }}
            dataClass={dataset.data_class as never}
            scale="diverging"
            bound={shown.bound}
            changeColumn={false}
            selected={selected}
            onSelect={openRegion}
            missingLabel={missing}
          />
        </>
      ) : (
        <div
          className={styles.frame}
          ref={frameRef}
          data-loading={loading || undefined}
          style={height ? ({ '--monitoring-map-height': height } as CSSProperties) : undefined}
        >
          <MapBoundary onError={() => setFailure('Xarita moduli yuklanmadi.')}>
            <Suspense fallback={<Skeleton shape="block" height="100%" />}>
              <MonitoringMapCanvas
                regions={regions}
                selected={selectedKey?.soato ?? null}
                resetKey={resetKey}
                onOpen={openRegion}
                onHover={(soato, point) => {
                  const el = frameRef.current
                  hoverRegion(soato)
                  setHover(soato && point && el ? { soato, ...point, width: el.clientWidth, height: el.clientHeight } : null)
                }}
                onFailure={setFailure}
                missingLabel={missing}
              />
            </Suspense>
          </MapBoundary>
          {loading ? <div className={styles.loading}>Yuklanmoqda…</div> : null}
          <div className={styles.controls}>
            <IconButton label="Kamerani qayta joylash" icon="crosshair" size="sm" onPress={() => setResetKey((k) => k + 1)} />
            <IconButton label={full ? 'To‘liq ekrandan chiqish' : 'To‘liq ekran'} icon={full ? 'collapse' : 'fullscreen'} size="sm" onPress={toggleFull} />
          </div>
          {hover && hoveredKey ? (
            <div className={styles.tooltip} style={tooltipAt(hover)} aria-hidden="true">
              <strong>{hoveredKey.statName}</strong>
              <span>{hovered ? hovered.valueText : missing}</span>
              {hovered?.changeText && hovered.sign !== 'none' ? (
                <span className={styles.change} data-direction={hovered.sign}>
                  {DIRECTION_MARK[hovered.sign]} {hovered.changeText}
                  {hovered.amountText ? ` (${hovered.amountText})` : ''}
                </span>
              ) : null}
              <span className={styles.missing}>
                {week ?? '–'} · {dataset.label}
              </span>
            </div>
          ) : null}
        </div>
      )}
      <Legend bound={shown.bound} boundSource={shown.boundSource} dataset={dataset} week={week} missing={missing} hint={compact} />
      <ul className={styles.list} aria-label="Hududlar">
        {[...UZBEKISTAN_REGIONS]
          .sort((a, b) => Math.abs(regions.get(b.soato)?.pct ?? 0) - Math.abs(regions.get(a.soato)?.pct ?? 0) || a.statName.localeCompare(b.statName, 'uz'))
          .map((key) => {
            const region = regions.get(key.soato)
            return (
              <li key={key.soato}>
                <Link
                  to={hududlarHref(productKey, key.soato)}
                  className={styles.chip}
                  aria-current={key.soato === selectedKey?.soato ? 'true' : undefined}
                  onMouseEnter={() => hoverRegion(key.soato)}
                  onMouseLeave={() => hoverRegion(null)}
                >
                  <i className={styles.keySwatch} style={{ background: changeSwatch(region?.step ?? null) }} aria-hidden="true" />
                  {key.statName}
                  <span className={styles.change} data-direction={region?.sign}>
                    {/* While a week loads nothing is claimed: «kuzatuv yo‘q» only once the week has answered. */}
                    {loading ? '…' : region?.changeText && region.sign !== 'none' ? `${DIRECTION_MARK[region.sign]} ${region.changeText}` : missing}
                  </span>
                </Link>
              </li>
            )
          })}
      </ul>
    </section>
  )
}

function Legend({
  bound,
  boundSource,
  dataset,
  week,
  missing,
  hint,
}: {
  bound: number | null
  boundSource: 'series' | 'week' | null
  dataset: ObservationDatasetOut
  week: string | null
  missing: string
  /** The compact header's hint, said here instead. */
  hint: boolean
}) {
  const edges = bound ? stepBounds(bound) : []
  const pct = (v: number) => formatPercent(v, 2, false).replace('%', '')
  return (
    <div className={styles.legend}>
      <span className={styles.legendTitle}>Narxning haftalik o‘zgarishi, %</span>
      <div className={styles.ramp}>
        <div className={styles.steps} role="img" aria-label={bound ? `Rang sinflari: pasayish va o‘sish, har tomonda ${CHANGE_STEPS} pog‘ona, chegara ${pct(bound)}%` : 'Rang sinflari'}>
          {[...Array.from({ length: CHANGE_STEPS }, (_, i) => -(CHANGE_STEPS - i)), 0, ...Array.from({ length: CHANGE_STEPS }, (_, i) => i + 1)].map((step) => (
            <span key={step} className={styles.step}>
              <i className={styles.swatch} style={{ background: changeSwatch(step) }} />
              {step === 0 ? '0' : edges.length ? `${step < 0 ? '−' : '+'}${pct(edges[Math.abs(step) - 1])}` : ''}
            </span>
          ))}
        </div>
        <span className={styles.key}>
          <i className={styles.keySwatch} style={{ background: changeSwatch(null) }} /> {missing}: faqat asos
        </span>
      </div>
      <p>
        Balandlik: |o‘zgarish| noldan chiziqli, shkala qat’iy: eng baland ustun = {bound ? `${pct(bound)}%` : '–'} (
        {boundSource === 'series' ? 'seriyadagi eng katta haftalik o‘zgarish, barcha haftalar uchun bir xil' : 'shu haftadagi eng katta o‘zgarish: seriya shkalasi berilmagan'}
        ); manfiy balandlik yo‘q, yo‘nalishni rang ko‘rsatadi. Asos qalinligi ma’lumot emas: har bir hudud bir xil asosda turadi.
      </p>
      {hint ? <p>Hududni xaritada yoki quyidagi ro‘yxatda tanlang: tumanlari Mahalliy bozorlarda ochiladi.</p> : null}
      <p>Usul: manbaning o‘z hudud qatoridagi o‘zgarish, % (oldingi kuzatilgan haftaga nisbatan); bu yerda hisoblanmaydi va to‘ldirilmaydi.</p>
      <p>
        <DataClassBadge value={dataset.data_class} size="sm" /> Manba: {dataset.label}
        {week ? `, ${week}` : ''}.
      </p>
    </div>
  )
}

const TOOLTIP_GAP = 12

function tooltipAt({ x, y, width, height }: Hover): CSSProperties {
  return {
    ...(x > width / 2 ? { right: width - x + TOOLTIP_GAP } : { left: x + TOOLTIP_GAP }),
    ...(y > height / 2 ? { bottom: height - y + TOOLTIP_GAP } : { top: y + TOOLTIP_GAP }),
  }
}
