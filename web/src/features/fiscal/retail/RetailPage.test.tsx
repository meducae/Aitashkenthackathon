// @vitest-environment jsdom
/**
 * /chakana over a stubbed fetch: without an authorized export the labelled sample (Namuna ma’lumot) shows under its
 * banner and its history keeps failed collection days as gaps with the Market DNA links; with exports the live review
 * queue decides with a reason (and is read-only without "entities.review"); the upload posts the form and shows the
 * rejected lines. Interactions paste instead of typing so the file stays fast under load.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import '../../../design-system/testing/render'
import { installLayoutStubs } from '../../uzex/testEnv.test-helpers'
import RetailPage from './RetailPage'

const permissions = new Set<string>()
vi.mock('../../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => permissions.has(p) }) }))
vi.mock('../../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

beforeAll(() => installLayoutStubs())
beforeEach(() => {
  permissions.clear()
  permissions.add('market.read')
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

const col = (name: string, type = 'string', unit?: string) => ({ name, type, role: 'dimension', label_uz: name, unit })

function overview(dataset: string, eligible: boolean) {
  const demo = dataset === 'demo_retail'
  return {
    kind: 'retail.overview',
    title_uz: 'Chakana tarmoqlar',
    context: {
      dataset_id: dataset,
      dataset_label: dataset,
      provenance: demo ? 'synthetic_evaluation' : 'observed_authorized',
      coverage_start: '2026-10-02',
      coverage_end: '2026-11-30',
    },
    eligibility: eligible ? { eligible: true } : { eligible: false, reasons: ['Joriy snapshotda bu chakana to‘plam yo‘q.'] },
    facts: eligible
      ? [
          { name: 'products', label_uz: 'p', value: 19 },
          { name: 'exact', label_uz: 'e', value: 11 },
          { name: 'comparable', label_uz: 'c', value: 3 },
          { name: 'unresolved', label_uz: 'u', value: 5 },
          { name: 'price_rows', label_uz: 'r', value: 1660 },
          { name: 'collection_failed', label_uz: 'f', value: 7 },
        ]
      : [],
    tables: eligible
      ? [{ name: 'retailers', title_uz: 'Tarmoqlar', columns: [col('retailer_id'), col('runs_failed', 'integer')], rows: [['NAMUNA-B', 1]], row_count: 1 }]
      : [],
  }
}

const PRODUCTS = {
  kind: 'retail.products',
  eligibility: { eligible: true },
  tables: [
    {
      name: 'products',
      title_uz: 'Mahsulotlar',
      columns: [col('retailer_id'), col('product_name'), col('identity_id'), col('product_key')],
      rows: [
        ['NAMUNA-A', 'Namuna shakar 1 kg', 'gtin:09520000010010', 'sugar~aaaa0001'],
        ['NAMUNA-B', 'Сахар Namuna 1 кг', 'gtin:09520000010010', 'sugar~aaaa0001'],
        ['NAMUNA-A', 'Yog‘ 1 l', null, null],
      ],
      row_count: 3,
    },
  ],
}

const HISTORY = {
  kind: 'retail.history',
  context: { dataset_id: 'demo_retail', dataset_label: 'Namuna', provenance: 'synthetic_evaluation' },
  eligibility: { eligible: true },
  facts: [{ name: 'product_key', label_uz: 'k', value: 'sugar~aaaa0001' }],
  tables: [
    {
      name: 'history',
      title_uz: 'Tarix',
      columns: [
        col('obs_date', 'date'),
        col('entity_id'),
        col('shelf_price', 'decimal', 'so‘m'),
        col('unit_price', 'number', 'so‘m/kg'),
        col('promotion_status'),
        col('availability_status'),
        col('availability_basis'),
        col('in_series', 'boolean'),
      ],
      rows: [
        ['2026-11-14', 'NAMUNA-A:A-01', '14500.00', 14500, 'regular', 'AVAILABLE', 'stated', true],
        ['2026-11-15', 'NAMUNA-B', null, null, 'unknown', 'COLLECTION_FAILED', 'failed_run', false],
      ],
      row_count: 2,
    },
  ],
}

const AVAILABILITY = {
  kind: 'retail.availability',
  eligibility: { eligible: true },
  tables: [
    {
      name: 'events',
      title_uz: 'Hodisalar',
      columns: [col('day', 'date'), col('entity_id'), col('event'), col('to_state')],
      rows: [['2026-11-22', 'NAMUNA-B', 'disappeared', 'NOT_LISTED']],
      row_count: 1,
    },
  ],
}

const QUEUE = {
  total: 1,
  note_uz: 'Aniqlanmagan mahsulotlar narx qatoriga kirmaydi.',
  items: [
    {
      why_uz: 'Qoida nomzodi bor: tasdiqlash kerak.',
      product: {
        id: 'sp-1', source_id: 'retail_export', retailer_id: 'TEST-X', source_sku: 'x-flour', gtin: null,
        gtin_status: 'missing', brand: null, product_name: 'Un oliy nav 2 kg', name_script: 'latin',
        package_quantity: '2.000', package_unit: 'kg', norm_unit: 't', relation: 'UNRESOLVED_MATCH', product_id: null,
        identity_id: null, links: [], first_seen: '2026-11-02', last_seen: '2026-11-02',
      },
      candidates: [
        {
          id: 'l-1', source_product_id: 'sp-1', relation: 'COMPARABLE_UNIT_PRICE', target_kind: 'catalogue_product',
          target_id: 'flour', product_id: 'flour', norm_unit: 't', method: 'attribute_rules', score: null,
          evidence: { terms: ['un'], package_quantity: '2', package_unit: 'kg' }, status: 'proposed', history: [],
          created_at: '2026-11-02T05:00:00Z',
        },
      ],
    },
  ],
}

function stubApi(real: boolean, handler: (call: Call) => Answer | undefined = () => undefined) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string, init?: RequestInit) => {
      const call = {
        url: new URL(input, 'http://localhost'),
        method: init?.method ?? 'GET',
        body: typeof init?.body === 'string' ? JSON.parse(init.body) : init?.body,
      }
      calls.push(call)
      const p = call.url.pathname
      const ds = call.url.searchParams.get('dataset_id') ?? ''
      const fallback = (): Answer => {
        if (p.endsWith('/retail/overview')) return { body: overview(ds, ds === 'demo_retail' || real) }
        if (p.endsWith('/retail/products')) return { body: PRODUCTS }
        if (p.endsWith('/retail/history')) return { body: HISTORY }
        if (p.endsWith('/retail/availability')) return { body: AVAILABILITY }
        if (p.endsWith('/retail/review')) return { body: QUEUE }
        if (p.endsWith('/retail/precision')) return { body: { methods: [], note_uz: 'Aniqlik faqat ko‘rib chiqilganda.' } }
        if (p.endsWith('/retail/catalogue')) return { body: [{ product_id: 'flour', uz: 'Un', ru: 'Мука', group: 'oziq-ovqat' }] }
        if (p.endsWith('/retail/contract')) {
          return { body: { format_version: 'retail_export v1', encoding: 'UTF-8', columns: [], rules_uz: [] } }
        }
        if (p.endsWith('/retail/runs')) return { body: { items: [], total: 0, limit: 50, offset: 0 } }
        return { status: 404, body: { title: 'Not found', status: 404, detail: p, code: 'not_found' } }
      }
      const { status = 200, body } = handler(call) ?? fallback()
      return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  return calls
}

function renderPage(path = '/chakana') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <RetailPage today="2026-11-30" />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('/chakana without an authorized export', () => {
  it('shows the labelled sample, its history with gaps and the Market DNA links', async () => {
    stubApi(false)
    renderPage()
    expect(await screen.findByRole('heading', { name: 'Quyidagi tarmoqlar va narxlar sintetik, haqiqiy emas' })).toBeTruthy()
    const chart = await screen.findByRole('img', { name: /1 kun ma’lumotsiz/ })
    expect(chart).toBeTruthy()
    // the banner and the KPI strip both carry the sample badge
    expect(screen.getAllByText('Namuna ma’lumot').length).toBe(2)
    // the unresolved product has no series to open
    expect(screen.queryByText(/Yog‘ 1 l/)).toBeNull()
    const dna = screen.getByRole('navigation', { name: 'Market DNA' })
    const links = within(dna).getAllByRole('link')
    expect(links.map((l) => l.getAttribute('href'))).toEqual([
      '/korxonalar/NAMUNA-A%3AA-01?dataset=demo_retail&product=sugar%7Eaaaa0001&eval=1',
      '/korxonalar/NAMUNA-B?dataset=demo_retail&product=sugar%7Eaaaa0001&eval=1',
    ])
    // a failed collection reads as a failed collection, never as unavailable
    expect(screen.getByText('Yig‘ish muvaffaqiyatsiz', { selector: 'td span' })).toBeTruthy()
    expect(screen.queryByText('Mavjud emas', { selector: 'td span' })).toBeNull()
  })

  it('labels availability events with their states', async () => {
    stubApi(false)
    renderPage('/chakana?bolim=mavjudlik')
    expect(await screen.findByText('Yo‘qoldi')).toBeTruthy()
    expect(screen.getByText('Ro‘yxatda yo‘q')).toBeTruthy()
  })
})

describe('/chakana with exports uploaded but not yet in the snapshot', () => {
  it('shows the live review queue, labelled, instead of the sample links', async () => {
    stubApi(false, (call) =>
      call.url.pathname.endsWith('/retail/runs')
        ? { body: { items: [{ id: 'run-1', status: 'complete' }], total: 1, limit: 50, offset: 0 } }
        : undefined,
    )
    renderPage('/chakana?bolim=identifikatsiya')
    expect(await screen.findByText('Un oliy nav 2 kg')).toBeTruthy()
    expect(screen.getByText('Yuklangan eksportlar (jonli navbat)')).toBeTruthy()
    expect(screen.getByRole('heading', { name: /sintetik/ })).toBeTruthy()
  })
})

describe('/chakana with authorized exports', () => {
  it('decides a proposal with a reason', async () => {
    permissions.add('entities.review')
    const calls = stubApi(true, (call) =>
      call.method === 'POST' && call.url.pathname.endsWith('/links/l-1/decision')
        ? { body: { ...QUEUE.items[0].candidates[0], status: 'confirmed' } }
        : undefined,
    )
    renderPage('/chakana?bolim=identifikatsiya')
    expect(await screen.findByText('Un oliy nav 2 kg')).toBeTruthy()
    expect(screen.queryByRole('heading', { name: /sintetik/ })).toBeNull()
    const confirm = screen.getByRole('button', { name: 'Tasdiqlash' })
    expect(confirm.hasAttribute('disabled') || confirm.getAttribute('aria-disabled') === 'true').toBe(true)
    const user = userEvent.setup()
    await user.click(screen.getByRole('textbox', { name: /Sabab/ }))
    await user.paste('Nom va qadoq mos')
    await user.click(screen.getByRole('button', { name: 'Tasdiqlash' }))
    await vi.waitFor(() => expect(calls.some((c) => c.method === 'POST')).toBe(true))
    const post = calls.find((c) => c.method === 'POST')
    expect(post?.body).toEqual({ decision: 'confirm', reason: 'Nom va qadoq mos' })
  })

  it('shows the queue read-only without entities.review', async () => {
    stubApi(true)
    renderPage('/chakana?bolim=identifikatsiya')
    expect(await screen.findByText('Un oliy nav 2 kg')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Tasdiqlash' })).toBeNull()
    expect(screen.getByText(/“entities.review” huquqi kerak/)).toBeTruthy()
  })

  it('uploads an export and lists the rejected lines', async () => {
    permissions.add('observations.submit')
    const calls = stubApi(true, (call) =>
      call.method === 'POST' && call.url.pathname.endsWith('/retail/uploads')
        ? {
            status: 201,
            body: {
              id: 'run-1', source_id: 'retail_export', dataset_id: 'retail_authorized_export', retailer_id: 'TEST-X',
              origin: 'upload', file_name: 'x.csv', file_sha256: 'a', run_date: '2026-11-30', status: 'partial',
              listing_complete: false, expected_items: null, collected_items: 3, rejected_rows: 1,
              schema_changed: false, failure_reason: null, submitted_by: 'u',
              errors: [{ line: 4, code: 'promo_above_regular', message_uz: 'promotional_price regular_price dan katta' }],
              created_at: '2026-11-30T06:00:00Z',
            },
          }
        : undefined,
    )
    renderPage('/chakana?yuklash=1')
    const user = userEvent.setup()
    const input = (await screen.findByLabelText('Fayl')) as HTMLInputElement
    await user.upload(input, new File(['observed_at\n'], 'x.csv', { type: 'text/csv' }))
    await user.click(screen.getByRole('textbox', { name: /Chakana tarmoq kodi/ }))
    await user.paste('TEST-X')
    await user.click(screen.getByRole('button', { name: 'Yuklash' }))
    expect(await screen.findByText('4-qator: promotional_price regular_price dan katta')).toBeTruthy()
    const post = calls.find((c) => c.method === 'POST')
    const form = post?.body as FormData
    expect([form.get('retailer_id'), form.get('run_date'), form.get('listing_complete')]).toEqual([
      'TEST-X',
      '2026-11-30',
      'false',
    ])
  })
})
