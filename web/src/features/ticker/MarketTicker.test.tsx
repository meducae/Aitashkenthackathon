// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import retailJson from '../sources/fixtures/market-watch.retail.json'
import ureaJson from '../sources/fixtures/market-watch.urea.json'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { problemMessage } from '../../api/client'
import { tickerQuery } from './api'
import { MarketTicker, MarketTickerView } from './MarketTicker'
import { EMPTY_TERMINAL_STATE } from '../../workspace/terminal'
import type { MarketWatchOut, MarketWatchRow } from './types'

const getJson = vi.hoisted(() => vi.fn())
vi.mock('../../api/client', async (importOriginal) => ({ ...(await importOriginal<typeof import('../../api/client')>()), getJson }))
// The content tests read the still strip (reduced motion); the moving strip has its own tests below.
const motion = vi.hoisted(() => ({ reduced: true }))
vi.mock('../../design-system/motion', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../design-system/motion')>()),
  useReducedMotion: () => motion.reduced,
}))

// Real read-model responses (data's fixtures, snapshot snp_p0_check3).
const retail = retailJson as unknown as MarketWatchOut
const urea = ureaJson as unknown as MarketWatchOut
const NNBSP = '\u202f' // the thousands separator lib/format prints

afterEach(() => {
  cleanup()
  getJson.mockReset()
})

const items = () => screen.getAllByRole('button', { pressed: false }).concat(screen.queryAllByRole('button', { pressed: true }))
const item = (name: RegExp) => screen.getByRole('button', { name })
const priceOf = (el: HTMLElement) => el.querySelector('[data-new], [class*="price"]') as HTMLElement

describe('MarketTickerView', () => {
  it('shows each product of the curated default once, as the read model gives it', () => {
    render(<MarketTickerView data={retail} onSelect={() => undefined} />)
    expect(items()).toHaveLength(9) // narx.stat.uz weekly rows (primary); SIAT's monthly rows are not the default
    const sugar = item(/^Shakar: /)
    expect(sugar.textContent).toContain(`12${NNBSP}222${NNBSP}712 so‘m/t`)
    expect(sugar.textContent).toContain('−0,64%16.11–23.11')
    expect(sugar.querySelector('[data-direction="down"]')).not.toBeNull()
    expect(sugar.textContent).toContain('Chakana · haftalik · 23.11.2026 · narx.stat.uz (yangi)')
    // The name says it all for assistive technology: price, unit, date, frequency, change with its interval, source.
    expect(sugar.getAttribute('title')).toBe(
      `Shakar: 12${NNBSP}222${NNBSP}712 so‘m/t, o‘rtacha bozor narxi, 23.11.2026, haftalik. O‘zgarish 16.11–23.11: −0,64%. ` +
        'Chakana. Manba: narx.stat.uz: hududlar bo‘yicha haftalik narxlar, yangi.',
    )
    // Two flours are told apart by their spec.
    expect(item(/^Un \(Bug‘doy uni \(1-nav\)\): /)).toBeTruthy()
    expect(item(/^Un \(Bug‘doy uni \(oliy nav\)\): /)).toBeTruthy()
  })

  it('dims a row whose source stopped reporting, says so, and puts it after the current ones', () => {
    const data = structuredClone(retail)
    const rows = data.groups[0].rows.filter((r) => r.primary)
    const sugar = rows.find((r) => r.product_label === 'Shakar')!
    sugar.coverage = { ...sugar.coverage, stale: true, note: 'oxirgi kuzatuv 2021' }
    render(<MarketTickerView data={data} onSelect={() => undefined} />)
    const stale = item(/^Shakar: /)
    expect(stale.closest('li')!.hasAttribute('data-stale')).toBe(true)
    expect(stale.textContent).toContain('eskirgan')
    expect(stale.getAttribute('title')).toContain('Eskirgan: manba yangi kuzatuv bermayapti (oxirgi kuzatuv 2021).')
    expect(items().at(-1)).toBe(stale)
    expect(document.querySelectorAll('li[data-stale]')).toHaveLength(1) // only that row
  })

  it('shows a selected dataset’s rows instead, at their own grain', () => {
    render(<MarketTickerView data={retail} datasetId="siat_3780" onSelect={() => undefined} />)
    expect(items()).toHaveLength(10)
    const wheat = item(/^Bug‘doy: /)
    expect(wheat.textContent).toContain('okt 2026')
    expect(item(/^Shakar: /).textContent).toContain('sen 2026–okt 2026')
  })

  it('shows a range as its band and appends no unit the source does not state', () => {
    render(<MarketTickerView data={urea} />)
    const rows = urea.groups[0].rows
    const band = rows.find((r) => r.price_unit_label === 'so‘m/t' && r.latest.value_min === '4501090') as MarketWatchRow
    const lot = rows.find((r) => r.price_unit_label === null && r.latest.value_min === '460182') as MarketWatchRow
    const bandItem = screen.getByTitle(new RegExp(`^Karbamid \\(${escape(band.spec_label)}\\)`))
    expect(bandItem.textContent).toContain(`4${NNBSP}501${NNBSP}090–4${NNBSP}503${NNBSP}777 so‘m/t`)
    const lotItem = screen.getByTitle(new RegExp(`^Karbamid \\(${escape(lot.spec_label)}\\)`))
    expect(lotItem.textContent).toContain(`460${NNBSP}182–460${NNBSP}182 so‘m`)
    expect(lotItem.textContent).not.toContain('so‘m/t')
    expect(lotItem.getAttribute('title')).toContain('so‘m, birlik manbada ko‘rsatilmagan')
    // No previous observation: no change is shown, and the reason is said.
    expect(lotItem.querySelector('[data-direction]')).toBeNull()
    expect(lotItem.getAttribute('title')).toContain('O‘zgarish taqqoslanmaydi: Oldingi kuzatuv yo‘q.')
    expect(lotItem.querySelector('[data-sparkline]')).toBeNull() // one point: no sparkline
    expect(bandItem.querySelector('[data-sparkline] path')?.getAttribute('d')).toMatch(/Z$/) // the band, closed
  })

  it('transitions an item only when its latest observations change, never for a reload or a new snapshot', () => {
    const { rerender } = render(<MarketTickerView data={retail} />)
    const sugarPrice = () => priceOf(screen.getByTitle(/^Shakar: /))
    expect(document.querySelectorAll('[data-new]')).toHaveLength(0) // the first response is the baseline
    const reloaded = { ...retail, snapshot_id: 'snp_next', computed_at: '2026-12-04T09:00:00+05:00' }
    rerender(<MarketTickerView data={reloaded} />)
    expect(document.querySelectorAll('[data-new]')).toHaveLength(0)
    const before = sugarPrice()
    const next = withRow(reloaded, (r) => r.product_label === 'Shakar' && !!r.primary, (r) => ({
      ...r,
      latest: { ...r.latest, period: '2026-11-30', value: '12300000', ref: 'next-ref', observation_ids: ['obs-next'] },
    }))
    rerender(<MarketTickerView data={next} />)
    const changed = [...document.querySelectorAll('[data-new]')]
    expect(changed).toHaveLength(1)
    expect(changed[0].closest('[title]')?.getAttribute('title')).toContain(`Shakar: 12${NNBSP}300${NNBSP}000 so‘m/t, o‘rtacha bozor narxi, 30.11.2026`)
    expect(sugarPrice()).not.toBe(before) // a new element, so the transition starts once
  })

  it('keeps demo rows in their own labelled group', () => {
    const demoRow = { ...retail.groups[0].rows[0], row_id: 'demo|milk', group: 'demo', demo: true, primary: false, product_id: 'milk_packaged', product_label: 'Sut', spec_label: null } as MarketWatchRow
    const data = {
      ...retail,
      groups: [...retail.groups, { group: 'demo', label: 'Namuna maʼlumot', data_classes: ['synthetic_demo'], demo: true, rows: [demoRow], scale: { min: null, max: null } }],
    } as MarketWatchOut
    render(<MarketTickerView data={data} onSelect={() => undefined} />)
    const observed = screen.getByRole('group', { name: 'Kuzatilgan narxlar' })
    const demo = screen.getByRole('group', { name: 'Namuna maʼlumot' })
    expect(within(observed).queryByRole('button', { name: /^Sut: / })).toBeNull()
    expect(within(demo).getByRole('button', { name: /^Sut: / })).toBeTruthy()
    expect(demo.textContent).toContain('Namuna maʼlumot') // the badge
  })

  it('lists a product without a price in this scope, with the reason', () => {
    render(<MarketTickerView data={retail} />)
    const gaps = screen.getByRole('group', { name: 'Narx yo‘q' })
    expect(gaps.textContent).toContain('Sut (qadoqlangan)narx yo‘q')
    expect(gaps.textContent).toContain(retail.unavailable[0].reason)
  })

  it('hands a selected item to the shell and marks the selected product', () => {
    const onSelect = vi.fn()
    render(<MarketTickerView data={retail} selected={{ product_id: 'sugar', product_key: 'sugar~25740219' }} onSelect={onSelect} />)
    const sugar = item(/^Shakar: /)
    expect(sugar.getAttribute('aria-pressed')).toBe('true')
    expect(screen.getAllByRole('button', { pressed: true })).toHaveLength(1)
    fireEvent.click(item(/^Guruch: /))
    expect(onSelect).toHaveBeenCalledWith(expect.objectContaining({ product_id: 'rice', row_id: expect.stringContaining('narxstat_weekly') }))
  })

  it('says so when the scope has no price at all', () => {
    render(<MarketTickerView data={{ ...retail, groups: [], unavailable: [] }} />)
    expect(screen.getByText('Tanlangan doirada kuzatilgan narx yo‘q.')).toBeTruthy()
  })
})

describe('MarketTicker', () => {
  function mount(url = '/monitoring') {
    const router = createMemoryRouter([{ path: '/monitoring', element: <MarketTicker /> }], { initialEntries: [url] })
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <RouterProvider router={router} />
      </QueryClientProvider>,
    )
    return router
  }

  it('asks the read model once for the view and shows its rows', async () => {
    getJson.mockResolvedValue(retail)
    mount()
    expect(screen.getByRole('region', { name: 'Bozor tikeri' }).getAttribute('aria-busy')).toBe('true')
    expect(await screen.findByRole('button', { name: /^Shakar: / })).toBeTruthy()
    expect(getJson).toHaveBeenCalledTimes(1)
    expect(getJson).toHaveBeenCalledWith('/api/v1/observations/market-watch', { registry: 'essential_goods' })
  })

  it('follows the terminal state and selects a product in it (decision 62)', async () => {
    getJson.mockResolvedValue(retail)
    const router = mount('/monitoring?market=retail&region=1726&product_id=sugar&product_key=sugar~25740219')
    expect(getJson).toHaveBeenCalledWith('/api/v1/observations/market-watch', { registry: 'essential_goods', market: 'retail', region: '1726' })
    expect((await screen.findByRole('button', { name: /^Shakar: / })).getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(screen.getByRole('button', { name: /^Guruch: / }))
    const params = new URLSearchParams(router.state.location.search)
    expect([params.get('product_id'), params.get('product_key'), params.get('market')]).toEqual(['rice', expect.stringMatching(/^rice/), 'retail'])
  })

  it('says when the prices did not load, with a retry', async () => {
    const error = new Error('tarmoq xatosi')
    getJson.mockRejectedValue(error)
    mount()
    expect((await screen.findByRole('alert')).textContent).toContain(`Bozor narxlari yuklanmadi: ${problemMessage(error)}`)
    expect(screen.getByRole('button', { name: 'Qayta urinish' })).toBeTruthy()
  })
})

describe('tickerQuery', () => {
  it('asks for the essential goods in the state’s market, place, dataset and origin; never for simulated prices', () => {
    expect(tickerQuery(EMPTY_TERMINAL_STATE)).toEqual({ registry: 'essential_goods' })
    expect(tickerQuery({ ...EMPTY_TERMINAL_STATE, market: 'exchange', district: '1726262', dataset_id: 'uzex_monitoring', origin: 'synthetic' })).toEqual({
      registry: 'essential_goods',
      market: 'exchange',
      district: '1726262',
      dataset_id: 'uzex_monitoring',
      origin: 'synthetic',
    })
    expect(tickerQuery({ ...EMPTY_TERMINAL_STATE, origin: 'simulated' })).toEqual({ registry: 'essential_goods' })
  })
})

function escape(text: string | null): string {
  return (text ?? '').replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

function withRow(data: MarketWatchOut, match: (r: MarketWatchRow) => boolean, change: (r: MarketWatchRow) => MarketWatchRow): MarketWatchOut {
  return { ...data, groups: data.groups.map((g) => ({ ...g, rows: g.rows.map((r) => (match(r) ? change(r) : r)) })) }
}

describe('MarketTickerView in motion (the user’s order)', () => {
  it('loops two copies, the second hidden from assistive technology and the keyboard, and pauses with its button', () => {
    motion.reduced = false
    try {
      const picked: string[] = []
      const { container } = render(<MarketTickerView data={retail} onSelect={(row) => picked.push(row.product_label)} />)
      const copies = container.querySelectorAll('[class*="copy"]')
      expect(copies).toHaveLength(2)
      expect(copies[1].getAttribute('aria-hidden')).toBe('true')
      expect(copies[1].hasAttribute('inert')).toBe(true)
      // Each product is offered once to the keyboard and to screen readers, however many copies move.
      const visible = within(copies[0] as HTMLElement).getAllByRole('button')
      const offered = screen.getAllByRole('button').filter((b) => !/^Lentani /.test(b.getAttribute('aria-label') ?? ''))
      expect(offered).toHaveLength(visible.length)
      // A product still selects while the strip moves.
      fireEvent.click(visible[0])
      expect(picked).toHaveLength(1)
      // The pause button stops and restarts the loop (WCAG 2.2.2).
      const marquee = container.querySelector('[class*="marquee"]') as HTMLElement
      expect(marquee.hasAttribute('data-paused')).toBe(false)
      fireEvent.click(screen.getByRole('button', { name: 'Lentani to‘xtatish' }))
      expect(marquee.hasAttribute('data-paused')).toBe(true)
      fireEvent.click(screen.getByRole('button', { name: 'Lentani davom ettirish' }))
      expect(marquee.hasAttribute('data-paused')).toBe(false)
    } finally {
      motion.reduced = true
    }
  })

  it('fades the moving strip’s ends instead of cutting items hard at the edge', async () => {
    const { readFileSync } = await import('node:fs')
    const css = readFileSync('src/features/ticker/MarketTicker.module.css', 'utf8')
    expect(css).toMatch(/\.viewport \{[^}]*mask-image: linear-gradient\(\s*to right,\s*transparent,\s*currentColor var\(--tz-space-6\)/)
  })

  it('stops the hidden top-bar copy on phones, where the page runs its own strip under the bar (review)', async () => {
    const { readFileSync } = await import('node:fs')
    const css = readFileSync('src/features/ticker/MarketTicker.module.css', 'utf8')
    expect(css).toMatch(/@media \(max-width: 767\.98px\) \{\s*\.ticker\[data-placement='topbar'\] \{\s*display: none;/)
  })

  it('keeps each price’s source and date in its title and accessible name in the compact top-bar strip', () => {
    motion.reduced = false
    try {
      const { container } = render(<MarketTickerView data={retail} onSelect={() => undefined} placement="topbar" />)
      const first = within(container.querySelector('[class*="copy"]') as HTMLElement).getAllByRole('button')[0]
      const title = first.getAttribute('title') ?? ''
      expect(title).toMatch(/Manba: /)
      expect(title).toMatch(/\d{2}\.\d{2}\.\d{4}/)
      // The same text is the button's accessible name, so every price names its source for assistive technology too.
      expect(first.textContent).toContain(title.slice(0, 40))
      expect(container.querySelector('[data-placement="topbar"]')).not.toBeNull()
    } finally {
      motion.reduced = true
    }
  })

  it('stays still under reduced motion: one copy and the arrows, no loop and no pause button', () => {
    const { container } = render(<MarketTickerView data={retail} onSelect={() => undefined} />)
    expect(container.querySelectorAll('[class*="copy"]')).toHaveLength(0)
    expect(screen.getByRole('button', { name: 'Keyingi mahsulotlar' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Lentani to‘xtatish' })).toBeNull()
  })
})
