// @vitest-environment jsdom
// §17: React StrictMode mounts every component twice in development. A query whose function reads the AbortSignal is
// cancelled when its only observer unmounts, so each such request went out twice and the server computed both (a sync
// FastAPI handler does not stop when the client goes away). A finished run's artefacts never change: they are fetched
// once and kept, whoever unmounts meanwhile.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, waitFor } from '@testing-library/react'
import { StrictMode } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useAgents, useCalibrationRun, useCards, useCompare, useConsumerImpact, useParameters, useRunResults, useRuns } from './api'
import { BASELINE_RUN, CALIBRATION_ID, SCENARIO_RUN, stubApi } from './fixtures.test-helpers'

afterEach(() => vi.unstubAllGlobals())

function Artefacts() {
  useRuns()
  useParameters()
  useRunResults(SCENARIO_RUN, 'week')
  useRunResults(SCENARIO_RUN, 'day')
  useCompare(BASELINE_RUN, SCENARIO_RUN, 'week')
  useConsumerImpact(SCENARIO_RUN, 'total')
  useAgents(SCENARIO_RUN)
  useCards(SCENARIO_RUN)
  useCalibrationRun(CALIBRATION_ID)
  return null
}

describe('simulator reads under StrictMode (§17)', () => {
  it('requests each one once although the page mounts twice', async () => {
    const calls = stubApi()
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <StrictMode>
        <QueryClientProvider client={client}>
          <Artefacts />
        </QueryClientProvider>
      </StrictMode>,
    )
    await waitFor(() => expect(client.isFetching()).toBe(0))
    const requested = calls.map((c) => `${c.method} ${c.url.pathname.replace(/^.*\/api\/v1/, '')}${c.url.searchParams.get('freq') ? `?freq=${c.url.searchParams.get('freq')}` : ''}`)
    expect(requested.sort()).toEqual(
      [
        'GET /simulation/runs',
        'GET /simulation/parameters',
        `GET /simulation/runs/${SCENARIO_RUN}/results?freq=week`,
        `GET /simulation/runs/${SCENARIO_RUN}/results?freq=day`,
        'POST /simulation/compare',
        `GET /simulation/runs/${SCENARIO_RUN}/consumer-impact`,
        `GET /simulation/runs/${SCENARIO_RUN}/agents`,
        `GET /simulation/runs/${SCENARIO_RUN}/cards`,
        `GET /calibration/runs/${CALIBRATION_ID}`,
      ].sort(),
    )
  })
})
