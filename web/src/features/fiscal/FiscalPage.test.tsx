// @vitest-environment jsdom
/**
 * /cheklar over a stubbed fetch: the two paths with their real counts (authorized export awaiting access), the
 * explained empty state, the manual entry flow (link parse, confirmations, attestation, the request body) and the
 * permission gate on submission.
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

beforeAll(() => installLayoutStubs())
beforeEach(() => {
  permissions.clear()
  permissions.add('fiscal.read')
  permissions.add('fiscal.submit')
})
afterEach(() => vi.unstubAllGlobals())

interface Call {
  url: URL
  method: string
  body: unknown
}
type Handler = (call: Call) => { status?: number; body: unknown } | undefined

const SOURCES = [
  {
    source_id: 'soliq_fiscal',
    path: 'authorized_export',
    dataset_id: 'fiscal_authorized_export',
    provenance: 'observed_authorized',
    integration_state: 'awaiting_access',
    integration_note: 'Soliq bilan ma’lumot almashish kelishuvi yo‘q.',
    label_uz: 'Ruxsat etilgan fiskal eksport',
    limitation_uz: 'Faqat import qilingan fayllar.',
    receipts: 0,
    lines: 0,
    merchants: 0,
    by_state: {},
    eligible_receipts: 0,
    first_purchase_at: null,
    last_purchase_at: null,
    last_received_at: null,
  },
  {
    source_id: 'soliq_receipt_check',
    path: 'receipt_check',
    dataset_id: 'fiscal_receipt_check',
    provenance: 'observed_public',
    integration_state: 'manual_upload',
    integration_note: null,
    label_uz: 'Ochiq chek tekshiruvi',
    limitation_uz: 'Tahlilchilar yuborgan namuna, to‘liq qamrov emas.',
    receipts: 3,
    lines: 7,
    merchants: 2,
    by_state: { accepted: 2, quarantined: 1 },
    eligible_receipts: 2,
    first_purchase_at: '2026-11-28T05:00:00Z',
    last_purchase_at: '2026-11-30T13:30:00Z',
    last_received_at: '2026-12-01T09:00:00Z',
  },
]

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

function stubApi(handler: Handler) {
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
      const answer = handler(call) ??
        (p.endsWith('/fiscal/sources')
          ? { body: SOURCES }
          : p.endsWith('/fiscal/receipts')
            ? { body: { items: [], total: 0, limit: 25, offset: 0 } }
            : p.endsWith('/fiscal/mxik')
              ? { body: { mappings: [], goods: [{ product_id: 'sugar', label_uz: 'Shakar', registries: ['A'], mapped_codes: 0, lines: 0 }], unmapped_codes: [] } }
              : { status: 404, body: { title: 'Not found', status: 404, detail: p, code: 'not_found' } })
      const { status = 200, body } = answer
      return new Response(JSON.stringify(body), {
        status,
        headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' },
      })
    }),
  )
  return calls
}

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <FiscalPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('FiscalPage', () => {
  it('shows both paths with their real counts; the authorized export is awaiting access', async () => {
    stubApi(() => undefined)
    renderAt('/cheklar')
    expect(await screen.findByText('Ruxsat etilgan eksport: kirish kutilmoqda')).toBeTruthy()
    expect(screen.getByText('Soliq bilan ma’lumot almashish kelishuvi yo‘q.')).toBeTruthy()
    const check = screen.getByRole('heading', { name: 'Ochiq chek tekshiruvi' }).closest('section') as HTMLElement
    expect(within(check).getByText('Tahlilchi qo‘lda kiritadi, QR havola dalil')).toBeTruthy()
    expect(within(check).getByText('Tahlilchilar yuborgan namuna, to‘liq qamrov emas.')).toBeTruthy()
    expect(within(check).getByText('3')).toBeTruthy()
    expect(within(check).getByText('7')).toBeTruthy()
    expect(within(check).getByText('Karantinda: 1')).toBeTruthy()
  })

  it('explains an empty receipt list instead of showing a blank table', async () => {
    const calls = stubApi(() => undefined)
    renderAt('/cheklar?tab=cheklar')
    expect(await screen.findByText('Hali chek yuborilmagan')).toBeTruthy()
    expect(screen.queryByRole('table')).toBeNull()
    expect(calls.find((c) => c.url.pathname.endsWith('/fiscal/receipts'))?.url.searchParams.get('source_id')).toBe(
      'soliq_receipt_check',
    )
  })

  it('submits a transcription only after every line is confirmed and the entry attested', async () => {
    const user = userEvent.setup()
    const calls = stubApi(({ url, method }) => {
      if (method === 'POST' && url.pathname.endsWith('/receipt-checks/link')) return { body: PARSED }
      if (method === 'POST' && url.pathname.endsWith('/receipt-checks')) {
        return { status: 201, body: { receipt_id: 'r-1', outcome: 'new', reliability_state: 'accepted', signals: 0, mappings_created: 0 } }
      }
      return undefined
    })
    renderAt('/cheklar?tab=kiritish')
    await user.type(await screen.findByLabelText('QR havola'), LINK_URL)
    await user.click(screen.getByRole('button', { name: 'Havolani tekshirish' }))
    expect(await screen.findByText('TESTFM0000000009')).toBeTruthy()
    expect(calls.find((c) => c.url.pathname.endsWith('/receipt-checks/link'))?.body).toEqual({ url: LINK_URL })

    await user.type(screen.getByLabelText(/Sotuvchi STIR/), '300000009')
    await user.type(screen.getByLabelText('JAMI, so‘m'), '14500')
    await user.type(screen.getByLabelText('Mahsulot nomi (chekdagidek)'), 'TEST non')
    await user.type(screen.getByLabelText(/^Summa, so‘m/), '14500')
    await user.click(screen.getByRole('button', { name: 'Chekni yuborish' }))
    expect(await screen.findByText('1-satr: rasmiy sahifa bilan solishtirib tasdiqlang.')).toBeTruthy()
    expect(calls.some((c) => c.url.pathname.endsWith('/receipt-checks') && c.method === 'POST')).toBe(false)

    await user.click(screen.getByRole('checkbox', { name: 'Rasmiy sahifa bilan solishtirdim' }))
    await user.click(screen.getByRole('checkbox', { name: /Rasmiy chek sahifasini o‘z brauzerimda ochdim/ }))
    await user.click(screen.getByRole('button', { name: 'Chekni yuborish' }))
    expect(await screen.findByText('Chek saqlandi')).toBeTruthy()
    const sent = calls.find((c) => c.url.pathname.endsWith('/receipt-checks') && c.method === 'POST')
    expect(sent?.body).toMatchObject({
      url: LINK_URL,
      merchant_tin: '300000009',
      total_amount: '14500.00',
      attested: true,
      entry_method: 'manual',
      lines: [{ line_no: 1, product_name: 'TEST non', quantity: '1.000', unit: 'dona', line_amount: '14500.00', confirmed: true }],
    })
  })

  it('starts a different receipt from an empty draft: no confirmation or attestation carries over', async () => {
    const user = userEvent.setup()
    stubApi(({ url, method, body }) =>
      method === 'POST' && url.pathname.endsWith('/receipt-checks/link')
        ? { body: { ...PARSED, url: (body as { url: string }).url } }
        : undefined,
    )
    renderAt('/cheklar?tab=kiritish')
    const field = await screen.findByLabelText('QR havola')
    await user.type(field, LINK_URL)
    await user.click(screen.getByRole('button', { name: 'Havolani tekshirish' }))
    await user.click(await screen.findByRole('checkbox', { name: 'Rasmiy sahifa bilan solishtirdim' }))
    await user.click(screen.getByRole('checkbox', { name: /Rasmiy chek sahifasini o‘z brauzerimda ochdim/ }))
    await user.type(screen.getByLabelText(/Sotuvchi STIR/), '300000009')

    await user.clear(field)
    await user.type(field, LINK_URL.replace('r=901', 'r=902'))
    await user.click(screen.getByRole('button', { name: 'Havolani tekshirish' }))
    const confirm = await screen.findByRole('checkbox', { name: 'Rasmiy sahifa bilan solishtirdim' })
    expect((confirm as HTMLInputElement).checked).toBe(false)
    const attest = screen.getByRole('checkbox', { name: /Rasmiy chek sahifasini o‘z brauzerimda ochdim/ })
    expect((attest as HTMLInputElement).checked).toBe(false)
    expect((screen.getByLabelText(/Sotuvchi STIR/) as HTMLInputElement).value).toBe('')
  })

  it('refuses the entry form without fiscal.submit', async () => {
    permissions.delete('fiscal.submit')
    stubApi(() => undefined)
    renderAt('/cheklar?tab=kiritish')
    expect(await screen.findByText('Chek yuborish: ruxsat yo‘q')).toBeTruthy()
    expect(screen.queryByLabelText('QR havola')).toBeNull()
  })
})
