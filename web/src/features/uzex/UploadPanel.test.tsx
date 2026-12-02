// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { DATASETS, episode, signal } from './fixtures.test-helpers'
import { installLayoutStubs } from './testEnv.test-helpers'
import type { UploadVerification } from './types'
import { UploadPanel } from './UploadPanel'

beforeAll(() => installLayoutStubs())
afterEach(() => vi.unstubAllGlobals())

const RESULT: UploadVerification = {
  data_class: 'observed_public',
  data_class_label: 'Kuzatilgan · ochiq manba (yuklovchi e’lon qilgan)',
  rejected_total: 1,
  episodes_total: 1,
  signals_total: 1,
  limitations: [],
  file_sha256: 'a'.repeat(64),
  rows_read: 12,
  rows_accepted: 11,
  rejected: [{ line: 7, column: 'price', reason: 'Narx son emas' }],
  series: 1,
  episodes: [episode({ observation_ids: ['line:3', 'line:4', 'line:5'] })],
  signals: [signal({ evidence_observation_ids: ['line:4', 'line:5'] })],
  rules: [{ rule_id: 'sudden_increase', version: 'v1', params: {}, description_uz: '', legal_basis: null, active: true }],
}

function renderPanel() {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <UploadPanel />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

/** A JSON response; the panel also reads the stored datasets (price type labels), answered with DATASETS. */
const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
const isDatasets = (input: string) => input.endsWith('/surveillance/datasets')

/** Choose the declared class through react-aria's hidden native select (the same state as the visible picker). */
function declareClass(value: string) {
  const select = document.querySelector('select') as HTMLSelectElement
  fireEvent.change(select, { target: { value } })
}

const isDisabled = (el: HTMLElement) => el.hasAttribute('disabled') || el.getAttribute('aria-disabled') === 'true'

describe('UploadPanel', () => {
  it('posts the file with its declared class and shows the recomputed card with line numbers', async () => {
    let sent: FormData | undefined
    const fetchMock = vi.fn(async (input: string, init?: RequestInit) => {
      if (isDatasets(input)) return json(DATASETS)
      sent = init?.body as FormData
      return new Response(JSON.stringify(RESULT), { status: 200, headers: { 'Content-Type': 'application/json' } })
    })
    vi.stubGlobal('fetch', fetchMock)
    renderPanel()

    const submit = screen.getByRole('button', { name: 'Tekshirish' })
    expect(submit.hasAttribute('disabled') || submit.getAttribute('aria-disabled') === 'true').toBe(true)

    const file = new File(['date,entity\n'], 'judge.csv', { type: 'text/csv' })
    fireEvent.change(screen.getByLabelText('Fayl'), { target: { files: [file] } })
    // No class is preselected: the file cannot be checked until its declared class is chosen.
    expect(isDisabled(screen.getByRole('button', { name: 'Tekshirish' }))).toBe(true)
    declareClass('observed_authorized')
    fireEvent.click(screen.getByRole('button', { name: 'Tekshirish' }))

    const card = await screen.findByRole('article', { name: 'Tekshiruv natijasi' })
    const posts = fetchMock.mock.calls.filter((c) => c[1]?.method === 'POST')
    expect(posts.map((c) => c[0])).toEqual(['/api/v1/surveillance/verify-upload'])
    expect(sent).toBeInstanceOf(FormData)
    expect((sent!.get('file') as File).name).toBe('judge.csv')
    expect(sent!.get('data_class')).toBe('observed_authorized')
    expect(within(card).getByText('fayl e’lon qilgan sinf')).toBeTruthy()

    expect(within(card).getByText('a'.repeat(64))).toBeTruthy()
    // Episode rows name the price type by its stored label, not its code.
    expect(await within(card).findByText('sugar · Minimal narx')).toBeTruthy()
    const rejected = within(card).getByRole('table', { name: /Rad etilgan qatorlar/ })
    expect(within(rejected).getByText('7')).toBeTruthy()
    expect(within(rejected).getByText('Narx son emas')).toBeTruthy()
    const episodes = within(card).getByRole('table', { name: /Epizodlar \(1\)/ })
    expect(within(episodes).getByText('3–5')).toBeTruthy()
    expect(within(card).getByText('4–5')).toBeTruthy()
    expect(within(card).getByText(/huquqbuzarlik xulosasi emas/)).toBeTruthy()
  })

  it('shows the server problem when the file is refused', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        new Response(JSON.stringify({ title: 'Xato', status: 422, detail: 'Sarlavha CSV v1 emas', code: 'invalid_csv' }), {
          status: 422,
          headers: { 'Content-Type': 'application/problem+json' },
        }),
      ),
    )
    renderPanel()
    fireEvent.change(screen.getByLabelText('Fayl'), { target: { files: [new File(['x'], 'bad.csv')] } })
    declareClass('observed_public')
    fireEvent.click(screen.getByRole('button', { name: 'Tekshirish' }))
    expect(await screen.findByText('Fayl tekshirilmadi')).toBeTruthy()
    expect(screen.getByText('Sarlavha CSV v1 emas')).toBeTruthy()
  })

  it('opens a long result short and shows every episode and signal on request', async () => {
    const many: UploadVerification = {
      ...RESULT,
      episodes: Array.from({ length: 14 }, (_, i) => episode({ id: `ep${i}`, episode_key: `k${i}`, observation_ids: [`line:${i + 2}`] })),
      signals: Array.from({ length: 7 }, (_, i) => signal({ id: `s${i}`, signal_key: `sk${i}`, title: `Signal ${i}` })),
    }
    vi.stubGlobal('fetch', vi.fn(async (input: string) => (isDatasets(input) ? json(DATASETS) : json(many))))
    renderPanel()
    fireEvent.change(screen.getByLabelText('Fayl'), { target: { files: [new File(['x'], 'long.csv')] } })
    declareClass('observed_public')
    fireEvent.click(screen.getByRole('button', { name: 'Tekshirish' }))
    const episodes = await screen.findByRole('table', { name: /Epizodlar \(14\)/ })
    expect(within(episodes).getAllByRole('row')).toHaveLength(11)
    fireEvent.click(screen.getByRole('button', { name: /Barcha 14 epizodni ko‘rsatish/ }))
    expect(within(episodes).getAllByRole('row')).toHaveLength(15)
    expect(screen.queryByText('Signal 6')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: /Barcha 7 signalni ko‘rsatish/ }))
    expect(screen.getByText('Signal 6')).toBeTruthy()
  })

  it('takes the server sample with its published class in one step and checks it', async () => {
    const posted: FormData[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: string, init?: RequestInit) => {
        if (input.endsWith('/surveillance/upload-sample')) {
          return new Response('date,entity\n2024-01-02,E1\n', {
            status: 200,
            headers: {
              'Content-Type': 'text/csv; charset=utf-8',
              'Content-Disposition': 'attachment; filename="uzex-shakar-2024.v1.csv"',
              'X-Data-Class': 'observed_public',
            },
          })
        }
        if (isDatasets(input)) return json(DATASETS)
        posted.push(init?.body as FormData)
        return new Response(JSON.stringify(RESULT), { status: 200, headers: { 'Content-Type': 'application/json' } })
      }),
    )
    renderPanel()
    fireEvent.click(screen.getByRole('button', { name: 'Maʼlumotnoma faylini olish' }))
    expect(await screen.findByText(/uzex-shakar-2024\.v1\.csv ·/)).toBeTruthy()
    expect((document.querySelector('select') as HTMLSelectElement).value).toBe('observed_public')
    fireEvent.click(screen.getByRole('button', { name: 'Tekshirish' }))
    await screen.findByRole('article', { name: 'Tekshiruv natijasi' })
    expect((posted[0].get('file') as File).name).toBe('uzex-shakar-2024.v1.csv')
    expect(posted[0].get('data_class')).toBe('observed_public')
  })

  it('says so when the sample cannot be fetched', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        new Response(JSON.stringify({ title: 'Topilmadi', status: 404, detail: 'Fayl serverda topilmadi.', code: 'upload_sample_missing' }), {
          status: 404,
          headers: { 'Content-Type': 'application/problem+json' },
        }),
      ),
    )
    renderPanel()
    fireEvent.click(screen.getByRole('button', { name: 'Maʼlumotnoma faylini olish' }))
    expect((await screen.findByRole('alert')).textContent).toContain('Maʼlumotnoma fayli olinmadi')
    expect(isDisabled(screen.getByRole('button', { name: 'Tekshirish' }))).toBe(true)
  })
})
