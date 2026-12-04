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
function mount(url: string, seriesBound: number | null = null, districtOnly = false, compactHeader = false) {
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
        <LazyMonitoringMap3D compactHeader={compactHeader} />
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
  it('shows the country card, the legend and every region; a region from the list opens it on /hududlar', async () => {
    mount(`/monitoring?product_key=${encodeURIComponent(NARXSTAT_KEY)}`, 1.8)
    const list = await screen.findByRole('list', { name: 'Hududlar' })
    expect(within(list).getAllByRole('link')).toHaveLength(14)
    // While the week loads the card says so and no region claims «kuzatuv yo‘q»; then the country card.
    expect(await screen.findByText('O‘zbekiston · Shakar')).toBeTruthy()
    expect(within(list).getByRole('link', { name: /^Namangan/ }).textContent).toContain('−1,16%')
    // jsdom has no WebGL: the 2D map cannot draw either, so its own notice and table are the one fallback.
    expect(screen.getByText('Xarita ko‘rsatilmadi')).toBeTruthy()
    expect(screen.queryByText('3D xarita ko‘rsatilmadi')).toBeNull()
    // The fixed scale: the series bound, the same for every week; the base slab is not data.
    const legend = screen.getByText(/^Balandlik:/)
    expect(legend.textContent).toContain('1,80%')
    expect(legend.textContent).toContain('barcha haftalar uchun bir xil')
    expect(legend.textContent).toContain('Asos qalinligi ma’lumot emas')
    // A region from the list opens its districts on /hududlar with the product (the map's click does the same after
    // the camera's flight, flight.ts).
    fireEvent.click(within(list).getByRole('link', { name: /^Toshkent shahri/ }))
    const opened = new URL(seen.path, 'http://localhost')
    expect(opened.pathname).toBe('/hududlar')
    expect(Object.fromEntries(opened.searchParams)).toEqual({ product_key: NARXSTAT_KEY, region: '1726' })
  })

  it('without WebGL, a click on the 2D map opens the region on /hududlar directly', async () => {
    mount(`/monitoring?product_key=${encodeURIComponent(NARXSTAT_KEY)}`, 1.8)
    await screen.findByText('O‘zbekiston · Shakar')
    const table = screen.getByRole('table')
    fireEvent.click(within(table).getByRole('button', { name: 'Andijon' }))
    const opened = new URL(seen.path, 'http://localhost')
    expect(opened.pathname).toBe('/hududlar')
    expect(opened.searchParams.get('region')).toBe('1703')
  })

  it('fills the card for the region the state selects (the «Hudud» choice above the map), with its link', async () => {
    mount(`/monitoring?product_key=${encodeURIComponent(NARXSTAT_KEY)}&region=1726`, 1.8)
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
    const list = screen.getByRole('list', { name: 'Hududlar' })
    expect(within(list).getByRole('link', { name: /^Toshkent shahri/ }).getAttribute('aria-current')).toBe('true')
  })

  it('with compactHeader, says the product, week and coverage in one small line and moves the hint to the legend', async () => {
    mount(`/monitoring?product_key=${encodeURIComponent(NARXSTAT_KEY)}`, 1.8, false, true)
    const line = (await screen.findByText('14/14 hudud')).closest('p')!
    expect(within(line).getByText('Shakar')).toBeTruthy()
    expect(line.getAttribute('title')).toBe(NARXSTAT.label)
    expect(screen.queryByText('O‘zbekiston · Shakar')).toBeNull()
    expect(screen.getByText(/Hududni xaritada yoki quyidagi ro‘yxatda tanlang: tumanlari/)).toBeTruthy()
  })

  it('with compactHeader, keeps a chosen region’s figures and its link on that one line', async () => {
    mount(`/monitoring?product_key=${encodeURIComponent(NARXSTAT_KEY)}&region=1726`, 1.8, false, true)
    const open = await screen.findByRole('link', { name: 'Mahalliy bozorlarda ochish' })
    const line = open.closest('p')!
    expect(within(line).getByText('Toshkent shahri')).toBeTruthy()
    expect((line.textContent ?? '').replace(/[\u202f\u00a0]/g, ' ')).toContain('12 419 so‘m/kg')
    expect(new URL(open.getAttribute('href')!, 'http://localhost').searchParams.get('region')).toBe('1726')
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
