// @vitest-environment jsdom
/**
 * Directive 14 §10 (narx06's live walk): a product the source publishes by district only (the narx.stat.uz fuels) is
 * never asked for region rows on /monitoring, so nothing answers 422 and logs a console error; the observation and the
 * region panel say it is at district level instead.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ObservationDatasetOut } from '../../api/generated/contracts'
import '../../design-system/testing/render'
import { NARXSTAT, NARXSTAT_KEY } from '../local/fixtures.test-helpers'
import { MarketPanels } from './MarketPanels'
import { Observation } from './Observation'

vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: () => true }) }))

// The product's own listing names only district_average, as the real one for gasoline does.
const DISTRICT_ONLY: ObservationDatasetOut = { ...NARXSTAT, price_types: NARXSTAT.price_types.filter((p) => p.geography === 'district') }

function mount() {
  const calls: URL[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const u = new URL(input, 'http://localhost')
      calls.push(u)
      const body = u.pathname.endsWith('/observations/datasets') ? (u.searchParams.has('product_id') ? [DISTRICT_ONLY] : [NARXSTAT]) : {}
      return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const element = (
    <QueryClientProvider client={client}>
      <Observation />
      <MarketPanels productKey={NARXSTAT_KEY} onProductChange={() => {}} />
    </QueryClientProvider>
  )
  render(<RouterProvider router={createMemoryRouter([{ path: '*', element }], { initialEntries: [`/monitoring?product_key=${encodeURIComponent(NARXSTAT_KEY)}`] })} />)
  return calls
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('Monitoring with a product published by district only', () => {
  it('asks no region rows and says the product is at district level', async () => {
    const calls = mount()
    expect(await screen.findByText('Faqat tuman darajasida')).toBeTruthy()
    expect(screen.getByText(/· faqat tuman darajasida/)).toBeTruthy()
    expect(calls.some((u) => u.pathname.endsWith('/observations/regions'))).toBe(false)
  })
})
