// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { DATASETS } from '../uzex/fixtures.test-helpers'
import { ExchangeMovers } from './ExchangeMovers'

const dataset = DATASETS[0]

const row = (over: Record<string, unknown> = {}) => ({
  series_key: 's1',
  entity_id: 'E1',
  entity_label: 'TRIMARD BIZNES МЧЖ',
  product_key: 'lpg~a0f4aa87',
  product_label: 'Suyultirilgan gaz · shartnoma 424896',
  price_type: 'range_max',
  price_type_label: 'Maksimal narx',
  unit_label: 'lot narxi, birlik e’lon qilinmagan',
  contract_ids: ['424896'],
  from_date: '2026-12-01',
  to_date: '2026-12-02',
  from_price: '11525000',
  to_price: '15550999',
  pct: 34.93,
  ...over,
})

const movers = (over: Record<string, unknown> = {}) => ({
  dataset_id: dataset.dataset_id,
  data_class: 'observed_public',
  as_of: '2026-12-02',
  scope: 'all',
  scope_label: 'Barcha birja shartnomalari',
  scope_basis: 'Joriy oynadagi barcha shartnomalar',
  window: { from_date: '2026-12-01', to_date: '2026-12-02', basis: 'Oxirgi ikki savdo kuni' },
  ranked: 120,
  left_out: 157,
  guarded: 1,
  rises: [row()],
  falls: [row({ series_key: 's2', entity_label: 'INTERNEFT', pct: -4.98, from_price: '400000', to_price: '380080' })],
  ...over,
})

function renderWith(body: unknown) {
  const calls: URL[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      calls.push(new URL(input, 'http://localhost'))
      return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ExchangeMovers dataset={dataset} demo={false} scope="social_basket" />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return calls
}

const plain = (s: string | null) => (s ?? '').replace(/[\u00a0\u202f]/g, ' ')

afterEach(() => vi.unstubAllGlobals())

describe('Exchange movers', () => {
  it('states the one window and what was left out, and every row its seller, contract, price type, unit and change', async () => {
    const calls = renderWith(movers())
    const section = await screen.findByRole('region', { name: 'Birja shartnomalari: eng katta o‘zgarishlar' })
    const note = plain((await within(section).findByText(/Oxirgi ikki savdo kuni/)).textContent)
    expect(note).toContain('01.12.2026–02.12.2026 · 120 ta qator solishtirildi')
    expect(note).toContain('157 tasida ikki kunning biri yo‘q')
    expect(note).toContain('1 tasi sifat nazorati sababli chiqarildi')
    const rise = within(section).getByRole('link', { name: 'TRIMARD BIZNES МЧЖ' }).closest('li')!
    const text = plain(rise.textContent)
    expect(text.match(/424896/g)).toHaveLength(1)
    expect(text).toContain('Maksimal narx')
    expect(text).toContain('11 525 000 → 15 550 999 lot narxi, birlik e’lon qilinmagan')
    expect(text).toContain('+34,93%')
    expect(within(rise).getByRole('link').getAttribute('href')).toMatch(/^\/uzex\/E1\?.*price_type=range_max/)
    expect(Object.fromEntries(calls[0].searchParams)).toEqual({ dataset_id: dataset.dataset_id, scope: 'social_basket', limit: '5' })
  })

  it('ranks nothing without two trading days, and says so', async () => {
    renderWith(movers({ window: { from_date: null, to_date: null, basis: 'Oxirgi ikki savdo kuni' }, rises: [], falls: [] }))
    expect(await screen.findByText(/Ikki savdo kuni topilmadi/)).toBeTruthy()
  })
})
