// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { Icon } from '../../design-system/icons/Icon'
import { KpiStrip } from '../../design-system/layout'
import type { PublicEvidence, PublicHighlight, PublicHighlights } from './api'
import { ProvenKpis, type ProvenKpisProps } from './ProvenKpis'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const fact = (name: string, value: string | number) => ({ name, value })

function highlight(over: Partial<PublicHighlight> & Pick<PublicHighlight, 'kind' | 'title_uz'>): PublicHighlight {
  return {
    data_class: 'observed_public',
    data_class_label: 'Kuzatilgan · ochiq manba',
    period_start: '2026-10-19',
    period_end: '2026-11-16',
    source_label: 'uzex.uz',
    source_url: 'https://www.uzex.uz',
    result: { facts: [] } as unknown as PublicHighlight['result'],
    stale: false,
    ...over,
  }
}

const change = (start: string, end: string) =>
  ({ facts: [fact('start_date', start), fact('end_date', end)] }) as unknown as PublicHighlight['result']

const HEADLINE = highlight({
  kind: 'headline',
  title_uz: 'Shakar (TS-2 toifali): so‘nggi 4 haftalik birja kotirovkasi o‘zgarishi',
  number_id: 'uzex.wq4w.sugar~ee79ebe7',
  shown: '+0,21%',
  as_of: '2026-11-16',
  result: change('2026-10-19', '2026-11-16'),
})
const QUOTE = highlight({
  kind: 'exchange_quote',
  title_uz: 'Bug‘doy uni 1 nav (Forvard)',
  number_id: 'uzex.wq4w.flour~15238d2e',
  shown: '−4,48%',
  as_of: '2026-11-16',
  result: change('2026-10-26', '2026-11-16'),
})
const STALE_QUOTE = highlight({
  kind: 'exchange_quote',
  title_uz: 'Paxta yog‘i',
  number_id: 'uzex.wq4w.oil~0000',
  shown: '+1,00%',
  as_of: '2026-09-01',
  stale: true,
})
const RATE = highlight({
  kind: 'cbu_base_rate',
  title_uz: 'Markaziy bankning asosiy stavkasi',
  number_id: 'cbu.base_rate',
  shown: '14%',
  as_of: '2026-12-03',
})
const USD = highlight({
  kind: 'usd_uzs',
  title_uz: 'AQSh dollarining rasmiy kursi (USD/UZS)',
  number_id: 'cbu.usd_uzs',
  shown: '12 045,97 so‘m',
  as_of: '2026-12-03',
})
const RANGE = highlight({ kind: 'sugar_daily_range', title_uz: 'Shakar: kunlik narx oralig‘i' }) // no shown number

const highlights = (items: PublicHighlight[]): PublicHighlights => ({
  snapshot_id: 'snp_test',
  generated_at: '2026-12-03T08:00:00Z',
  items,
})

const EVIDENCE: PublicEvidence = {
  number_id: 'cbu.base_rate',
  title_uz: 'Markaziy bankning asosiy stavkasi',
  snapshot_id: 'snp_test',
  computed_at: '2026-12-03T08:00:00Z',
  data_class: 'observed_public',
  value: '14.0',
  shown: '14%',
  precision: 0,
  unit: '%',
  formula: 'oxirgi qiymat',
  method_id: 'public.numbers',
  method_version: '1',
  window_start: '2025-03-24',
  window_end: '2026-12-03',
  as_of: '2026-12-03',
  stale: false,
  sources: [
    { file_sha256: 'ab'.repeat(32), file_name: 'cbu-base-rate.html', bytes: 2048, url: 'https://cbu.uz', retrieved_at: null, source_label: 'cbu.uz' },
  ],
  rows: [
    {
      role: 'value',
      observation_id: 'obs-1',
      obs_date: '2025-03-24',
      label: 'Asosiy stavka',
      value: '14.0',
      unit: '%',
      file_sha256: 'ab'.repeat(32),
      url: null,
      line: 3,
    },
  ],
  limitations: ['Stavka o‘zgargan kundan boshlab amal qiladi.'],
  verify_command: 'xray verify cbu.base_rate',
}

/** Answers the public endpoints; `highlightsReply` decides the highlights response. */
function stubApi(highlightsReply: () => { status?: number; body: unknown } | Promise<never>) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const url = new URL(input, 'http://localhost')
      const reply = url.pathname.endsWith('/public/highlights')
        ? await highlightsReply()
        : url.pathname.startsWith('/api/v1/public/evidence/')
          ? { body: EVIDENCE }
          : { status: 404, body: { title: 'Topilmadi', status: 404, code: 'not_found' } }
      const status = reply.status ?? 200
      return new Response(JSON.stringify(reply.body), {
        status,
        headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' },
      })
    }),
  )
}

function renderStrip(props: ProvenKpisProps = {}) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <KpiStrip label="Bozor holati">
        <ProvenKpis {...props} />
      </KpiStrip>
    </QueryClientProvider>,
  )
}

const strip = () => document.querySelector('dl[aria-label="Bozor holati"]') as HTMLElement
const terms = () => [...strip().querySelectorAll('dt')].map((dt) => dt.textContent)

describe('ProvenKpis', () => {
  it('while loading shows one loading cell per place, never a value', () => {
    stubApi(() => new Promise<never>(() => {}))
    renderStrip({ limit: 4 })
    const cells = strip().querySelectorAll('[aria-busy="true"]')
    expect(cells).toHaveLength(4)
    expect(strip().textContent).not.toMatch(/\d/)
  })

  it('on an error shows one unavailable cell saying why', async () => {
    stubApi(() => ({ status: 503, body: { title: 'Snapshot hali tayyor emas', status: 503, code: 'no_snapshot' } }))
    renderStrip()
    expect(await screen.findByText(/Ko‘rsatkichlar yuklanmadi: Snapshot hali tayyor emas/)).toBeTruthy()
    expect(strip().querySelectorAll('dt')).toHaveLength(1)
  })

  it('shows current figures in the default order, as the API printed them, up to the limit', async () => {
    stubApi(() => ({ body: highlights([QUOTE, USD, RANGE, RATE, HEADLINE]) }))
    renderStrip()
    await screen.findByText('+0,21%')
    expect(terms()).toEqual(['Shakar (TS-2 toifali)', 'Markaziy bankning asosiy stavkasi', 'AQSh dollarining rasmiy kursi (USD/UZS)'])
    expect(screen.getByText('14%')).toBeTruthy()
    expect(screen.getByText('12 045,97 so‘m')).toBeTruthy() // verbatim, unit included
    expect(screen.queryByText('−4,48%')).toBeNull() // the fourth figure only with limit 4
    expect(strip().textContent).toContain('Kuzatilgan · ochiq manba · holati 16.11.2026')
  })

  it('leaves stale figures out instead of labelling them, and a stale USD rate too', async () => {
    stubApi(() => ({ body: highlights([HEADLINE, RATE, { ...USD, stale: true }, STALE_QUOTE, QUOTE]) }))
    renderStrip({ limit: 4 })
    await screen.findByText('+0,21%')
    expect(terms()).toEqual(['Shakar (TS-2 toifali)', 'Markaziy bankning asosiy stavkasi', 'Bug‘doy uni 1 nav (Forvard)'])
    expect(screen.queryByText('12 045,97 so‘m')).toBeNull()
    expect(screen.queryByText('Paxta yog‘i')).toBeNull()
    expect(strip().textContent).not.toMatch(/Eskirgan/)
  })

  it('gives a change figure its direction from the printed sign and the two days compared; levels have no trend', async () => {
    stubApi(() => ({ body: highlights([HEADLINE, RATE, QUOTE]) }))
    const { container } = renderStrip({ kinds: ['headline', 'exchange_quote', 'cbu_base_rate'] })
    await screen.findByText('+0,21%')
    const cells = [...container.querySelectorAll('dl > div')]
    expect(cells[0].textContent).toContain('19.10–16.11.2026')
    expect(cells[1].textContent).toContain('26.10–16.11.2026')
    expect(cells[2].textContent).not.toMatch(/–\d/) // the rate: no trend line
    // The arrow follows the sign: up for "+0,21%", down for "−4,48%".
    const glyph = (name: 'arrow-up' | 'arrow-down') => renderToStaticMarkup(<Icon name={name} size={12} />)
    expect(cells[0].querySelector('[data-tone] svg')?.outerHTML).toBe(glyph('arrow-up'))
    expect(cells[1].querySelector('[data-tone] svg')?.outerHTML).toBe(glyph('arrow-down'))
  })

  it('opens the proof in a drawer named after the figure; Escape closes it and focus returns to "Isbot"', async () => {
    const user = userEvent.setup()
    stubApi(() => ({ body: highlights([RATE]) }))
    renderStrip()
    const button = await screen.findByRole('button', { name: 'Isbot: Markaziy bankning asosiy stavkasi' })
    expect(button.textContent).toBe('Isbot')
    await user.click(button)
    const drawer = await screen.findByRole('dialog', { name: 'Isbot: Markaziy bankning asosiy stavkasi' })
    expect(await within(drawer).findByText('oxirgi qiymat')).toBeTruthy() // the formula
    // One series: its name is in the caption once, not a repeated column; the file and line columns stay.
    const table = within(drawer).getByRole('table', { name: 'Hisobga kirgan qatorlar · Asosiy stavka' })
    expect(within(table).queryByRole('columnheader', { name: 'Nomi' })).toBeNull()
    expect(within(table).getByRole('columnheader', { name: 'Qator' })).toBeTruthy()
    expect(within(table).getByRole('columnheader', { name: 'Qiymat, %' })).toBeTruthy() // one unit, said once
    expect(within(drawer).getByText('ab'.repeat(32))).toBeTruthy() // the file's sha256
    expect(within(drawer).getByText('xray verify cbu.base_rate')).toBeTruthy()
    expect(within(drawer).getByRole('link', { name: /Isbot to‘plamini yuklab olish/ }).getAttribute('href')).toBe(
      '/api/v1/public/evidence/cbu.base_rate/pack',
    )
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).toBeNull()
    await waitFor(() => expect(document.activeElement).toBe(button))
  })

  it('shows nothing, not a placeholder, when no figure is current', async () => {
    stubApi(() => ({ body: highlights([{ ...HEADLINE, stale: true }, RANGE]) }))
    const { container } = renderStrip()
    await waitFor(() => expect(container.querySelector('[aria-busy="true"]')).toBeNull())
    expect(container.querySelectorAll('dl > div')).toHaveLength(0)
  })
})
