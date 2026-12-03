// @vitest-environment jsdom
import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Mascot } from './Mascot'
import { MASCOT_STATES } from './stateMachine'
import { MAX_LIVE_ENGINES } from './webgl'

// The 3D chunk is replaced by a probe: it counts how often the chunk module is evaluated and how many canvases are
// mounted, keeps the last props so a test can play the engine's callbacks, and can throw like a failing engine.
type CanvasProps = { onReady: () => void; onContextLost: () => void; onFatal: () => void }
const chunk = vi.hoisted(() => ({ imported: 0, mounted: 0, props: null as CanvasProps | null, fail: false }))
vi.mock('./MascotCanvas', async () => {
  chunk.imported += 1
  const { useEffect } = await import('react')
  return {
    default: function Probe(props: CanvasProps) {
      if (chunk.fail) throw new Error('engine failed')
      chunk.props = props
      useEffect(() => {
        chunk.mounted += 1
        return () => {
          chunk.mounted -= 1
        }
      }, [])
      return <div data-testid="mascot-canvas" />
    },
  }
})
const gl = vi.hoisted(() => ({ supported: false }))
vi.mock('./webgl', async (original) => ({ ...(await original<typeof import('./webgl')>()), supportsWebGL: () => gl.supported }))

function screenIs({ wide }: { wide: boolean }) {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: query.includes('min-width') ? wide : false,
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }))
}
const idle = () => act(() => new Promise((r) => setTimeout(r, 300)))

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  gl.supported = false
  chunk.fail = false
  chunk.props = null
  delete document.documentElement.dataset.reducedMotion
})

describe('Mascot', () => {
  it('renders the static picture at once in its reserved box and never loads the 3D chunk without WebGL', async () => {
    screenIs({ wide: true })
    const before = chunk.imported
    const { container } = render(<Mascot state="thinking" size="lg" />)
    const box = screen.getByTestId('mascot')
    expect(box.dataset.mascotState).toBe('thinking')
    expect(box.dataset.renderer).toBe('static')
    expect(box.style.getPropertyValue('--mz-size')).toBe('280px')
    expect(screen.getByTestId('mascot-static').dataset.state).toBe('thinking')
    await idle()
    expect(chunk.imported).toBe(before) // the module (and three.js behind it) was not requested
    expect(container.querySelector('[data-testid="mascot-canvas"], canvas')).toBeNull()
  })

  it('is decorative without a label and an image with one', () => {
    const { rerender } = render(<Mascot state="idle" />)
    expect(screen.getByTestId('mascot').getAttribute('aria-hidden')).toBe('true')
    rerender(<Mascot state="idle" label="Mezon, AI tahlilchi" />)
    expect(screen.getByRole('img', { name: 'Mezon, AI tahlilchi' })).toBeTruthy()
  })

  it('shows every state without motion in the static voxel picture: a face per state, the slate only while presenting', () => {
    const mouths = new Set<string>()
    for (const state of MASCOT_STATES) {
      const { unmount } = render(<Mascot state={state} size="sm" />)
      const box = screen.getByTestId('mascot')
      const still = screen.getByTestId('mascot-static')
      expect(box.dataset.mascotState).toBe(state)
      expect(box.style.getPropertyValue('--mz-size')).toBe('120px')
      expect(still.dataset.state).toBe(state)
      expect(still.querySelector('[data-part="slate"]') !== null).toBe(state === 'presenting')
      mouths.add([...still.querySelectorAll('[data-part="mouth"]')].map((m) => m.getAttribute('points')).join('|'))
      expect(still.querySelectorAll('polygon').length).toBeGreaterThan(100) // voxels
      expect(still.querySelector('text')).toBeNull() // never text or numbers
      unmount()
    }
    expect(mouths.size).toBe(MASCOT_STATES.length)
  })

  it('mounts the 3D scene at every size on a wide screen with WebGL (sm too: the analyst header, 120 px)', async () => {
    gl.supported = true
    screenIs({ wide: true })
    render(<Mascot state="idle" size="sm" />)
    await waitFor(() => expect(chunk.mounted).toBe(1))
  })

  it('stays static on a narrow screen and under reduced motion', async () => {
    gl.supported = true
    screenIs({ wide: false })
    const narrow = render(<Mascot state="idle" size="lg" />)
    await idle()
    expect(chunk.mounted).toBe(0)
    narrow.unmount()
    screenIs({ wide: true })
    document.documentElement.dataset.reducedMotion = 'true'
    render(<Mascot state="idle" size="lg" />)
    await idle()
    expect(chunk.mounted).toBe(0)
    expect(screen.getByTestId('mascot').dataset.renderer).toBe('static')
  })

  it('follows the engine: hides the picture once drawn, shows it while the context is lost, and for good after a fatal error', async () => {
    gl.supported = true
    screenIs({ wide: true })
    render(<Mascot state="thinking" size="lg" />)
    await waitFor(() => expect(chunk.props).not.toBeNull())
    const box = screen.getByTestId('mascot')
    const still = screen.getByTestId('mascot-static')
    act(() => chunk.props!.onReady())
    expect(box.dataset.renderer).toBe('webgl')
    expect(still.hasAttribute('data-hidden')).toBe(true)
    act(() => chunk.props!.onContextLost())
    expect(box.dataset.renderer).toBe('lost')
    expect(still.hasAttribute('data-hidden')).toBe(false)
    act(() => chunk.props!.onReady())
    act(() => chunk.props!.onFatal())
    expect(box.dataset.renderer).toBe('static')
    expect(still.hasAttribute('data-hidden')).toBe(false)
    expect(screen.queryByTestId('mascot-canvas')).toBeNull()
  })

  it('falls back to the static picture when the 3D part throws', async () => {
    gl.supported = true
    chunk.fail = true
    screenIs({ wide: true })
    vi.spyOn(console, 'error').mockImplementation(() => undefined) // React reports the caught error
    render(<Mascot state="warning" size="lg" />)
    await idle()
    expect(screen.queryByTestId('mascot-canvas')).toBeNull()
    expect(screen.getByTestId('mascot').dataset.renderer).toBe('static')
    expect(screen.getByTestId('mascot-static').hasAttribute('data-hidden')).toBe(false)
  })

  it(`runs at most ${MAX_LIVE_ENGINES} engines at once; the others keep their static picture, and slots are freed on unmount`, async () => {
    gl.supported = true
    screenIs({ wide: true })
    const many = render(
      <>
        {Array.from({ length: MAX_LIVE_ENGINES + 2 }, (_, i) => (
          <Mascot key={i} state="idle" size="md" />
        ))}
      </>,
    )
    await waitFor(() => expect(chunk.mounted).toBe(MAX_LIVE_ENGINES))
    await idle()
    expect(chunk.mounted).toBe(MAX_LIVE_ENGINES)
    many.unmount()
    expect(chunk.mounted).toBe(0)
    render(<Mascot state="idle" size="md" />)
    await waitFor(() => expect(chunk.mounted).toBe(1))
  })
})
