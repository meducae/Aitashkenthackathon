/**
 * The choropleth core shared by the district map and the region map (lazy chunks only: this module imports MapLibre).
 * Boundaries come from a local file checked against its recorded sha256; the style has no tiles, glyphs or sprites.
 * Areas are filled by the `level` feature state, hatched when not `observed`, and the `selected` one gets an accent line
 * on a paper casing (visible on the lightest and the darkest fill). `hover` (pointer) and `focus` (the host's table row
 * under the pointer or keyboard focus) thicken the border line.
 */
import { AttributionControl, Map as MapLibreMap, NavigationControl, setWorkerUrl, type StyleSpecification } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { steps } from './colors'
import { BOUNDARIES_ATTRIBUTION, BOUNDARIES_LICENCE_URL } from './districts'
import { bounds, type AreaGeometry } from './geometry'
import { LEVEL_CLASSES } from './model'
import { paintColor, RAMP_TOKENS, SELECTION_TOKEN, type PaintToken } from './spatial/ramps'
import { CHANGE_STEPS } from './spatial/scales'

setWorkerUrl(workerUrl)

export interface BoundaryFeature {
  type: 'Feature'
  properties: { osm_id: number }
  geometry: AreaGeometry
}

export interface Boundaries {
  type: 'FeatureCollection'
  features: BoundaryFeature[]
}

export const AREA_SOURCE = 'areas'
const FILL = 'area-fill'
const LINE = 'area-line'

/** Fetches a local boundary file and checks it against its recorded sha256 (null: the browser cannot hash here). */
export async function loadBoundaries(url: string, sha256: string): Promise<{ data: Boundaries; verified: boolean | null }> {
  const response = await fetch(url)
  if (!response.ok) throw new Error(`boundaries: HTTP ${response.status}`)
  const bytes = await response.arrayBuffer()
  let verified: boolean | null = null
  if (globalThis.crypto?.subtle) {
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
    verified = [...digest].map((b) => b.toString(16).padStart(2, '0')).join('') === sha256
  }
  return { data: JSON.parse(new TextDecoder().decode(bytes)) as Boundaries, verified }
}

/** An 8 × 8 diagonal hatch in the strong border colour: «kuzatuv yo‘q», quiet. */
function hatch(color: string): { width: number; height: number; data: Uint8Array } {
  const size = 8
  const data = new Uint8Array(size * size * 4)
  const rgb = /^#([0-9a-f]{6})$/i.test(color) ? [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16)) : [201, 206, 214]
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      if ((x + y) % size !== 0) continue
      data.set([...rgb, 255], (y * size + x) * 4)
    }
  }
  return { width: size, height: size, data }
}

const state = (name: string) => ['boolean', ['feature-state', name], false]

export interface ChoroplethOptions {
  /** Accessible name of the map canvas. */
  title: string
  /** Which file the attribution names (e.g. «Tuman chegaralari»). */
  onClickArea: (relation: number) => void
  onHoverArea?: (relation: number | null, point: { x: number; y: number } | null) => void
  /** A 3D view: rotation and pitch by mouse and touch, and a compass (the dashboard's 3D map). */
  rotate?: boolean
}

export type FillScale = 'sequential' | 'diverging'

/**
 * The fill of an area by its `level` class: the sequential ramp (levels), or the diverging one (negative, the middle
 * class for zero, positive). Unobserved areas keep the paper (and the hatch).
 */
function fillColor(el: HTMLElement, scale: FillScale): unknown {
  const paper = paintColor(el, '--tz-color-canvas')
  const color = (name: PaintToken) => paintColor(el, name)
  // Diverging (scales.ts): the strongest fall first (class 0), zero alone in the middle, the strongest rise last.
  const levels =
    scale === 'diverging'
      ? [
          ...steps(color(RAMP_TOKENS.fall[0]), color(RAMP_TOKENS.fall[1]), CHANGE_STEPS).reverse(),
          color(RAMP_TOKENS.zero),
          ...steps(color(RAMP_TOKENS.rise[0]), color(RAMP_TOKENS.rise[1]), CHANGE_STEPS),
        ]
      : steps(color(RAMP_TOKENS.sequential[0]), color(RAMP_TOKENS.sequential[1]), LEVEL_CLASSES)
  const middle = scale === 'diverging' ? CHANGE_STEPS : Math.floor(LEVEL_CLASSES / 2)
  const match: unknown[] = ['match', ['coalesce', ['feature-state', 'level'], middle]]
  levels.forEach((c, i) => match.push(i, c))
  match.push(levels[middle])
  return ['case', state('observed'), match, paper]
}

/** Switches the fill between the sequential and the diverging ramp (a map layer's scale). */
export function setFillScale(map: MapLibreMap, el: HTMLElement, scale: FillScale): void {
  map.setPaintProperty(FILL, 'fill-color', fillColor(el, scale) as never)
}

/**
 * Builds the map in `el` over `data`. Throws when WebGL cannot start; the caller turns that into its failure state.
 * Feature ids are the OSM relation ids (`promoteId: 'osm_id'`).
 */
export function createChoropleth(el: HTMLElement, data: Boundaries, options: ChoroplethOptions): MapLibreMap {
  const paper = paintColor(el, '--tz-color-canvas')
  const border = paintColor(el, '--tz-color-border-strong')
  const accent = paintColor(el, SELECTION_TOKEN)
  const style: StyleSpecification = {
    version: 8,
    sources: { [AREA_SOURCE]: { type: 'geojson', data: data as never, promoteId: 'osm_id', attribution: '' } },
    layers: [
      { id: 'paper', type: 'background', paint: { 'background-color': paper } },
      { id: FILL, type: 'fill', source: AREA_SOURCE, paint: { 'fill-color': fillColor(el, 'sequential') as never } },
      { id: LINE, type: 'line', source: AREA_SOURCE, paint: { 'line-color': border, 'line-width': ['case', ['any', state('hover'), state('focus')], 2.5, 1] as never } },
      {
        id: 'area-selected-casing',
        type: 'line',
        source: AREA_SOURCE,
        paint: { 'line-color': paper, 'line-width': ['case', state('selected'), 6, 0] as never },
      },
      {
        id: 'area-selected',
        type: 'line',
        source: AREA_SOURCE,
        paint: { 'line-color': accent, 'line-width': ['case', state('selected'), 3, 0] as never },
      },
    ],
  }
  const map = new MapLibreMap({
    container: el,
    style,
    bounds: bounds(data.features.map((f) => f.geometry)),
    fitBoundsOptions: { padding: 32, animate: false },
    attributionControl: false,
    dragRotate: Boolean(options.rotate),
    pitchWithRotate: Boolean(options.rotate),
    touchPitch: Boolean(options.rotate),
    scrollZoom: false,
    locale: {
      'Map.Title': options.title,
      'NavigationControl.ZoomIn': 'Yaqinlashtirish',
      'NavigationControl.ZoomOut': 'Uzoqlashtirish',
      'NavigationControl.ResetBearing': 'Shimolga qaytarish',
      'AttributionControl.ToggleAttribution': 'Manba',
    },
  })
  map.addControl(
    new AttributionControl({
      compact: false,
      customAttribution: `<a href="${BOUNDARIES_LICENCE_URL}" target="_blank" rel="noreferrer noopener">${BOUNDARIES_ATTRIBUTION}</a>`,
    }),
    'bottom-right',
  )
  map.addControl(new NavigationControl({ showCompass: Boolean(options.rotate), visualizePitch: Boolean(options.rotate) }), 'top-right')
  map.on('load', () => {
    map.addImage('hatch', hatch(border))
    map.addLayer(
      {
        id: 'area-nodata',
        type: 'fill',
        source: AREA_SOURCE,
        paint: { 'fill-pattern': 'hatch', 'fill-opacity': ['case', state('observed'), 0, 1] as never },
      },
      LINE,
    )
  })
  map.on('click', FILL, (event) => {
    const id = event.features?.[0]?.id
    if (typeof id === 'number') options.onClickArea(id)
  })
  let hovered: number | null = null
  const setHover = (id: number | null) => {
    if (hovered === id) return
    if (hovered !== null) map.setFeatureState({ source: AREA_SOURCE, id: hovered }, { hover: false })
    if (id !== null) map.setFeatureState({ source: AREA_SOURCE, id }, { hover: true })
    hovered = id
  }
  map.on('mousemove', FILL, (event) => {
    const id = event.features?.[0]?.id
    setHover(typeof id === 'number' ? id : null)
    map.getCanvas().style.cursor = 'pointer'
    options.onHoverArea?.(typeof id === 'number' ? id : null, event.point)
  })
  map.on('mouseleave', FILL, () => {
    setHover(null)
    map.getCanvas().style.cursor = ''
    options.onHoverArea?.(null, null)
  })
  return map
}

/** Sets one area's state (call after the map's `load`). */
export function setAreaState(
  map: MapLibreMap,
  relation: number,
  value: { observed: boolean; level: number | null; selected: boolean; focus?: boolean },
) {
  map.setFeatureState({ source: AREA_SOURCE, id: relation }, { focus: false, ...value })
}
