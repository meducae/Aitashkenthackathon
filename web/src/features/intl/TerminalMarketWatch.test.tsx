// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import retailJson from '../sources/fixtures/market-watch.retail.json'
import type { MarketWatchOut } from '../ticker/types'
import { setTerminalHover } from '../../workspace/terminal'
import TerminalMarketWatch from './TerminalMarketWatch'

const getJson = vi.hoisted(() => vi.fn())
vi.mock('../../api/client', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../api/client')>()),
  getJson,
}))

const retail = retailJson as unknown as MarketWatchOut
const first = retail.groups[0].rows[0]

function mount(url: string) {
  getJson.mockResolvedValue(retail)
  const router = createMemoryRouter([{ path: '/grafik', element: <TerminalMarketWatch /> }], { initialEntries: [url] })
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return router
}

/** The first row of a product (the fixture has one row per region and dataset). */
const rowOf = (label: string) => screen.getAllByRole('button', { name: label })[0].closest('tr') as HTMLElement
const firstButton = async (label: string) => (await screen.findAllByRole('button', { name: label }))[0]

afterEach(() => {
  cleanup()
  getJson.mockReset()
  setTerminalHover(null)
})

describe('TerminalMarketWatch (11.SYNC)', () => {
  it('a row click writes the selection to the terminal state, and the selected row is highlighted', async () => {
    const router = mount('/grafik?origin=observed')
    fireEvent.click(await firstButton(first.product_label))
    const params = new URLSearchParams(router.state.location.search)
    expect(params.get('product_key')).toBe(first.product_key)
    expect(params.get('product_id')).toBe(first.product_id)
    expect(params.get('dataset_id')).toBe(first.dataset_id)
    expect(params.get('market')).toBe('retail')
    await firstButton(first.product_label)
    expect(rowOf(first.product_label).getAttribute('aria-current')).toBe('true')
    expect(router.state.historyAction).toBe('PUSH') // Back restores the previous selection
  })

  it('follows a selection made elsewhere and sends the terminal market, region and origin to the read model', async () => {
    mount(`/grafik?product_key=${encodeURIComponent(first.product_key)}&market=retail&region=1726&origin=observed`)
    await firstButton(first.product_label)
    expect(rowOf(first.product_label).getAttribute('aria-current')).toBe('true')
    expect(screen.queryByText(/Tovar tanlanmagan/)).toBeNull()
    expect(getJson).toHaveBeenCalledWith(
      '/api/v1/observations/market-watch',
      expect.objectContaining({ market: 'retail', region: '1726', origin: 'observed', registry: 'essential_goods' }),
    )
  })

  it('states its snapshot and computation date in Uzbek, never the method’s internal id', async () => {
    mount('/grafik')
    const foot = await screen.findByText(new RegExp(`Joriy snapshot ${retail.snapshot_id}`))
    expect(foot.textContent).toContain('hisoblangan')
    expect(foot.textContent).not.toContain(retail.method.method_id)
  })

  it('shows a labelled hint while nothing is selected, and highlights a product hovered in another view', async () => {
    mount('/grafik')
    await firstButton(first.product_label)
    expect(screen.getByText(/Tovar tanlanmagan/)).toBeTruthy()
    act(() => setTerminalHover({ source: 'chart', product_key: first.product_key }))
    expect(rowOf(first.product_label).className).toMatch(/hovered/)
    const group = screen.getByRole('region', { name: retail.groups[0].label })
    expect(within(group).getAllByRole('row').length).toBe(retail.groups[0].rows.length + 1)
  })
})
