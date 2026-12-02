// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import { stubApi } from './fixtures.test-helpers'
import recordedDatasets from './fixtures/observation-datasets.json'
import PriceScenarioPage from './PriceScenarioPage'

vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => p === 'market.read' }) }))
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

beforeAll(() => installLayoutStubs())
afterEach(() => vi.unstubAllGlobals())

function renderPage(path = '/simulyator/bir-oylik') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/simulyator/bir-oylik" element={<PriceScenarioPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

// GET /observations/datasets as recorded (fixtures/observation-datasets.json): district weekly and city monthly
// aggregates only, no per-seller daily prices.
const datasetsOnly = stubApi.bind(null, ({ url }) =>
  url.pathname === '/api/v1/observations/datasets' ? { body: recordedDatasets } : undefined,
)

describe('PriceScenarioPage without a per-seller daily dataset (recorded inventory)', () => {
  it('explains what the scenario needs and computes nothing', async () => {
    const calls = datasetsOnly()
    renderPage()
    expect(await screen.findByRole('heading', { level: 2, name: 'Sotuvchi kesimidagi kunlik narxlar to‘plami yo‘q' })).toBeTruthy()
    expect(screen.getByText(/uzex\.uz ning ochiq to‘rt haftalik oynasi yoki yuklangan CSV kuzatuvlari/)).toBeTruthy()
    expect(screen.getByText(/Sun’iy sinov to‘plami faqat sintetik baholash rejimida ko‘rinadi/)).toBeTruthy()
    expect(screen.getByRole('heading', { level: 1, name: 'Bir oylik narx ssenariysi' })).toBeTruthy()
    expect(calls.some((c) => c.url.pathname.endsWith('/simulation/price-scenario'))).toBe(false)
  })

  it('turns synthetic evaluation mode on through the URL switch and still invents nothing', async () => {
    const calls = datasetsOnly()
    renderPage()
    const toggle = await screen.findByRole('switch', { name: /Sintetik baholash rejimi/ })
    fireEvent.click(toggle)
    expect(await screen.findByText(/na kuzatilgan, na sun’iy sinov to‘plami bor/)).toBeTruthy()
    expect((screen.getByRole('switch', { name: /Sintetik baholash rejimi/ }) as HTMLInputElement).checked).toBe(true)
    expect(calls.some((c) => c.url.pathname.endsWith('/simulation/price-scenario'))).toBe(false)
  })

  it('says the inventory failed instead of showing an empty state', async () => {
    stubApi(() => ({ status: 503, body: { title: 'Xizmat vaqtincha mavjud emas', status: 503 } }))
    renderPage()
    expect(await screen.findByText('Kuzatuv to‘plamlari yuklanmadi')).toBeTruthy()
    expect(screen.queryByText('Sotuvchi kesimidagi kunlik narxlar to‘plami yo‘q')).toBeNull()
  })
})
