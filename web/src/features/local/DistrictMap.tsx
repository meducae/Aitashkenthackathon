/**
 * The district map (lazy chunk: MapLibre, its worker and its CSS load only here, through `choropleth.ts`). Boundaries
 * come from the local OSM extract, checked against its recorded sha256; there are no tiles, glyphs, sprites or other
 * network requests. Labels are HTML buttons (keyboard-reachable, no glyph server). The fill is the price level of the
 * selected period; districts without an observation are quietly hatched; the selected district gets a strong outline.
 * Where labels would overlap or be cut at the frame's edge, the smaller districts' labels shrink to dots
 * (`labelLayout.ts`), re-laid out on load, move, zoom, resize and every value change.
 */
import { Marker, type Map as MapLibreMap } from 'maplibre-gl'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { createChoropleth, loadBoundaries, setAreaState } from './choropleth'
import { districtByRelation } from './districtIndex'
import { labelPoint, planarArea } from './geometry'
import { collapsedLabels } from './labelLayout'
import styles from './Local.module.css'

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
  /** The region's boundary file (`districtFile`), checked against its recorded sha256. */
  file: { url: string; sha256: string }
  /** The map's accessible name, e.g. "Andijon viloyati tumanlari xaritasi". */
  title: string
  /** The drawn districts (a city without an OSM boundary has no area here). */
  districts: readonly MapDistrict[]
  selected: string | null
  onSelect: (soato: string) => void
  onFailure: (reason: string) => void
  /** Whether the boundary file matched its recorded sha256 (null: the browser cannot hash here). */
  onVerified?: (verified: boolean | null) => void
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

export default function DistrictMap({ file, title, districts, selected, onSelect, onFailure, onVerified }: DistrictMapProps) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<MapLibreMap | null>(null)
  const labels = useRef(new Map<string, HTMLButtonElement>())
  const areas = useRef(new Map<string, number>())
  const [loaded, setLoaded] = useState(false)
  const select = useEffectEvent((soato: string) => onSelect(soato))
  const fail = useEffectEvent((reason: string) => onFailure(reason))
  const verifiedEvent = useEffectEvent((verified: boolean | null) => onVerified?.(verified))
  // Measures every label at full size, then shrinks the ones that would collide (reads `selected` at call time).
  const layoutLabels = useEffectEvent(() => {
    const frame = container.current?.getBoundingClientRect() ?? null
    const boxes = [...labels.current].map(([soato, el]) => {
      delete el.dataset.collapsed
      const { left, top, right, bottom } = el.getBoundingClientRect()
      return { id: soato, left, top, right, bottom, priority: areas.current.get(soato) ?? 0 }
    })
    const dots = collapsedLabels(boxes, frame, selected)
    for (const [soato, el] of labels.current) el.dataset.collapsed = String(dots.has(soato))
  })

  useEffect(() => {
    let cancelled = false
    let instance: MapLibreMap | null = null
    const markers: Marker[] = []
    loadBoundaries(file.url, file.sha256)
      .then(
        ({ data, verified }) => {
          if (cancelled || !container.current) return
          verifiedEvent(verified)
          if (verified === false) {
            fail('Chegara fayli saqlangan sha256 yozuviga mos kelmadi.')
            return
          }
          try {
            instance = createChoropleth(container.current, data, {
              title,
              onClickArea: (relation) => {
                const key = districtByRelation(relation)
                if (key) select(key.soato)
              },
            })
          } catch {
            fail('Brauzer WebGL xaritasini ishga tushira olmadi.')
            return
          }
          const current = instance
          current.on('load', () => setLoaded(true))
          current.on('moveend', () => layoutLabels())
          current.on('resize', () => layoutLabels())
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
            areas.current.set(key.soato, planarArea(feature.geometry))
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
    const areaMap = areas.current
    return () => {
      cancelled = true
      markers.forEach((m) => m.remove())
      labelMap.clear()
      areaMap.clear()
      instance?.remove()
      map.current = null
    }
    // A new region is a new map: the host also remounts it (key), so its labels and areas start empty.
  }, [file.url, file.sha256, title])

  useEffect(() => {
    const current = map.current
    for (const d of districts) {
      const button = labels.current.get(d.soato)
      if (button) renderLabel(button, d, d.soato === selected)
      if (current && loaded) {
        setAreaState(current, d.relation, { observed: d.observed, level: d.level, selected: d.soato === selected })
      }
    }
    // Values, the selection and the labels' widths changed: lay the labels out again.
    if (current && loaded) layoutLabels()
  }, [districts, selected, loaded])

  return <div ref={container} className={styles.mapCanvas} />
}
