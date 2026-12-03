// @vitest-environment jsdom
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import { useState } from 'react'
import { formatDecimalString } from '../../lib/format'
import { MarketReplayBlock, REPLAY_LABEL, REPLAY_STEP_MS, replayView, type ReplayLike } from './blocks'
import { AREA_READY } from '../registry'
import { TERMINAL_MODES, isModeAvailable } from '../../workspace/terminal/modes'
import { annotationsOf, axisRange, buildReplayCrossSection, buildReplayTimeline, focusOf, issuesOn, markedOn, recordedDates, snapToRecorded } from './blocks/replay'

vi.mock('../../charts/PriceChart', () => ({
  PriceChart: ({ title }: { title: string }) => <div role="img" aria-label={title} />,
}))
vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

beforeAll(() => installLayoutStubs())
afterEach(() => {
  vi.useRealTimers()
  delete document.documentElement.dataset.reducedMotion
})

const THEME = { textMuted: '#666', grid: '#eee', axis: '#999', categorical: ['#111', '#222'], warning: '#c80', roles: { primary: '#00f', benchmark: '#0a0' } } as never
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

const day = (date: string, price: string, extra: Partial<ReplayLike['frames'][number]> = {}) => ({
  date,
  trading_day: true,
  values: [val('s1', price, [`obs-${date}`])],
  episodes: [],
  signals: [],
  ...extra,
})
/** Four recorded dates (the weekend has none): 06, 09, 10 and 11 November. */
const LONG: ReplayLike = { ...REPLAY, frames: [...REPLAY.frames, day('2026-11-10', '10600'), day('2026-11-11', '10700')] }
/** A data issue on the 10th: a scale break on B, never a rise. */
const ISSUE: ReplayLike = {
  ...REPLAY,
  frames: [
    ...REPLAY.frames,
    day('2026-11-10', '10600', {
      values: [val('s1', '10600', ['obs-5']), val('s2', '102000', ['obs-6'])],
      signals: [{ signal_key: 'dq-1', kind: 'insufficient_data', title: 'Ma’lumot muammosi', series_key: 's2', priority_tier: 'info' }],
    }),
  ],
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
    // The Saturday holds a stored value, so it is a recorded date; the Sunday is not.
    fireEvent.click(screen.getByRole('button', { name: 'Keyingi kuzatuv' }))
    expect(screen.getByText(/savdo bo‘lmagan kun \(1 ta qatorda shu sanaga yozilgan narx\)/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Keyingi kuzatuv' }))
    expect(screen.getByText('09.11.2026')).toBeTruthy()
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

describe('market replay, recorded dates and annotations', () => {
  it('stands only on recorded dates: the server’s list where it gives one, else the dates holding a value', () => {
    expect(recordedDates(REPLAY)).toEqual(['2026-11-06', '2026-11-09'])
    // A listed date without a frame is not a date the replay can show.
    expect(recordedDates({ ...REPLAY, observation_dates: ['2026-11-06', '2026-11-08', '2026-12-01'] })).toEqual(['2026-11-06', '2026-11-08'])
    expect(snapToRecorded(['2026-11-06', '2026-11-09'], '2026-11-07')).toBe('2026-11-09')
    expect(snapToRecorded(['2026-11-06', '2026-11-09'], '2026-11-20')).toBe('2026-11-09')
    expect(snapToRecorded([], '2026-11-07')).toBeNull()
  })

  it('annotates each event once, on the day it is first known, and a data issue as a data issue', () => {
    const labels = replayView(ISSUE).labels
    expect(annotationsOf(ISSUE, labels)).toEqual([
      { key: 'episode:ep-1', date: '2026-11-06', kind: 'episode', label: 'Epizod boshlandi · Do‘kon A · 1 kg' },
      { key: 'signal:sig-1', date: '2026-11-09', kind: 'signal', label: 'Keskin oshish · Do‘kon A · 1 kg' },
      { key: 'signal:dq-1', date: '2026-11-10', kind: 'data_issue', label: 'Ma’lumot muammosi · Do‘kon B · 1 kg' },
    ])
    // A title that already names its series keeps it once.
    const named = { ...ISSUE, frames: [{ ...ISSUE.frames[3], signals: [{ ...ISSUE.frames[3].signals[0], title: 'Keskin oshish 5 % — Do‘kon A · 1 kg' }] }] }
    expect(annotationsOf(named, labels).find((a) => a.kind === 'signal')?.label).toBe('Keskin oshish 5 % — Do‘kon A · 1 kg')
    const issueDay = ISSUE.frames[4]
    expect([...markedOn(issueDay)]).toEqual([])
    expect([...issuesOn(issueDay)]).toEqual(['s2'])
  })

  it('draws only the annotations known by the active date, and a data issue apart from rises', () => {
    const view = replayView(ISSUE)
    const notes = annotationsOf(ISSUE, view.labels)
    type Marked = { series: { markLine?: { data: { xAxis: string; lineStyle?: { color: string; type: string } }[] } }[] }
    const lines = (i: number) => (buildReplayTimeline(ISSUE, view, ['s1', 's2'], i, THEME, { tooltip: {} }, notes) as Marked).series[0].markLine?.data ?? []
    // On the first day only the episode that starts that day is known, then the current date.
    expect(lines(0).map((d) => d.xAxis)).toEqual(['2026-11-06', '2026-11-06'])
    // Whole days on the time axis, so a short replay never repeats a date label.
    expect((buildReplayTimeline(ISSUE, view, ['s1'], 0, THEME, { tooltip: {} }) as { xAxis: { minInterval: number } }).xAxis.minInterval).toBe(86_400_000)
    expect(lines(4).map((d) => [d.xAxis, d.lineStyle?.type ?? 'dotted'])).toEqual([
      ['2026-11-06', 'solid'],
      ['2026-11-09', 'solid'],
      ['2026-11-10', 'dashed'],
      ['2026-11-10', 'dotted'],
    ])
    const dots = (buildReplayCrossSection(ISSUE, view, 4, THEME, { tooltip: {} }) as { series: Dots[] }).series
    expect(dots.map((d) => [d.name, d.data.map((p) => p.name)])).toEqual([
      ['Saqlangan narx', ['Do‘kon A · 1 kg']],
      ['Signal yoki ochiq epizod', []],
      ['Ma’lumot muammosi', ['Do‘kon B · 1 kg']],
    ])
  })
})

describe('MarketReplayBlock', () => {
  const readout = () => screen.getByText(/\d+ \/ \d+ kuzatuv sanasi/).closest('p') as HTMLElement

  it('is labelled historical replay, never simulation, and steps recorded date to recorded date with what was known', async () => {
    const open = vi.fn()
    render(<MarketReplayBlock replay={REPLAY} onOpenSource={open} title="Bozorni takrorlash" />)
    expect(screen.getByText(REPLAY_LABEL)).toBeTruthy()
    expect(screen.queryByText(/simulyatsiya/i)).toBeNull()
    // Source, product, price type, unit, frequency and period in one line (directive 11 §20).
    expect(screen.getByText(/ds-1 · sugar · retail · so‘m\/kg · kuzatuv sanalari bo‘yicha · 06\.11\.2026 – 09\.11\.2026/)).toBeTruthy()
    expect(readout().textContent).toContain('06.11.2026 · 1 / 2 kuzatuv sanasi · 3 ta qatorda saqlangan narx')
    expect(screen.getByText(/1 ta qator boshqa birlikda/)).toBeTruthy()

    // The weekend has no stored observation: the next step is Monday.
    fireEvent.click(screen.getByRole('button', { name: 'Keyingi kuzatuv' }))
    expect(readout().textContent).toContain('09.11.2026 · 2 / 2 kuzatuv sanasi')
    fireEvent.change(screen.getByRole('slider', { name: 'Sana' }), { target: { value: '0' } })
    expect(readout().textContent).toContain('1 / 2')
    expect((screen.getByRole('slider', { name: 'Sana' }) as HTMLInputElement).getAttribute('aria-valuetext')).toBe('06.11.2026')
    fireEvent.change(screen.getByRole('slider', { name: 'Sana' }), { target: { value: '1' } })
    expect(screen.getByText(/Keskin oshish · Do‘kon A · 1 kg · ustuvorlik: yuqori/)).toBeTruthy()
    // Episode prices as the rest of the page shows prices (grouped, two decimals), never the API's raw decimal strings.
    const episode = screen.getByText(/1 marta oshgan · jami 5,0 % · davom etmoqda/)
    expect(episode.textContent).toContain(`${formatDecimalString('10000.00', 2)} → ${formatDecimalString('10500', 2)} so‘m/kg`)
    expect(episode.textContent).not.toContain('10000.00')
    expect((screen.getByRole('button', { name: 'Keyingi kuzatuv' }) as HTMLButtonElement).disabled).toBe(true)

    fireEvent.click(screen.getByText(/kuni qiymatlari \(1 \/ 3\)/))
    const table = await screen.findByRole('region', { name: /kuni qiymatlari/ })
    const rows = within(table).getAllByRole('row')
    expect(rows[1].textContent).toContain('10500 so‘m/kg')
    expect(rows[2].textContent).toContain('saqlangan narx yo‘q')
    fireEvent.click(within(rows[1]).getByRole('button', { name: 'Manba qatori (1)' }))
    expect(open).toHaveBeenCalledWith('ds-1', ['obs-4'])
  })

  it('lists the events and moves to the recorded date an event lands on', () => {
    render(<MarketReplayBlock replay={REPLAY} />)
    const list = screen.getByRole('list', { name: 'Takrorlash hodisalari' })
    const chips = within(list).getAllByRole('button')
    expect(chips.map((c) => c.textContent)).toEqual(['06.11.2026 · Epizod boshlandi · Do‘kon A · 1 kg', '09.11.2026 · Keskin oshish · Do‘kon A · 1 kg'])
    fireEvent.click(chips[1])
    expect(readout().textContent).toContain('2 / 2')
  })

  it('keeps data issues apart from rises in what was known', () => {
    render(<MarketReplayBlock replay={ISSUE} />)
    fireEvent.change(screen.getByRole('slider', { name: 'Sana' }), { target: { value: '2' } })
    expect(screen.getByText('Ma’lumot muammolari, narx o‘sishi emas (1)')).toBeTruthy()
    expect(screen.queryByText(/Shu kungacha ma’lum signallar/)).toBeNull()
  })

  it('shows the demo label when the data context marks sample data', () => {
    const { rerender } = render(<MarketReplayBlock replay={REPLAY} />)
    expect(screen.queryByText(/Namuna/)).toBeNull()
    rerender(<MarketReplayBlock replay={{ ...REPLAY, context: { dataset_id: 'ds-1', dataset_label: 'Namunaviy narxlar', demo: true } }} />)
    expect(screen.getAllByText(/Namuna/).length).toBeGreaterThan(0)
  })

  it('plays one recorded date per step, silent for screen readers while playing, and stops on the last', () => {
    vi.useFakeTimers()
    render(<MarketReplayBlock replay={LONG} />)
    fireEvent.click(screen.getByRole('button', { name: 'Ijro etish' }))
    expect(readout().getAttribute('aria-live')).toBe('off')
    act(() => vi.advanceTimersByTime(REPLAY_STEP_MS))
    expect(readout().textContent).toContain('09.11.2026 · 2 / 4')
    // Each step schedules the next after its render: advance step by step, past the end.
    for (let i = 0; i < 5; i++) act(() => vi.advanceTimersByTime(REPLAY_STEP_MS))
    expect(readout().textContent).toContain('4 / 4')
    expect(screen.getByRole('button', { name: 'Ijro etish' })).toBeTruthy()
    expect(readout().getAttribute('aria-live')).toBe('polite')
  })

  it('plays faster at a higher speed', () => {
    vi.useFakeTimers()
    render(<MarketReplayBlock replay={LONG} />)
    const speeds = screen.getByRole('radiogroup', { name: 'Ijro tezligi' })
    expect(within(speeds).getAllByRole('radio').map((r) => r.textContent)).toEqual(['0,5×', '1×', '2×'])
    fireEvent.click(within(speeds).getByRole('radio', { name: '2×' }))
    fireEvent.click(screen.getByRole('button', { name: 'Ijro etish' }))
    act(() => vi.advanceTimersByTime(REPLAY_STEP_MS / 2))
    expect(readout().textContent).toContain('2 / 4')
  })

  it('never resumes playback by itself after it ends, and a manual step stops it', () => {
    vi.useFakeTimers()
    render(<MarketReplayBlock replay={LONG} />)
    fireEvent.click(screen.getByRole('button', { name: 'Ijro etish' }))
    for (let i = 0; i < 4; i++) act(() => vi.advanceTimersByTime(REPLAY_STEP_MS))
    expect(readout().textContent).toContain('4 / 4')
    fireEvent.click(screen.getByRole('button', { name: 'Oldingi kuzatuv' }))
    act(() => vi.advanceTimersByTime(REPLAY_STEP_MS * 3))
    expect(readout().textContent).toContain('3 / 4')
    fireEvent.click(screen.getByRole('button', { name: 'Boshiga' }))
    fireEvent.click(screen.getByRole('button', { name: 'Ijro etish' }))
    act(() => vi.advanceTimersByTime(REPLAY_STEP_MS))
    fireEvent.click(screen.getByRole('button', { name: 'Keyingi kuzatuv' }))
    act(() => vi.advanceTimersByTime(REPLAY_STEP_MS * 3))
    expect(readout().textContent).toContain('3 / 4')
  })

  it('opens another replay on its first recorded date, stopped', () => {
    vi.useFakeTimers()
    const { rerender } = render(<MarketReplayBlock replay={LONG} />)
    fireEvent.change(screen.getByRole('slider', { name: 'Sana' }), { target: { value: '2' } })
    fireEvent.click(screen.getByRole('button', { name: 'Ijro etish' }))
    rerender(<MarketReplayBlock replay={{ ...LONG, product_key: 'flour' }} />)
    expect(readout().textContent).toContain('1 / 4')
    act(() => vi.advanceTimersByTime(REPLAY_STEP_MS * 2))
    expect(readout().textContent).toContain('1 / 4')
  })

  it('handles a one-date replay and says when the server capped the series', () => {
    render(<MarketReplayBlock replay={{ ...REPLAY, frames: [REPLAY.frames[0]], series_total: 250 }} />)
    expect(readout().textContent).toContain('1 / 1')
    expect((screen.getByRole('button', { name: 'Keyingi kuzatuv' }) as HTMLButtonElement).disabled).toBe(true)
    expect((screen.getByRole('button', { name: 'Ijro etish' }) as HTMLButtonElement).disabled).toBe(true)
    expect(screen.getByText(/Oynada 250 ta qator bor; 3 tasi ko‘rsatilmoqda/)).toBeTruthy()
  })

  it('offers no playback or speed under reduced motion, only steps', () => {
    document.documentElement.dataset.reducedMotion = 'true'
    render(<MarketReplayBlock replay={LONG} />)
    expect(screen.queryByRole('button', { name: 'Ijro etish' })).toBeNull()
    expect(screen.queryByRole('radiogroup', { name: 'Ijro tezligi' })).toBeNull()
    expect(screen.getByText(/avtomatik ijro o‘chirilgan/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Keyingi kuzatuv' }))
    expect(readout().textContent).toContain('2 / 4')
  })

  it('says when there is no date to replay', () => {
    render(<MarketReplayBlock replay={{ ...REPLAY, frames: [] }} />)
    expect(screen.getByText('Bu oynada takrorlanadigan kun yo‘q.')).toBeTruthy()
  })
})

describe('MarketReplayBlock driven by the terminal state', () => {
  const readout = () => screen.getByText(/\d+ \/ \d+ kuzatuv sanasi/).closest('p') as HTMLElement

  it('shows the host’s frame, reports steps as scrubs and keeps no frame of its own', () => {
    const change = vi.fn()
    const { rerender } = render(<MarketReplayBlock replay={LONG} frame="2026-11-10" onFrameChange={change} />)
    expect(readout().textContent).toContain('10.11.2026 · 3 / 4')
    fireEvent.click(screen.getByRole('button', { name: 'Oldingi kuzatuv' }))
    expect(change).toHaveBeenLastCalledWith('2026-11-09', 'scrub')
    expect(readout().textContent).toContain('3 / 4')
    rerender(<MarketReplayBlock replay={LONG} frame="2026-11-09" onFrameChange={change} />)
    expect(readout().textContent).toContain('2 / 4')
  })

  it('says when the frame is not a recorded date, and never moves the URL by itself', () => {
    const change = vi.fn()
    render(<MarketReplayBlock replay={LONG} frame="2026-11-07" onFrameChange={change} />)
    expect(screen.getByText('07.11.2026 bu qatorlarda kuzatuv sanasi emas: takrorlash birinchi kuzatuv sanasidan ko‘rsatilmoqda.')).toBeTruthy()
    expect(readout().textContent).toContain('06.11.2026 · 1 / 4')
    expect(change).not.toHaveBeenCalled()
  })

  it('reports an event choice as a selection, with the event when the host takes it', () => {
    const change = vi.fn()
    const select = vi.fn()
    const { rerender } = render(<MarketReplayBlock replay={LONG} frame={null} onFrameChange={change} />)
    const chip = () => within(screen.getByRole('list', { name: 'Takrorlash hodisalari' })).getAllByRole('button')[1]
    fireEvent.click(chip())
    expect(change).toHaveBeenLastCalledWith('2026-11-09', 'select')
    rerender(<MarketReplayBlock replay={LONG} frame={null} onFrameChange={change} selectedEvent="signal:sig-1" onSelectEvent={select} />)
    expect(chip().getAttribute('aria-current')).toBe('true')
    fireEvent.click(chip())
    expect(select).toHaveBeenLastCalledWith('signal:sig-1', '2026-11-09')
  })

  it('plays through the host and restarts from the first date after the end', () => {
    vi.useFakeTimers()
    function Host() {
      const [frame, setFrame] = useState<string | null>('2026-11-11')
      return <MarketReplayBlock replay={LONG} frame={frame} onFrameChange={(d) => setFrame(d)} />
    }
    render(<Host />)
    expect(readout().textContent).toContain('4 / 4')
    fireEvent.click(screen.getByRole('button', { name: 'Ijro etish' }))
    expect(readout().textContent).toContain('1 / 4')
    act(() => vi.advanceTimersByTime(REPLAY_STEP_MS))
    expect(readout().textContent).toContain('2 / 4')
    expect(screen.getByRole('button', { name: 'To‘xtatish' })).toBeTruthy()
  })
})

describe('the Replay mode in the final round', () => {
  it('is hidden in production and listed in development only (docs/PRODUCT.md: review found defects on the live demo)', () => {
    const replay = TERMINAL_MODES.find((m) => m.id === 'replay')
    expect(replay?.path).toBe('/qayta-korish')
    expect(AREA_READY['/qayta-korish']).toBe(false)
    expect(isModeAvailable(replay!, AREA_READY, false)).toBe(false)
    expect(isModeAvailable(replay!, AREA_READY, true)).toBe(true)
  })
})
