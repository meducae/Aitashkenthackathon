// @vitest-environment jsdom
import { act, cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Mezon } from './Mezon'
import { MEZON_STATES } from './motion'

// The 3D chunk is replaced by a probe: it counts the chunk's evaluations and live canvases and keeps the last props,
// so a test can play the engine's callbacks (drawn, context lost, failed).
type CanvasProps = { state: string; selectionKey?: unknown; onReady: () => void; onContextLost: () => void; onFatal: () => void }
const chunk = vi.hoisted(() => ({ imported: 0, mounted: 0, props: null as CanvasProps | null }))
vi.mock('./MezonCanvas', async () => {
  chunk.imported += 1
  const { useEffect } = await import('react')
  return {
    default: function Probe(props: CanvasProps) {
      chunk.props = props
      useEffect(() => {
        chunk.mounted += 1
        return () => {
          chunk.mounted -= 1
        }
      }, [])
      return <div data-testid="mezon-canvas" />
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
const idle = () => act(() => new Promise((r) => setTimeout(r, 400)))
const box = () => screen.getByTestId('mezon')
const shownPoster = () => [...box().querySelectorAll('img')].filter((img) => !img.hasAttribute('data-hidden')).map((img) => img.dataset.poster)

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  gl.supported = false
  chunk.props = null
  delete document.documentElement.dataset.reducedMotion
})

describe('Mezon', () => {
  it('shows the poster of the model at once in its reserved box, decorative, with no text in it', () => {
    screenIs({ wide: false })
    render(<Mezon state="kutish" size="compact" />)
    expect(box().dataset.mezonState).toBe('kutish')
    expect(box().dataset.renderer).toBe('poster')
    expect(box().style.getPropertyValue('--mezon-size')).toBe('64px')
    expect(shownPoster()).toEqual(['smoked'])
    const model = box().firstElementChild as HTMLElement
    expect(model.getAttribute('aria-hidden')).toBe('true')
    expect(model.textContent).toBe('')
    expect(screen.getByRole('status').textContent).toBe('')
  })

  it('offers «Dalilni ochish» only in dalil_tayyor and only with a handler; the button opens the evidence', async () => {
    screenIs({ wide: false })
    const open = vi.fn()
    const { rerender } = render(<Mezon state="kutish" onOpenEvidence={open} />)
    expect(screen.queryByRole('button')).toBeNull()
    rerender(<Mezon state="tanlash" selectionKey="1726" onOpenEvidence={open} />)
    expect(screen.queryByRole('button')).toBeNull()
    rerender(<Mezon state="dalil_tayyor" onOpenEvidence={open} />)
    expect(shownPoster()).toEqual(['clear'])
    expect(screen.getByRole('status').textContent).toBe('Dalil tayyor')
    const button = screen.getByRole('button', { name: 'Dalilni ochish' })
    expect(document.activeElement).not.toBe(button) // it never takes focus by itself
    const user = userEvent.setup()
    await user.click(button)
    await user.keyboard('{Enter}')
    expect(open).toHaveBeenCalledTimes(2)
    rerender(<Mezon state="dalil_tayyor" />)
    expect(screen.queryByRole('button')).toBeNull()
  })

  it('loads the 3D chunk only on a wide screen with WebGL and motion, after the page is idle, and hands over on the first frame', async () => {
    screenIs({ wide: true })
    gl.supported = true
    render(<Mezon state="kutish" size="md" />)
    expect(screen.queryByTestId('mezon-canvas')).toBeNull() // not before the page is idle
    await idle()
    expect(screen.getByTestId('mezon-canvas')).toBeTruthy()
    expect(box().dataset.renderer).toBe('poster') // until the engine has drawn
    act(() => chunk.props!.onReady())
    expect(box().dataset.renderer).toBe('webgl')
    expect(shownPoster()).toEqual([])
    act(() => chunk.props!.onContextLost())
    expect(box().dataset.renderer).toBe('poster')
    expect(shownPoster()).toEqual(['smoked'])
  })

  it('passes every state and selection to the engine', async () => {
    screenIs({ wide: true })
    gl.supported = true
    const { rerender } = render(<Mezon state="kutish" />)
    await idle()
    for (const state of MEZON_STATES) {
      rerender(<Mezon state={state} selectionKey={`k-${state}`} />)
      expect(chunk.props).toMatchObject({ state, selectionKey: `k-${state}` })
    }
  })

  it('keeps the poster for good after a failure, and the button still works', async () => {
    screenIs({ wide: true })
    gl.supported = true
    const open = vi.fn()
    render(<Mezon state="dalil_tayyor" onOpenEvidence={open} />)
    await idle()
    act(() => chunk.props!.onReady())
    act(() => chunk.props!.onFatal())
    expect(screen.queryByTestId('mezon-canvas')).toBeNull()
    expect(box().dataset.renderer).toBe('poster')
    expect(shownPoster()).toEqual(['clear'])
    await userEvent.setup().click(screen.getByRole('button', { name: 'Dalilni ochish' }))
    expect(open).toHaveBeenCalledOnce()
  })

  it('stays the poster without WebGL, under reduced motion and on a phone', async () => {
    const cases: [string, () => void][] = [
      ['no WebGL', () => screenIs({ wide: true })],
      ['reduced motion', () => {
        screenIs({ wide: true })
        gl.supported = true
        document.documentElement.dataset.reducedMotion = 'true'
      }],
      ['phone', () => {
        screenIs({ wide: false })
        gl.supported = true
      }],
    ]
    for (const [name, arrange] of cases) {
      arrange()
      const open = vi.fn()
      const { unmount } = render(<Mezon state="dalil_tayyor" onOpenEvidence={open} />)
      await idle()
      expect(screen.queryByTestId('mezon-canvas'), name).toBeNull()
      expect(box().dataset.renderer, name).toBe('poster')
      await userEvent.setup().click(screen.getByRole('button', { name: 'Dalilni ochish' }))
      expect(open, name).toHaveBeenCalledOnce()
      unmount()
      gl.supported = false
      delete document.documentElement.dataset.reducedMotion
    }
  })
})
