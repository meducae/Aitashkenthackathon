/**
 * PriceChart's drawing primitives (lightweight-charts series primitives): episode regions, the reported min-max band,
 * benchmark bands and the replay frame. They draw only what they are given; times are already snapped to dates on the
 * chart's time scale (model.ts), so every x has a coordinate.
 */
import type {
  IChartApi,
  IPrimitivePaneRenderer,
  IPrimitivePaneView,
  ISeriesApi,
  ISeriesPrimitive,
  PrimitivePaneViewZOrder,
  SeriesAttachedParameter,
  SeriesType,
  Time,
} from 'lightweight-charts'

type CanvasRenderingTarget2D = Parameters<IPrimitivePaneRenderer['draw']>[0]

abstract class Primitive implements ISeriesPrimitive<Time> {
  protected chart: IChartApi | null = null
  protected series: ISeriesApi<SeriesType> | null = null
  private request: (() => void) | null = null
  private readonly view: IPrimitivePaneView

  constructor(zOrder: PrimitivePaneViewZOrder) {
    const renderer: IPrimitivePaneRenderer = {
      draw: (target) => this.draw(target),
      drawBackground: (target) => this.drawBackground(target),
    }
    this.view = { zOrder: () => zOrder, renderer: () => renderer }
  }

  attached({ chart, series, requestUpdate }: SeriesAttachedParameter<Time>) {
    this.chart = chart
    this.series = series
    this.request = requestUpdate
  }

  detached() {
    this.chart = null
    this.series = null
    this.request = null
  }

  paneViews() {
    return [this.view]
  }

  protected update() {
    this.request?.()
  }

  protected x(time: string): number | null {
    return this.chart?.timeScale().timeToCoordinate(time as Time) ?? null
  }

  protected y(price: number): number | null {
    return this.series?.priceToCoordinate(price) ?? null
  }

  protected draw(_target: CanvasRenderingTarget2D): void {}
  protected drawBackground(_target: CanvasRenderingTarget2D): void {}
}

export interface Region {
  from: string
  to: string
  selected: boolean
}

/** Increase episodes: shaded spans behind the series, the selected one stronger, with edge rules. */
export class EpisodeRegions extends Primitive {
  private regions: readonly Region[]
  private colors: { fill: string; selected: string; edge: string }

  constructor(regions: readonly Region[], colors: { fill: string; selected: string; edge: string }) {
    super('bottom')
    this.regions = regions
    this.colors = colors
  }

  set(regions: readonly Region[], colors: { fill: string; selected: string; edge: string }) {
    this.regions = regions
    this.colors = colors
    this.update()
  }

  protected override drawBackground(target: CanvasRenderingTarget2D) {
    target.useBitmapCoordinateSpace(({ context, bitmapSize, horizontalPixelRatio: h }) => {
      for (const r of this.regions) {
        const a = this.x(r.from)
        const b = this.x(r.to)
        if (a === null || b === null) continue
        const left = Math.round(Math.min(a, b) * h)
        const width = Math.max(Math.round(Math.abs(b - a) * h), Math.round(2 * h))
        context.fillStyle = r.selected ? this.colors.selected : this.colors.fill
        context.fillRect(left, 0, width, bitmapSize.height)
        if (r.selected) {
          context.fillStyle = this.colors.edge
          context.fillRect(left, 0, Math.max(1, Math.round(h)), bitmapSize.height)
          context.fillRect(left + width - Math.max(1, Math.round(h)), 0, Math.max(1, Math.round(h)), bitmapSize.height)
        }
      }
    })
  }
}

export interface BandPoint {
  time: string
  min: number
  max: number
}

/** The reported minimum and maximum of each observation as one filled band with hairline edges (never candles). */
export class RangeBand extends Primitive {
  private points: readonly BandPoint[]
  private colors: { fill: string; edge: string }

  constructor(points: readonly BandPoint[], colors: { fill: string; edge: string }) {
    super('bottom')
    this.points = points
    this.colors = colors
  }

  set(points: readonly BandPoint[], colors: { fill: string; edge: string }) {
    this.points = points
    this.colors = colors
    this.update()
  }

  protected override drawBackground(target: CanvasRenderingTarget2D) {
    target.useBitmapCoordinateSpace(({ context, horizontalPixelRatio: h, verticalPixelRatio: v }) => {
      const upper: [number, number][] = []
      const lower: [number, number][] = []
      const flush = () => {
        if (upper.length === 0) return
        context.beginPath()
        upper.forEach(([x, y], i) => (i ? context.lineTo(x, y) : context.moveTo(x, y)))
        for (let i = lower.length - 1; i >= 0; i--) context.lineTo(lower[i][0], lower[i][1])
        context.closePath()
        context.fillStyle = this.colors.fill
        context.fill()
        context.strokeStyle = this.colors.edge
        context.lineWidth = Math.max(1, Math.round(h))
        for (const edge of [upper, lower]) {
          context.beginPath()
          edge.forEach(([x, y], i) => (i ? context.lineTo(x, y) : context.moveTo(x, y)))
          context.stroke()
        }
        upper.length = 0
        lower.length = 0
      }
      for (const p of this.points) {
        const x = this.x(p.time)
        const top = this.y(p.max)
        const bottom = this.y(p.min)
        if (x === null || top === null || bottom === null) {
          flush()
          continue
        }
        upper.push([x * h, top * v])
        lower.push([x * h, bottom * v])
      }
      flush()
    })
  }
}

export interface Band {
  low: number
  high: number
  from: string | null
  to: string | null
}

/** Benchmark bands: a price interval, over the whole chart or a period, as a light fill with hairline edges. */
export class PriceBands extends Primitive {
  private bands: readonly Band[]
  private colors: { fill: string; edge: string }

  constructor(bands: readonly Band[], colors: { fill: string; edge: string }) {
    super('bottom')
    this.bands = bands
    this.colors = colors
  }

  set(bands: readonly Band[], colors: { fill: string; edge: string }) {
    this.bands = bands
    this.colors = colors
    this.update()
  }

  protected override drawBackground(target: CanvasRenderingTarget2D) {
    target.useBitmapCoordinateSpace(({ context, bitmapSize, horizontalPixelRatio: h, verticalPixelRatio: v }) => {
      for (const b of this.bands) {
        const top = this.y(b.high)
        const bottom = this.y(b.low)
        if (top === null || bottom === null) continue
        const left = b.from ? this.x(b.from) : 0
        const right = b.to ? this.x(b.to) : bitmapSize.width / h
        if (left === null || right === null) continue
        const x = Math.round(left * h)
        const w = Math.round((right - left) * h)
        const y = Math.round(top * v)
        const height = Math.max(Math.round((bottom - top) * v), 1)
        context.fillStyle = this.colors.fill
        context.fillRect(x, y, w, height)
        context.fillStyle = this.colors.edge
        context.fillRect(x, y, w, Math.max(1, Math.round(v)))
        context.fillRect(x, y + height - Math.max(1, Math.round(v)), w, Math.max(1, Math.round(v)))
      }
    })
  }
}

/** The replay frame: one vertical rule at the recorded date being shown. */
export class FrameLine extends Primitive {
  private time: string | null
  private color: string

  constructor(time: string | null, color: string) {
    super('top')
    this.time = time
    this.color = color
  }

  set(time: string | null, color: string) {
    this.time = time
    this.color = color
    this.update()
  }

  protected override draw(target: CanvasRenderingTarget2D) {
    if (!this.time) return
    const x = this.x(this.time)
    if (x === null) return
    target.useBitmapCoordinateSpace(({ context, bitmapSize, horizontalPixelRatio: h }) => {
      context.fillStyle = this.color
      const w = Math.max(1, Math.round(2 * h))
      context.fillRect(Math.round(x * h) - Math.floor(w / 2), 0, w, bitmapSize.height)
    })
  }
}
