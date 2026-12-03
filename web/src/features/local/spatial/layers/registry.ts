/**
 * The map layer registry (directive 11 §7, decision 65; NARX-NAZORATI §13.3): every layer the map offers, in the
 * picker's order. Owners export their definitions from their own folders; this list names them. The terminal state's
 * `layer` is one of these ids; the default layer is never written to the link.
 */
import { DATA_MAP_LAYERS, PRICE_LEVEL_LAYER } from './data'
import type { LayerResolution, MapLayerDefinition } from './types'

export const MAP_LAYERS: readonly MapLayerDefinition[] = [...DATA_MAP_LAYERS]

export const DEFAULT_LAYER: MapLayerDefinition = PRICE_LEVEL_LAYER

export function layerById(id: string | null | undefined): MapLayerDefinition | null {
  return MAP_LAYERS.find((layer) => layer.id === id) ?? null
}

export function layersFor(resolution: LayerResolution): MapLayerDefinition[] {
  return MAP_LAYERS.filter((layer) => layer.resolution.includes(resolution))
}
