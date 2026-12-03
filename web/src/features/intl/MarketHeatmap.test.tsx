// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import retailJson from '../sources/fixtures/market-watch.retail.json'
import type { MarketWatchOut } from '../ticker/types'
import MarketHeatmap from './MarketHeatmap'
import { direction, firstChange, heatStep, oneRowPerProduct } from './model'

const getJson = vi.hoisted(() => vi.fn())
vi.mock('../../api/client', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../api/client')>()),
  getJson,
}))

const retail = retailJson as unknown as MarketWatchOut

afterEach(() => {
  cleanup()
  getJson.mockReset()
})

describe('MarketHeatmap', () => {
  it('one equal tile per product, coloured by its change, linking to /grafik with the product selected', async () => {
    getJson.mockResolvedValue(retail)
    const router = createMemoryRouter([{ path: '/monitoring', element: <MarketHeatmap /> }], {
      initialEntries: ['/monitoring'],
    })
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <RouterProvider router={router} />
      </QueryClientProvider>,
    )
    const tiles = oneRowPerProduct(retail.groups[0].rows)
    const links = await screen.findAllByRole('link')
    expect(links).toHaveLength(tiles.length)
    const maxAbs = Math.max(0, ...tiles.map((r) => Math.abs(firstChange(r)?.pct ?? 0)))
    tiles.forEach((row, i) => {
      const change = firstChange(row)
      expect(links[i].getAttribute('data-direction')).toBe(change ? direction(change.pct) : 'flat')
      expect(links[i].getAttribute('data-step')).toBe(String(change ? heatStep(change.pct, maxAbs) : 0))
      const href = new URL(links[i].getAttribute('href') ?? '', 'http://x')
      expect(href.pathname).toBe('/grafik')
      expect(href.searchParams.get('product_key')).toBe(row.product_key)
      expect(href.searchParams.get('dataset_id')).toBe(row.dataset_id)
    })
    expect(tiles.some((r) => firstChange(r) !== null)).toBe(true) // the fixture exercises the colours
  })

  it('scales colour steps to the largest change shown, with no change neutral', () => {
    expect([heatStep(0, 5), heatStep(5, 5), heatStep(-1, 4), heatStep(2, 0)]).toEqual([0, 4, 1, 0])
  })
})
