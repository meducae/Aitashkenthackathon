// @vitest-environment jsdom
/**
 * /cheklar over a stubbed fetch: a path without receipts shows the synthetic sample (Namuna ma’lumot, decision 53)
 * under its banner with the real entry at hand and a read-only inspector, the export path awaiting access above the
 * sample, real receipts replacing the sample, the workspace with receipts (ledger, inspector, integrity chart, the price band's reason), the
 * manual entry drawer (link parse, confirmations, attestation, the request body), a fresh draft per receipt and the
 * permission gate. Interactions paste instead of typing so the file stays fast under load.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import FiscalPage from './FiscalPage'

const permissions = new Set<string>()
vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => permissions.has(p) }) }))
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

beforeAll(() => installLayoutStubs())
beforeEach(() => {
  permissions.clear()
  permissions.add('fiscal.read')
  permissions.add('fiscal.submit')
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

interface Call {
  url: URL
  method: string
  body: unknown
}
type Answer = { status?: number; body: unknown }
type Handler = (call: Call) => Answer | undefined

function source(path: 'receipt_check' | 'authorized_export', receipts: number) {
  const check = path === 'receipt_check'
  return {
    source_id: check ? 'soliq_receipt_check' : 'soliq_fiscal',
    path,
    dataset_id: check ? 'fiscal_receipt_check' : 'fiscal_authorized_export',
    provenance: check ? 'observed_public' : 'observed_authorized',
    integration_state: check ? 'manual_upload' : 'awaiting_access',
    integration_note: check ? null : 'Soliq bilan ma’lumot almashish kelishuvi yo‘q.',
    label_uz: check ? 'Ochiq chek tekshiruvi' : 'Ruxsat etilgan fiskal eksport',
    limitation_uz: check ? 'Tahlilchilar kiritgan namuna.' : 'Faqat import qilingan fayllar.',
    receipts,
    lines: receipts * 2,
    merchants: receipts ? 2 : 0,
    by_state: receipts ? { accepted_with_limitations: 2, quarantined: 1 } : {},
    eligible_receipts: receipts ? 2 : 0,
    first_purchase_at: receipts ? '2026-11-28T05:00:00Z' : null,
    last_purchase_at: receipts ? '2026-11-30T13:30:00Z' : null,
    last_received_at: null,
  }
}

const INTEGRITY = {
  kind: 'fiscal.integrity',
  title_uz: 'Yaxlitlik',
  facts: [{ name: 'open_signals', label_uz: 'Ochiq signallar', value: 1 }],
  tables: [
    {
      name: 'by_state',
      title_uz: 'Ishonchlilik holatlari',
      columns: [
        { name: 'state', type: 'string', role: 'dimension', label_uz: 'Holat' },
        { name: 'eligible', type: 'boolean', role: 'annotation', label_uz: 'Tahlilga kiradi' },
        { name: 'receipts', type: 'integer', role: 'measure', label_uz: 'Cheklar' },
        { name: 'lines', type: 'integer', role: 'measure', label_uz: 'Satrlar' },
      ],
      rows: [
        ['verified', true, 0, 0],
        ['accepted_with_limitations', true, 2, 4],
        ['quarantined', false, 1, 2],
      ],
      row_count: 3,
    },
    {
      name: 'by_rule',
      title_uz: 'Qoidalar',
      columns: [
        { name: 'rule_id', type: 'string', role: 'dimension', label_uz: 'Qoida' },
        { name: 'title', type: 'string', role: 'annotation', label_uz: 'Nomi' },
        { name: 'signals', type: 'integer', role: 'measure', label_uz: 'Signallar' },
      ],
      rows: [
        ['FV04', 'Chek jami', 1],
        ['FV05', 'To‘lovlar mosligi', 0],
      ],
      row_count: 2,
    },
  ],
}

const RECEIPT = {
  id: 'r-1',
  purchased_at: '2026-11-30T13:30:00Z',
  merchant: 'M-1a2b3c4d',
  branch: 'D1',
  region_id: 'toshkent_shahri',
  receipt_kind: 'sale',
  total_amount: '29000.00',
  reliability_state: 'quarantined',
  verification_status: 'not_available',
  signal_count: 1,
  claim_count: 0,
  observation_count: 1,
}

const DETAIL = {
  ...RECEIPT,
  provenance: 'observed_public',
  terminal_id: 'TESTFM0000000009',
  receipt_number: '901',
  fiscal_sign: '900000000901',
  discount_amount: '0.00',
  payments: { cash_amount: '29000.00' },
  receipt_link: 'https://ofd.soliq.uz/check?t=TESTFM0000000009&r=901&c=20261130183000&s=900000000901',
  line_details: [
    { line_no: 1, product_name: 'TEST shakar 1 kg', quantity: '1.000', unit: 'kg', unit_price: '14500.00', effective_unit_price: '14500.00', classification_code: '10000000000000009' },
  ],
  signals: [{ rule_id: 'FV04', reason_code: 'lines_sum_differs', severity: 'medium', signal_class: 'validation_failure', created_at: '2026-12-01T09:00:00Z', resolved_at: null }],
  history: [{ at: '2026-12-01T09:00:00Z', from_state: null, to_state: 'quarantined', reason_code: 'validation_or_conflict', rationale: null }],
  verifications: [{ method: 'manual', result: 'not_available', authority: 'analyst_attestation', checked_at: '2026-12-01T09:00:00Z', attested: true }],
}

const CONTEXT = { dataset_id: 'fiscal_receipt_check', dataset_label: 'Ochiq chek tekshiruvi', provenance: 'observed_public' }

const SERIES = {
  kind: 'fiscal.series',
  title_uz: 'Kunlik chek narxlari',
  context: CONTEXT,
  eligibility: { eligible: true, reasons: [] },
  tables: [
    {
      name: 'daily',
      title_uz: 'Kunlik',
      columns: [
        { name: 'obs_date', type: 'date', role: 'dimension', label_uz: 'Sana' },
        { name: 'entity_id', type: 'string', role: 'identifier', label_uz: 'Filial (kod)' },
        { name: 'product_key', type: 'string', role: 'identifier', label_uz: 'SKU kaliti' },
        { name: 'product_label', type: 'string', role: 'annotation', label_uz: 'Tovar' },
        { name: 'price_unit', type: 'string', role: 'annotation', label_uz: 'Narx birligi' },
        { name: 'lines', type: 'integer', role: 'measure', label_uz: 'Satrlar' },
        { name: 'price_min', type: 'number', role: 'measure', label_uz: 'Eng past narx' },
        { name: 'price_median', type: 'number', role: 'measure', label_uz: 'Median narx' },
        { name: 'price_max', type: 'number', role: 'measure', label_uz: 'Eng yuqori narx' },
      ],
      rows: [
        ['2026-11-28', 'B-1a2b', 'sugar', 'Shakar', 'so‘m/kg', 2, 14000, 14500, 15000],
        ['2026-11-29', 'B-3c4d', 'sugar', 'Shakar', 'so‘m/kg', 1, 14800, 14800, 14800],
        ['2026-11-29', 'B-1a2b', 'flour', 'Un', 'so‘m/kg', 1, 7000, 7000, 7000],
      ],
      row_count: 3,
    },
  ],
}

const SAMPLING = {
  kind: 'fiscal.sampling',
  title_uz: 'Namuna',
  context: CONTEXT,
  eligibility: { eligible: true },
  facts: [{ name: 'branches', label_uz: 'Filiallar', value: 2 }],
  tables: [],
}

const DEMO_LABEL = 'Namuna ma’lumot: sintetik cheklar (haqiqiy emas)'
const DEMO_CONTEXT = { dataset_id: 'demo_fiscal', dataset_label: DEMO_LABEL, provenance: 'synthetic_evaluation' }
const DEMO_DETAIL = {
  ...DETAIL,
  id: 'd-1',
  merchant: 'NAMUNA-S01',
  branch: 'F01',
  reliability_state: 'accepted',
  signal_count: 0,
  provenance: 'synthetic_evaluation',
  terminal_id: 'NAMUNA-FM-01',
  receipt_number: 'NAMUNA-0001',
  fiscal_sign: 'NAMUNA-FB-010001',
  receipt_link: null,
  line_details: [
    { line_no: 1, product_name: 'NAMUNA Oq shakar 1 kg', quantity: '1.000', unit: 'kg', unit_price: '14500.00', effective_unit_price: '14500.00', classification_code: '000101' },
  ],
  signals: [],
  history: [{ at: '2026-11-30T04:00:00Z', from_state: null, to_state: 'accepted', reason_code: 'no_signals', rationale: null }],
  verifications: [],
}
const DEMO = {
  generator: { generator_id: 'demo_fiscal', version: '1', seed: 20261201, identifier_prefix: 'NAMUNA-', note_uz: 'Generator demo_fiscal v1, urug‘ 20261201.' },
  source: {
    ...source('receipt_check', 1),
    source_id: 'demo_fiscal',
    path: 'demo',
    dataset_id: 'demo_fiscal',
    provenance: 'synthetic_evaluation',
    integration_state: 'synthetic_demo',
    label_uz: DEMO_LABEL,
    lines: 1,
    merchants: 1,
    by_state: { accepted: 1 },
    eligible_receipts: 1,
  },
  receipts: [DEMO_DETAIL],
  integrity: { ...INTEGRITY, context: DEMO_CONTEXT },
  series: { ...SERIES, context: DEMO_CONTEXT },
  sampling: { ...SAMPLING, context: DEMO_CONTEXT },
  impact: { ...SAMPLING, kind: 'fiscal.impact', facts: [], context: DEMO_CONTEXT },
}

const LINK_URL = 'https://ofd.soliq.uz/check?t=TESTFM0000000009&r=901&c=20261130183000&s=900000000901'
const PARSED = {
  url: LINK_URL,
  kind: 'check',
  terminal_id: 'TESTFM0000000009',
  receipt_number: '901',
  issued_raw: '20261130183000',
  issued_at: '2026-11-30T13:30:00Z',
  fiscal_sign: '900000000901',
  existing_receipt_id: null,
}

function stubApi(receipts: number, handler: Handler = () => undefined, exportReceipts = 0) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const call = {
        url: new URL(input, 'http://localhost'),
        method: init?.method ?? 'GET',
        body: typeof init?.body === 'string' ? JSON.parse(init.body) : undefined,
      }
      calls.push(call)
      const p = call.url.pathname
      const fallback = (): Answer => {
        if (p.endsWith('/fiscal/sources')) {
          return { body: [source('authorized_export', exportReceipts), source('receipt_check', receipts)] }
        }
        if (p.endsWith('/fiscal/integrity/summary')) return { body: INTEGRITY }
        if (p.endsWith('/fiscal/receipts')) return { body: { items: receipts ? [RECEIPT] : [], total: receipts ? 1 : 0, limit: 25, offset: 0 } }
        if (p.endsWith('/fiscal/receipts/r-1')) return { body: DETAIL }
        if (p.endsWith('/fiscal/series')) {
          return { body: { kind: 'fiscal.series', eligibility: { eligible: false, reasons: ['Joriy snapshotda chek satrlari yo‘q.'] }, tables: [] } }
        }
        if (p.endsWith('/fiscal/demo')) return { body: DEMO }
        if (p.endsWith('/fiscal/mxik')) return { body: { mappings: [], goods: [], unmapped_codes: [] } }
        return { status: 404, body: { title: 'Not found', status: 404, detail: p, code: 'not_found' } }
      }
      const { status = 200, body } = handler(call) ?? fallback()
      return new Response(JSON.stringify(body), {
        status,
        headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' },
      })
    }),
  )
  return calls
}

function renderAt(path: string) {
  // The hooks keep their own retry policy (5xx retried twice); no delay between tries keeps the tests fast.
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, retryDelay: 0 } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <FiscalPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const fast = () => userEvent.setup({ delay: null })

function wideScreen() {
  vi.spyOn(window, 'matchMedia').mockImplementation(
    (query: string) =>
      ({
        matches: query === '(min-width: 64rem)',
        media: query,
        addEventListener() {},
        removeEventListener() {},
      }) as unknown as MediaQueryList,
  )
}

async function paste(user: ReturnType<typeof fast>, field: HTMLElement, text: string) {
  await user.click(field)
  await user.paste(text)
}

describe('FiscalPage', () => {
  it('shows the synthetic sample under its banner while a path has no receipts, with the real entry at hand', async () => {
    wideScreen()
    permissions.add('fiscal.review')
    const user = fast()
    const calls = stubApi(0)
    renderAt('/cheklar')
    expect(await screen.findByRole('heading', { name: 'Quyidagi cheklar sintetik, haqiqiy emas' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Haqiqiy chek kiritish' })).toBeTruthy()
    const stats = screen.getByLabelText(`${DEMO_LABEL}: ko‘rsatkichlar`)
    expect(within(stats).getAllByText('1').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Namuna ma’lumot').length).toBe(2)
    expect(screen.getAllByText('Sintetik baholash').length).toBeGreaterThan(0)
    const ledger = await screen.findByRole('table', { name: 'Chek daftari' })
    expect(within(ledger).getByText('NAMUNA-S01')).toBeTruthy()
    expect(await screen.findByRole('img', { name: /Ishonchlilik holatlari bo‘yicha cheklar/ })).toBeTruthy()
    expect(await screen.findByRole('img', { name: /Chek satrlaridan kunlik median narx/ })).toBeTruthy()
    expect(screen.queryByRole('button', { name: /MXIK → reyestr tovari/ })).toBeNull()
    // one request for the whole sample; nothing of a real path's receipts, integrity or analytics is asked for
    const paths = calls.map((c) => c.url.pathname)
    expect(paths.filter((p) => p.endsWith('/fiscal/demo'))).toHaveLength(1)
    expect(paths.filter((p) => /\/fiscal\/(receipts|integrity|series|sampling|impact)/.test(p))).toEqual([])

    await user.click(within(ledger).getByRole('button', { name: /Chekni inspektorda ochish/ }))
    const inspector = screen.getByRole('complementary', { name: 'Chek inspektori' })
    expect(await within(inspector).findByText('1. NAMUNA Oq shakar 1 kg')).toBeTruthy()
    expect(within(inspector).getByText('NAMUNA-FM-01 / NAMUNA-0001')).toBeTruthy()
    expect(within(inspector).queryByRole('heading', { name: 'Ishonchlilik qarori' })).toBeNull()
  })

  it('on the export path states that access is awaited above the sample', async () => {
    stubApi(0)
    renderAt('/cheklar?manba=eksport')
    expect(await screen.findByRole('heading', { name: 'Quyidagi cheklar sintetik, haqiqiy emas' })).toBeTruthy()
    expect(screen.getByText('Ruxsat etilgan eksport: kirish kutilmoqda')).toBeTruthy()
    expect(screen.getByText(/eksport cheklari kelgach, namuna o‘rnini ular egallaydi/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Haqiqiy chek kiritish' })).toBeNull()
  })

  it('never opens a receipt of a real path inside the sample', async () => {
    stubApi(0)
    renderAt('/cheklar?chek=r-1')
    const sheet = await screen.findByRole('dialog', { name: 'Chek' })
    expect(await within(sheet).findByText('Bu chek tanlangan manbaga tegishli emas')).toBeTruthy()
    expect(within(sheet).queryByText('1. TEST shakar 1 kg')).toBeNull()
  })

  it('says why when the sample cannot be loaded', async () => {
    stubApi(0, ({ url }) =>
      url.pathname.endsWith('/fiscal/demo') ? { status: 500, body: { title: 'Xato', status: 500, detail: 'Namuna xatosi' } } : undefined,
    )
    renderAt('/cheklar')
    expect(await screen.findByRole('heading', { name: 'Namuna yuklanmadi' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Quyidagi cheklar sintetik, haqiqiy emas' })).toBeTruthy()
    expect(screen.queryByRole('table')).toBeNull()
  })

  it('with receipts: the ledger, the inspector, the integrity chart and the price band reason', async () => {
    const user = fast()
    const calls = stubApi(3)
    renderAt('/cheklar')
    const ledger = await screen.findByRole('table', { name: 'Chek daftari' })
    expect(within(ledger).getByText('M-1a2b3c4d')).toBeTruthy()
    // real receipts replace the sample: no banner, no sample request
    expect(screen.queryByText('Namuna ma’lumot')).toBeNull()
    expect(calls.some((c) => c.url.pathname.endsWith('/fiscal/demo'))).toBe(false)
    const chart = await screen.findByRole('img', { name: /Ishonchlilik holatlari bo‘yicha cheklar/ })
    expect(chart.getAttribute('aria-label')).toBe(
      'Ishonchlilik holatlari bo‘yicha cheklar: Cheklov bilan qabul 2, Karantinda 1.',
    )
    expect(screen.getByRole('table', { name: 'Ochiq signallar qoida bo‘yicha' })).toBeTruthy()
    expect(await screen.findByText(/Narx qatorlari hozir yo‘q: Joriy snapshotda chek satrlari yo‘q\./)).toBeTruthy()

    await user.click(within(ledger).getByRole('button', { name: /Chekni inspektorda ochish/ }))
    const dialog = await screen.findByRole('dialog', { name: 'Chek' })
    expect(await within(dialog).findByText('1. TEST shakar 1 kg')).toBeTruthy()
    expect(within(dialog).getByText('Tahlilchi tasdig‘i (organ tekshiruvi emas)', { exact: false })).toBeTruthy()
    expect(within(dialog).getByRole('link', { name: /rasmiy chek sahifasi/ }).getAttribute('href')).toBe(DETAIL.receipt_link)
  })

  it('with a wide screen keeps the inspector beside the ledger and focuses it when a user opens a receipt', async () => {
    wideScreen()
    const user = fast()
    stubApi(3)
    renderAt('/cheklar')
    const inspector = await screen.findByRole('complementary', { name: 'Chek inspektori' })
    expect(within(inspector).getByText(/Daftardan chekni tanlang/)).toBeTruthy()
    const ledger = await screen.findByRole('table', { name: 'Chek daftari' })
    await user.click(within(ledger).getByRole('button', { name: /Chekni inspektorda ochish/ }))
    expect(await within(inspector).findByText('1. TEST shakar 1 kg')).toBeTruthy()
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(document.activeElement).toBe(within(inspector).getByRole('heading', { name: 'Chek' }))
    expect(within(ledger).getByRole('button', { name: /Chekni inspektorda ochish/ }).getAttribute('aria-current')).toBe('true')
    await user.click(within(inspector).getByRole('button', { name: 'Inspektorni yopish' }))
    expect(within(inspector).getByText(/Daftardan chekni tanlang/)).toBeTruthy()
  })

  it('draws the receipt price series per branch when the snapshot holds receipt lines', async () => {
    const user = fast()
    const calls = stubApi(3, ({ url }) => {
      if (url.pathname.endsWith('/fiscal/series')) return { body: SERIES }
      if (url.pathname.endsWith('/fiscal/sampling')) return { body: SAMPLING }
      if (url.pathname.endsWith('/fiscal/impact')) return { body: { ...SAMPLING, kind: 'fiscal.impact', facts: [] } }
      return undefined
    })
    renderAt('/cheklar')
    const chart = await screen.findByRole('img', { name: /Chek satrlaridan kunlik median narx/ })
    expect(chart.getAttribute('aria-label')).toBe(
      'Chek satrlaridan kunlik median narx, so‘m/kg, filiallar bo‘yicha: 2 filial, 2 kun-filial nuqtasi.',
    )
    expect(await screen.findByText('Filiallar')).toBeTruthy()
    expect(calls.find((c) => c.url.pathname.endsWith('/fiscal/series'))?.url.searchParams.get('dataset_id')).toBe(
      'fiscal_receipt_check',
    )
    const mxik = screen.getByRole('button', { name: 'MXIK → reyestr tovari: 0 bog‘lanish, 0 bog‘lanmagan kod' })
    expect(mxik.getAttribute('aria-expanded')).toBe('false')
    await user.click(mxik)
    expect(mxik.getAttribute('aria-expanded')).toBe('true')
  })

  it('opens ?chek= from the URL in the side inspector without taking focus', async () => {
    wideScreen()
    stubApi(3)
    renderAt('/cheklar?chek=r-1')
    const inspector = await screen.findByRole('complementary', { name: 'Chek inspektori' })
    expect(await within(inspector).findByText('1. TEST shakar 1 kg')).toBeTruthy()
    expect(document.activeElement).not.toBe(within(inspector).getByRole('heading', { name: 'Chek' }))
  })

  it('never shows a receipt of one path under the other path', async () => {
    stubApi(3, undefined, 2)
    renderAt('/cheklar?manba=eksport&chek=r-1')
    const sheet = await screen.findByRole('dialog', { name: 'Chek' })
    expect(await within(sheet).findByText('Bu chek tanlangan manbaga tegishli emas')).toBeTruthy()
    expect(within(sheet).queryByText('1. TEST shakar 1 kg')).toBeNull()
  })

  it('starts the ledger afresh on a source switch: no state filter or page carries over', async () => {
    const user = fast()
    const calls = stubApi(3, undefined, 2)
    renderAt('/cheklar')
    await screen.findByRole('table', { name: 'Chek daftari' })
    await user.click(screen.getByRole('button', { name: /Holat/ }))
    await user.click(await screen.findByRole('option', { name: 'Karantinda' }))
    await screen.findAllByText('Karantinda')
    const filtered = calls.filter((c) => c.url.pathname.endsWith('/fiscal/receipts'))
    expect(filtered.at(-1)?.url.searchParams.get('state')).toBe('quarantined')

    await user.click(screen.getByRole('radio', { name: 'Ruxsatli eksport' }))
    await screen.findByRole('table', { name: 'Chek daftari' })
    const exported = calls.filter(
      (c) => c.url.pathname.endsWith('/fiscal/receipts') && c.url.searchParams.get('source_id') === 'soliq_fiscal',
    )
    expect(exported.length).toBeGreaterThan(0)
    expect(exported.every((c) => c.url.searchParams.get('state') === null)).toBe(true)
    expect(exported.every((c) => (c.url.searchParams.get('offset') ?? '0') === '0')).toBe(true)
  })

  it('shows a failed integrity summary as an error, and the open-signal figure as unknown', async () => {
    stubApi(3, ({ url }) =>
      url.pathname.endsWith('/fiscal/integrity/summary')
        ? { status: 500, body: { title: 'Server xatosi', status: 500, detail: 'xato', code: 'internal' } }
        : undefined,
    )
    renderAt('/cheklar')
    expect(await screen.findByRole('heading', { name: 'Yaxlitlik yuklanmadi' })).toBeTruthy()
    const stats = screen.getByLabelText('Ochiq chek tekshiruvi: ko‘rsatkichlar')
    expect(within(stats).getByText('Ochiq signallar').nextElementSibling?.textContent).toBe('—')
  })

  it('draws at most eight branches and says how many there are', async () => {
    const rows = Array.from({ length: 9 }, (_, i) => ['2026-11-28', `B-${i}`, 'sugar', 'Shakar', 'so‘m/kg', 9 - i, 1, 1, 1])
    const series = { ...SERIES, tables: [{ ...SERIES.tables[0], rows, row_count: rows.length }] }
    stubApi(3, ({ url }) => {
      if (url.pathname.endsWith('/fiscal/series')) return { body: series }
      if (url.pathname.endsWith('/fiscal/sampling')) return { body: SAMPLING }
      if (url.pathname.endsWith('/fiscal/impact')) return { status: 503, body: { title: 'x', status: 503, detail: 'Snapshot yo‘q', code: 'no_snapshot' } }
      return undefined
    })
    renderAt('/cheklar')
    expect((await screen.findByRole('img', { name: /Chek satrlaridan/ })).getAttribute('aria-label')).toContain('8 filial')
    expect(screen.getByText('Eng ko‘p satrli 8 filial ko‘rsatildi (jami 9).')).toBeTruthy()
    expect(await screen.findByText(/^Ta’sir hozir yo‘q:/)).toBeTruthy()
  })

  it('submits from the entry drawer only after every line is confirmed and the entry attested', async () => {
    const user = fast()
    const calls = stubApi(0, ({ url, method }) => {
      if (method === 'POST' && url.pathname.endsWith('/receipt-checks/link')) return { body: PARSED }
      if (method === 'POST' && url.pathname.endsWith('/receipt-checks')) {
        return { status: 201, body: { receipt_id: 'r-1', outcome: 'new', reliability_state: 'accepted_with_limitations', signals: 0, mappings_created: 0 } }
      }
      return undefined
    })
    renderAt('/cheklar?kiritish=1')
    const drawer = await screen.findByRole('dialog', { name: 'Chek kiritish' })
    await paste(user, within(drawer).getByLabelText('QR havola'), LINK_URL)
    await user.click(within(drawer).getByRole('button', { name: 'Havolani tekshirish' }))
    expect(await within(drawer).findByText('TESTFM0000000009')).toBeTruthy()

    await paste(user, within(drawer).getByLabelText(/Sotuvchi STIR/), '300000009')
    await paste(user, within(drawer).getByLabelText('JAMI, so‘m'), '14500')
    await paste(user, within(drawer).getByLabelText('Mahsulot nomi (chekdagidek)'), 'TEST non')
    await paste(user, within(drawer).getByLabelText(/^Summa, so‘m/), '14500')
    await user.click(within(drawer).getByRole('button', { name: 'Chekni yuborish' }))
    expect(await within(drawer).findByText('1-satr: rasmiy sahifa bilan solishtirib tasdiqlang.')).toBeTruthy()
    expect(calls.some((c) => c.url.pathname.endsWith('/receipt-checks') && c.method === 'POST')).toBe(false)

    await user.click(within(drawer).getByRole('checkbox', { name: 'Rasmiy sahifa bilan solishtirdim' }))
    await user.click(within(drawer).getByRole('checkbox', { name: /Rasmiy chek sahifasini o‘z brauzerimda ochdim/ }))
    await user.click(within(drawer).getByRole('button', { name: 'Chekni yuborish' }))
    expect(await within(drawer).findByText('Chek saqlandi')).toBeTruthy()
    expect(calls.find((c) => c.url.pathname.endsWith('/receipt-checks') && c.method === 'POST')?.body).toMatchObject({
      url: LINK_URL,
      merchant_tin: '300000009',
      total_amount: '14500.00',
      attested: true,
      entry_method: 'manual',
      lines: [{ line_no: 1, product_name: 'TEST non', quantity: '1.000', unit: 'dona', line_amount: '14500.00', confirmed: true }],
    })
  })

  it('starts a different receipt from an empty draft: no confirmation or attestation carries over', async () => {
    const user = fast()
    stubApi(0, ({ url, method, body }) =>
      method === 'POST' && url.pathname.endsWith('/receipt-checks/link')
        ? { body: { ...PARSED, url: (body as { url: string }).url } }
        : undefined,
    )
    renderAt('/cheklar?kiritish=1')
    const drawer = await screen.findByRole('dialog', { name: 'Chek kiritish' })
    const field = within(drawer).getByLabelText('QR havola')
    await paste(user, field, LINK_URL)
    await user.click(within(drawer).getByRole('button', { name: 'Havolani tekshirish' }))
    await user.click(await within(drawer).findByRole('checkbox', { name: 'Rasmiy sahifa bilan solishtirdim' }))
    await user.click(within(drawer).getByRole('checkbox', { name: /Rasmiy chek sahifasini o‘z brauzerimda ochdim/ }))
    await paste(user, within(drawer).getByLabelText(/Sotuvchi STIR/), '300000009')

    await user.clear(field)
    await user.paste(LINK_URL.replace('r=901', 'r=902'))
    await user.click(within(drawer).getByRole('button', { name: 'Havolani tekshirish' }))
    const confirm = await within(drawer).findByRole('checkbox', { name: 'Rasmiy sahifa bilan solishtirdim' })
    expect((confirm as HTMLInputElement).checked).toBe(false)
    const attest = within(drawer).getByRole('checkbox', { name: /Rasmiy chek sahifasini o‘z brauzerimda ochdim/ })
    expect((attest as HTMLInputElement).checked).toBe(false)
    expect((within(drawer).getByLabelText(/Sotuvchi STIR/) as HTMLInputElement).value).toBe('')
  })

  it('offers no entry without fiscal.submit, not even from the URL', async () => {
    permissions.delete('fiscal.submit')
    stubApi(0)
    renderAt('/cheklar?kiritish=1')
    expect(await screen.findByText(/“fiscal.submit” huquqi kerak/)).toBeTruthy()
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Chek kiritish' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Haqiqiy chek kiritish' })).toBeNull()
  })
})
