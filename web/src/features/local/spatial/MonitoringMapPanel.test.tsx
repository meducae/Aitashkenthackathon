import { useEffect } from 'react'
// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, configure, fireEvent, render, screen, within } from '@testing-library/react'
import { Suspense, type ComponentType } from 'react'
import { createMemoryRouter, RouterProvider, useLocation } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { NARXSTAT, NARXSTAT_KEY, regionsResult } from '../fixtures.test-helpers'
import { LazyMonitoringMap3D } from './LazyMonitoringMap3D'
import { LazyMonitoringMapPanel } from './LazyMonitoringMapPanel'

configure({ asyncUtilTimeout: 5000 })

const seen = { path: '' }
function Probe() {
  const location = useLocation()
  const path = `${location.pathname}${location.search}`
  useEffect(() => {
    seen.path = path
  })
  return null
}

function mount(url: string, Panel: ComponentType = LazyMonitoringMapPanel) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const u = new URL(input, 'http://localhost')
      const body = u.pathname.endsWith('/datasets') ? [NARXSTAT] : regionsResult({ period: u.searchParams.get('period') })
      return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const element = (
    <QueryClientProvider client={client}>
      <Suspense fallback={null}>
        <Panel />
      </Suspense>
      <Probe />
    </QueryClientProvider>
  )
  render(<RouterProvider router={createMemoryRouter([{ path: '*', element }], { initialEntries: [url] })} />)
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('MonitoringMapPanel', () => {
  it('maps the newest week’s observed change by region for the default product, and a region opens /hududlar on it', async () => {
    mount('/monitoring?product_key=urea~00000000')
    const table = await screen.findByRole('table', { name: /^Shakar · narx o‘zgarishi · / })
    expect(within(table).getAllByRole('columnheader').map((h) => h.textContent)).toEqual(['Hudud', 'O‘zgarish'])
    expect(within(table).getAllByRole('row')[1].textContent).toMatch(/[+−-]?\d+,\d{2}%$/)
    fireEvent.click(within(table).getByRole('button', { name: 'Andijon' }))
    const opened = new URL(seen.path, 'http://localhost')
    expect(opened.pathname).toBe('/hududlar')
    expect(Object.fromEntries(opened.searchParams)).toEqual({ product_key: NARXSTAT_KEY, region: '1703', layer: 'data.price_change' })
  })

  it('maps the terminal state’s product when the map’s dataset has it, and links to the full page', async () => {
    mount(`/monitoring?product_key=${encodeURIComponent(NARXSTAT_KEY)}`)
    await screen.findByRole('table', { name: /narx o‘zgarishi/ })
    const link = screen.getByRole('link', { name: 'Hududlar va tumanlar bo‘yicha batafsil' })
    const href = new URL(link.getAttribute('href')!, 'http://localhost')
    expect(href.pathname).toBe('/hududlar')
    expect(Object.fromEntries(href.searchParams)).toEqual({ product_key: NARXSTAT_KEY, layer: 'data.price_change' })
  })
})

describe('Map3D', () => {
  it('falls back to the 2D choropleth without WebGL (jsdom has none), with the same values and the click to /hududlar', async () => {
    mount('/monitoring', LazyMonitoringMap3D)
    const table = await screen.findByRole('table', { name: /^Shakar · narx o‘zgarishi · / })
    fireEvent.click(within(table).getByRole('button', { name: 'Toshkent shahri' }))
    expect(new URL(seen.path, 'http://localhost').searchParams.get('region')).toBe('1726')
  })
})
