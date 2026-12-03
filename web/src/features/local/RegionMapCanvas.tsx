/**
 * The region map canvas (lazy chunk: MapLibre through `choropleth.ts`). The 14 units of Uzbekistan from the local OSM
 * file, checked against its recorded sha256. No HTML labels at national scale: the host's ranked table is the keyboard
 * path and names every region; the pointer gets a tooltip from the host through `onHover`.
 */
import type { Map as MapLibreMap } from 'maplibre-gl'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { createChoropleth, loadBoundaries, setAreaState, setFillScale, type FillScale } from './choropleth'
import { REGION_BOUNDARIES_SHA256, REGION_BOUNDARIES_URL, regionByRelation } from './regions'
import styles from './Local.module.css'

export interface CanvasRegion {
  soato: string
  relation: number
  observed: boolean
  level: number | null
}

export interface RegionMapCanvasProps {
  regions: readonly CanvasRegion[]
  selected: string | null
  /** The region whose table row is under the pointer or has keyboard focus. */
  focused: string | null
  onSelect: (soato: string) => void
  onHover: (soato: string | null, point: { x: number; y: number } | null) => void
  onFailure: (reason: string) => void
  onVerified: (verified: boolean | null) => void
  /** The fill's ramp (the layer's scale); default sequential. */
  scale?: FillScale
}

export default function RegionMapCanvas({ regions, selected, focused, onSelect, onHover, onFailure, onVerified, scale = 'sequential' }: RegionMapCanvasProps) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<MapLibreMap | null>(null)
  const [loaded, setLoaded] = useState(false)
  // The ramp the map was built with (sequential); switched only when a layer asks for another.
  const applied = useRef<FillScale>('sequential')
  const select = useEffectEvent((soato: string) => onSelect(soato))
  const hover = useEffectEvent((soato: string | null, point: { x: number; y: number } | null) => onHover(soato, point))
  const fail = useEffectEvent((reason: string) => onFailure(reason))
  const verifiedEvent = useEffectEvent((verified: boolean | null) => onVerified(verified))

  useEffect(() => {
    let cancelled = false
    let instance: MapLibreMap | null = null
    loadBoundaries(REGION_BOUNDARIES_URL, REGION_BOUNDARIES_SHA256)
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
              title: 'O‘zbekiston viloyatlari xaritasi',
              onClickArea: (relation) => {
                const key = regionByRelation(relation)
                if (key) select(key.soato)
              },
              onHoverArea: (relation, point) => hover(relation === null ? null : (regionByRelation(relation)?.soato ?? null), point),
            })
          } catch {
            fail('Brauzer WebGL xaritasini ishga tushira olmadi.')
            return
          }
          const current = instance
          applied.current = 'sequential'
          current.on('load', () => setLoaded(true))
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
      instance?.remove()
      map.current = null
    }
  }, [])

  useEffect(() => {
    const current = map.current
    if (!current || !loaded) return
    for (const r of regions) {
      setAreaState(current, r.relation, { observed: r.observed, level: r.level, selected: r.soato === selected, focus: r.soato === focused })
    }
  }, [regions, selected, focused, loaded])

  useEffect(() => {
    const current = map.current
    if (!current || !loaded || !container.current || applied.current === scale) return
    setFillScale(current, container.current, scale)
    applied.current = scale
  }, [scale, loaded])

  return <div ref={container} className={styles.mapCanvas} data-scale={scale} />
}
