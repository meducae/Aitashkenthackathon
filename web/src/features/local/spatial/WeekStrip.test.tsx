// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, configure, fireEvent, render, screen, within } from '@testing-library/react'
import { Suspense, useEffect } from 'react'
import { createMemoryRouter, RouterProvider, useLocation } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { NARXSTAT, NARXSTAT_KEY, regionsResult, result } from '../fixtures.test-helpers'
import WeekStrip from './WeekStrip'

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

/** Toshkent shahri's own weekly series, as GET /observations/series answers for its entity (published unit). */
const TASHKENT_SERIES = result({
  kind: 'observations.series',
  context: { dataset_id: NARXSTAT.dataset_id, dataset_label: NARXSTAT.label, provenance: 'aggregated_observations' },
  tables: [
    {
      name: 'series',
      title_uz: 'Shakar · Toshkent shahri',
      columns: [
        { name: 'period', type: 'date', role: 'dimension', label_uz: 'Davr', unit: null },
        { name: 'value', type: 'decimal', role: 'measure', label_uz: 'O‘rtacha bozor narxi', unit: 'so‘m/kg' },
      ],
      rows: [
        ['2026-11-16', '12335.93073593'],
        ['2026-11-23', '12419.26406926'],
      ],
      row_count: 2,
    },
  ],
})

function mount(url: string) {
  const calls: URL[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const u = new URL(input, 'http://localhost')
      calls.push(u)
      const body = u.pathname.endsWith('/datasets')
        ? [NARXSTAT]
        : u.pathname.endsWith('/observations/series')
          ? TASHKENT_SERIES
          : regionsResult({ period: u.searchParams.get('period'), published: true })
      return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const element = (
    <QueryClientProvider client={client}>
      <Suspense fallback={null}>
        <WeekStrip />
      </Suspense>
      <Probe />
    </QueryClientProvider>
  )
  render(<RouterProvider router={createMemoryRouter([{ path: '*', element }], { initialEntries: [url] })} />)
  return calls
}

const plain = (s: string | null | undefined) => (s ?? '').replace(/[  ]/g, ' ')

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('WeekStrip (under the Monitoring map)', () => {
  it('lists the observed weeks with their coverage, never a national price, and marks the newest', async () => {
    const calls = mount(`/monitoring?product_key=${encodeURIComponent(NARXSTAT_KEY)}`)
    const strip = await screen.findByRole('radiogroup', { name: 'Kuzatilgan haftalar' })
    const stops = within(strip).getAllByRole('radio')
    expect(stops).toHaveLength(2)
    expect(stops[1].getAttribute('aria-checked')).toBe('true')
    expect(plain(stops[1].textContent)).toContain('14/14 hudud')
    expect(screen.getByText(/Respublika narxi hisoblanmaydi/)).toBeTruthy()
    // No region chosen: no series request.
    expect(calls.some((u) => u.pathname.endsWith('/observations/series'))).toBe(false)
  })

  it('writes the chosen week to `frame`, by click and by the keyboard', async () => {
    mount(`/monitoring?product_key=${encodeURIComponent(NARXSTAT_KEY)}`)
    const strip = await screen.findByRole('radiogroup', { name: 'Kuzatilgan haftalar' })
    fireEvent.click(within(strip).getAllByRole('radio')[0])
    expect(new URL(seen.path, 'http://localhost').searchParams.get('frame')).toBe('2026-11-16')
    fireEvent.keyDown(strip, { key: 'End' })
    expect(new URL(seen.path, 'http://localhost').searchParams.get('frame')).toBe('2026-11-23')
  })

  it('with a region chosen, shows that region’s own weekly values from its series, in the service’s unit', async () => {
    const calls = mount(`/monitoring?product_key=${encodeURIComponent(NARXSTAT_KEY)}&region=1726`)
    const strip = await screen.findByRole('radiogroup', { name: 'Kuzatilgan haftalar' })
    await vi.waitFor(() => expect(plain(within(strip).getAllByRole('radio')[1].textContent)).toContain('12 419 so‘m/kg'))
    const series = calls.find((u) => u.pathname.endsWith('/observations/series'))!
    expect(series.searchParams.get('entity_id')).toBe('narxstat:1726')
  })
})
