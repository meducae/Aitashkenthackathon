import { useEffect } from 'react'
// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, configure, fireEvent, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider, useLocation } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ReactNode } from 'react'
import { setTerminalHover, useTerminalHover, type TerminalHover } from '../../../workspace/terminal'
import { NARXSTAT, NARXSTAT_KEY, regionsResult } from '../fixtures.test-helpers'
import { RegionLayerMap } from './RegionLayerMap'
import TerminalMapPanel from './TerminalMapPanel'

// The canvas is a lazy chunk; the table and the legend are what these tests read.
configure({ asyncUtilTimeout: 5000 })

const seen: { search: string; hover: TerminalHover | null } = { search: '', hover: null }
function Probe() {
  const search = useLocation().search
  const hover = useTerminalHover()
  useEffect(() => {
    seen.search = search
    seen.hover = hover
  })
  return null
}
const where = () => new URLSearchParams(seen.search)

function mount(url: string, ui: ReactNode) {
  const calls: URL[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const u = new URL(input, 'http://localhost')
      calls.push(u)
      const body = u.pathname.endsWith('/datasets') ? [NARXSTAT] : regionsResult({ period: u.searchParams.get('period') })
      return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const element = (
    <QueryClientProvider client={client}>
      {ui}
      <Probe />
    </QueryClientProvider>
  )
  render(<RouterProvider router={createMemoryRouter([{ path: '*', element }], { initialEntries: [url] })} />)
  return calls
}

const renderAt = (url: string, frame: string | null = null) =>
  mount(
    url,
    <RegionLayerMap
      query={{ datasetId: NARXSTAT.dataset_id, productKey: NARXSTAT_KEY, productId: null, frame, priceType: 'average_market' }}
      title="Shakar · hafta"
      dataClass={NARXSTAT.data_class}
    />,
  )

const table = () => screen.findByRole('table', { name: 'Shakar · hafta' })
const headers = (t: HTMLElement) => within(t).getAllByRole('columnheader').map((h) => h.textContent)

afterEach(() => {
  cleanup()
  setTerminalHover(null)
  vi.unstubAllGlobals()
})

describe('RegionLayerMap', () => {
  it('says a product published by district only is at district level, never «kuzatuv yo‘q», and asks no region rows', async () => {
    const calls = mount(
      '/issiqlik',
      <RegionLayerMap
        query={{ datasetId: NARXSTAT.dataset_id, productKey: NARXSTAT_KEY, productId: null, frame: null, priceType: null }}
        title="Shakar · hafta"
        dataClass={NARXSTAT.data_class}
      />,
    )
    const t = await table()
    expect(within(t).getAllByText('faqat tuman darajasida')).toHaveLength(14)
    expect(within(t).queryByText('kuzatuv yo‘q')).toBeNull()
    expect(screen.getByText(/faqat tumanlar bo‘yicha e’lon qiladi/)).toBeTruthy()
    expect(calls.some((u) => u.pathname.endsWith('/observations/regions'))).toBe(false)
  })

  it('shows the registry’s default layer, the price, and switches to the change layer as a selection in the link', async () => {
    const calls = renderAt('/monitoring')
    expect(headers(await table())).toEqual(['Hudud', 'Narx', 'O‘zgarish'])
    const picker = screen.getByRole('radiogroup', { name: 'Xarita ko‘rsatkichi' })
    fireEvent.click(within(picker).getByRole('radio', { name: 'O‘zgarish' }))
    expect(where().get('layer')).toBe('data.price_change')
    const changed = await table()
    expect(headers(changed)).toEqual(['Hudud', 'O‘zgarish'])
    // A signed value carries its sign in the text; the colour is never the only cue.
    expect(within(changed).getAllByRole('row')[1].textContent).toMatch(/[+−-]?\d+,\d{2}%$/)
    expect(screen.getByText(/Nol o‘rtadagi rangda/)).toBeTruthy()
    // The layer asks the query the republic level asks: one request for both layers.
    expect(calls.filter((u) => u.pathname.endsWith('/observations/regions'))).toHaveLength(1)
    fireEvent.click(within(picker).getByRole('radio', { name: 'Narx' }))
    expect(where().get('layer')).toBeNull()
  })

  it('writes a chosen region to the terminal state and highlights the region the state names', async () => {
    renderAt('/monitoring?region=1703')
    const t = await table()
    expect(within(t).getByRole('button', { name: 'Andijon' }).getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(within(t).getByRole('button', { name: 'Buxoro' }))
    expect(Object.fromEntries(where())).toEqual({ region: '1706' })
    expect(within(await table()).getByRole('button', { name: 'Buxoro' }).getAttribute('aria-pressed')).toBe('true')
  })

  it('shares its hover with the other views and marks the region another view hovers', async () => {
    renderAt('/monitoring')
    const t = await table()
    const andijon = within(t).getByRole('button', { name: 'Andijon' }).closest('tr')!
    fireEvent.pointerEnter(andijon)
    expect(seen.hover).toEqual({ source: 'map', region: '1703' })
    fireEvent.pointerLeave(andijon)
    expect(seen.hover).toBeNull()
    // A chart's district: its region is marked; the map never follows its own hover.
    act(() => setTerminalHover({ source: 'chart', district: '1706204' }))
    expect(within(t).getByRole('button', { name: 'Buxoro' }).closest('tr')!.getAttribute('data-hovered')).toBe('true')
    act(() => setTerminalHover({ source: 'map', region: '1703' }))
    expect(t.querySelector('tr[data-hovered]')).toBeNull()
  })

  it('marks a region without a value «kuzatuv yo‘q»', async () => {
    renderAt('/monitoring?layer=data.price_change', '2026-11-16')
    // The first week has no earlier one: no change anywhere.
    const t = await table()
    expect(within(t).getAllByText('kuzatuv yo‘q')).toHaveLength(14)
  })

  it('shows the default layer for a layer id the registry does not have, and says so', async () => {
    renderAt('/monitoring?layer=fiscal.receipts')
    expect(headers(await table())).toEqual(['Hudud', 'Narx', 'O‘zgarish'])
    expect(screen.getByText('«fiscal.receipts» ko‘rsatkichi bu xaritada yo‘q: narx ko‘rsatilmoqda.')).toBeTruthy()
  })
})

describe('TerminalMapPanel', () => {
  it('has no props: without a product in the terminal state it says what it needs', async () => {
    mount('/grafik', <TerminalMapPanel />)
    expect(await screen.findByText('Mahsulot tanlanmagan')).toBeTruthy()
  })

  it('maps the state’s product, and a region chosen on it is the terminal state’s region', async () => {
    mount(`/grafik?product_key=${encodeURIComponent(NARXSTAT_KEY)}&region=1726`, <TerminalMapPanel />)
    const t = await screen.findByRole('table', { name: 'Hududlar xaritasi' })
    expect(within(t).getByRole('button', { name: 'Toshkent shahri' }).getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(within(t).getByRole('button', { name: 'Andijon' }))
    expect(where().get('region')).toBe('1703')
  })

  it('never shows another product’s values for a product the map’s dataset does not have', async () => {
    mount('/grafik?product_key=urea~00000000', <TerminalMapPanel />)
    expect(await screen.findByText('Bu mahsulotning hudud narxlari yo‘q')).toBeTruthy()
    expect(screen.queryByRole('table')).toBeNull()
  })
})
