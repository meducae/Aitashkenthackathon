// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import type { ReactElement } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import type { AnalyticResult } from '../../api/generated/openapi'
import { HeroStat } from './HeroStat'
import LandingSections from './LandingSections'
import { comparisonOf, storySteps, type PublicHighlight, type PublicHighlights, type PublicRegistryCoverage, type PublicSimulationTeaser } from './publicData'

// jsdom has no canvas; the chart host renders its accessible name only.
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

afterEach(() => vi.unstubAllGlobals())

const col = (name: string, unit: string | null = null, label_uz = name) => ({ name, type: 'number', role: 'measure', label_uz, unit })

function result(partial: Partial<AnalyticResult>): AnalyticResult {
  return { kind: 'series', title_uz: '', tables: [], facts: [], source_refs: [], ...partial } as unknown as AnalyticResult
}

const fact = (name: string, value: number | string, unit: string | null = null) => ({ name, label_uz: name, value, unit, exact: true })

/** Two sellers, then a gap, then the last observed day with both, then a final day with one seller. */
const SUGAR_ROWS = [
  ['2024-03-18', '13580000', '13602999.5', 2, 2],
  ['2024-03-19', null, null, 0, 0],
  ['2024-08-02', '13260000', '13260032', 2, 2],
  ['2024-12-26', '12300000', '12300000', 1, 1],
]

const SUGAR: PublicHighlight = {
  kind: 'sugar_daily_range',
  title_uz: 'Shakar · Shakar TS-2 · 50 kg qop: kunlik minimal va maksimal narx',
  data_class: 'observed_public',
  data_class_label: 'Kuzatilgan · ochiq manba',
  period_start: '2024-03-18',
  period_end: '2024-12-26',
  source_label: 'uzex.uz',
  source_url: 'https://www.uzex.uz',
  stale: false,
  result: result({
    tables: [
      {
        name: 'series',
        columns: [col('period'), col('value_min', 'so‘m/t', 'Minimal narx'), col('value_max', 'so‘m/t', 'Maksimal narx'), col('observations'), col('entities')],
        rows: SUGAR_ROWS,
      },
    ] as unknown as AnalyticResult['tables'],
    facts: [fact('periods', 4), fact('periods_with_data', 3), fact('observations', 5)] as AnalyticResult['facts'],
  }),
}

const HEADLINE: PublicHighlight = {
  ...SUGAR,
  kind: 'headline',
  title_uz: 'Shakar · Shakar TS-2 · 50 kg qop: e’lon qilingan kunlik minimal narx o‘zgarishi',
  period_end: '2024-08-02',
  result: result({
    facts: [fact('change_pct', -2.36, '%'), fact('start_date', '2024-03-18'), fact('end_date', '2024-08-02'), fact('sellers', 2, 'sotuvchi')] as AnalyticResult['facts'],
  }),
}

const USD: PublicHighlight = {
  kind: 'usd_uzs',
  title_uz: 'AQSh dollarining rasmiy kursi (USD/UZS)',
  data_class: 'observed_public',
  data_class_label: 'Kuzatilgan · ochiq manba',
  period_start: '2024-07-08',
  period_end: '2024-07-10',
  source_label: 'cbu.uz',
  source_url: 'https://cbu.uz/uz/arkhiv-kursov-valyut/',
  stale: false,
  result: result({
    tables: [{ name: 'series', columns: [col('period'), col('value', 'so‘m / 1 USD'), col('observations')], rows: [['2024-07-08', 12603.72, 1], ['2024-07-10', 12630.03, 1]] }] as unknown as AnalyticResult['tables'],
    facts: [fact('last_value', 12630.03, 'so‘m / 1 USD'), fact('last_date', '2024-07-10')] as AnalyticResult['facts'],
  }),
}

const HIGHLIGHTS: PublicHighlights = { snapshot_id: 'snp_test', generated_at: '2026-12-02T09:00:00Z', items: [HEADLINE, SUGAR, USD] } as PublicHighlights

const COVERAGE: PublicRegistryCoverage = {
  registry_id: 'essential_goods',
  title_uz: 'Ijtimoiy ahamiyatga ega mahsulotlar',
  legal_basis: 'VMQ-716 Nizomiga 1-ilova',
  source_url: 'https://lex.uz/uz/docs/6321693',
  snapshot_id: 'snp_test',
  items: [
    { entry_id: 'e9', position: 9, name_uz: 'Shakar', coverage: 'observed', datasets: ['uzex.uz narx darajalari'], latest_observation: '2024-12-26' },
    { entry_id: 'e10', position: 10, name_uz: 'Sut (qadoqlangan)', coverage: 'not_observed', datasets: [], latest_observation: null },
  ],
} as PublicRegistryCoverage

const TEASER: PublicSimulationTeaser = {
  data_class: 'simulation_output',
  label_uz: 'Simulyatsiya natijasi — kuzatuv emas',
  run_id: 'run-1',
  scenario_label: 'Import bojining pasayishi',
  calibration_targets: ['sugar_level — uzex (2024-03-18 … 2024-12-26)'],
  result: result({
    tables: [
      {
        name: 'series',
        columns: [col('period'), col('value', 'so‘m/t', 'Ssenariy'), col('value_lo'), col('value_hi'), col('baseline', 'so‘m/t', 'Bazaviy')],
        rows: [['2024-04-01', 99000000, 98000000, 99500000, 99100000], ['2024-04-08', 99100000, 98100000, 99600000, 99200000]],
      },
    ] as unknown as AnalyticResult['tables'],
    facts: [{ name: 'consumer_cost_change', label_uz: 'Iste’molchi xarajati o‘zgarishi', value: -1.5, unit: '%', exact: false }] as AnalyticResult['facts'],
  }),
} as PublicSimulationTeaser

type Routes = { highlights?: unknown; coverage?: unknown; teaser?: unknown | null }

function stubApi({ highlights = HIGHLIGHTS, coverage = COVERAGE, teaser = null }: Routes) {
  const calls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const path = new URL(input, 'http://localhost').pathname
      calls.push(path)
      const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
      if (path === '/api/v1/public/highlights') return json(highlights)
      if (path === '/api/v1/public/registry-coverage') return json(coverage)
      if (path === '/api/v1/public/simulation-teaser') return teaser ? json(teaser) : new Response(null, { status: 204 })
      return new Response(JSON.stringify({ title: 'Not found', status: 404, code: 'not_found' }), { status: 404, headers: { 'Content-Type': 'application/problem+json' } })
    }),
  )
  return calls
}

function renderWithClient(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>)
}

describe('landing sections', () => {
  it('renders the observed ticker, story and registry from the public API, each with its class, period and source', async () => {
    const calls = stubApi({})
    renderWithClient(<LandingSections />)

    const ticker = await screen.findByRole('region', { name: 'Kuzatilgan narxlar' })
    const ticks = within(ticker).getAllByRole('listitem')
    expect(ticks).toHaveLength(2)
    expect(within(ticks[0]).getByText('Kuzatilgan · ochiq manba')).toBeTruthy()
    expect(within(ticks[0]).getByText('18.03.2024 – 26.12.2024')).toBeTruthy()
    expect(within(ticks[0]).getByRole('link', { name: 'www.uzex.uz' }).getAttribute('href')).toBe('https://www.uzex.uz')
    expect(within(ticks[0]).getByText(/1 sotuvchi/)).toBeTruthy()
    expect(within(ticks[1]).getByRole('link', { name: 'cbu.uz' })).toBeTruthy()

    const story = screen.getByRole('region', { name: /Birja narxi kunma-kun/ })
    expect(story.id).toBe('kuzatuv')
    const steps = within(story).getAllByRole('listitem')
    expect(steps.map((s) => within(s).getByRole('heading').textContent)).toEqual([
      'Kuzatuv boshlanishi',
      'Bir xil 2 sotuvchi kuzatilgan oxirgi kun',
      'Davrning oxirgi kuni',
    ])
    // The headline's own change is quoted on the beat it ends on; no percentage is computed in the browser.
    expect(within(steps[1]).getByText(/−2,36%/)).toBeTruthy()
    await within(story).findByRole('img', { name: /kunlik minimal va maksimal narx/ })

    const registry = screen.getByRole('region', { name: COVERAGE.title_uz })
    expect(within(registry).getByText('Kuzatuv yo‘q')).toBeTruthy()
    const count = within(registry).getByText((_, el) => el?.classList.contains('lp-count') ?? false)
    expect(count.textContent?.replace(/\s+/g, ' ').trim()).toBe('1 / 2 tovar kuzatilmoqda')

    // No teaser without a calibrated run (204), and nothing simulated anywhere on the page.
    await waitFor(() => expect(calls).toContain('/api/v1/public/simulation-teaser'))
    expect(screen.queryByText(/Simulyatsiya natijasi/)).toBeNull()
    expect(screen.getByRole('region', { name: 'Manbalar' })).toBeTruthy()
  })

  it('shows the simulation teaser in its own labelled section, apart from observed figures', async () => {
    stubApi({ teaser: TEASER })
    renderWithClient(<LandingSections />)

    const teaser = await screen.findByRole('region', { name: /raqamli egizagi/ })
    expect(teaser.getAttribute('data-class')).toBe('simulation_output')
    expect(within(teaser).getByRole('note').textContent).toContain('Simulyatsiya natijasi — kuzatuv emas')
    const fact = within(teaser).getByText('Iste’molchi xarajati o‘zgarishi').closest('div')!
    expect(within(fact).getByText('Simulyatsiya')).toBeTruthy()
    expect(await within(teaser).findByRole('img', { name: /^Simulyatsiya: Import bojining pasayishi/ })).toBeTruthy()

    // The observed sections never carry the simulation label or its numbers.
    for (const name of ['Kuzatilgan narxlar', /Birja narxi kunma-kun/]) {
      const region = screen.getByRole('region', { name })
      expect(region.textContent).not.toMatch(/Simulyatsiya/)
      expect(region.textContent).not.toMatch(/99\s?000\s?000/)
    }
  })

  it('renders no data section when the snapshot has no data', async () => {
    const calls = stubApi({ highlights: { ...HIGHLIGHTS, items: [] }, coverage: { ...COVERAGE, items: [] } })
    renderWithClient(<LandingSections />)
    await waitFor(() => expect(calls).toHaveLength(3))
    await screen.findByRole('region', { name: /Nima bo‘ldi/ })
    expect(screen.queryByRole('region', { name: 'Kuzatilgan narxlar' })).toBeNull()
    expect(screen.queryByRole('region', { name: /Birja narxi/ })).toBeNull()
    expect(screen.queryByRole('region', { name: COVERAGE.title_uz })).toBeNull()
    expect(screen.queryByRole('region', { name: 'Manbalar' })).toBeNull()
  })

  it('renders nothing and does not fail when the API is unavailable', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ title: 'Snapshot yo‘q', status: 503, code: 'no_snapshot' }), { status: 503, headers: { 'Content-Type': 'application/problem+json' } })))
    renderWithClient(<LandingSections />)
    await screen.findByRole('region', { name: /Nima bo‘ldi/ })
    await waitFor(() => expect(screen.queryByRole('region', { name: 'Kuzatilgan narxlar' })).toBeNull())
    expect(screen.queryByRole('region', { name: COVERAGE.title_uz })).toBeNull()
  })
})

describe('hero figure', () => {
  it('shows the headline change with its class, matched period and source link', async () => {
    stubApi({})
    renderWithClient(<HeroStat />)
    const stat = await screen.findByRole('complementary', { name: 'Kuzatilgan ma’lumotdan ko‘rsatkich' })
    expect(within(stat).getAllByText('2,36%').length).toBeGreaterThan(0)
    expect(within(stat).getByText('pasaydi')).toBeTruthy()
    expect(within(stat).getByText('Kuzatilgan · ochiq manba')).toBeTruthy()
    expect(stat.textContent).toContain('18.03.2024 – 02.08.2024')
    expect(within(stat).getByRole('link', { name: 'www.uzex.uz' }).getAttribute('href')).toBe('https://www.uzex.uz')
  })

  it('is absent without a headline item', async () => {
    const calls = stubApi({ highlights: { ...HIGHLIGHTS, items: [SUGAR] } })
    const { container } = renderWithClient(<HeroStat />)
    await waitFor(() => expect(calls).toContain('/api/v1/public/highlights'))
    await waitFor(() => expect(container.textContent).toBe(''))
  })
})

describe('story beats', () => {
  const compare = comparisonOf(HEADLINE)

  it('are the first day, the headline comparison end, and the last day outside the comparison', () => {
    expect(compare).toEqual({ start: '2024-03-18', end: '2024-08-02', sellers: 2, changePct: -2.36 })
    expect(storySteps(SUGAR.result, compare).map((s) => [s.kind, s.period, s.sellers])).toEqual([
      ['start', '2024-03-18', 2],
      ['compare_end', '2024-08-02', 2],
      ['end', '2024-12-26', 1],
    ])
  })

  it('add the comparison start when it is later than the first day, and end on it when it is the last day', () => {
    const later = { start: '2024-08-02', end: '2024-12-26', sellers: 1, changePct: null }
    expect(storySteps(SUGAR.result, later).map((s) => s.kind)).toEqual(['start', 'compare_start', 'compare_end'])
  })

  it('are the first and the last day without a headline', () => {
    expect(storySteps(SUGAR.result, null).map((s) => s.kind)).toEqual(['start', 'end'])
    expect(comparisonOf(SUGAR)).toBeNull()
  })

  it('need two observed days', () => {
    const r = result({ tables: [{ ...(SUGAR.result.tables![0] as object), rows: SUGAR_ROWS.slice(0, 2) }] as unknown as AnalyticResult['tables'] })
    expect(storySteps(r)).toEqual([])
  })
})
