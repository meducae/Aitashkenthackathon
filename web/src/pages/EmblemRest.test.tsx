// @vitest-environment jsdom
import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { EngineOptions } from '../intro/engine/IntroEngine'
import { EMBLEM_STILL, EmblemRest } from './EmblemRest'

const env = vi.hoisted(() => ({ value: { search: '', isDev: false, reducedMotion: false, saveData: false, webgl: true } }))
vi.mock('../intro/introPolicy', () => ({ readIntroEnvironment: () => env.value }))

// A recording stand-in for the intro engine: the calls made on it, in order, and the options it was built with.
const engines = vi.hoisted(() => ({ made: [] as { opts: EngineOptions; calls: string[] }[], fail: false, gate: null as Promise<void> | null }))
vi.mock('../intro/engine/IntroEngine', () => ({
  createIntroEngine: vi.fn(async (opts: EngineOptions) => {
    if (engines.gate) await engines.gate // construction still running
    if (engines.fail) throw new Error('no context')
    const record = { opts, calls: [] as string[] }
    engines.made.push(record)
    const log = (name: string) => () => void record.calls.push(name)
    return { finish: log('finish'), rest: log('rest'), dispose: log('dispose') }
  }),
}))

const settle = () => act(async () => {})
const stage = () => screen.getByTestId('emblem-rest')

beforeEach(() => {
  env.value = { search: '', isDev: false, reducedMotion: false, saveData: false, webgl: true }
  engines.made.length = 0
  engines.fail = false
  engines.gate = null
})
afterEach(() => {
  cleanup()
  delete document.documentElement.dataset.reducedMotion
})

describe('EmblemRest', () => {
  it('shows the still at once, decorative, before any engine', () => {
    const { container } = render(<EmblemRest />)
    expect(stage().dataset.renderer).toBe('still')
    expect(stage().getAttribute('aria-hidden')).toBe('true')
    const img = container.querySelector('img')!
    expect(img.getAttribute('src')).toBe(EMBLEM_STILL)
    expect(img.getAttribute('alt')).toBe('')
  })

  it('with WebGL, builds the engine on its own stage and slot, shows the final frame and starts the rest', async () => {
    render(<EmblemRest />)
    await settle()
    expect(engines.made).toHaveLength(1)
    const [{ opts, calls }] = engines.made
    expect(opts.container).toBe(stage())
    expect(opts.host).toBe(stage())
    expect(opts.slot.parentElement).toBe(stage())
    expect(calls).toEqual(['finish', 'rest'])
    expect(stage().dataset.renderer).toBe('gl')
  })

  it.each([
    ['without WebGL', { webgl: false }],
    ['with Save-Data', { saveData: true }],
    ['under reduced motion', { reducedMotion: true }],
  ])('keeps the still and never loads the engine %s', async (_, over) => {
    env.value = { ...env.value, ...over }
    render(<EmblemRest />)
    await settle()
    expect(engines.made).toHaveLength(0)
    expect(stage().dataset.renderer).toBe('still')
  })

  it("keeps the still under the site's own reduced-motion setting", async () => {
    document.documentElement.dataset.reducedMotion = 'true'
    render(<EmblemRest />)
    await settle()
    expect(engines.made).toHaveLength(0)
  })

  it('falls back to the still for good when the engine fails, and releases it', async () => {
    render(<EmblemRest />)
    await settle()
    act(() => engines.made[0].opts.onFailure?.('webgl-context-lost'))
    expect(stage().dataset.renderer).toBe('still')
    expect(engines.made[0].calls).toContain('dispose')
  })

  it('keeps the still when the engine cannot be built', async () => {
    engines.fail = true
    render(<EmblemRest />)
    await settle()
    expect(stage().dataset.renderer).toBe('still')
  })

  it('disposes the engine on unmount', async () => {
    const view = render(<EmblemRest />)
    await settle()
    view.unmount()
    expect(engines.made[0].calls).toEqual(['finish', 'rest', 'dispose'])
  })

  it('disposes an engine that finishes building after the unmount, without starting it', async () => {
    let release = () => {}
    engines.gate = new Promise<void>((resolve) => (release = resolve))
    const view = render(<EmblemRest />)
    await settle() // the code has arrived and construction has begun
    view.unmount()
    release()
    await settle()
    expect(engines.made).toHaveLength(1)
    expect(engines.made[0].calls).toEqual(['dispose'])
  })
})
