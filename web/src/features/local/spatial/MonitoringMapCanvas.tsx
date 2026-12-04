/**
 * The Monitoring map's canvas (lazy chunk: MapLibre through choropleth.ts): the 14 regions from the local OSM file
 * (sha256 checked) as two extrusions (decision 65).
 * - A base slab of the same thickness everywhere: the country's relief, never data.
 * - The data on top of it: height and graded colour class from the host (regions3d.ts), on a fixed scale.
 * Hover and selection lift a region slightly. A click on a region or its label flies the camera into it, then the host
 * opens it (flight.ts: at once under reduced motion; a second click during the flight opens nothing more).
 * The camera settles from flat to its tilt on load, or is placed there at once under reduced motion.
 * Labels: one per region (name and change), each a click target; a label that would overlap a larger region's becomes
 * a dot, and Toshkent shahri always keeps a callout with a leader line. Labels are aria-hidden: the host's region list
 * is the accessible path.
 */
import { Marker, type LngLat, type Map as MapLibreMap, type MapMouseEvent } from 'maplibre-gl'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { AREA_SOURCE, createChoropleth, loadBoundaries, type BoundaryFeature } from '../choropleth'
import { steps } from '../colors'
import { DIRECTION_MARK } from '../format'
import { bounds, labelPoint, planarArea } from '../geometry'
import { collapsedLabels } from '../labelLayout'
import { REGION_BOUNDARIES_SHA256, REGION_BOUNDARIES_URL, regionByRelation, UZBEKISTAN_REGIONS } from '../regions'
import { flyThenOpen, type FlightState } from './flight'
import { paintColor } from './ramps'
import { SLAB_M, type Region3D } from './regions3d'
import { CHANGE_STEPS } from './scales'
import styles from './MonitoringMap.module.css'

const PITCH = 50
const BEARING = -12
const SETTLE_MS = 1200
/** How much closer than the tilted fit the camera settles. */
const ZOOM_IN = 0.1
const SLAB = 'region-slab'
const DATA = 'region-change'
/** How far hover and selection lift a region, in metres. */
const LIFT_HOVER_M = 4_000
const LIFT_SELECTED_M = 9_000
/** The callout region: the capital is too small at national zoom for a label of its own. */
const CALLOUT = '1726'
/** The callout stands up and to the right of the city, over the empty land north of it, shorter on a narrow frame. */
function calloutOffset(frameWidth: number): [number, number] {
  return frameWidth < 520 ? [18, -58] : [34, -96]
}
/** Feature-state class for a region without a change (no data extrusion colour). */
const NO_STEP = 99

export interface MonitoringMapCanvasProps {
  regions: ReadonlyMap<string, Region3D>
  selected: string | null
  /** Increments to put the camera back where it settled (the host's reset button). */
  resetKey: number
  /** A region was clicked and the camera has flown into it: the host opens it (/hududlar). */
  onOpen: (soato: string) => void
  onHover: (soato: string | null, point: { x: number; y: number } | null) => void
  onFailure: (reason: string) => void
  /** The words for a region without a value (the host's: «kuzatuv yo‘q», or «faqat tuman darajasida» for a product
   * the source publishes by district only). */
  missingLabel?: string
}

function reducedMotion(): boolean {
  return typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches === true
}

function labelElement(name: string, region: Region3D | undefined, callout: [number, number] | null, missingLabel: string): HTMLElement {
  const el = document.createElement('div')
  el.className = styles.label
  el.setAttribute('aria-hidden', 'true')
  if (callout) {
    el.dataset.callout = 'true'
    // The leader runs from the label to the region's point, the marker's anchor (the callout offset away).
    const leader = document.createElement('i')
    leader.className = styles.leader
    const [dx, dy] = callout
    leader.style.width = `${Math.hypot(dx, dy) - 24}px`
    leader.style.transform = `rotate(${Math.atan2(-dy, -dx)}rad)`
    el.append(leader)
  }
  const title = document.createElement('strong')
  title.textContent = name
  el.append(title)
  if (!region) {
    const missing = document.createElement('span')
    missing.className = styles.missing
    missing.textContent = missingLabel
    el.append(missing)
    return el
  }
  if (region.changeText && region.sign !== 'none') {
    const change = document.createElement('span')
    change.className = styles.change
    change.dataset.direction = region.sign
    change.textContent = `${DIRECTION_MARK[region.sign]} ${region.changeText}`
    el.append(change)
  }
  return el
}

export default function MonitoringMapCanvas({
  regions,
  selected,
  resetKey,
  onOpen,
  onHover,
  onFailure,
  missingLabel = 'kuzatuv yo‘q',
}: MonitoringMapCanvasProps) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<MapLibreMap | null>(null)
  const features = useRef<BoundaryFeature[]>([])
  const home = useRef<{ center: LngLat; zoom: number; pitch: number; bearing: number } | null>(null)
  const markers = useRef<Marker[]>([])
  const labels = useRef(new Map<string, HTMLElement>())
  const areas = useRef(new Map<string, number>())
  const hovered = useRef<string | null>(null)
  const [loaded, setLoaded] = useState(false)
  const flight = useRef<FlightState>({ busy: false, cancelled: false })
  const open = useEffectEvent((soato: string) => onOpen(soato))
  // Into the clicked region, then open it; reduced motion opens at once (flight.ts).
  const fly = useEffectEvent((soato: string) => {
    const feature = features.current.find((f) => regionByRelation(f.properties.osm_id)?.soato === soato)
    flyThenOpen(flight.current, map.current, feature ? bounds([feature.geometry]) : null, () => open(soato), { reduced: reducedMotion(), pitch: PITCH })
  })
  const hover = useEffectEvent((soato: string | null, point: { x: number; y: number } | null) => onHover(soato, point))
  const fail = useEffectEvent((reason: string) => onFailure(reason))
  const lift = useEffectEvent((soato: string) => (soato === selected ? LIFT_SELECTED_M : soato === hovered.current ? LIFT_HOVER_M : 0))

  // No two full labels overlap: the selected one and the callout first, then larger regions; the rest become dots.
  const layout = useEffectEvent(() => {
    const el = container.current
    if (!el || labels.current.size === 0) return
    for (const label of labels.current.values()) label.dataset.collapsed = 'false'
    const frame = el.getBoundingClientRect()
    const boxes = [...labels.current].map(([soato, label]) => {
      const box = label.getBoundingClientRect()
      const priority = soato === CALLOUT ? Number.MAX_SAFE_INTEGER : (areas.current.get(soato) ?? 0)
      return { id: soato, left: box.left, top: box.top, right: box.right, bottom: box.bottom, priority }
    })
    const dots = collapsedLabels(boxes, { left: frame.left, top: frame.top, right: frame.right, bottom: frame.bottom }, selected)
    for (const [soato, label] of labels.current) {
      label.dataset.collapsed = String(dots.has(soato))
      label.dataset.selected = String(soato === selected)
    }
  })

  const paintState = useEffectEvent(() => {
    const current = map.current
    if (!current) return
    for (const key of UZBEKISTAN_REGIONS) {
      const region = regions.get(key.soato)
      current.setFeatureState(
        { source: AREA_SOURCE, id: key.osmRelation },
        { height: region?.height ?? 0, step: region?.step ?? NO_STEP, lift: lift(key.soato), observed: Boolean(region), selected: key.soato === selected },
      )
    }
  })

  useEffect(() => {
    let cancelled = false
    let instance: MapLibreMap | null = null
    loadBoundaries(REGION_BOUNDARIES_URL, REGION_BOUNDARIES_SHA256)
      .then(
        ({ data, verified }) => {
          const el = container.current
          if (cancelled || !el) return
          if (verified === false) {
            fail('Chegara fayli saqlangan sha256 yozuviga mos kelmadi.')
            return
          }
          try {
            // The 2D fill below stays for the attribution and the hatch; this canvas handles the pointer itself, on the
            // extrusions, so a tilted column never picks the region behind it.
            instance = createChoropleth(el, data, { title: 'O‘zbekiston hududlari: narx o‘zgarishi, 3D xarita', rotate: true, onClickArea: () => {} })
          } catch {
            fail('Brauzer WebGL xaritasini ishga tushira olmadi.')
            return
          }
          features.current = data.features
          const current = instance
          current.on('load', () => {
            const surface = paintColor(el, '--tz-color-surface-sunken')
            const fall = steps(paintColor(el, '--tz-color-down-soft'), paintColor(el, '--tz-color-down'), CHANGE_STEPS)
            const rise = steps(paintColor(el, '--tz-color-up-soft'), paintColor(el, '--tz-color-up'), CHANGE_STEPS)
            const colour: unknown[] = ['match', ['to-number', ['coalesce', ['feature-state', 'step'], NO_STEP]], 0, paintColor(el, '--tz-chart-flat')]
            for (let i = 1; i <= CHANGE_STEPS; i++) colour.push(-i, fall[i - 1], i, rise[i - 1])
            colour.push(surface)
            const lifted = ['to-number', ['coalesce', ['feature-state', 'lift'], 0]]
            current.addLayer({
              id: SLAB,
              type: 'fill-extrusion',
              source: AREA_SOURCE,
              paint: {
                'fill-extrusion-color': surface,
                'fill-extrusion-base': lifted as never,
                'fill-extrusion-height': ['+', lifted, SLAB_M] as never,
                'fill-extrusion-opacity': 1,
              },
            })
            current.addLayer({
              id: DATA,
              type: 'fill-extrusion',
              source: AREA_SOURCE,
              paint: {
                'fill-extrusion-color': colour as never,
                'fill-extrusion-base': ['+', lifted, SLAB_M] as never,
                'fill-extrusion-height': ['+', lifted, SLAB_M, ['to-number', ['coalesce', ['feature-state', 'height'], 0]]] as never,
                'fill-extrusion-opacity': 0.95,
              },
            })
            const pick = (event: MapMouseEvent & { features?: { id?: string | number }[] }) => {
              const id = event.features?.[0]?.id
              return typeof id === 'number' ? (regionByRelation(id)?.soato ?? null) : null
            }
            for (const layer of [DATA, SLAB]) {
              current.on('click', layer, (event) => {
                const soato = pick(event)
                if (soato) fly(soato)
              })
              current.on('mousemove', layer, (event) => {
                const soato = pick(event)
                if (soato !== hovered.current) {
                  hovered.current = soato
                  paintState()
                }
                current.getCanvas().style.cursor = soato ? 'pointer' : ''
                hover(soato, soato ? event.point : null)
              })
              current.on('mouseleave', layer, () => {
                hovered.current = null
                paintState()
                current.getCanvas().style.cursor = ''
                hover(null, null)
              })
            }
            // The whole country, Qoraqalpog‘iston to Farg‘ona, at the tilt: room above for the columns and on the right
            // and below for the eastern valley, in proportion to the frame. A frame without its size yet is left alone.
            const width = el.clientWidth
            const height = el.clientHeight
            const padding = {
              top: Math.round(Math.max(24, height * 0.06)),
              bottom: Math.round(Math.max(12, height * 0.04)),
              left: Math.round(Math.max(8, width * 0.02)),
              right: Math.round(Math.max(20, width * 0.06)),
            }
            if (width > padding.left + padding.right + 40 && height > padding.top + padding.bottom + 40) {
              current.fitBounds(bounds(data.features.map((f) => f.geometry)), { padding, pitch: PITCH, bearing: BEARING, animate: false })
              // fitBounds keeps the tilted far edge's whole box; the country itself sits lower and fills more of it.
              current.setZoom(current.getZoom() + ZOOM_IN)
            }
            home.current = { center: current.getCenter(), zoom: current.getZoom(), pitch: current.getPitch(), bearing: current.getBearing() }
            if (!reducedMotion()) {
              const settled = home.current
              current.jumpTo({ center: settled.center, zoom: settled.zoom - 0.25, pitch: 0, bearing: 0 })
              current.easeTo({ ...settled, duration: SETTLE_MS, essential: false })
            }
            current.on('moveend', () => layout())
            current.on('resize', () => layout())
            setLoaded(true)
          })
          map.current = current
        },
        () => {
          if (!cancelled) fail('Chegara fayli yuklanmadi.')
        },
      )
      .catch(() => {
        if (!cancelled) fail('Xarita ishga tushmadi.')
      })
    // A fresh flight state per mount (React may run this effect twice in development).
    const pending: FlightState = { busy: false, cancelled: false }
    flight.current = pending
    return () => {
      cancelled = true
      // A flight cut short by leaving the page opens nothing.
      pending.cancelled = true
      for (const marker of markers.current) marker.remove()
      markers.current = []
      instance?.remove()
      map.current = null
    }
  }, [])

  useEffect(() => {
    if (loaded) paintState()
  }, [regions, selected, loaded])

  useEffect(() => {
    const current = map.current
    if (!current || !loaded) return
    for (const marker of markers.current) marker.remove()
    labels.current = new Map()
    markers.current = features.current.flatMap((feature) => {
      const key = regionByRelation(feature.properties.osm_id)
      if (!key) return []
      const callout = key.soato === CALLOUT ? calloutOffset(container.current?.clientWidth ?? 0) : null
      const element = labelElement(key.label, regions.get(key.soato), callout, missingLabel)
      element.addEventListener('click', () => fly(key.soato))
      labels.current.set(key.soato, element)
      areas.current.set(key.soato, planarArea(feature.geometry))
      const marker = new Marker({ element, anchor: 'center', ...(callout ? { offset: callout } : {}) })
      return [marker.setLngLat(labelPoint(feature.geometry)).addTo(current)]
    })
    layout()
  }, [regions, loaded, missingLabel])

  useEffect(() => {
    if (loaded) layout()
  }, [selected, loaded])

  useEffect(() => {
    const current = map.current
    if (!current || !loaded || resetKey === 0 || !home.current) return
    if (reducedMotion()) current.jumpTo(home.current)
    else current.easeTo({ ...home.current, duration: 600, essential: false })
  }, [resetKey, loaded])

  return <div ref={container} className={styles.canvas} data-pitch={PITCH} />
}
