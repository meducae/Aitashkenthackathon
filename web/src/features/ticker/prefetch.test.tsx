// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { prefetchMarketWatch, TICKER_REGISTRY, useMarketWatch } from './api'

afterEach(() => vi.unstubAllGlobals())

function Probe() {
  const q = useMarketWatch({ registry: TICKER_REGISTRY })
  return <p>{q.data ? 'bor' : 'yo‘q'}</p>
}

describe('prefetchMarketWatch (review R3)', () => {
  it('fills the very entry the first screen reads, so the page does not ask again', async () => {
    const calls: URL[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: string) => {
        calls.push(new URL(input, 'http://localhost'))
        return new Response(JSON.stringify({ groups: [] }), { status: 200, headers: { 'Content-Type': 'application/json' } })
      }),
    )
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    await prefetchMarketWatch(client)
    expect(calls).toHaveLength(1)
    expect(calls[0].pathname).toBe('/api/v1/observations/market-watch')
    expect(calls[0].searchParams.get('registry')).toBe('essential_goods')
    render(
      <QueryClientProvider client={client}>
        <Probe />
      </QueryClientProvider>,
    )
    await waitFor(() => expect(screen.getByText('bor')).toBeTruthy())
    expect(calls).toHaveLength(1)
  })
})
