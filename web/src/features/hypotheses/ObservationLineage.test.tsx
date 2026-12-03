// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import type { LineageOut } from '../shared/sourcesApi'
import { ObservationLineage } from './ObservationLineage'

afterEach(() => vi.unstubAllGlobals())

const FILE = { file_id: 'f1', name: 'uzex-monitoring-2026-11.csv', sha256: 'ab12'.padEnd(64, '0'), bytes: 4096, rows: 40, origin_ref: null }

function lineage(id: string, date: string, value: string, rawPrice: string, line: number): LineageOut {
  return {
    dataset_id: 'uzex_monitoring',
    data_class: 'observed_public',
    observation_id: id,
    table: 'obs.price_observations',
    obs_date: date,
    entity_label: 'S-014',
    product_key: 'sugar~99742f62',
    price_type: 'range_min',
    value,
    unit_label: 'so‘m/t',
    reliability_state: 'accepted',
    file: FILE,
    line,
    ingestion_runs: [{ id: 'r1', status: 'succeeded', mode: 'full', started_at: null, finished_at: '2026-12-01T06:00:00Z' }],
    raw: { sana: date, narx: rawPrice, manba: 'https://uzex.uz/home/monitoring' },
    snapshot_id: 'snp_1',
  }
}

const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })

function renderLineage(ids: string[], answers: Record<string, LineageOut | 'error'>, selectedId?: string) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const url = new URL(input, 'http://x')
      expect(url.pathname).toBe('/api/v1/sources/lineage')
      expect(url.searchParams.get('dataset_id')).toBe('uzex_monitoring')
      const id = url.searchParams.get('observation_id') ?? ''
      calls.push(id)
      const a = answers[id]
      if (a === 'error' || !a) return new Response(JSON.stringify({ title: 'Topilmadi', status: 404 }), { status: 404, headers: { 'Content-Type': 'application/problem+json' } })
      return json(a)
    }),
  )
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ObservationLineage datasetId="uzex_monitoring" observationIds={ids} selectedId={selectedId} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return calls
}

describe('ObservationLineage', () => {
  it('traces each row to its file line and sha256, in date order, and marks the selected observation', async () => {
    renderLineage(['o2', 'o1'], { o1: lineage('o1', '2026-11-10', '9800000.0000', '9800000', 12), o2: lineage('o2', '2026-11-11', '9900000.0000', '9900000', 13) }, 'o2')
    const table = await screen.findByRole('table', { name: /Manba kuzatuvlari \(2\)/ })
    await within(table).findByText('13')
    const rows = within(table).getAllByRole('row').slice(1)
    expect(rows.map((r) => within(r).getByRole('rowheader').textContent)).toEqual(['10.11.2026', '11.11.2026'])
    expect(rows[1].getAttribute("aria-current")).toBe("true")
    expect(screen.getByText(FILE.sha256)).toBeTruthy()
    expect(within(table).getAllByText('mos')).toHaveLength(2)
    expect(screen.getByText('Kuzatilgan · ochiq manba')).toBeTruthy()
  })

  it('shows a stored value that differs from its raw row instead of hiding it', async () => {
    renderLineage(['o1'], { o1: lineage('o1', '2026-11-10', '9800000.0000', '9700000', 12) })
    expect(await screen.findByText('Manba qatori mos kelmaydi')).toBeTruthy()
    expect(screen.getByText(/mos emas: xom/)).toBeTruthy()
  })

  it('reports rows whose lineage failed to load, with a retry', async () => {
    renderLineage(['o1', 'gone'], { o1: lineage('o1', '2026-11-10', '9800000.0000', '9800000', 12), gone: 'error' })
    expect(await screen.findByText('1 ta kuzatuvning manbasi yuklanmadi')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Qayta urinish' })).toBeTruthy()
  })

  it('loads lineage a page at a time', async () => {
    const ids = Array.from({ length: 25 }, (_, i) => `o${i}`)
    const answers = Object.fromEntries(ids.map((id, i) => [id, lineage(id, `2026-11-${String(i + 1).padStart(2, '0')}`, '1.0000', '1', i + 2)]))
    const calls = renderLineage(ids, answers)
    expect(await screen.findByRole('button', { name: /Yana 5 ta qator/ })).toBeTruthy()
    expect(calls).toHaveLength(20)
  })

  it('says when an evidence item has no source observations', () => {
    renderLineage([], {})
    expect(screen.getByText(/manba kuzatuviga bog‘lanmagan/)).toBeTruthy()
  })
})
