import { describe, expect, it } from 'vitest'
import { DEFAULT_LAYER, layerById, layersFor, MAP_LAYERS } from './registry'

describe('the map layer registry', () => {
  it('has unique ids the terminal state can carry, words for missing values, and never extrudes a signed value', () => {
    const ids = MAP_LAYERS.map((layer) => layer.id)
    expect(new Set(ids).size).toBe(ids.length)
    for (const layer of MAP_LAYERS) {
      expect(layer.id).toMatch(/^[a-z0-9][a-z0-9_.-]{0,63}$/)
      expect(layer.missing.label).not.toBe('')
      if (layer.scale === 'diverging') expect(layer.extrusion).toBeNull()
    }
  })

  it('offers the price and its change on the region map, the price by default', () => {
    expect(layersFor('region').map((layer) => layer.id)).toEqual(['data.price_level', 'data.price_change'])
    expect(DEFAULT_LAYER.id).toBe('data.price_level')
    expect(layerById('data.price_change')?.scale).toBe('diverging')
    expect(layerById('fiscal.receipts')).toBeNull()
    expect(layerById(null)).toBeNull()
  })
})
