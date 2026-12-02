/**
 * The district map (lazy chunk: MapLibre, its worker and its CSS load only here, through `choropleth.ts`). Boundaries
 * come from the local OSM extract, checked against its recorded sha256; there are no tiles, glyphs, sprites or other
 * network requests. Labels are HTML buttons (keyboard-reachable, no glyph server). The fill is the price level of the
 * selected period; districts without an observation are quietly hatched; the selected district gets a strong outline.
 */
import { Marker, type Map as MapLibreMap } from 'maplibre-gl'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { createChoropleth, loadBoundaries, setAreaState } from './choropleth'
import { BOUNDARIES_SHA256, BOUNDARIES_URL, districtByRelation } from './districts'
import { labelPoint } from './geometry'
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
    loadBoundaries(BOUNDARIES_URL, BOUNDARIES_SHA256)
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
              title: 'Toshkent tumanlari xaritasi',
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
        setAreaState(current, d.relation, { observed: d.observed, level: d.level, selected: d.soato === selected })
      }
    }
  }, [districts, selected, loaded])

  return <div ref={container} className={styles.mapCanvas} />
}
