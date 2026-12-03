// @vitest-environment jsdom
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import { MarketReplayBlock, REPLAY_LABEL, REPLAY_STEP_MS, replayView, type ReplayLike } from './blocks'
import { axisRange, buildReplayCrossSection, buildReplayTimeline, focusOf } from './blocks/replay'

vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

beforeAll(() => installLayoutStubs())
afterEach(() => {
  vi.useRealTimers()
  delete document.documentElement.dataset.reducedMotion
})

const THEME = { textMuted: '#666', grid: '#eee', axis: '#999', categorical: ['#111', '#222'], warning: '#c80', roles: { primary: '#00f' } } as never
const val = (series_key: string, price: string, ids: string[]) => ({ series_key, price, observation_ids: ids })
const kg = (key: string, label: string) => ({ series_key: key, entity_id: `e-${key}`, entity_label: label, spec_label: '1 kg', region_id: null, price_unit_label: 'so‘m/kg' })

/** Friday, a weekend without sessions, then Monday with one series' price missing and a signal and episode known that day. */
const REPLAY: ReplayLike = {
  context: { dataset_id: 'ds-1' },
  data_class: 'observed_public',
  demo: false,
  product_key: 'sugar',
  price_type: 'retail',
  series: [kg('s1', 'Do‘kon A'), kg('s2', 'Do‘kon B'), { ...kg('s3', 'Do‘kon C'), spec_label: '1 dona', price_unit_label: 'so‘m/dona' }],
  series_total: 3,
  frames: [
    { date: '2026-11-06', trading_day: true, values: [val('s1', '10000.00', ['obs-1']), val('s2', '10200', ['obs-2']), val('s3', '500', ['obs-3'])], episodes: [], signals: [] },
    { date: '2026-11-07', trading_day: false, values: [], episodes: [], signals: [] },
    { date: '2026-11-08', trading_day: false, values: [], episodes: [], signals: [] },
    {
      date: '2026-11-09',
      trading_day: true,
      values: [val('s1', '10500', ['obs-4'])],
      episodes: [{ episode_key: 'ep-1', series_key: 's1', start_date: '2026-11-06', before_price: '10000.00', last_price: '10500', increases: 1, cumulative_pct: 5, status: 'ongoing' }],
      signals: [{ signal_key: 'sig-1', kind: 'sudden_price_increase', title: 'Keskin oshish', series_key: 's1', priority_tier: 'high' }],
    },
  ],
  limitations: ['Keyin olingan fayl kuzatuv sanasida ko‘rinadi.'],
}

type Line = { id: string; data: [string, number | null][] }
type Dots = { name: string; data: { value: [number, number]; name: string }[] }

describe('market replay, the pure part', () => {
  const view = replayView(REPLAY)

  it('draws in the unit most series carry, on axes fixed over the whole replay', () => {
    expect(view.unit).toBe('so‘m/kg')
    expect(view.otherUnit).toBe(1)
    expect(view.range).toEqual([10000, 10500])
    expect(view.dates).toEqual(['2026-11-06', '2026-11-09'])
    expect(focusOf(view, ['s3', 's1', 's1', 'nope'])).toEqual(['s1'])
    expect(focusOf(view)).toEqual(['s1', 's2'])
  })

  it('replays stored prices only up to the current day: a missing price is a gap, a day without a session no point', () => {
    const at = (i: number) => (buildReplayTimeline(REPLAY, view, ['s1', 's2'], i, THEME, { tooltip: {} }) as { series: Line[] }).series
    expect(at(0).map((s) => s.data)).toEqual([[['2026-11-06', 10000]], [['2026-11-06', 10200]]])
    const monday = at(3)
    expect(monday[0].data).toEqual([['2026-11-06', 10000], ['2026-11-09', 10500]])
    // B has no stored price on Monday: null, never carried forward or interpolated.
    expect(monday[1].data).toEqual([['2026-11-06', 10200], ['2026-11-09', null]])
  })

  it('shows each series’ stored price that day, marking the ones a signal or open episode names', () => {
    const series = (buildReplayCrossSection(REPLAY, view, 3, THEME, { tooltip: {} }) as { series: Dots[] }).series
    const [plain, marked] = series
    expect(plain.data).toEqual([])
    expect(marked.data.map((d) => [d.name, d.value[0]])).toEqual([['Do‘kon A · 1 kg', 10500]])
    const friday = (buildReplayCrossSection(REPLAY, view, 0, THEME, { tooltip: {} }) as { series: Dots[] }).series
    // The other-unit series (C, per piece) is not drawn on the per-kg axis.
    expect(friday[0].data.map((d) => d.name)).toEqual(['Do‘kon A · 1 kg', 'Do‘kon B · 1 kg'])
  })
})

describe('market replay, edge cases', () => {
  it('draws a price stored for a day without a session, and keeps a non-numeric price out of the chart', () => {
    const weekend: ReplayLike = {
      ...REPLAY,
      frames: REPLAY.frames.map((f) => (f.date === '2026-11-07' ? { ...f, values: [val('s1', '10100', ['obs-late'])] } : f.date === '2026-11-09' ? { ...f, values: [val('s1', 'n/a', ['obs-4'])] } : f)),
    }
    const view = replayView(weekend)
    const line = (buildReplayTimeline(weekend, view, ['s1'], 3, THEME, { tooltip: {} }) as { series: Line[] }).series[0]
    expect(line.data).toEqual([['2026-11-06', 10000], ['2026-11-07', 10100], ['2026-11-09', null]])
    render(<MarketReplayBlock replay={weekend} />)
    fireEvent.click(screen.getByRole('button', { name: 'Keyingi kun' }))
    expect(screen.getByText(/savdo bo‘lmagan kun \(1 ta qatorda shu sanaga yozilgan narx\)/)).toBeTruthy()
  })

  it('pads the fixed axis so one price is not a flat axis and the extremes sit inside', () => {
    expect(axisRange([100, 100])).toEqual([99, 101])
    expect(axisRange([10000, 10500])).toEqual([9975, 10525])
    expect(axisRange(null)).toBeNull()
  })

  it('escapes labels from the data in both tooltips and shows stored prices unrounded', () => {
    const evil: ReplayLike = {
      ...REPLAY,
      series: [{ ...kg('s1', '<img src=x onerror=alert(1)>'), spec_label: '1 kg' }, kg('s2', 'Do‘kon B')],
      frames: [{ ...REPLAY.frames[0], values: [val('s1', '10000.125', ['obs-1'])] }],
    }
    const view = replayView(evil)
    type Fmt = { tooltip: { formatter: (p: unknown) => string } }
    const timeline = buildReplayTimeline(evil, view, ['s1'], 0, THEME, { tooltip: {} }) as Fmt
    const html = timeline.tooltip.formatter([{ seriesId: 'replay:s1', seriesName: view.labels.get('s1'), marker: '', data: ['2026-11-06', 10000.125] }])
    expect(html).not.toContain('<img')
    expect(html).toContain('&#60;img')
    expect(html).toContain('10000.125 so‘m/kg')
    const cross = buildReplayCrossSection(evil, view, 0, THEME, { tooltip: {} }) as Fmt
    expect(cross.tooltip.formatter({ name: view.labels.get('s1'), data: { raw: '10000.125' } })).not.toContain('<img')
  })
})

describe('MarketReplayBlock', () => {
  const readout = () => screen.getByText(/ kun · /).closest('p') as HTMLElement

  it('is labelled historical replay, never simulation, and steps through the days with what was known on each', async () => {
    const open = vi.fn()
    render(<MarketReplayBlock replay={REPLAY} onOpenSource={open} title="Bozorni takrorlash" />)
    expect(screen.getByText(REPLAY_LABEL)).toBeTruthy()
    expect(screen.queryByText(/simulyatsiya/i)).toBeNull()
    expect(readout().textContent).toContain('1 / 4 kun')
    expect(readout().textContent).toContain('3 ta qatorda saqlangan narx')
    expect(screen.getByText(/1 ta qator boshqa birlikda/)).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Keyingi kun' }))
    expect(readout().textContent).toContain('savdo bo‘lmagan kun')

    fireEvent.change(screen.getByRole('slider', { name: 'Kun' }), { target: { value: '3' } })
    expect(readout().textContent).toContain('4 / 4 kun')
    expect(screen.getByText(/Keskin oshish · Do‘kon A · 1 kg · ustuvorlik: yuqori/)).toBeTruthy()
    expect(screen.getByText(/10000\.00 → 10500 so‘m\/kg · 1 marta oshgan · jami 5,0 % · davom etmoqda/)).toBeTruthy()
    expect((screen.getByRole('button', { name: 'Keyingi kun' }) as HTMLButtonElement).disabled).toBe(true)

    fireEvent.click(screen.getByText(/kuni qiymatlari \(1 \/ 3\)/))
    const table = await screen.findByRole('region', { name: /kuni qiymatlari/ })
    const rows = within(table).getAllByRole('row')
    expect(rows[1].textContent).toContain('10500 so‘m/kg')
    expect(rows[2].textContent).toContain('saqlangan narx yo‘q')
    fireEvent.click(within(rows[1]).getByRole('button', { name: 'Manba qatori (1)' }))
    expect(open).toHaveBeenCalledWith('ds-1', ['obs-4'])
  })

  it('plays one day per step, stays silent for screen readers while playing, and stops on the last day', () => {
    vi.useFakeTimers()
    render(<MarketReplayBlock replay={REPLAY} />)
    fireEvent.click(screen.getByRole('button', { name: 'Ijro etish' }))
    expect(readout().getAttribute('aria-live')).toBe('off')
    act(() => vi.advanceTimersByTime(REPLAY_STEP_MS))
    expect(readout().textContent).toContain('2 / 4 kun')
    // Each step schedules the next after its render: advance step by step, past the end.
    for (let i = 0; i < 5; i++) act(() => vi.advanceTimersByTime(REPLAY_STEP_MS))
    expect(readout().textContent).toContain('4 / 4 kun')
    expect(screen.getByRole('button', { name: 'Ijro etish' })).toBeTruthy()
    expect(readout().getAttribute('aria-live')).toBe('polite')
  })

  it('never resumes playback by itself after it ends, and a manual step stops it', () => {
    vi.useFakeTimers()
    render(<MarketReplayBlock replay={REPLAY} />)
    fireEvent.click(screen.getByRole('button', { name: 'Ijro etish' }))
    for (let i = 0; i < 4; i++) act(() => vi.advanceTimersByTime(REPLAY_STEP_MS))
    expect(readout().textContent).toContain('4 / 4 kun')
    fireEvent.click(screen.getByRole('button', { name: 'Oldingi kun' }))
    act(() => vi.advanceTimersByTime(REPLAY_STEP_MS * 3))
    expect(readout().textContent).toContain('3 / 4 kun')
    fireEvent.click(screen.getByRole('button', { name: 'Boshiga' }))
    fireEvent.click(screen.getByRole('button', { name: 'Ijro etish' }))
    act(() => vi.advanceTimersByTime(REPLAY_STEP_MS))
    fireEvent.click(screen.getByRole('button', { name: 'Keyingi kun' }))
    act(() => vi.advanceTimersByTime(REPLAY_STEP_MS * 3))
    expect(readout().textContent).toContain('3 / 4 kun')
  })

  it('opens another replay on its first day, stopped', () => {
    vi.useFakeTimers()
    const { rerender } = render(<MarketReplayBlock replay={REPLAY} />)
    fireEvent.change(screen.getByRole('slider', { name: 'Kun' }), { target: { value: '2' } })
    fireEvent.click(screen.getByRole('button', { name: 'Ijro etish' }))
    rerender(<MarketReplayBlock replay={{ ...REPLAY, product_key: 'flour' }} />)
    expect(readout().textContent).toContain('1 / 4 kun')
    act(() => vi.advanceTimersByTime(REPLAY_STEP_MS * 2))
    expect(readout().textContent).toContain('1 / 4 kun')
  })

  it('handles a one-day replay and says when the server capped the series', () => {
    render(<MarketReplayBlock replay={{ ...REPLAY, frames: [REPLAY.frames[0]], series_total: 250 }} />)
    expect(readout().textContent).toContain('1 / 1 kun')
    expect((screen.getByRole('button', { name: 'Keyingi kun' }) as HTMLButtonElement).disabled).toBe(true)
    expect(screen.getByText(/Oynada 250 ta qator bor; 3 tasi ko‘rsatilmoqda/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Ijro etish' }))
    expect(readout().textContent).toContain('1 / 1 kun')
    expect(screen.getByRole('button', { name: 'Ijro etish' })).toBeTruthy()
  })

  it('offers no autoplay under reduced motion, only steps', () => {
    document.documentElement.dataset.reducedMotion = 'true'
    render(<MarketReplayBlock replay={REPLAY} />)
    expect(screen.queryByRole('button', { name: 'Ijro etish' })).toBeNull()
    expect(screen.getByText(/avtomatik ijro o‘chirilgan/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Keyingi kun' }))
    expect(readout().textContent).toContain('2 / 4 kun')
  })

  it('says when there is no day to replay', () => {
    render(<MarketReplayBlock replay={{ ...REPLAY, frames: [] }} />)
    expect(screen.getByText('Bu oynada takrorlanadigan kun yo‘q.')).toBeTruthy()
  })
})
