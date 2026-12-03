// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { MonitoringRule } from '../uzex/types'
import type { MethodOut } from './api'
import { formatParam } from './api'
import { MethodSummary } from './MethodSummary'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const RULES: MonitoringRule[] = [
  { rule_id: 'old_rule', version: '0.9', params: {}, description_uz: 'Eski qoida.', legal_basis: null, active: false },
  {
    rule_id: 'sharp_price_swing',
    version: '1.2',
    params: { window_days: 30, comparison: '>=' },
    description_uz: 'Narx 30 kun ichida asosiy stavkaga teng yoki undan ko‘p oshdi.',
    legal_basis: '716-son qaror Nizomining 3-bandi',
    active: true,
  },
]
const METHODS: MethodOut[] = [
  {
    method_id: 'robust_z_returns',
    version: '1.0',
    owner: 'screening',
    name_uz: 'Robust z-baho (log o‘zgarishlar)',
    description_uz: 'Median va MAD bo‘yicha standartlangan o‘zgarish.',
    thresholds: { k: 3.5, floor_log: 0.01, bands: [1, 2] },
    prerequisites: {},
    references: [],
  },
]

type Reply = { status?: number; body: unknown } | 'pending'

function stubApi(rules: Reply, methods: Reply) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string) => {
      const path = new URL(input, 'http://localhost').pathname
      const reply = path.endsWith('/surveillance/rules') ? rules : path.endsWith('/analysis/methods') ? methods : { status: 404, body: {} }
      if (reply === 'pending') return new Promise<never>(() => {})
      const status = reply.status ?? 200
      return new Response(JSON.stringify(reply.body), {
        status,
        headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' },
      })
    }),
  )
}

function renderSummary() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MethodSummary />
    </QueryClientProvider>,
  )
}

const section = (title: string) => screen.getByRole('heading', { name: title }).closest('section') as HTMLElement

describe('MethodSummary', () => {
  it('lists every rule and method from the API on one line each, active rules first, thresholds as written', async () => {
    stubApi({ body: RULES }, { body: METHODS })
    renderSummary()
    await screen.findByText('sharp_price_swing')
    const rules = within(section('Kuzatuv qoidalari')).getAllByRole('listitem')
    expect(rules.map((li) => li.querySelector('span')?.textContent)).toEqual(['sharp_price_swing', 'old_rule'])
    expect(rules[0].textContent).toContain('v1.2')
    expect(rules[0].textContent).toContain('Asos: 716-son qaror Nizomining 3-bandi.')
    expect(rules[0].textContent).toContain('window_days = 30, comparison = >=')
    expect(rules[1].textContent).toContain('(nofaol)')
    const methods = within(section('Tahlil usullari')).getAllByRole('listitem')
    expect(methods).toHaveLength(1)
    expect(methods[0].textContent).toContain('Robust z-baho (log o‘zgarishlar)')
    expect(methods[0].textContent).toContain('k = 3.5, floor_log = 0.01, bands = [1,2]') // not re-rounded or localised
  })

  it('says that signals are leads and scores are ranks', async () => {
    stubApi({ body: RULES }, { body: METHODS })
    renderSummary()
    expect(screen.getByText(/qoidabuzarlik xulosasi emas/).textContent).toContain('Ball — tartib, ehtimollik emas')
  })

  it('shows each list’s own loading and error state, never a restated threshold', async () => {
    stubApi('pending', { status: 403, body: { title: 'Ruxsat yo‘q', status: 403, code: 'forbidden' } })
    renderSummary()
    expect(await within(section('Tahlil usullari')).findByText('Tahlil usullari yuklanmadi')).toBeTruthy()
    expect(within(section('Tahlil usullari')).getByText(/Ruxsat yo‘q/)).toBeTruthy()
    expect(within(section('Kuzatuv qoidalari')).queryAllByRole('listitem')).toHaveLength(0)
    expect(document.body.textContent).not.toMatch(/\d+ ?%/)
  })

  it('says so when a list is empty', async () => {
    stubApi({ body: [] }, { body: [] })
    renderSummary()
    expect(await screen.findByText('Qoidalar ro‘yxati bo‘sh.')).toBeTruthy()
    expect(await screen.findByText('Usullar ro‘yxati bo‘sh.')).toBeTruthy()
  })
})

describe('formatParam', () => {
  it('prints a parameter as written in code', () => {
    expect(formatParam('k', 3.5)).toBe('k = 3.5')
    expect(formatParam('active', true)).toBe('active = true')
    expect(formatParam('basis', null)).toBe('basis = null')
    expect(formatParam('window', { days: 30 })).toBe('window = {"days":30}')
  })
})
