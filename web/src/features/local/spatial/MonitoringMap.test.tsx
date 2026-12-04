// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, configure, fireEvent, render, screen, within } from '@testing-library/react'
import { Suspense, useEffect } from 'react'
import { createMemoryRouter, RouterProvider, useLocation } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { AnalyticResult } from '../../../api/generated/contracts'
import { NARXSTAT, NARXSTAT_KEY, regionsResult } from '../fixtures.test-helpers'
import { LazyMonitoringMap3D } from './LazyMonitoringMap3D'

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

/** The regional endpoint's answer, with the series' largest weekly |change| as the service states it, or without. */
function mount(url: string, seriesBound: number | null = null, districtOnly = false) {
  const calls: URL[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const u = new URL(input, 'http://localhost')
      calls.push(u)
      // A product published by district only: its own listing names only the district price type (the real fuels).
      let body: unknown =
        districtOnly && u.searchParams.has('product_id')
          ? [{ ...NARXSTAT, price_types: NARXSTAT.price_types.filter((p) => p.geography === 'district') }]
          : [NARXSTAT]
      if (!u.pathname.endsWith('/datasets')) {
        const result: AnalyticResult = regionsResult({ period: u.searchParams.get('period'), published: true })
        if (seriesBound !== null) {
          result.facts = [...(result.facts ?? []), { name: 'series_change_pct_abs_max', label_uz: 'Eng katta haftalik o‘zgarish', value: seriesBound, unit: '%' }]
        }
        body = result
      }
      return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const element = (
    <QueryClientProvider client={client}>
      <Suspense fallback={null}>
        <LazyMonitoringMap3D />
      </Suspense>
      <Probe />
    </QueryClientProvider>
  )
  render(<RouterProvider router={createMemoryRouter([{ path: '*', element }], { initialEntries: [url] })} />)
  return calls
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('MonitoringMap (the Monitoring screen’s map)', () => {
  it('shows the country card, the legend and every region; a region from the list writes `region` and fills the card', async () => {
    mount(`/monitoring?product_key=${encodeURIComponent(NARXSTAT_KEY)}`, 1.8)
    const list = await screen.findByRole('list', { name: 'Hududlar' })
    expect(within(list).getAllByRole('button')).toHaveLength(14)
    // While the week loads the card says so and no region claims «kuzatuv yo‘q»; then the country card.
    expect(await screen.findByText('O‘zbekiston · Shakar')).toBeTruthy()
    expect(within(list).getByRole('button', { name: /^Namangan/ }).textContent).toContain('−1,16%')
    // jsdom has no WebGL: the 2D map cannot draw either, so its own notice and table are the one fallback.
    expect(screen.getByText('Xarita ko‘rsatilmadi')).toBeTruthy()
    expect(screen.queryByText('3D xarita ko‘rsatilmadi')).toBeNull()
    // The fixed scale: the series bound, the same for every week; the base slab is not data.
    const legend = screen.getByText(/^Balandlik:/)
    expect(legend.textContent).toContain('1,80%')
    expect(legend.textContent).toContain('barcha haftalar uchun bir xil')
    expect(legend.textContent).toContain('Asos qalinligi ma’lumot emas')
    fireEvent.click(within(list).getByRole('button', { name: /^Toshkent shahri/ }))
    expect(new URL(seen.path, 'http://localhost').searchParams.get('region')).toBe('1726')
    const open = await screen.findByRole('link', { name: 'Mahalliy bozorlarda ochish' })
    const card = open.parentElement!
    expect(within(card).getByText('Toshkent shahri')).toBeTruthy()
    // Figures in the house format (thin-space groups): compared with plain spaces.
    const text = (card.textContent ?? '').replace(/[\u202f\u00a0]/g, ' ')
    expect(text).toContain('12 419 so‘m/kg')
    expect(text).toContain('▲ +0,68% (+83 so‘m/kg)')
    const href = new URL(open.getAttribute('href')!, 'http://localhost')
    expect(href.searchParams.get('region')).toBe('1726')
    expect(href.searchParams.has('layer')).toBe(false)
    expect(within(list).getByRole('button', { name: /^Toshkent shahri/ }).getAttribute('aria-pressed')).toBe('true')
  })

  it('says when the scale is the shown week’s, because the service states no series bound', async () => {
    mount(`/monitoring?product_key=${encodeURIComponent(NARXSTAT_KEY)}`)
    await screen.findByText('O‘zbekiston · Shakar')
    expect(screen.getByText(/^Balandlik:/).textContent).toContain('seriya shkalasi berilmagan')
  })

  it('says a product published by district only is at district level, never «kuzatuv yo‘q», and asks no region rows', async () => {
    const calls = mount(`/monitoring?product_key=${encodeURIComponent(NARXSTAT_KEY)}`, null, true)
    expect(await screen.findByText('Hudud qatorlari yo‘q')).toBeTruthy()
    expect(screen.getByText(/faqat tuman darajasida: faqat asos/)).toBeTruthy()
    const list = screen.getByRole('list', { name: 'Hududlar' })
    expect(within(list).getAllByText('faqat tuman darajasida')).toHaveLength(14)
    expect(within(list).queryByText('kuzatuv yo‘q')).toBeNull()
    expect(calls.some((u) => u.pathname.endsWith('/observations/regions'))).toBe(false)
  })

  it('never shows another product’s values: a product the regional dataset lacks gets a labelled empty state', async () => {
    mount('/monitoring?product_key=urea~00000000')
    expect(await screen.findByText('Bu tovar hududlar bo‘yicha kuzatilmaydi')).toBeTruthy()
    expect(screen.queryByRole('list', { name: 'Hududlar' })).toBeNull()
  })
})
