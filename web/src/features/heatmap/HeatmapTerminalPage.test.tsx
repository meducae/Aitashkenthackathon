// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { beforeAll, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import HeatmapTerminalPage from './HeatmapTerminalPage'

vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: () => true }) }))
// Each panel is tested in its own area; here they must sit in their slots.
vi.mock('../intl/TerminalMarketHeatmap', () => ({ default: () => <p>Issiqlik paneli</p> }))
vi.mock('../local/spatial/TerminalMapPanel', () => ({ default: () => <p>Xarita paneli</p> }))
vi.mock('../ticker/TopMovers', () => ({ default: () => <p>O‘zgarganlar paneli</p> }))
vi.mock('../terminal/CompactWatch', () => ({ default: () => <p>Ixcham kuzatuv paneli</p> }))

beforeAll(() => installLayoutStubs())

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <HeatmapTerminalPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('Heatmap mode (/issiqlik)', () => {
  it('shows the compact market watch, the heatmap and the movers, and keeps the map folded until a product is chosen', async () => {
    renderAt('/issiqlik')
    expect(await screen.findByText('Ixcham kuzatuv paneli')).toBeTruthy()
    expect(await screen.findByText('Issiqlik paneli')).toBeTruthy()
    expect(await screen.findByText('O‘zgarganlar paneli')).toBeTruthy()
    expect((await screen.findByText('Xarita paneli')).closest('[hidden]')).not.toBeNull()
    expect(screen.getByText('mahsulot tanlanmagan')).toBeTruthy()
  })

  it('opens the map once the state names a product', async () => {
    renderAt('/issiqlik?product_key=sugar~25740219&dataset_id=narxstat_weekly')
    expect((await screen.findByText('Xarita paneli')).closest('[hidden]')).toBeNull()
    expect(screen.queryByText('mahsulot tanlanmagan')).toBeNull()
  })
})
