import { describe, expect, it } from 'vitest'
import { AREA_READY } from '../registry'
import { isModeAvailable, TERMINAL_MODES } from '../../workspace/terminal/modes'
import { heatmapRoutes, ready } from './routes'

describe('the heatmap mode (/issiqlik)', () => {
  it('is a ready route, so the terminal offers it in production', () => {
    expect(ready).toBe(true)
    expect(heatmapRoutes.map((r) => r.path)).toEqual(['issiqlik'])
    expect(AREA_READY['/issiqlik']).toBe(true)
    const mode = TERMINAL_MODES.find((m) => m.id === 'heatmap')
    expect(mode && isModeAvailable(mode, AREA_READY, false)).toBe(true)
  })
})
