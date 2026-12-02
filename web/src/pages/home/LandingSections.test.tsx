// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { ReactElement } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import type { AnalyticResult } from '../../api/generated/openapi'
import * as content from '../../content'
import { SiteFooter, SiteHeader } from '../../components/SiteChrome'
import { HeroStat } from './HeroStat'
import LandingSections from './LandingSections'
import {
  comparisonOf,
  formatSpan,
  storySteps,
  type PublicEvidence,
  type PublicHighlight,
  type PublicHighlights,
  type PublicRegistryCoverage,
  type PublicSimulationTeaser,
} from './publicData'

// jsdom has no canvas; the chart host renders its accessible name only.
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

afterEach(() => {
  vi.unstubAllGlobals()
  window.history.replaceState(null, '', '/')
})

const col = (name: string, unit: string | null = null, label_uz = name) => ({ name, type: 'number', role: 'measure', label_uz, unit })

function result(partial: Partial<AnalyticResult>): AnalyticResult {
  return { kind: 'series', title_uz: '', tables: [], facts: [], source_refs: [], ...partial } as unknown as AnalyticResult
}

const fact = (name: string, value: number | string, unit: string | null = null) => ({ name, label_uz: name, value, unit, exact: true })
const facts = (...f: ReturnType<typeof fact>[]) => f as AnalyticResult['facts']
const limits = (...l: string[]) => ({ eligible_observations: 0, coverage: {}, limitations: l }) as unknown as AnalyticResult['quality']

const OBSERVED = { data_class: 'observed_public', data_class_label: 'Kuzatilgan · ochiq manba' } as const
const WEEKS = [['2026-10-26', '11895000'], ['2026-11-02', '11920000'], ['2026-11-09', '11920000'], ['2026-11-16', '11920000']]
const weekly = (rows: string[][]) =>
  [{ name: 'series', columns: [col('period'), col('value'), col('observations')], rows: rows.map(([p, v]) => [p, v, 1]) }] as unknown as AnalyticResult['tables']

/** The real hero of snp_20261202T122955_35ed57: sugar's weekly quote, +0,21% over the four open weeks. */
const HEADLINE: PublicHighlight = {
  ...OBSERVED,
  kind: 'headline',
  title_uz: 'Shakar (TS-2 toifali): so‘nggi 4 haftalik birja kotirovkasi o‘zgarishi',
  period_start: '2026-10-26',
  period_end: '2026-11-16',
  source_label: 'uzex.uz',
  source_url: 'https://www.uzex.uz',
  number_id: 'uzex.wq4w.sugar~3d8a3875',
  shown: '+0,21%',
  as_of: '2026-11-16',
  stale: false,
  expected_cadence: 'P7D',
  result: result({
    tables: weekly(WEEKS),
    facts: facts(fact('number', 0.2102, '%'), fact('shown', '+0,21%'), fact('start_value', '11895000.0000'), fact('start_date', '2026-10-19'), fact('end_value', '11920000.0000'), fact('end_date', '2026-11-16')),
    quality: limits('Birja kotirovkasi mahsulot darajasida. Chakana narx emas.', 'Jadval narx birligini ko‘rsatmaydi.'),
  }),
}

const FLOUR: PublicHighlight = {
  ...HEADLINE,
  kind: 'exchange_quote',
  title_uz: 'Bug‘doy uni 1 nav',
  number_id: 'uzex.wq4w.flour~0e2dd409',
  shown: '−2,57%',
  result: result({
    tables: weekly([['2026-10-26', '4125876.50'], ['2026-11-02', '4022194.34'], ['2026-11-09', '3997080.30'], ['2026-11-16', '4019872.02']]),
    facts: facts(fact('number', -2.57, '%'), fact('end_value', '4019872.0200'), fact('end_date', '2026-11-16')),
    quality: limits('Birja kotirovkasi mahsulot darajasida. Chakana narx emas.'),
  }),
}

/** A quote whose last publication is old: shown with its date and the word "Eskirgan", never as current. */
const OLD_QUOTE: PublicHighlight = {
  ...FLOUR,
  title_uz: 'Guruch',
  number_id: 'uzex.wq4w.rice~00000001',
  shown: '+1,10%',
  period_start: '2026-08-17',
  period_end: '2026-09-07',
  as_of: '2026-09-07',
  stale: true,
}

const RATE: PublicHighlight = {
  ...OBSERVED,
  kind: 'cbu_base_rate',
  title_uz: 'Markaziy bankning asosiy stavkasi',
  period_start: '2025-01-01',
  period_end: '2026-11-23',
  source_label: 'cbu.uz',
  source_url: 'https://cbu.uz/uz/monetary-policy/refinancing-rate/',
  number_id: 'cbu.base_rate',
  shown: '14%',
  as_of: '2026-11-23',
  stale: false,
  result: result({
    tables: [{ name: 'series', columns: [col('period'), col('value', '%')], rows: [['2025-01-01', 13.5], ['2025-04-01', 14], ['2026-11-01', 14]] }] as unknown as AnalyticResult['tables'],
    facts: facts(
      fact('value_value', '14.0', '%'),
      fact('value_date', '2025-03-24'),
      fact('swing_window_days', 30, 'kun'),
      fact('swing_comparison', '>='),
      fact('swing_clause', '3-band'),
      fact('swing_definition', 'narxlarning o‘ttiz kun ichida Markaziy bankning asosiy stavkasiga teng yoki undan yuqori darajada o‘sishi'),
      fact('swing_source_url', 'https://lex.uz/uz/docs/6321693'),
    ),
    quality: limits('Stavka cbu.uz rasmiy jadvalining saqlangan nusxasidan.'),
  }),
}

/** An older server may still send a stale official rate: the page must not show it. */
const OLD_USD: PublicHighlight = {
  ...OBSERVED,
  kind: 'usd_uzs',
  title_uz: 'AQSh dollarining rasmiy kursi (USD/UZS)',
  period_start: '2024-07-10',
  period_end: '2024-07-10',
  source_label: 'cbu.uz',
  source_url: 'https://cbu.uz/uz/arkhiv-kursov-valyut/',
  number_id: 'cbu.usd_uzs',
  shown: '12 630,03 so‘m',
  as_of: '2024-07-10',
  stale: true,
  result: result({}),
}

/** Two sellers, then a gap, then the last observed day with both, then a final day with one seller. */
const SUGAR_ROWS = [
  ['2026-11-04', '13580000', '13602999.5', 2, 2],
  ['2026-11-05', null, null, 0, 0],
  ['2026-11-18', '13260000', '13260032', 2, 2],
  ['2026-11-27', '12300000', '12300000', 1, 1],
]

/** Daily monitoring history, served only inside the source's open window, with its own comparison facts. */
const SUGAR: PublicHighlight = {
  ...OBSERVED,
  kind: 'sugar_daily_range',
  title_uz: 'Shakar · Shakar TS-2 · 50 kg qop: kunlik minimal va maksimal narx',
  period_start: '2026-11-04',
  period_end: '2026-11-27',
  source_label: 'uzex.uz',
  source_url: 'https://www.uzex.uz',
  as_of: '2026-11-27',
  stale: true,
  result: result({
    tables: [
      {
        name: 'series',
        columns: [col('period'), col('value_min', 'so‘m/t', 'Minimal narx'), col('value_max', 'so‘m/t', 'Maksimal narx'), col('observations'), col('entities')],
        rows: SUGAR_ROWS,
      },
    ] as unknown as AnalyticResult['tables'],
    facts: facts(fact('change_pct', -2.36, '%'), fact('start_date', '2026-11-04'), fact('end_date', '2026-11-18'), fact('sellers', 2, 'sotuvchi'), fact('periods', 4), fact('periods_with_data', 3), fact('observations', 5)),
  }),
}

const HIGHLIGHTS = {
  snapshot_id: 'snp_test',
  generated_at: '2026-12-02T09:00:00Z',
  freshness_date: '2026-12-02',
  items: [HEADLINE, FLOUR, OLD_QUOTE, RATE, OLD_USD],
} as PublicHighlights

const EVIDENCE: Record<string, PublicEvidence> = {
  [HEADLINE.number_id!]: {
    number_id: HEADLINE.number_id!,
    title_uz: HEADLINE.title_uz,
    snapshot_id: 'snp_test',
    computed_at: '2026-12-02T09:00:00Z',
    data_class: 'observed_public',
    value: '0.21017234131988230348886086',
    shown: '+0,21%',
    precision: 2,
    unit: '%',
    formula: '100 × (P_oxirgi / P_boshlang‘ich − 1)',
    method_id: 'public.weekly_quote_change',
    method_version: '1.0',
    window_start: '2026-10-26',
    window_end: '2026-11-16',
    as_of: '2026-11-16',
    stale: false,
    sources: [
      { file_sha256: 'a'.repeat(64), file_name: 'weekly_quotes_900_1.html', bytes: 52011, url: 'https://uzex.uz/WeeklyQuotes?importId=900', retrieved_at: '2026-12-02T07:00:00Z', source_label: 'uzex.uz' },
      { file_sha256: 'b'.repeat(64), file_name: 'weekly_quotes_903_1.html', bytes: 50120, url: 'https://uzex.uz/WeeklyQuotes?importId=903', retrieved_at: '2026-12-02T07:00:00Z', source_label: 'uzex.uz' },
    ],
    rows: [
      { role: 'start', observation_id: 'o1', obs_date: '2026-10-19', label: 'Shakar (TS-2 toifali)', value: '11895000.0000', unit: '', file_sha256: 'a'.repeat(64), url: 'https://uzex.uz/WeeklyQuotes?importId=900', line: 84 },
      { role: 'end', observation_id: 'o2', obs_date: '2026-11-16', label: 'Shakar (TS-2 toifali)', value: '11920000.0000', unit: '', file_sha256: 'b'.repeat(64), url: 'https://uzex.uz/WeeklyQuotes?importId=903', line: 63 },
    ],
    limitations: ['Birja kotirovkasi mahsulot darajasida. Chakana narx emas.'],
    verify_command: 'xray verify uzex.wq4w.sugar~3d8a3875',
  },
}
EVIDENCE[RATE.number_id!] = {
  ...EVIDENCE[HEADLINE.number_id!],
  number_id: 'cbu.base_rate',
  title_uz: 'Markaziy bankning asosiy stavkasi',
  value: '14.0',
  shown: '14%',
  precision: 0,
  formula: 'Oxirgi kunda amal qilgan qaror qiymati',
  method_id: 'public.base_rate',
  window_start: '2025-03-24',
  window_end: '2026-11-23',
  as_of: '2026-11-23',
  sources: [{ file_sha256: 'c'.repeat(64), file_name: 'cbu-base-rate.xlsx', bytes: 9000, url: 'https://cbu.uz/', retrieved_at: '2026-11-30T07:00:00Z', source_label: 'cbu.uz' }],
  rows: [{ role: 'value', observation_id: 'cbu_base_rate:2025-03-24', obs_date: '2025-03-24', label: 'Markaziy bankning asosiy stavkasi', value: '14.0', unit: '%', file_sha256: 'c'.repeat(64), url: 'https://cbu.uz/', line: 2 }],
  verify_command: 'xray verify cbu.base_rate',
}

const COVERAGE: PublicRegistryCoverage = {
  registry_id: 'essential_goods',
  title_uz: 'Ijtimoiy ahamiyatga ega mahsulotlar',
  legal_basis: 'VMQ-716 Nizomiga 1-ilova',
  source_url: 'https://lex.uz/uz/docs/6321693',
  snapshot_id: 'snp_test',
  items: [
    { entry_id: 'e9', position: 9, name_uz: 'Shakar', coverage: 'observed', datasets: ['uzex.uz haftalik kotirovkalari'], latest_observation: '2026-11-16' },
    { entry_id: 'e10', position: 10, name_uz: 'Sut (qadoqlangan)', coverage: 'not_observed', datasets: [], latest_observation: null },
  ],
} as PublicRegistryCoverage

const TEASER: PublicSimulationTeaser = {
  data_class: 'simulation_output',
  label_uz: 'Simulyatsiya natijasi — kuzatuv emas',
  run_id: 'run-1',
  scenario_label: 'Import bojining pasayishi',
  calibration_targets: ['sugar_level — uzex (2026-10-26 … 2026-11-16)'],
  result: result({
    tables: [
      {
        name: 'series',
        columns: [col('period'), col('value', 'so‘m/t', 'Ssenariy'), col('value_lo'), col('value_hi'), col('baseline', 'so‘m/t', 'Bazaviy')],
        rows: [['2026-11-02', 99000000, 98000000, 99500000, 99100000], ['2026-11-09', 99100000, 98100000, 99600000, 99200000]],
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
      const path = decodeURIComponent(new URL(input, 'http://localhost').pathname)
      calls.push(path)
      const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
      if (path === '/api/v1/public/highlights') return json(highlights)
      if (path === '/api/v1/public/registry-coverage') return json(coverage)
      if (path === '/api/v1/public/simulation-teaser') return teaser ? json(teaser) : new Response(null, { status: 204 })
      const evidence = path.match(/^\/api\/v1\/public\/evidence\/([^/]+)$/)
      if (evidence && EVIDENCE[evidence[1]]) return json(EVIDENCE[evidence[1]])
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
  it('shows the current numbers as the API printed them, each with its date, source, evidence link and limitations', async () => {
    stubApi({})
    renderWithClient(<LandingSections />)

    const ticker = await screen.findByRole('region', { name: 'Joriy ko‘rsatkichlar' })
    expect(ticker.id).toBe('kuzatuv')
    expect(ticker.textContent).toContain('Ma’lumotlar holati: 02.12.2026')
    const ticks = within(ticker).getAllByRole('listitem').filter((li) => li.classList.contains('lp-tick'))
    // The headline is the hero's; the stale official rate is not shown at all.
    expect(ticks.map((t) => t.querySelector('.lp-tick__name')?.textContent)).toEqual(['Bug‘doy uni 1 nav', 'Guruch', 'Markaziy bankning asosiy stavkasi'])
    expect(ticker.textContent).not.toMatch(/USD|12 630/)

    const [flour, rice, rate] = ticks
    expect(within(flour).getByText('−2,57%')).toBeTruthy()
    expect(flour.textContent).toContain('holati: 16.11.2026')
    expect(flour.textContent).toContain('Haftalar: 26.10–16.11.2026')
    expect(within(flour).getByRole('link', { name: 'www.uzex.uz' }).getAttribute('href')).toBe('https://www.uzex.uz')
    expect(within(flour).getByRole('link', { name: 'Isbot' }).getAttribute('href')).toBe('#isbot:uzex.wq4w.flour~0e2dd409')
    expect(within(flour).getByText('Cheklovlar va izoh').closest('details')?.textContent).toContain('Chakana narx emas')

    // A stale quote says so in words, with its date, and never as "holati" alone.
    expect(rice.dataset.stale).toBe('true')
    expect(within(rice).getByText(/Eskirgan · holati: 07\.09\.2026/)).toBeTruthy()

    // The base rate with the sharp-swing threshold it sets (Nizom, from the regulatory facts).
    expect(within(rate).getByText('14%')).toBeTruthy()
    expect(rate.textContent).toContain('24.03.2025 dan amal qiladi')
    expect(rate.textContent).toContain('Keskin narx tebranishi: 30 kun ichida o‘sish ≥ 14%.')
    expect(within(rate).getByRole('link', { name: '3-band' }).getAttribute('href')).toBe('https://lex.uz/uz/docs/6321693')
    expect(rate.querySelector('blockquote')?.textContent).toContain('asosiy stavkasiga teng yoki undan yuqori')

    expect(screen.getByRole('region', { name: 'Manbalar' })).toBeTruthy()
    // The monitoring history is not served (outside the open window), so there is no story.
    expect(screen.queryByRole('region', { name: /Birja narxi kunma-kun/ })).toBeNull()
  })

  it('proves the selected number: rows with line numbers, files with sha256, formula, pack and verify command', async () => {
    const calls = stubApi({})
    renderWithClient(<LandingSections />)

    const proof = await screen.findByRole('region', { name: 'Har bir raqamni o‘zingiz tekshiring' })
    expect(proof.id).toBe('isbot')
    const picks = within(proof).getAllByRole('button')
    expect(picks.map((b) => b.textContent)).toEqual([
      'Shakar (TS-2 toifali)+0,21%',
      'Bug‘doy uni 1 nav−2,57%',
      'Guruch+1,10%',
      'Markaziy bankning asosiy stavkasi14%',
    ])
    expect(picks[0].getAttribute('aria-pressed')).toBe('true')

    const card = await within(proof).findByRole('article')
    expect(within(card).getByText('100 × (P_oxirgi / P_boshlang‘ich − 1)')).toBeTruthy()
    expect(card.textContent).toContain('Joriy · holati: 16.11.2026')
    const rows = within(card).getAllByRole('row').slice(1)
    expect(rows.map((r) => [...r.querySelectorAll('td')].map((td) => td.textContent))).toEqual([
      ['Boshlang‘ich', '19.10.2026', 'Shakar (TS-2 toifali)', '11895000.0000', '1-fayl', '84'],
      ['Oxirgi', '16.11.2026', 'Shakar (TS-2 toifali)', '11920000.0000', '2-fayl', '63'],
    ])
    expect(within(rows[0]).getByRole('link', { name: '1-fayl' }).getAttribute('href')).toBe('https://uzex.uz/WeeklyQuotes?importId=900')
    expect(card.textContent).toContain('a'.repeat(64))
    expect(within(card).getByRole('link', { name: /Isbot to‘plamini yuklab olish/ }).getAttribute('href')).toBe('/api/v1/public/evidence/uzex.wq4w.sugar~3d8a3875/pack')
    expect(within(card).getByText('xray verify uzex.wq4w.sugar~3d8a3875')).toBeTruthy()
    expect(calls).toContain('/api/v1/public/evidence/uzex.wq4w.sugar~3d8a3875')

    // Another number on click, and from a link anywhere on the page (#isbot:<number_id>).
    fireEvent.click(picks[3])
    expect(await within(proof).findByText('Oxirgi kunda amal qilgan qaror qiymati')).toBeTruthy()
    expect(picks[3].getAttribute('aria-pressed')).toBe('true')
    window.location.hash = '#isbot:uzex.wq4w.sugar~3d8a3875'
    window.dispatchEvent(new HashChangeEvent('hashchange'))
    await waitFor(() => expect(picks[0].getAttribute('aria-pressed')).toBe('true'))
  })

  it('opens the evidence named by the page hash on arrival', async () => {
    window.history.replaceState(null, '', '/#isbot:cbu.base_rate')
    stubApi({})
    renderWithClient(<LandingSections />)
    const proof = await screen.findByRole('region', { name: 'Har bir raqamni o‘zingiz tekshiring' })
    expect(await within(proof).findByText('Oxirgi kunda amal qilgan qaror qiymati')).toBeTruthy()
  })

  it('tells the monitoring history from current numbers, with its own comparison', async () => {
    stubApi({ highlights: { ...HIGHLIGHTS, items: [...HIGHLIGHTS.items, SUGAR] } })
    renderWithClient(<LandingSections />)

    const story = await screen.findByRole('region', { name: /Birja narxi kunma-kun/ })
    expect(story.id).toBe('tarix')
    expect(within(story).getByText(/Tarixiy ma’lumot · holati: 27\.11\.2026/)).toBeTruthy()
    const steps = within(story).getAllByRole('listitem')
    expect(steps.map((s) => within(s).getByRole('heading').textContent)).toEqual([
      'Kuzatuv boshlanishi',
      'Bir xil 2 sotuvchi kuzatilgan oxirgi kun',
      'Davrning oxirgi kuni',
    ])
    // The series' own change is quoted on the beat it ends on; no percentage is computed in the browser.
    expect(within(steps[1]).getByText(/−2,36%/)).toBeTruthy()
    await within(story).findByRole('img', { name: /kunlik minimal va maksimal narx/ })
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
    for (const name of ['Joriy ko‘rsatkichlar', 'Har bir raqamni o‘zingiz tekshiring']) {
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
    expect(screen.queryByRole('region', { name: 'Joriy ko‘rsatkichlar' })).toBeNull()
    expect(screen.queryByRole('region', { name: /tekshiring/ })).toBeNull()
    expect(screen.queryByRole('region', { name: COVERAGE.title_uz })).toBeNull()
    expect(screen.queryByRole('region', { name: 'Manbalar' })).toBeNull()
  })

  it('renders nothing and does not fail when the API is unavailable', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ title: 'Snapshot yo‘q', status: 503, code: 'no_snapshot' }), { status: 503, headers: { 'Content-Type': 'application/problem+json' } })))
    renderWithClient(<LandingSections />)
    await screen.findByRole('region', { name: /Nima bo‘ldi/ })
    await waitFor(() => expect(screen.queryByRole('region', { name: 'Joriy ko‘rsatkichlar' })).toBeNull())
    expect(screen.queryByRole('region', { name: COVERAGE.title_uz })).toBeNull()
  })
})

describe('hero figure', () => {
  it('prints the headline as the API shows it, over its exact window, with its date, source, evidence and limitations', async () => {
    stubApi({})
    renderWithClient(<HeroStat />)
    const stat = await screen.findByRole('complementary', { name: 'Joriy ko‘rsatkich' })
    expect(within(stat).getByText('Kuzatilgan · ochiq manba')).toBeTruthy()
    expect(stat.textContent).toContain('so‘nggi 4 hafta: 26.10–16.11.2026 haftalari · holati: 16.11.2026')
    expect(within(stat).getByRole('link', { name: 'www.uzex.uz' }).getAttribute('href')).toBe('https://www.uzex.uz')
    expect(within(stat).getByRole('link', { name: 'Isbot va qayta hisob' }).getAttribute('href')).toBe('#isbot:uzex.wq4w.sugar~3d8a3875')
    expect(within(stat).getByText('Cheklovlar (2)').closest('details')?.textContent).toContain('Chakana narx emas')

    // One accessible reading of the figure; the sliding characters and the visible verb are hidden from it.
    const figure = stat.querySelector('.hero-stat__figure')!
    expect(within(stat).getByText('Shakar (TS-2 toifali): so‘nggi 4 haftada 0,21% oshdi')).toBeTruthy()
    const chars = figure.querySelectorAll('.lp-sliding__mask')
    expect([...chars].map((c) => c.textContent).join('')).toBe('+0,21%')
    expect([...chars].every((c) => c.getAttribute('aria-hidden') === 'true')).toBe(true)
    expect(figure.querySelector('.hero-stat__verb')?.getAttribute('aria-hidden')).toBe('true')
  })

  it('is absent without a current headline', async () => {
    for (const items of [[FLOUR, RATE], [{ ...HEADLINE, stale: true }]]) {
      const calls = stubApi({ highlights: { ...HIGHLIGHTS, items } })
      const { container, unmount } = renderWithClient(<HeroStat />)
      await waitFor(() => expect(calls).toContain('/api/v1/public/highlights'))
      await waitFor(() => expect(container.textContent).toBe(''))
      unmount()
    }
  })
})

describe('public wording', () => {
  const EVENT_OR_DEMO = /AI-11|hackathon|xakaton|demo|namuna|sample|prototip/i

  it('carries no event, demo or sample wording in the site copy or the chrome', () => {
    expect(JSON.stringify(content)).not.toMatch(EVENT_OR_DEMO)
    const { container } = render(
      <>
        <SiteHeader />
        <SiteFooter />
      </>,
    )
    expect(container.textContent).not.toMatch(EVENT_OR_DEMO)
    // The disclaimer stays.
    expect(container.textContent).toContain('Davlat organlari tomonidan tasdiqlanmagan va ularning rasmiy xizmati emas.')
  })
})

describe('story beats', () => {
  const compare = comparisonOf(SUGAR)

  it('are the first day, the comparison end, and the last day outside the comparison', () => {
    expect(compare).toEqual({ start: '2026-11-04', end: '2026-11-18', sellers: 2, changePct: -2.36 })
    expect(storySteps(SUGAR.result, compare).map((s) => [s.kind, s.period, s.sellers])).toEqual([
      ['start', '2026-11-04', 2],
      ['compare_end', '2026-11-18', 2],
      ['end', '2026-11-27', 1],
    ])
  })

  it('add the comparison start when it is later than the first day, and end on it when it is the last day', () => {
    const later = { start: '2026-11-18', end: '2026-11-27', sellers: 1, changePct: null }
    expect(storySteps(SUGAR.result, later).map((s) => s.kind)).toEqual(['start', 'compare_start', 'compare_end'])
  })

  it('are the first and the last day without a comparison', () => {
    expect(storySteps(SUGAR.result, null).map((s) => s.kind)).toEqual(['start', 'end'])
    expect(comparisonOf(FLOUR)).toBeNull()
  })

  it('need two observed days', () => {
    const r = result({ tables: [{ ...(SUGAR.result.tables![0] as object), rows: SUGAR_ROWS.slice(0, 2) }] as unknown as AnalyticResult['tables'] })
    expect(storySteps(r)).toEqual([])
  })
})

describe('window text', () => {
  it('shortens the start date within one year', () => {
    expect(formatSpan('2026-10-26', '2026-11-16')).toBe('26.10–16.11.2026')
    expect(formatSpan('2025-12-22', '2026-01-12')).toBe('22.12.2025 – 12.01.2026')
    expect(formatSpan('2026-11-16', '2026-11-16')).toBe('16.11.2026')
  })
})
