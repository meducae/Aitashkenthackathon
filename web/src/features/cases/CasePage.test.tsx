// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { ToastProvider } from '../../design-system/components'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import CasePage from './CasePage'
import { DETAIL, EVIDENCE, ME, problem, stubApi, type Reply } from './fixtures.test-helpers'

const isDisabled = (el: HTMLElement) => el.hasAttribute('disabled') || el.getAttribute('aria-disabled') === 'true'
const permissions = new Set<string>()
vi.mock('../../app/auth', () => ({ useAuth: () => ({ user: ME, can: (p: string) => permissions.has(p) }) }))

beforeAll(() => installLayoutStubs())
beforeEach(() => {
  permissions.clear()
  permissions.add('cases.read')
  permissions.add('cases.edit')
})
afterEach(() => vi.unstubAllGlobals())

const ROUTES: Record<string, Reply> = {
  '/api/v1/cases/c-1': { body: DETAIL },
  '/api/v1/cases/c-1/events': {
    body: [{ id: 1, at: '2026-12-01T09:00:00Z', actor: ME, type: 'created', data: { title: DETAIL.title } }],
  },
  '/api/v1/cases/c-1/reports': { body: [] },
}

function renderPage(path = '/tekshiruvlar/c-1') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/tekshiruvlar/:caseId" element={<CasePage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

describe('CasePage', () => {
  it('shows the case, its signals with drill-down, the evidence timeline and the note chain', async () => {
    stubApi(ROUTES)
    renderPage()
    expect(await screen.findByRole('heading', { level: 1, name: DETAIL.title })).toBeTruthy()
    expect(screen.getByText('Statistik signal huquqiy xulosa emas', { exact: false })).toBeTruthy()
    expect((screen.getByRole('link', { name: 'Epizodni ochish' })).getAttribute('href')).toBe(
      '/uzex/E7?dataset=uzex_registry_sample&product=sugar%7E1&price_type=executed&date=2025-03-14&eval=1',
    )
    expect((screen.getByRole('list', { name: 'Dalillar xronologiyasi' })).textContent).toContain('Narx sinxronligi')
    const superseded = screen.getByText('Birinchi izoh.')
    expect(superseded.tagName).toBe('S')
    expect(screen.getByText('Tuzatilgan izoh.').tagName).not.toBe('S')
    expect(await screen.findByText('Tekshiruv ochildi')).toBeTruthy()
    expect(screen.getByText('Bozor (sub’ekt ko‘rsatilmagan)')).toBeTruthy()
  })

  it('names the dataset, the product, the rule and the engine, and keeps the codes without the catalogue', async () => {
    stubApi({
      ...ROUTES,
      '/api/v1/surveillance/datasets': {
        body: [
          {
            dataset_id: 'uzex_registry_sample',
            label: 'Tashkilotchi namunasi',
            products: [{ product_key: 'sugar~1', label: 'Shakar', registry_ids: [] }],
          },
        ],
      },
    })
    const { unmount } = renderPage()
    expect(await screen.findByText('Tashkilotchi namunasi')).toBeTruthy()
    expect(screen.getByText('Shakar')).toBeTruthy()
    expect(screen.getAllByText(/^Keskin narx o‘sishi · /).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/Kunlik narx kuzatuvi/).length).toBeGreaterThan(0)
    expect(screen.queryByText(/sudden_price_increase|uzex_daily_surveillance/)).toBeNull()
    unmount()
    stubApi(ROUTES) // the catalogue answers 404: the codes stay
    renderPage()
    expect(await screen.findByText('uzex_registry_sample')).toBeTruthy()
    expect(screen.getByText('sugar~1')).toBeTruthy()
  })

  it('changes the status with a rationale and shows what the server returns', async () => {
    const calls = stubApi({
      ...ROUTES,
      'POST /api/v1/cases/c-1/status': { body: { ...DETAIL, status: 'awaiting_evidence', allowed_transitions: ['in_review'] } },
    })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Dalil kutish' }))
    const dialog = await screen.findByRole('dialog')
    const confirm = within(dialog).getByRole('button', { name: 'Tasdiqlash' })
    expect(isDisabled(confirm)).toBe(true)
    fireEvent.change(within(dialog).getByRole('textbox', { name: /Sabab/ }), { target: { value: 'Bojxona ma’lumoti kutilmoqda.' } })
    fireEvent.click(confirm)
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ to: 'awaiting_evidence', rationale: 'Bojxona ma’lumoti kutilmoqda.' })
    expect(await screen.findAllByText('Dalil kutilmoqda')).not.toHaveLength(0)
  })

  it('shows the server refusal inside the dialog', async () => {
    stubApi({ ...ROUTES, 'POST /api/v1/cases/c-1/status': problem(409, 'invalid_transition', 'Bu holatga o‘tib bo‘lmaydi.') })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Dalil kutish' }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByRole('textbox', { name: /Sabab/ }), { target: { value: 'x' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Tasdiqlash' }))
    expect(await within(dialog).findByText('Bu holatga o‘tib bo‘lmaydi.', { exact: false })).toBeTruthy()
  })

  it('lets a supervisor outside the case write only the review comment', async () => {
    stubApi({ ...ROUTES, '/api/v1/cases/c-1': { body: { ...DETAIL, permissions: ['decide'] } } })
    renderPage()
    await screen.findByRole('heading', { level: 1, name: DETAIL.title })
    expect(screen.getByRole('button', { name: 'Izoh qo‘shish' })).toBeTruthy()
    expect(screen.getAllByText('Nazoratchi izohi').length).toBeGreaterThan(0) // the only kind offered (review R2)
    expect(screen.queryByText('Muqobil izoh')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Tuzatish' })).toBeNull()
  })

  it('marks a demo case in its header, and an ordinary one without', async () => {
    stubApi({ ...ROUTES, '/api/v1/cases/c-1': { body: { ...DETAIL, demo: true } } })
    const { unmount } = renderPage()
    await screen.findByRole('heading', { level: 1, name: DETAIL.title })
    expect(screen.getByText('Namuna maʼlumot')).toBeTruthy()
    expect(screen.getByText(/haqiqiy bozor maʼlumoti emas/)).toBeTruthy() // read by assistive technology
    unmount()
    vi.unstubAllGlobals()
    stubApi(ROUTES)
    renderPage()
    await screen.findByRole('heading', { level: 1, name: DETAIL.title })
    expect(screen.queryByText('Namuna maʼlumot')).toBeNull()
  })

  it('offers no editing on a read-only case', async () => {
    stubApi({ ...ROUTES, '/api/v1/cases/c-1': { body: { ...DETAIL, permissions: [], allowed_transitions: [] } } })
    renderPage()
    await screen.findByRole('heading', { level: 1, name: DETAIL.title })
    expect(screen.queryByRole('button', { name: 'Izoh qo‘shish' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Tuzatish' })).toBeNull()
    expect(screen.queryByRole('group', { name: 'Holatni o‘zgartirish' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'HTML hisobot tuzish' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Dalil sifatida saqlash' })).toBeNull()
  })

  it('corrects a note by superseding it', async () => {
    const calls = stubApi({
      ...ROUTES,
      '/api/v1/cases/c-1': { body: { ...DETAIL, notes: [DETAIL.notes[0]] } },
      'POST /api/v1/cases/c-1/notes': { status: 201, body: DETAIL.notes[1] },
    })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Tuzatish' }))
    const body = screen.getByRole('textbox', { name: /Matn/ })
    expect(((body) as HTMLInputElement).value).toBe('Birinchi izoh.')
    fireEvent.change(body, { target: { value: 'Tuzatilgan izoh.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Tuzatishni saqlash' }))
    await waitFor(() => expect(calls.some((c) => c.method === 'POST')).toBe(true))
    expect(calls.find((c) => c.method === 'POST')?.body).toMatchObject({
      kind: 'note',
      body: 'Tuzatilgan izoh.',
      supersedes_id: 'n-1',
    })
  })

  it('requests a report and lists it when the job has produced it', async () => {
    let reports: unknown[] = []
    stubApi({
      ...ROUTES,
      '/api/v1/cases/c-1': { body: { ...DETAIL, permissions: ['edit', 'export'] } },
      '/api/v1/cases/c-1/reports': () => ({ body: reports }),
      'POST /api/v1/cases/c-1/reports': () => {
        reports = [
          {
            id: 'r-1',
            format: 'html',
            data_classes: ['synthetic_evaluation'],
            content_sha256: 'b'.repeat(64),
            bytes: 20480,
            snapshot_id: 'snp_1',
            generated_by: ME,
            generated_at: '2026-12-01T11:00:00Z',
          },
        ]
        return { status: 202, body: { job_id: 'j-1', status: 'queued', kind: 'investigations.report' } }
      },
    })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'HTML hisobot tuzish' }))
    expect((await screen.findByRole('link', { name: 'Yuklab olish' }, { timeout: 4000 })).getAttribute('href')).toBe(
      '/api/v1/reports/r-1/download',
    )
  })

  it('explains the assessed priority apart from the analyst priority and the reliability notes', async () => {
    stubApi({ ...ROUTES, '/api/v1/cases/c-1': { body: { ...DETAIL, priority: 'low' } } })
    renderPage()
    expect(await screen.findByText('Hisoblangan daraja: Yuqori')).toBeTruthy()
    expect(screen.getByText('Tahlilchi belgilagan ustuvorlik: Past', { exact: false })).toBeTruthy()
    expect(screen.getByRole('list', { name: 'Qoida asoslari' }).textContent).toContain('1-qoida')
    expect(screen.getByText('Hissa qo‘shgan signallar (1)')).toBeTruthy()
    expect(screen.getByText('Ma’lumot ishonchliligi (darajani o‘zgartirmaydi)')).toBeTruthy()
    expect(screen.getByText('qoidabuzarlik ehtimoli emas', { exact: false })).toBeTruthy()
  })

  it('shows the scope the case was opened from', async () => {
    const market = 'district:toshkent_shahri:1726290'
    stubApi({ ...ROUTES, '/api/v1/cases/c-1': { body: { ...DETAIL, entity_ids: ['E-1', 'E-2'], market_id: market } } })
    renderPage()
    expect(await screen.findByText('E-1, E-2')).toBeTruthy()
    expect(screen.getByText(market)).toBeTruthy()
  })

  it('says when no tier could be assessed', async () => {
    const none = {
      tier: null,
      rule_version: '1',
      reasons: ['Xulq-atvor signali bog‘lanmagan.'],
      contributors: [],
      reliability: [],
      note: 'Daraja — navbat uchun.',
    }
    stubApi({ ...ROUTES, '/api/v1/cases/c-1': { body: { ...DETAIL, priority_assessment: none } } })
    renderPage()
    expect(await screen.findByText('Daraja hisoblanmagan')).toBeTruthy()
    expect(screen.queryByText('Hissa qo‘shgan signallar', { exact: false })).toBeNull()
  })

  it('pins a linked signal as frozen evidence', async () => {
    const calls = stubApi({ ...ROUTES, 'POST /api/v1/cases/c-1/evidence': { status: 201, body: { id: 'ev-2' } } })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Dalil sifatida saqlash' }))
    expect(await screen.findByText('Dalil sifatida saqlandi.')).toBeTruthy()
    const post = calls.find((c) => c.method === 'POST' && c.url.pathname === '/api/v1/cases/c-1/evidence')
    expect(post?.body).toEqual({
      kind: 'signal_snapshot',
      title: 'Signal: Shakar narxi 12 kunda 18% oshdi',
      signal_id: 's-1',
    })
  })

  it('shows an external document record and the hypothesis events in the history', async () => {
    const doc = { ...EVIDENCE, id: 'ev-3', kind: 'external_document', title: 'Aksiya bayonnomasi', data_class: 'observed_public' }
    stubApi({
      ...ROUTES,
      '/api/v1/cases/c-1': { body: { ...DETAIL, evidence: [doc] } },
      '/api/v1/cases/c-1/evidence/ev-3': {
        body: {
          ...doc,
          payload: {
            document: { sha256: 'f'.repeat(64), file_name: 'aksiya.pdf' },
            rows: [
              { kind: 'promotion', discount_percent: 10 },
              { kind: 'cost', amount: '1200' },
            ],
          },
        },
      },
      '/api/v1/cases/c-1/events': {
        body: [{ id: 2, at: '2026-12-02T09:00:00Z', actor: ME, type: 'hypothesis.reviewed', data: { evaluation_id: 'h-1' } }],
      },
    })
    renderPage()
    expect(await screen.findByText('Gipoteza bahosi ko‘rib chiqildi')).toBeTruthy()
    expect(screen.getByText('Tashqi hujjat')).toBeTruthy()
    expect(screen.getByText('tahlilchi e’lon qilgan sinf')).toBeTruthy() // the analyst declared it (review I1)
    fireEvent.click(screen.getByRole('button', { name: 'Ko‘rish' }))
    expect(await screen.findByText('aksiya.pdf')).toBeTruthy()
    expect(screen.getByText('f'.repeat(64))).toBeTruthy()
    const table = screen.getByRole('table')
    for (const column of ['kind', 'discount_percent', 'amount']) {
      expect(within(table).getByRole('columnheader', { name: column })).toBeTruthy()
    }
  })

  it('says a permission denial plainly, with no retry that could never succeed', async () => {
    stubApi({ '/api/v1/cases/c-1': problem(403, 'forbidden', 'Bu amal uchun ruxsatingiz yo‘q.') })
    renderPage()
    expect(await screen.findByRole('heading', { level: 1, name: 'Tekshiruv: ruxsat yo‘q' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: /Qayta urinish/ })).toBeNull()
  })

  it('offers a retry on a server error, under the page h1', async () => {
    stubApi({ '/api/v1/cases/c-1': problem(503, 'unavailable', 'Xizmat vaqtincha ishlamayapti.') })
    renderPage()
    expect(await screen.findByRole('heading', { level: 1, name: 'Tekshiruv yuklanmadi' })).toBeTruthy()
    expect(screen.getByRole('button', { name: /Qayta urinish/ })).toBeTruthy()
  })

  it('says a case the user cannot see does not exist', async () => {
    stubApi({ '/api/v1/cases/does-not-exist': problem(404, 'case_not_found', 'Tekshiruv topilmadi.') })
    renderPage('/tekshiruvlar/does-not-exist')
    // the 404 is the whole page: its title is the page's one h1 (simweb's directive 14 §8 audit, D3)
    expect(await screen.findByRole('heading', { level: 1, name: 'Tekshiruv topilmadi' })).toBeTruthy()
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
    expect((screen.getByRole('link', { name: 'Tekshiruvlar navbati' })).getAttribute('href')).toBe( '/tekshiruvlar')
  })
})
