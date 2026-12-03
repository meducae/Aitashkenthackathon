/**
 * The dashboard's 3D map canvas (lazy chunk: MapLibre through choropleth.ts). The 14 regions from the local OSM file
 * (sha256 checked), each a fill-extrusion whose height and colour the host gives (regions3d.ts), with an HTML label per
 * region (aria-hidden: the host's list is the accessible path). Pitch 45°, rotation and pitch by mouse and touch, a
 * compass; a click flies to the region, then the host opens it.
 */
import { Marker, type LngLat, type Map as MapLibreMap } from 'maplibre-gl'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { AREA_SOURCE, createChoropleth, loadBoundaries, setAreaState, type BoundaryFeature } from '../choropleth'
import { token } from '../colors'
import { DIRECTION_MARK } from '../format'
import { bounds, labelPoint, planarArea } from '../geometry'
import { collapsedLabels } from '../labelLayout'
import { REGION_BOUNDARIES_SHA256, REGION_BOUNDARIES_URL, regionByRelation, UZBEKISTAN_REGIONS } from '../regions'
import type { Region3D } from './regions3d'
import styles from './Map3D.module.css'

export const PITCH_3D = 45
const EXTRUSION = 'area-extrusion'

export interface Map3DCanvasProps {
  regions: ReadonlyMap<string, Region3D>
  selected: string | null
  /** Increments to put the camera back where it started (the host's reset button). */
  resetKey: number
  onOpen: (soato: string) => void
  onHover: (soato: string | null, point: { x: number; y: number } | null) => void
  onFailure: (reason: string) => void
}

function labelElement(name: string, region: Region3D | undefined): HTMLElement {
  const el = document.createElement('div')
  el.className = styles.label
  el.setAttribute('aria-hidden', 'true')
  const title = document.createElement('strong')
  title.textContent = name
  el.append(title)
  if (!region) {
    const missing = document.createElement('span')
    missing.className = styles.missing
    missing.textContent = 'ma’lumot yo‘q'
    el.append(missing)
    return el
  }
  // At national zoom a label carries the name and the change; the value with its unit is in the hover tooltip.
  if (region.changeText && region.sign !== 'none') {
    const change = document.createElement('span')
    change.className = styles.change
    change.dataset.direction = region.sign
    change.textContent = `${DIRECTION_MARK[region.sign]} ${region.changeText}`
    el.append(change)
  }
  return el
}

export default function Map3DCanvas({ regions, selected, resetKey, onOpen, onHover, onFailure }: Map3DCanvasProps) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<MapLibreMap | null>(null)
  const features = useRef<BoundaryFeature[]>([])
  const home = useRef<{ center: LngLat; zoom: number } | null>(null)
  const markers = useRef<Marker[]>([])
  const labels = useRef(new Map<string, HTMLElement>())
  const areas = useRef(new Map<string, number>())
  const [loaded, setLoaded] = useState(false)
  const open = useEffectEvent((soato: string) => onOpen(soato))
  const hover = useEffectEvent((soato: string | null, point: { x: number; y: number } | null) => onHover(soato, point))
  const fail = useEffectEvent((reason: string) => onFailure(reason))
  // No two full labels overlap: larger regions keep theirs, smaller ones give way to a dot (labelLayout.ts); the hover
  // tooltip and the host's list carry every value.
  const layout = useEffectEvent(() => {
    const el = container.current
    if (!el || labels.current.size === 0) return
    for (const label of labels.current.values()) label.dataset.collapsed = 'false'
    const frame = el.getBoundingClientRect()
    const boxes = [...labels.current].map(([soato, label]) => {
      const box = label.getBoundingClientRect()
      return { id: soato, left: box.left, top: box.top, right: box.right, bottom: box.bottom, priority: areas.current.get(soato) ?? 0 }
    })
    const dots = collapsedLabels(boxes, { left: frame.left, top: frame.top, right: frame.right, bottom: frame.bottom }, selected)
    for (const [soato, label] of labels.current) label.dataset.collapsed = String(dots.has(soato))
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
            instance = createChoropleth(el, data, {
              title: 'O‘zbekiston hududlari: narx o‘zgarishi, 3D xarita',
              rotate: true,
              onClickArea: (relation) => {
                const key = regionByRelation(relation)
                const current = map.current
                const feature = features.current.find((f) => f.properties.osm_id === relation)
                if (!key) return
                if (!current || !feature) {
                  open(key.soato)
                  return
                }
                current.once('moveend', () => open(key.soato))
                current.fitBounds(bounds([feature.geometry]), { padding: 48, pitch: PITCH_3D, duration: 700, essential: false })
              },
              onHoverArea: (relation, point) => hover(relation === null ? null : (regionByRelation(relation)?.soato ?? null), point),
            })
          } catch {
            fail('Brauzer WebGL xaritasini ishga tushira olmadi.')
            return
          }
          features.current = data.features
          const current = instance
          current.on('load', () => {
            const up = token(el, '--tz-color-up', '#00874f')
            const down = token(el, '--tz-color-down', '#d12c3a')
            const flat = token(el, '--tz-chart-flat', '#8ea6c4')
            const none = token(el, '--tz-color-surface', '#ffffff')
            current.addLayer({
              id: EXTRUSION,
              type: 'fill-extrusion',
              source: AREA_SOURCE,
              paint: {
                'fill-extrusion-color': ['match', ['to-string', ['coalesce', ['feature-state', 'sign'], 'none']], 'up', up, 'down', down, 'flat', flat, none] as never,
                'fill-extrusion-height': ['to-number', ['coalesce', ['feature-state', 'height'], 0]] as never,
                'fill-extrusion-base': 0,
                'fill-extrusion-opacity': 0.9,
              },
            })
            // The whole country, Qoraqalpog‘iston to Farg‘ona, centred at the 3D pitch: room above for the columns and on
            // the right and below for the tilted eastern valley, in proportion to the frame.
            const width = el.clientWidth
            const height = el.clientHeight
            current.fitBounds(bounds(data.features.map((f) => f.geometry)), {
              padding: {
                top: Math.round(Math.max(56, height * 0.14)),
                bottom: Math.round(Math.max(28, height * 0.1)),
                left: Math.round(Math.max(20, width * 0.04)),
                right: Math.round(Math.max(36, width * 0.08)),
              },
              pitch: PITCH_3D,
              bearing: 0,
              animate: false,
            })
            home.current = { center: current.getCenter(), zoom: current.getZoom() }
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
    return () => {
      cancelled = true
      for (const marker of markers.current) marker.remove()
      markers.current = []
      instance?.remove()
      map.current = null
    }
  }, [])

  useEffect(() => {
    const current = map.current
    if (!current || !loaded) return
    for (const key of UZBEKISTAN_REGIONS) {
      const region = regions.get(key.soato)
      current.setFeatureState({ source: AREA_SOURCE, id: key.osmRelation }, { height: region?.height ?? 0, sign: region?.sign ?? 'none' })
      setAreaState(current, key.osmRelation, { observed: Boolean(region), level: null, selected: key.soato === selected })
    }
  }, [regions, selected, loaded])

  useEffect(() => {
    const current = map.current
    if (!current || !loaded) return
    for (const marker of markers.current) marker.remove()
    labels.current = new Map()
    markers.current = features.current.flatMap((feature) => {
      const key = regionByRelation(feature.properties.osm_id)
      if (!key) return []
      const element = labelElement(key.label, regions.get(key.soato))
      labels.current.set(key.soato, element)
      areas.current.set(key.soato, planarArea(feature.geometry))
      return [new Marker({ element, anchor: 'center' }).setLngLat(labelPoint(feature.geometry)).addTo(current)]
    })
    layout()
  }, [regions, loaded])

  useEffect(() => {
    const current = map.current
    if (!current || !loaded || resetKey === 0 || !home.current) return
    current.easeTo({ center: home.current.center, zoom: home.current.zoom, pitch: PITCH_3D, bearing: 0, duration: 600, essential: false })
  }, [resetKey, loaded])

  return <div ref={container} className={styles.canvas} data-pitch={PITCH_3D} />
}
