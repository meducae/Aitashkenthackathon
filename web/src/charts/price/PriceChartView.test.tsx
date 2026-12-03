// @vitest-environment jsdom
import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { formatNumber } from '../../lib/format'
import { setTerminalHover } from '../../workspace/terminal/hover'
import { PriceChart } from '../PriceChart'
import PriceChartView, { type PriceChartProps } from './PriceChartView'

interface FakeSeries {
  def: string
  opts: Record<string, unknown>
  data: unknown[] | null
  primitives: { constructor: { name: string } }[]
  priceLines: Record<string, unknown>[]
}

const lc = vi.hoisted(() => ({
  options: null as Record<string, unknown> | null,
  series: [] as FakeSeries[],
  visible: [] as unknown[],
  markers: [] as unknown[][],
  click: null as ((p: unknown) => void) | null,
  crosshair: null as ((p: unknown) => void) | null,
  crosshairSet: [] as unknown[][],
}))

vi.mock('lightweight-charts', () => {
  const createChart = (_el: HTMLElement, options: Record<string, unknown>) => {
    lc.options = options
    let removed = false
    return {
      addSeries(def: { type: string }, opts: Record<string, unknown>) {
        const s: FakeSeries & Record<string, unknown> = {
          def: def.type,
          opts,
          data: null,
          primitives: [],
          priceLines: [],
          setData(d: unknown[]) {
            s.data = d
          },
          attachPrimitive(p: FakeSeries['primitives'][number]) {
            s.primitives.push(p)
          },
          createPriceLine(o: Record<string, unknown>) {
            s.priceLines.push(o)
          },
        }
        lc.series.push(s)
        return s
      },
      removeSeries(s: FakeSeries) {
        if (removed) throw new Error('Value is undefined') // as the library does on a removed chart
        lc.series = lc.series.filter((x) => x !== s)
      },
      timeScale: () => ({ setVisibleRange: (r: unknown) => lc.visible.push(r), timeToCoordinate: () => 0 }),
      subscribeCrosshairMove: (h: (p: unknown) => void) => (lc.crosshair = h),
      unsubscribeCrosshairMove() {},
      subscribeClick: (h: (p: unknown) => void) => (lc.click = h),
      unsubscribeClick() {},
      setCrosshairPosition: (...args: unknown[]) => lc.crosshairSet.push(args),
      clearCrosshairPosition() {},
      remove() {
        removed = true
      },
      takeScreenshot: () => document.createElement('canvas'),
    }
  }
  return {
    createChart,
    createSeriesMarkers: (_s: unknown, m: unknown[]) => {
      lc.markers.push(m)
      return { detach() {} }
    },
    LineSeries: { type: 'Line' },
    AreaSeries: { type: 'Area' },
    BaselineSeries: { type: 'Baseline' },
    LineStyle: { Solid: 0, Dashed: 2 },
    LineType: { Simple: 0, WithSteps: 1 },
    CrosshairMode: { Magnet: 1 },
    TickMarkType: { Year: 0, Month: 1, DayOfMonth: 2 },
  }
})

beforeEach(() => {
  lc.series = []
  lc.visible = []
  lc.markers = []
  lc.crosshairSet = []
})
afterEach(() => setTerminalHover(null))

const weekly = Array.from({ length: 20 }, (_, i) => new Date(Date.UTC(2026, 6, 6 + i * 7)).toISOString().slice(0, 10))
const BASE: PriceChartProps = {
  title: 'Shakar · birja narxi',
  series: [{ id: 'p', label: 'O‘rtacha narx', role: 'primary', points: weekly.map((time, i) => ({ time, value: i === 3 ? null : 9000 + i * 10 })) }],
  unit: 'so‘m/kg',
  disclosure: { source: 'uzex.uz kotirovkalari', frequency: 'haftalik' },
}

const primary = () => lc.series.find((s) => s.def !== 'Line' || s.opts.lineVisible !== false)!

describe('PriceChart', () => {
  it('labels the price axis in the Uzbek number format: a narrow space between thousands, a decimal comma', () => {
    const { unmount } = render(<PriceChartView {...BASE} />)
    const axis = (lc.options as { localization: { priceFormatter: (p: number) => string } }).localization.priceFormatter
    expect(axis(12222712)).toBe('12\u202f222\u202f712')
    expect(axis(12222712)).toBe(formatNumber(12222712, 0))
    unmount()
    render(<PriceChartView {...BASE} decimals={2} />)
    const precise = (lc.options as { localization: { priceFormatter: (p: number) => string } }).localization.priceFormatter
    expect(precise(1234.5)).toBe('1\u202f234,50')
  })

  it('unmounts without touching the removed chart (the live crash when the price type changed)', () => {
    const { unmount } = render(<PriceChartView {...BASE} />)
    expect(() => unmount()).not.toThrow()
  })

  it('draws recorded observations with gaps as gaps, turns the library’s logo into a caption link and states source, frequency, unit and period', () => {
    render(<PriceChartView {...BASE} />)
    expect(lc.options).toMatchObject({ layout: { attributionLogo: false }, rightPriceScale: { entireTextOnly: true } })
    const main = primary()
    expect(main.def).toBe('Line')
    expect(main.data?.[3]).toEqual({ time: weekly[3] })
    expect(main.data?.[4]).toEqual({ time: weekly[4], value: 9040 })
    const caption = screen.getByRole('figure', { name: 'Shakar · birja narxi' }).querySelector('figcaption')!
    expect(caption.textContent).toContain('Manba: uzex.uz kotirovkalari · haftalik · so‘m/kg · 06.07.2026–16.11.2026')
    expect(within(caption).getByRole('link', { name: 'TradingView Lightweight Charts™' }).getAttribute('href')).toBe('https://www.tradingview.com/')
  })

  it('calls the points of a simulated series computed points, never observations', () => {
    render(<PriceChartView {...BASE} pointNoun="hisoblangan nuqta" />)
    const figure = screen.getByRole('figure', { name: 'Shakar · birja narxi' })
    expect(figure.textContent).toContain('19 ta hisoblangan nuqta')
    expect(figure.textContent).not.toMatch(/ta kuzatuv/)
  })

  it('says “birlik ko‘rsatilmagan” when the source gives no unit (a lot price), never a guessed one', () => {
    render(<PriceChartView {...BASE} unit={null} />)
    expect(screen.getByRole('figure').querySelector('figcaption')!.textContent).toContain('birlik ko‘rsatilmagan')
  })

  it('offers only intervals the observations support and shows the chosen one from the latest observation', async () => {
    const onIntervalChange = vi.fn()
    const user = userEvent.setup()
    render(<PriceChartView {...BASE} interval="1M" onIntervalChange={onIntervalChange} />)
    const group = screen.getByRole('radiogroup', { name: 'Davr' })
    expect(within(group).getAllByRole('radio').map((r) => r.textContent)).toEqual(['1H', '1O', '3O', 'Hammasi'])
    expect(lc.visible.at(-1)).toEqual({ from: '2026-10-16', to: '2026-11-16' })
    await user.click(within(group).getByRole('radio', { name: '3O' }))
    expect(onIntervalChange).toHaveBeenCalledWith('3M')
  })

  it('says so when it cannot honour an interval or a kind, instead of substituting silently', () => {
    // Twenty weekly figures: six months would show all of them, so 6M is not offered.
    render(<PriceChartView {...BASE} interval="6M" kind="range" />)
    expect(screen.getByText('6 oy oralig‘i bu qatorga mos emas: butun davr ko‘rsatilmoqda.')).toBeTruthy()
    expect(screen.getByText('Min–maks ko‘rinishi uchun ma’lumot yo‘q: chiziq ko‘rsatilmoqda.')).toBeTruthy()
    expect(primary().def).toBe('Line')
  })

  it('draws the reported min and max as a band (never candles) and lists them in the table', async () => {
    const user = userEvent.setup()
    const range = weekly.map((time) => ({ time, min: 8900, max: 9300 }))
    render(<PriceChartView {...BASE} kind="range" range={range} />)
    const edges = lc.series.filter((s) => s.opts.lineVisible === false)
    expect(edges).toHaveLength(2)
    expect(edges[0].primitives.map((p) => p.constructor.name)).toEqual(['RangeBand'])
    expect(lc.series.some((s) => /candle|bar/i.test(s.def))).toBe(false)
    await user.click(screen.getByRole('button', { name: 'Qiymatlar jadvali' }))
    const table = screen.getByRole('table')
    expect(within(table).getAllByRole('columnheader').map((h) => h.textContent)).toEqual(['Sana', 'O‘rtacha narx', 'Minimal', 'Maksimal'])
  })

  it('draws area, baseline and step kinds for the primary series only', () => {
    const { rerender } = render(<PriceChartView {...BASE} kind="area" />)
    expect(primary().def).toBe('Area')
    rerender(<PriceChartView {...BASE} kind="baseline" />)
    expect(primary().def).toBe('Baseline')
    // The baseline is the first observation of the visible period, as observed.
    expect(primary().opts.baseValue).toEqual({ type: 'price', price: 9000 })
    rerender(<PriceChartView {...BASE} kind="step" />)
    expect(primary().opts.lineType).toBe(1)
  })

  it('marks episodes, benchmark bands, price levels and the replay frame', () => {
    render(
      <PriceChartView
        {...BASE}
        episodes={[{ id: 'ep-1', from: '2026-08-01', to: '2026-08-20', label: 'O‘sish' }]}
        selectedEpisode="ep-1"
        bands={[{ id: 'kz', label: 'Qozog‘iston', low: 8800, high: 9100 }]}
        levels={[{ id: 'ref', label: 'Ma’lumotnoma narx', value: 9050 }]}
        frame="2026-09-15"
      />,
    )
    expect(primary().primitives.map((p) => p.constructor.name)).toEqual(['EpisodeRegions', 'PriceBands', 'FrameLine'])
    expect(primary().priceLines).toMatchObject([{ price: 9050, title: 'Ma’lumotnoma narx' }])
    expect(screen.getByRole('list', { name: 'Grafikdagi mezonlar' }).textContent).toContain(
      `Qozog‘iston: ${formatNumber(8800)}–${formatNumber(9100)} so‘m/kg`,
    )
  })

  it('opens an event from its marker or from the list (the keyboard path), snapping markers to observed dates', async () => {
    const onMarkerSelect = vi.fn()
    const user = userEvent.setup()
    const marker = { id: 'signal:s-1', time: '2026-07-28', kind: 'signal' as const, label: 'Narx sakrashi' }
    render(<PriceChartView {...BASE} markers={[marker]} onMarkerSelect={onMarkerSelect} />)
    // 27.07 is a recorded gap, so the marker sits on the nearest observed date.
    expect(lc.markers.at(-1)).toMatchObject([{ id: 'signal:s-1', time: '2026-08-03', shape: 'arrowDown' }])
    act(() => lc.click?.({ hoveredObjectId: 'signal:s-1' }))
    expect(onMarkerSelect).toHaveBeenCalledWith(marker)
    await user.click(within(screen.getByRole('list', { name: 'Grafikdagi hodisalar' })).getByRole('button', { name: /Signal 28\.07\.2026 · Narx sakrashi/ }))
    expect(onMarkerSelect).toHaveBeenCalledTimes(2)
  })

  it('shares the analyst’s own crosshair date and follows another view’s hover', () => {
    render(<PriceChartView {...BASE} />)
    act(() => lc.crosshair?.({ time: weekly[5], sourceEvent: {} }))
    act(() => setTerminalHover({ source: 'map', date: weekly[6] }))
    expect(lc.crosshairSet.at(-1)?.slice(0, 2)).toEqual([9060, weekly[6]])
  })

  it('loads lazily behind a box of its height', async () => {
    render(<PriceChart {...BASE} />)
    expect(await screen.findByRole('figure', { name: 'Shakar · birja narxi' })).toBeTruthy()
  })
})
