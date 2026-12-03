// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { EvaluationPanel } from './EvaluationPanel'
import { REC, recorded, stubApi } from './fixtures.test-helpers'

afterEach(() => vi.unstubAllGlobals())

// The recorded evaluation: daily surveillance on a scenario without hidden coordination (targets 0 on both sides).
const recordedEval = REC.evaluations.items[0]
const scenarioId = (recordedEval.params as { scenario_id: string }).scenario_id

function renderPanel(scenario = scenarioId) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/simulyator']}>
        <EvaluationPanel scenarioId={scenario} canRun={false} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('EvaluationPanel', () => {
  it('never shows a 0 % precision for a scenario without hidden coordination: not measurable, with its false cards', async () => {
    stubApi()
    renderPanel()
    const table = await screen.findByRole('table')
    const text = table.textContent ?? ''
    // precision@5, recall@20, event precision and recall, and the delay: not measurable, never «0% (0/…)»
    expect(text.match(/o‘lchanmaydi/g)?.length).toBeGreaterThanOrEqual(5)
    expect(text).not.toMatch(/(^|[^\d])0\s?% \(0\//)
    expect(screen.getByText(/maqsadlar 0\): aniqlik, qamrov va kechikish o‘lchanmaydi/)).toBeTruthy()
    expect(within(table).getByRole('columnheader', { name: 'Yashirin maqsadlar' })).toBeTruthy()
    // The scenario's own false cards, all of them and those under the common shock (882 of 1 621 in the recording).
    expect(text).toMatch(/100\s?% \(1\s?621\/1\s?621\)/)
    expect(text).toMatch(/54\s?% \(882\/1\s?621\)/)
  })

  it('opens the newest stored evaluation from a scenario that has none, on its detectors tab', async () => {
    stubApi()
    renderPanel('01a00000-0000-7000-8000-00000000abcd')
    expect(await screen.findByText('Bu ssenariy uchun detektor baholashi hali yo‘q.')).toBeTruthy()
    const link = screen.getByRole('link', { name: /^Oxirgi saqlangan detektor baholashini ochish \(sintetik, / })
    const url = new URL(link.getAttribute('href')!, 'http://localhost')
    expect(url.pathname).toBe('/simulyator')
    expect(url.searchParams.get('run')).toBe(String(recordedEval.run_ids[0]))
    expect(url.searchParams.get('tab')).toBe('detectors')
  })

  it('notes the Aniqlik@5 ceiling the evaluation itself sets: one target a sample caps it at 20 %', async () => {
    const oneEach = structuredClone(recordedEval) as typeof recordedEval
    const scenario = (oneEach.metrics as { by_value: { scenario: Record<string, unknown> }[] }).by_value[0].scenario
    scenario.samples = 15
    scenario.targets = 15
    scenario.precision_at_5 = { value: 0.2, numerator: 15, denominator: 75 }
    stubApi((call) =>
      call.url.pathname.endsWith('/detector-evaluations') ? { body: { ...REC.evaluations, items: [oneEach] } } : recorded(call),
    )
    renderPanel()
    expect(await screen.findByText(/^Aniqlik@5: har namunada 1 maqsad: eng ko‘pi 20\s?%\.$/)).toBeTruthy()
  })

  it('shows the measured precision when the scenario hides coordination', async () => {
    const withTargets = structuredClone(recordedEval) as typeof recordedEval
    const scenario = (withTargets.metrics as { by_value: { scenario: Record<string, unknown> }[] }).by_value[0].scenario
    scenario.targets = 4
    scenario.precision_at_5 = { value: 0.6, numerator: 3, denominator: 5 }
    stubApi((call) =>
      call.url.pathname.endsWith('/detector-evaluations') ? { body: { ...REC.evaluations, items: [withTargets] } } : recorded(call),
    )
    renderPanel()
    const table = await screen.findByRole('table')
    expect(table.textContent).toMatch(/60\s?% \(3\/5\)/)
    expect(table.textContent).not.toMatch(/o‘lchanmaydi/)
    expect(screen.queryByText(/aniqlik, qamrov va kechikish o‘lchanmaydi/)).toBeNull()
  })
})
