// @vitest-environment jsdom
import { act, render, renderHook } from '@testing-library/react'
import type { ReactNode } from 'react'
import { createMemoryRouter, MemoryRouter, RouterProvider, useLocation } from 'react-router'
import { describe, expect, it } from 'vitest'
import { setTerminalHover, useTerminalHover } from './hover'
import { useTerminalHref, useTerminalState } from './useTerminalState'

function setup(initial: string) {
  const seen: { search: string; state: ReturnType<typeof useTerminalState> | null } = { search: '', state: null }
  function Probe() {
    seen.state = useTerminalState()
    seen.search = useLocation().search
    return null
  }
  const router = createMemoryRouter([{ path: '*', element: <Probe /> }], { initialEntries: [initial] })
  render(<RouterProvider router={router} />)
  return { seen, router }
}

describe('useTerminalState', () => {
  it('adds a history entry for a selection and replaces it while scrubbing the replay frame', async () => {
    const { seen, router } = setup('/monitoring?product_key=shakar~0a1b2c3d')
    await act(async () => seen.state![1]({ region: '1726' }))
    expect(seen.search).toBe('?product_key=shakar%7E0a1b2c3d&region=1726')
    await act(async () => seen.state![1]({ frame: '2026-11-02' }))
    await act(async () => seen.state![1]({ frame: '2026-11-09' }))
    expect(seen.state![0].frame).toBe('2026-11-09')
    await act(async () => router.navigate(-1))
    // Back skips the frames scrubbed and returns to the selection before the region.
    expect(seen.search).toBe('?product_key=shakar~0a1b2c3d')
  })

  it('keeps two quick updates (neither undoes the other) and resets paging on a new selection', async () => {
    const { seen } = setup('/uzex?tab=csv&offset=40&product_key=shakar~0a1b2c3d')
    await act(async () => {
      seen.state![1]({ district: '1726266' })
      seen.state![1]({ range: '3M' })
    })
    expect(seen.state![0]).toMatchObject({ product_key: 'shakar~0a1b2c3d', region: '1726', district: '1726266', range: '3M' })
    expect(new URLSearchParams(seen.search).get('tab')).toBe('csv')
    expect(new URLSearchParams(seen.search).has('offset')).toBe(false)
  })

  it('adds no history entry and keeps paging when a patch changes nothing', async () => {
    const { seen, router } = setup('/uzex?region=1726&offset=40')
    const before = router.state.location.key
    await act(async () => seen.state![1]({ region: '1726' }))
    await act(async () => seen.state![1]({}))
    expect(router.state.location.key).toBe(before)
    expect(seen.search).toBe('?region=1726&offset=40')
  })

  it('reads legacy keys at once and rewrites them in place, without a new history entry', async () => {
    const { seen, router } = setup('/hududlar?viloyat=1726&product=shakar~0a1b2c3d')
    expect(seen.state![0]).toMatchObject({ region: '1726', product_key: 'shakar~0a1b2c3d' })
    await act(async () => {})
    expect(seen.search).toBe('?region=1726&product_key=shakar%7E0a1b2c3d')
    expect(router.state.historyAction).toBe('REPLACE')
  })
})

describe('useTerminalHref', () => {
  it('carries the terminal state (legacy keys included) to another view and leaves the URL as it is', () => {
    const wrapper = ({ children }: { children: ReactNode }) => (
      <MemoryRouter initialEntries={['/monitoring?product=shakar~0a1b2c3d&eval=1&q=un']}>{children}</MemoryRouter>
    )
    const { result } = renderHook(() => ({ href: useTerminalHref(), search: useLocation().search }), { wrapper })
    expect(result.current.href('/grafik', { chart: 'area' })).toBe('/grafik?product_key=shakar%7E0a1b2c3d&origin=synthetic&chart=area')
    expect(result.current.search).toBe('?product=shakar~0a1b2c3d&eval=1&q=un')
  })
})

describe('terminal hover', () => {
  it('is shared in memory between views and cleared on leave', () => {
    const a = renderHook(() => useTerminalHover())
    const b = renderHook(() => useTerminalHover())
    act(() => setTerminalHover({ date: '2026-11-16' }))
    expect(a.result.current).toEqual({ date: '2026-11-16' })
    expect(b.result.current).toEqual({ date: '2026-11-16' })
    // A new but equal object (every pointer move) re-renders nobody.
    let renders = 0
    renderHook(() => {
      renders++
      return useTerminalHover()
    })
    const start = renders
    act(() => setTerminalHover({ date: '2026-11-16' }))
    expect(renders).toBe(start)
    act(() => setTerminalHover(null))
    expect(a.result.current).toBeNull()
  })
})
