/**
 * The district map (lazy chunk: MapLibre, its worker and its CSS load only here). Boundaries come from the local OSM
 * extract, checked against its recorded sha256; there are no tiles, glyphs, sprites or other network requests. Labels
 * are HTML buttons (keyboard-reachable, no glyph server). The fill is the price level of the selected period; districts
 * without an observation are quietly hatched; the selected district gets a strong outline.
 */
import { AttributionControl, Map as MapLibreMap, Marker, NavigationControl, setWorkerUrl, type StyleSpecification } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { steps, token } from './colors'
import { BOUNDARIES_ATTRIBUTION, BOUNDARIES_LICENCE_URL, BOUNDARIES_SHA256, BOUNDARIES_URL, districtByRelation } from './districts'
import { bounds, labelPoint, type AreaGeometry } from './geometry'
import { LEVEL_CLASSES } from './model'
import styles from './Local.module.css'

setWorkerUrl(workerUrl)

export interface MapDistrict {
  soato: string
  relation: number
  label: string
  observed: boolean
  valueText: string | null
  changeMark: string | null
  changeText: string | null
  direction: 'up' | 'down' | 'flat' | null
  level: number | null
  /** Accessible name of the label button. */
  spoken: string
}

export interface DistrictMapProps {
  districts: readonly MapDistrict[]
  selected: string | null
  onSelect: (soato: string) => void
  onFailure: (reason: string) => void
  /** Whether the boundary file matched its recorded sha256 (null: the browser cannot hash here). */
  onVerified?: (verified: boolean | null) => void
}

interface BoundaryFeature {
  type: 'Feature'
  properties: { osm_id: number }
  geometry: AreaGeometry
}
interface Boundaries {
  type: 'FeatureCollection'
  features: BoundaryFeature[]
}

const SOURCE = 'districts'

async function loadBoundaries(): Promise<{ data: Boundaries; verified: boolean | null }> {
  const response = await fetch(BOUNDARIES_URL)
  if (!response.ok) throw new Error(`boundaries: HTTP ${response.status}`)
  const bytes = await response.arrayBuffer()
  let verified: boolean | null = null
  if (globalThis.crypto?.subtle) {
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
    verified = [...digest].map((b) => b.toString(16).padStart(2, '0')).join('') === BOUNDARIES_SHA256
  }
  return { data: JSON.parse(new TextDecoder().decode(bytes)) as Boundaries, verified }
}

/** An 8 × 8 diagonal hatch in the strong border colour: «ma’lumot yo‘q», quiet. */
function hatch(color: string): { width: number; height: number; data: Uint8Array } {
  const size = 8
  const data = new Uint8Array(size * size * 4)
  const rgb = /^#([0-9a-f]{6})$/i.test(color) ? [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16)) : [201, 206, 214]
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      if ((x + y) % size !== 0) continue
      const o = (y * size + x) * 4
      data.set([...rgb, 255], o)
    }
  }
  return { width: size, height: size, data }
}

function renderLabel(el: HTMLButtonElement, d: MapDistrict, selected: boolean) {
  // Add, never assign: MapLibre positions the marker through its own classes on the same element.
  el.classList.add(styles.mapLabel)
  el.setAttribute('aria-pressed', String(selected))
  el.setAttribute('aria-label', d.spoken)
  el.dataset.observed = String(d.observed)
  el.replaceChildren()
  const name = document.createElement('span')
  name.className = styles.mapLabelName
  name.textContent = d.label
  el.append(name)
  if (d.valueText) {
    const value = document.createElement('span')
    value.className = styles.mapLabelValue
    value.textContent = d.valueText
    el.append(value)
  }
  if (d.changeMark && d.changeText) {
    const change = document.createElement('span')
    change.className = styles.mapLabelChange
    change.dataset.direction = d.direction ?? 'flat'
    change.textContent = `${d.changeMark} ${d.changeText}`
    el.append(change)
  }
}

export default function DistrictMap({ districts, selected, onSelect, onFailure, onVerified }: DistrictMapProps) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<MapLibreMap | null>(null)
  const labels = useRef(new Map<string, HTMLButtonElement>())
  const [loaded, setLoaded] = useState(false)
  const select = useEffectEvent((soato: string) => onSelect(soato))
  const fail = useEffectEvent((reason: string) => onFailure(reason))
  const verifiedEvent = useEffectEvent((verified: boolean | null) => onVerified?.(verified))

  useEffect(() => {
    let cancelled = false
    let instance: MapLibreMap | null = null
    const markers: Marker[] = []
    loadBoundaries()
      .then(
        ({ data, verified }) => {
        if (cancelled || !container.current) return
        verifiedEvent(verified)
        if (verified === false) {
          fail('Chegara fayli saqlangan sha256 yozuviga mos kelmadi.')
          return
        }
        const el = container.current
        const paper = token(el, '--tz-color-canvas', '#f4f6f9')
        const border = token(el, '--tz-color-border-strong', '#c9ced6')
        const ink = token(el, '--tz-color-ink', '#101828')
        const levels = steps(token(el, '--tz-chart-seq-low', '#ebeff7'), token(el, '--tz-chart-seq-high', '#002c7d'), LEVEL_CLASSES)
        const match: unknown[] = ['match', ['coalesce', ['feature-state', 'level'], Math.floor(LEVEL_CLASSES / 2)]]
        levels.forEach((c, i) => match.push(i, c))
        match.push(levels[Math.floor(LEVEL_CLASSES / 2)])
        const style: StyleSpecification = {
          version: 8,
          sources: {
            [SOURCE]: { type: 'geojson', data: data as never, promoteId: 'osm_id', attribution: '' },
          },
          layers: [
            { id: 'paper', type: 'background', paint: { 'background-color': paper } },
            {
              id: 'district-fill',
              type: 'fill',
              source: SOURCE,
              paint: { 'fill-color': ['case', ['boolean', ['feature-state', 'observed'], false], match, paper] as never },
            },
            { id: 'district-line', type: 'line', source: SOURCE, paint: { 'line-color': border, 'line-width': 1 } },
            // The selected district: an ink line on a paper casing, visible on the lightest and the darkest fill.
            {
              id: 'district-selected-casing',
              type: 'line',
              source: SOURCE,
              paint: { 'line-color': paper, 'line-width': ['case', ['boolean', ['feature-state', 'selected'], false], 6, 0] },
            },
            {
              id: 'district-selected',
              type: 'line',
              source: SOURCE,
              paint: { 'line-color': ink, 'line-width': ['case', ['boolean', ['feature-state', 'selected'], false], 2.5, 0] },
            },
          ],
        }
        try {
          instance = new MapLibreMap({
            container: el,
            style,
            bounds: bounds(data.features.map((f) => f.geometry)),
            fitBoundsOptions: { padding: 32, animate: false },
            attributionControl: false,
            dragRotate: false,
            pitchWithRotate: false,
            touchPitch: false,
            scrollZoom: false,
            locale: {
              'Map.Title': 'Toshkent tumanlari xaritasi',
              'NavigationControl.ZoomIn': 'Yaqinlashtirish',
              'NavigationControl.ZoomOut': 'Uzoqlashtirish',
              'AttributionControl.ToggleAttribution': 'Manba',
            },
          })
        } catch {
          fail('Brauzer WebGL xaritasini ishga tushira olmadi.')
          return
        }
        instance.addControl(
          new AttributionControl({
            compact: false,
            customAttribution: `<a href="${BOUNDARIES_LICENCE_URL}" target="_blank" rel="noreferrer noopener">${BOUNDARIES_ATTRIBUTION}</a>`,
          }),
          'bottom-right',
        )
        instance.addControl(new NavigationControl({ showCompass: false }), 'top-right')
        const current = instance
        current.on('load', () => {
          current.addImage('hatch', hatch(border))
          current.addLayer(
            {
              id: 'district-nodata',
              type: 'fill',
              source: SOURCE,
              paint: { 'fill-pattern': 'hatch', 'fill-opacity': ['case', ['boolean', ['feature-state', 'observed'], false], 0, 1] },
            },
            'district-line',
          )
          setLoaded(true)
        })
        current.on('click', 'district-fill', (event) => {
          const id = event.features?.[0]?.id
          const key = typeof id === 'number' ? districtByRelation(id) : null
          if (key) select(key.soato)
        })
        current.on('mouseenter', 'district-fill', () => (current.getCanvas().style.cursor = 'pointer'))
        current.on('mouseleave', 'district-fill', () => (current.getCanvas().style.cursor = ''))
        for (const feature of data.features) {
          const key = districtByRelation(feature.properties.osm_id)
          if (!key) continue
          const button = document.createElement('button')
          button.type = 'button'
          // Named from the start; the second effect fills value and change once the map has loaded.
          button.textContent = key.label
          button.setAttribute('aria-label', key.label)
          // The label is the target: its click must not also reach the map, whose fill under the pointer may be a
          // neighbouring district, and its keys must not pan or zoom the map.
          button.addEventListener('click', (event) => {
            event.stopPropagation()
            select(key.soato)
          })
          button.addEventListener('keydown', (event) => event.stopPropagation())
          labels.current.set(key.soato, button)
          markers.push(new Marker({ element: button, anchor: 'center' }).setLngLat(labelPoint(feature.geometry)).addTo(current))
        }
        map.current = current
        },
        () => {
          if (!cancelled) fail('Chegara fayli yuklanmadi.')
        },
      )
      .catch(() => {
        if (!cancelled) fail('Xarita ishga tushmadi.')
      })
    const labelMap = labels.current
    return () => {
      cancelled = true
      markers.forEach((m) => m.remove())
      labelMap.clear()
      instance?.remove()
      map.current = null
    }
  }, [])

  useEffect(() => {
    const current = map.current
    for (const d of districts) {
      const button = labels.current.get(d.soato)
      if (button) renderLabel(button, d, d.soato === selected)
      if (current && loaded) {
        current.setFeatureState({ source: SOURCE, id: d.relation }, { observed: d.observed, level: d.level, selected: d.soato === selected })
      }
    }
  }, [districts, selected, loaded])

  return <div ref={container} className={styles.mapCanvas} />
}
