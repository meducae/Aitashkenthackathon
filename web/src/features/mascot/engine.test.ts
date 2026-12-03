// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MAX_DPR, MascotEngine, type EngineOptions } from './engine'

// WebGL does not exist in jsdom: the renderer is replaced by a recording fake; the rest of three (scene graph, rig,
// geometry) is the real library, so construction, the frame loop and disposal run as in a browser.
const fakes = vi.hoisted(() => ({ renderers: [] as { render: ReturnType<typeof vi.fn>; dispose: ReturnType<typeof vi.fn>; forceContextLoss: ReturnType<typeof vi.fn>; pixelRatio: number }[] }))
vi.mock('three', async (importOriginal) => {
  const three = await importOriginal<typeof import('three')>()
  class WebGLRenderer {
    info = { render: { calls: 26, triangles: 17128 } }
    outputColorSpace = ''
    toneMapping = 0
    toneMappingExposure = 1
    pixelRatio = 1
    render = vi.fn()
    dispose = vi.fn()
    forceContextLoss = vi.fn()
    constructor() {
      fakes.renderers.push(this)
    }
    setClearColor() {}
    setPixelRatio(ratio: number) {
      this.pixelRatio = ratio
    }
    setSize() {}
  }
  return { ...three, WebGLRenderer }
})

let frames: FrameRequestCallback[] = []
const made: MascotEngine[] = []
let intersect: (entries: { isIntersecting: boolean }[]) => void = () => undefined
let hidden = false
const flush = (now: number) => {
  const run = frames
  frames = []
  for (const callback of run) callback(now)
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  frames = []
  hidden = false
  fakes.renderers.length = 0
  vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => frames.push(cb))
  vi.stubGlobal('cancelAnimationFrame', () => undefined)
  vi.stubGlobal('devicePixelRatio', 3)
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      disconnect() {}
    },
  )
  vi.stubGlobal(
    'IntersectionObserver',
    class {
      constructor(cb: (entries: { isIntersecting: boolean }[]) => void) {
        intersect = cb
      }
      observe() {}
      disconnect() {}
    },
  )
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden })
})

afterEach(() => {
  for (const engine of made.splice(0)) engine.dispose() // no listener of one test may wake another's engine
  vi.useRealTimers()
  vi.unstubAllGlobals()
  document.body.innerHTML = ''
})

function make(overrides: Partial<EngineOptions> = {}) {
  const host = document.createElement('div')
  document.body.appendChild(host)
  const options: EngineOptions = {
    reducedMotion: false,
    getState: () => 'thinking',
    onReady: vi.fn(),
    onContextLost: vi.fn(),
    onContextRestored: vi.fn(),
    onFatal: vi.fn(),
    ...overrides,
  }
  const engine = new MascotEngine(host, options)
  made.push(engine)
  return { engine, host, options, renderer: fakes.renderers[0], canvas: host.querySelector('canvas')! }
}

describe('MascotEngine', () => {
  it('draws on the next animation frame with the device pixel ratio capped, and reports ready once', () => {
    const { renderer, options, canvas } = make()
    expect(canvas.getAttribute('aria-hidden')).toBe('true')
    expect(renderer.pixelRatio).toBe(MAX_DPR)
    flush(16)
    expect(renderer.render).toHaveBeenCalledTimes(1)
    vi.advanceTimersByTime(40) // the next frame is scheduled by the frame budget, not at display rate
    flush(56)
    expect(renderer.render).toHaveBeenCalledTimes(2)
    expect(options.onReady).toHaveBeenCalledTimes(1)
  })

  it('stops while the tab is hidden and resumes when it is shown', () => {
    const { renderer } = make()
    flush(16)
    hidden = true
    vi.advanceTimersByTime(40)
    flush(56)
    vi.advanceTimersByTime(1000)
    expect(frames).toEqual([]) // nothing scheduled while hidden
    expect(renderer.render).toHaveBeenCalledTimes(1)
    hidden = false
    document.dispatchEvent(new Event('visibilitychange'))
    flush(2000)
    expect(renderer.render).toHaveBeenCalledTimes(2)
  })

  it('stops off screen and resumes when it scrolls back into view', () => {
    const { renderer } = make()
    flush(16)
    intersect([{ isIntersecting: false }])
    vi.advanceTimersByTime(40)
    flush(56)
    vi.advanceTimersByTime(1000)
    expect(frames).toEqual([])
    expect(renderer.render).toHaveBeenCalledTimes(1)
    intersect([{ isIntersecting: true }])
    flush(2000)
    expect(renderer.render).toHaveBeenCalledTimes(2)
  })

  it('on a lost context reports it, keeps the context restorable and draws nothing until it is restored', () => {
    const { renderer, options, canvas } = make()
    flush(16)
    const lost = new Event('webglcontextlost', { cancelable: true })
    canvas.dispatchEvent(lost)
    expect(lost.defaultPrevented).toBe(true)
    expect(options.onContextLost).toHaveBeenCalledTimes(1)
    vi.advanceTimersByTime(1000)
    flush(1016)
    expect(renderer.render).toHaveBeenCalledTimes(1)
    canvas.dispatchEvent(new Event('webglcontextrestored'))
    flush(1032)
    expect(renderer.render).toHaveBeenCalledTimes(2)
    expect(options.onReady).toHaveBeenCalledTimes(2) // the host swaps the static picture out again
  })

  it('releases the renderer, the context, the canvas and its listeners on dispose', () => {
    const { engine, renderer, host } = make()
    flush(16)
    engine.dispose()
    expect(renderer.dispose).toHaveBeenCalled()
    expect(renderer.forceContextLoss).toHaveBeenCalled()
    expect(host.querySelector('canvas')).toBeNull()
    document.dispatchEvent(new Event('visibilitychange'))
    vi.advanceTimersByTime(1000)
    expect(frames).toEqual([])
    engine.wake()
    expect(frames).toEqual([])
  })

  it('a frame that throws reports a fatal error once and stops the loop', () => {
    const { engine, renderer, options } = make()
    renderer.render.mockImplementation(() => {
      throw new Error('driver')
    })
    flush(16)
    expect(options.onFatal).toHaveBeenCalledTimes(1)
    engine.wake()
    vi.advanceTimersByTime(1000)
    expect(frames).toEqual([])
  })

  it('a failure while building the scene releases the context before rethrowing', () => {
    vi.stubGlobal('getComputedStyle', () => {
      throw new Error('style')
    })
    const host = document.createElement('div')
    const options = { reducedMotion: false, getState: () => 'idle' as const, onReady: vi.fn(), onContextLost: vi.fn(), onContextRestored: vi.fn(), onFatal: vi.fn() }
    expect(() => new MascotEngine(host, options)).toThrow('style')
    expect(fakes.renderers[0].dispose).toHaveBeenCalled()
    expect(fakes.renderers[0].forceContextLoss).toHaveBeenCalled()
    expect(host.querySelector('canvas')).toBeNull()
  })
})
