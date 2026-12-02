import { SAMPLE_DAYS, SAMPLE_ROWS, SAMPLE_SELLERS, SAMPLE_SIGNAL, SAMPLE_SKU, fmtPct, fmtPp, fmtPrice, lastChange } from '../sample'
import { LEDGER_ROWS, PHASE, SAMPLE_PANELS, clamp01, easeOutCubic, type IntroFrame } from '../timeline'

/**
 * Product layer of the HUD: what the platform does, shown on a labelled sample (NAMUNA).
 *   ledger  stage 02–04  observation rows are digitised, checked by the scan, then the signal rows flagged
 *   chart   stage 04     the synchronised change: three owners step together, the control stays flat
 *   card    stage 05     the signal lands in the review queue for an analyst
 * Side mode puts the ledger left and chart/card right of the emblem; dock mode (narrow or
 * portrait screens) shows them one after another under the emblem.
 */
export const INK = '236, 235, 230'
export const ACCENT = '92, 200, 230'
export const MONO = '"IBM Plex Mono", ui-monospace, Menlo, monospace'

export interface Rect {
  x: number
  y: number
  w: number
  h: number
}

export interface PanelLayout {
  /** 'none': no room for the product layer (very short screens); the emblem story still plays. */
  mode: 'side' | 'dock' | 'none'
  left: Rect
  right: Rect
  dock: Rect
  /** Screen y of the flagged ledger rows in side mode (the HUD draws a trace from there). */
  flaggedRowsY: number | null
}

interface Metrics {
  font: number
  small: number
  rowH: number
  head: number
}

const metrics = (compact: boolean): Metrics =>
  compact ? { font: 9, small: 8, rowH: 13, head: 32 } : { font: 10, small: 9, rowH: 16, head: 40 }

/** Height each panel needs (CSS px). */
export function panelHeights(compact: boolean) {
  const m = metrics(compact)
  return {
    ledger: m.head + LEDGER_ROWS * m.rowH + 4,
    chart: compact ? 150 : 196,
    card: compact ? 140 : 166,
  }
}

/** Centre y of the flagged signal rows (owners A–C on the signal day) inside a ledger rect. */
export function flaggedRowsCenter(rect: Rect, compact: boolean) {
  const m = metrics(compact)
  const first = SAMPLE_ROWS.findIndex((r) => r.signalDay)
  return rect.y + m.head + (first + 1.5) * m.rowH
}

export interface LayoutPlan {
  layout: PanelLayout
  /** Emblem height during the sequence (CSS px). */
  emblemPx: number
  /** How far the emblem is raised above the canvas centre (CSS px, positive = up). */
  liftPx: number
}

/**
 * Where the product panels go and how large the emblem is while they are on screen.
 * - side: panels left and right of the emblem (wide screens);
 * - dock: emblem raised and shrunk until the tallest panel fits underneath it;
 * - none: too short for either (landscape phones), or the sample is hidden (timeline SAMPLE_PANELS = 0); the emblem
 *   story plays centred, without panels.
 */
export function computeLayout(
  width: number,
  height: number,
  compact: boolean,
  aspect: number,
  panels: boolean = SAMPLE_PANELS > 0,
): LayoutPlan {
  const zero = (): Rect => ({ x: 0, y: 0, w: 0, h: 0 })
  const layout: PanelLayout = { mode: 'none', left: zero(), right: zero(), dock: zero(), flaggedRowsY: null }
  if (!panels) return { layout, emblemPx: noneEmblemPx(width, height, compact, aspect), liftPx: 0 } // sample hidden
  const heights = panelHeights(compact)
  const inset = compact ? 16 : 28

  const sideEmblemPx = Math.min(height * 0.66, (width * 0.8) / aspect)
  const sideFree = (width - sideEmblemPx * aspect) / 2
  if (!compact && sideFree >= 400) {
    layout.mode = 'side'
    const pw = Math.min(300, sideFree - 160)
    const px = inset + 24
    layout.left = { x: px, y: height / 2 - heights.ledger / 2, w: pw, h: heights.ledger }
    const rh = Math.max(heights.chart, heights.card)
    layout.right = { x: width - px - pw, y: height / 2 - rh / 2, w: pw, h: rh }
    layout.flaggedRowsY = flaggedRowsCenter(layout.left, compact)
    return { layout, emblemPx: sideEmblemPx, liftPx: 0 }
  }

  const lift = height * 0.1
  const bottom = height - inset - (compact ? 48 : 56)
  const panelH = Math.max(heights.ledger, heights.chart, heights.card)
  // Largest emblem whose lower edge (+18 px gap) still leaves panelH above `bottom`.
  const fitPx = 2 * (bottom - 18 - panelH - height / 2 + lift)
  const dockPx = Math.min(height * 0.46, (width * 0.84) / aspect, fitPx)
  if (dockPx >= height * 0.3) {
    layout.mode = 'dock'
    const top = height / 2 - lift + dockPx / 2 + 18
    const pw = Math.min(width - 2 * inset - 8, 440)
    const y = Math.max(top, bottom - panelH)
    layout.dock = { x: (width - pw) / 2, y, w: pw, h: bottom - y }
    return { layout, emblemPx: dockPx, liftPx: lift }
  }

  return { layout, emblemPx: noneEmblemPx(width, height, compact, aspect), liftPx: 0 }
}

/** The centred emblem of the "none" layout: no panels to make room for. */
function noneEmblemPx(width: number, height: number, compact: boolean, aspect: number) {
  return Math.min(height * (compact ? 0.5 : 0.66), (width * (compact ? 0.84 : 0.8)) / aspect)
}

const NOISE = '#%&/\\<>=+*01'

const groupSellers = SAMPLE_SELLERS.filter((s) => !s.control)
const range = (day: number) => {
  const v = groupSellers.map((s) => s.prices[day])
  return `${fmtPrice(Math.min(...v))}–${fmtPrice(Math.max(...v))}`
}
/** Group price range the day before → the signal day, from the sample. */
const PRICE_RANGE = `${range(SAMPLE_DAYS.length - 2)} → ${range(SAMPLE_DAYS.length - 1)}`

export function rand(n: number) {
  const x = Math.sin(n * 91.345 + 17.23) * 43758.5453
  return x - Math.floor(x)
}

/** Replaces a share of characters with noise glyphs (deterministic per glitch frame). */
export function scramble(text: string, amount: number, seed: number) {
  if (amount < 0.05) return text
  let out = ''
  for (let i = 0; i < text.length; i++) {
    const c = text[i]
    out += c !== ' ' && rand(seed * 31 + i * 7.13) < amount * 0.6 ? NOISE[Math.floor(rand(seed + i * 3.7) * NOISE.length)] : c
  }
  return out
}

export function drawProductPanels(ctx: CanvasRenderingContext2D, layout: PanelLayout, f: IntroFrame, compact: boolean) {
  const g = f.glitch * (1 - f.glitchLocal)
  if (layout.mode === 'none') return
  if (layout.mode === 'side') {
    if (f.ledger > 0.005) drawLedger(ctx, jolt(layout.left, g, f.glitchSeed, 1), f.ledger, f, compact)
    if (f.chart > 0.005) drawChart(ctx, jolt(layout.right, g, f.glitchSeed, 2), f.chart, f, compact)
    if (f.card > 0.005) drawCard(ctx, jolt(layout.right, g, f.glitchSeed, 3), f.card, f, compact)
    return
  }
  // Dock: one panel at a time under the emblem. The ledger stays until its flagged rows have been
  // seen, then hands over to the chart quickly (no long cross-fade of two tables in one place).
  const handover = clamp01((f.t - (PHASE.detect + 0.32)) / 0.15)
  const ledgerA = f.ledger * (1 - handover)
  const chartA = f.chart * handover
  const r = jolt(layout.dock, g, f.glitchSeed, 1)
  if (ledgerA > 0.005) drawLedger(ctx, r, ledgerA, f, compact)
  if (chartA > 0.005) drawChart(ctx, r, chartA, f, compact)
  if (f.card > 0.005) drawCard(ctx, r, f.card, f, compact)
}

/** During a glitch burst a panel may jump sideways for a frame. */
function jolt(r: Rect, g: number, seed: number, k: number): Rect {
  if (g < 0.25 || rand(seed * 3 + k) < 0.45) return r
  return { ...r, x: r.x + Math.round((rand(seed * 5 + k * 11) - 0.5) * 22 * g) }
}

function header(ctx: CanvasRenderingContext2D, r: Rect, title: string, a: number, m: Metrics, g: number, seed: number) {
  ctx.textBaseline = 'top'
  ctx.font = `500 ${m.font}px ${MONO}`
  ctx.fillStyle = `rgba(${INK}, ${0.9 * a})`
  ctx.fillText(scramble(title, g, seed), r.x, r.y)
  // Sample tag: these numbers illustrate the method; they are not market data.
  ctx.font = `500 ${m.small}px ${MONO}`
  const tag = 'NAMUNA'
  const tw = ctx.measureText(tag).width + 8
  const tx = r.x + r.w - tw
  ctx.strokeStyle = `rgba(${INK}, ${0.6 * a})`
  ctx.lineWidth = 1
  ctx.strokeRect(Math.round(tx) + 0.5, Math.round(r.y - 2) + 0.5, Math.round(tw), m.small + 5)
  ctx.fillStyle = `rgba(${INK}, ${0.85 * a})`
  ctx.fillText(tag, tx + 4, r.y + 1)
  ctx.fillStyle = `rgba(${INK}, ${0.22 * a})`
  ctx.fillRect(r.x, r.y + m.font + 8, r.w, 1)
}

function drawLedger(ctx: CanvasRenderingContext2D, r: Rect, a: number, f: IntroFrame, compact: boolean) {
  const m = metrics(compact)
  const g = f.glitch * (1 - f.glitchLocal)
  header(ctx, r, `KUZATUVLAR · ${SAMPLE_SKU}`, a, m, g, f.glitchSeed)

  const colY = r.y + m.font + 14
  const xDay = r.x + 10
  const xSeller = r.x + (compact ? 52 : 60)
  const xPrice = r.x + r.w - (compact ? 58 : 66)
  const xDelta = r.x + r.w
  ctx.font = `400 ${m.small}px ${MONO}`
  ctx.fillStyle = `rgba(${INK}, ${0.4 * a})`
  ctx.textAlign = 'left'
  ctx.fillText('SANA', xDay, colY)
  ctx.fillText('EGA', xSeller, colY)
  ctx.textAlign = 'right'
  ctx.fillText("NARX, SO'M", xPrice, colY)
  ctx.fillText('Δ', xDelta, colY)
  ctx.textAlign = 'left'

  const shown = f.ledgerRows
  SAMPLE_ROWS.forEach((row, i) => {
    if (i >= Math.ceil(shown)) return
    const y = r.y + m.head + i * m.rowH
    const typed = clamp01(shown - i)
    const checked = f.ledgerChecked > i + 0.5
    const flagged = row.signalDay && !row.seller.control
    const flag = flagged ? f.ledgerFlag : 0
    const controlDim = row.signalDay && row.seller.control ? 1 - 0.35 * f.ledgerFlag : 1
    const otherDim = row.signalDay ? 1 : 1 - 0.55 * f.ledgerFlag
    const rowA = a * controlDim * otherDim
    // The detection burst is local to the flagged pattern: its rows scramble with it.
    const rg = flagged ? f.glitch * f.glitchLocal : g

    if (flag > 0.01) {
      ctx.fillStyle = `rgba(${ACCENT}, ${0.1 * flag * a})`
      ctx.fillRect(r.x, y - 3, r.w, m.rowH)
      ctx.fillStyle = `rgba(${ACCENT}, ${0.9 * flag * a})`
      ctx.fillRect(r.x, y - 3, 2, m.rowH)
    }
    // Check mark from the scan: a small filled square.
    ctx.fillStyle = checked ? `rgba(${flag > 0.5 ? ACCENT : INK}, ${0.85 * rowA})` : `rgba(${INK}, ${0.18 * rowA})`
    ctx.fillRect(r.x + 4, y + Math.round(m.font / 2) - 2, 3, 3)

    const color = flag > 0.5 ? ACCENT : INK
    const fresh = 1 - clamp01((shown - i - 1) / 1.5) // new rows arrive bright, then settle
    ctx.font = `400 ${m.font}px ${MONO}`
    ctx.fillStyle = `rgba(${color}, ${(0.62 + 0.3 * fresh + 0.08 * flag) * rowA * typed})`
    ctx.fillText(scramble(row.day, rg, f.glitchSeed + i), xDay, y)
    ctx.fillText(scramble(row.seller.id, rg, f.glitchSeed + i * 2), xSeller, y)
    ctx.textAlign = 'right'
    const price = fmtPrice(row.price)
    ctx.fillText(scramble(price.slice(0, Math.ceil(price.length * typed)), rg, f.glitchSeed + i * 3), xPrice, y)
    if (row.signalDay && f.ledgerFlag > 0.01) {
      ctx.fillStyle = `rgba(${color}, ${(row.seller.control ? 0.5 : 0.95) * f.ledgerFlag * rowA})`
      ctx.fillText(fmtPct(lastChange(row.seller)), xDelta, y)
    }
    ctx.textAlign = 'left'
  })
}

function drawChart(ctx: CanvasRenderingContext2D, r: Rect, a: number, f: IntroFrame, compact: boolean) {
  const m = metrics(compact)
  const g = f.glitch * (1 - f.glitchLocal)
  header(ctx, r, 'SINXRON NARX O‘ZGARISHI', a, m, g, f.glitchSeed)

  const plotTop = r.y + m.font + 22
  const plotH = compact ? 70 : 104
  const labelW = compact ? 44 : 52
  const x0 = r.x + 2
  const x1 = r.x + r.w - labelW
  const y0 = plotTop + plotH
  const minV = -1
  const maxV = 7
  const days = SAMPLE_DAYS.length
  const px = (i: number) => x0 + ((x1 - x0) * i) / (days - 1)
  const py = (v: number) => y0 - ((v - minV) / (maxV - minV)) * plotH

  // Grid: zero line and the +3% group threshold.
  ctx.lineWidth = 1
  ctx.strokeStyle = `rgba(${INK}, ${0.2 * a})`
  ctx.beginPath()
  ctx.moveTo(x0, Math.round(py(0)) + 0.5)
  ctx.lineTo(x1, Math.round(py(0)) + 0.5)
  ctx.stroke()
  ctx.setLineDash([2, 3])
  ctx.strokeStyle = `rgba(${INK}, ${0.22 * a})`
  ctx.beginPath()
  ctx.moveTo(x0, Math.round(py(3)) + 0.5)
  ctx.lineTo(x1, Math.round(py(3)) + 0.5)
  ctx.stroke()
  ctx.font = `400 ${m.small}px ${MONO}`
  ctx.fillStyle = `rgba(${INK}, ${0.38 * a})`
  ctx.fillText('+3%', x0, py(3) - m.small - 3)

  // Lines, drawn left to right with chartDraw.
  const progress = f.chartDraw * (days - 1)
  for (const s of SAMPLE_SELLERS) {
    const base = s.prices[0]
    const v = s.prices.map((p) => ((p - base) / base) * 100)
    ctx.setLineDash(s.control ? [3, 3] : [])
    ctx.strokeStyle = s.control ? `rgba(${INK}, ${0.5 * a})` : `rgba(${ACCENT}, ${0.95 * a})`
    ctx.lineWidth = s.control ? 1 : 1.4
    ctx.beginPath()
    ctx.moveTo(px(0), py(v[0]))
    for (let i = 1; i < days; i++) {
      if (progress <= i - 1) break
      const k = Math.min(1, progress - (i - 1))
      // Step chart: the price holds through the day, then changes.
      ctx.lineTo(px(i - 1) + (px(i) - px(i - 1)) * Math.min(1, k / 0.8), py(v[i - 1]))
      if (k > 0.8) ctx.lineTo(px(i), py(v[i - 1] + (v[i] - v[i - 1]) * ((k - 0.8) / 0.2)))
    }
    ctx.stroke()
  }
  ctx.setLineDash([])

  // Results at the right edge once the last day is drawn.
  const done = clamp01((f.chartDraw - 0.85) / 0.15)
  ctx.font = `500 ${m.font}px ${MONO}`
  ctx.fillStyle = `rgba(${ACCENT}, ${a * done})`
  ctx.fillText(fmtPct(SAMPLE_SIGNAL.groupMedian), x1 + 6, py(SAMPLE_SIGNAL.groupMedian) - m.font / 2)
  ctx.fillStyle = `rgba(${INK}, ${0.6 * a * done})`
  ctx.fillText(fmtPct(SAMPLE_SIGNAL.controlMedian), x1 + 6, py(SAMPLE_SIGNAL.controlMedian) - m.font / 2)

  // Axis labels and legend.
  ctx.font = `400 ${m.small}px ${MONO}`
  ctx.fillStyle = `rgba(${INK}, ${0.4 * a})`
  ctx.fillText(SAMPLE_DAYS[0], x0, y0 + 6)
  ctx.textAlign = 'right'
  ctx.fillText(SAMPLE_DAYS[days - 1], x1, y0 + 6)
  ctx.textAlign = 'left'
  const ly = y0 + 6 + m.small + 10
  ctx.fillStyle = `rgba(${ACCENT}, ${0.95 * a})`
  ctx.fillRect(x0, ly + 4, 12, 1.5)
  ctx.fillText(`${SAMPLE_SIGNAL.owners} mustaqil ega`, x0 + 18, ly)
  ctx.fillStyle = `rgba(${INK}, ${0.55 * a})`
  const lx = x0 + (compact ? 120 : 140)
  ctx.fillRect(lx, ly + 4, 3, 1)
  ctx.fillRect(lx + 6, ly + 4, 3, 1)
  ctx.fillText('nazorat', lx + 14, ly)
  if (!compact || r.h > 140) {
    ctx.font = `500 ${m.font}px ${MONO}`
    ctx.fillStyle = `rgba(${ACCENT}, ${a * done})`
    ctx.fillText(scramble(`d = ${fmtPp(SAMPLE_SIGNAL.d)} ≥ 3  →  NAVBATGA`, g, f.glitchSeed), x0, ly + m.small + 10)
  }
}

function drawCard(ctx: CanvasRenderingContext2D, r: Rect, a: number, f: IntroFrame, compact: boolean) {
  const m = metrics(compact)
  const g = f.glitch * (1 - f.glitchLocal)
  header(ctx, r, 'TEKSHIRUV NAVBATI', a, m, g, f.glitchSeed)
  const lift = (1 - easeOutCubic(clamp01(a))) * 10
  const top = r.y + m.font + 18 + lift
  const cardH = compact ? 70 : 84
  const lh = compact ? 12 : 14
  ctx.fillStyle = `rgba(10, 14, 16, ${0.85 * a})`
  ctx.fillRect(r.x, top, r.w, cardH)
  ctx.strokeStyle = `rgba(${ACCENT}, ${0.5 * a})`
  ctx.lineWidth = 1
  ctx.strokeRect(Math.round(r.x) + 0.5, Math.round(top) + 0.5, Math.round(r.w) - 1, cardH - 1)
  ctx.fillStyle = `rgba(${ACCENT}, ${a})`
  ctx.fillRect(r.x, top, 2, cardH)

  const s = SAMPLE_SIGNAL
  // What a review card carries (see the pipeline copy): owners, day, prices before/after,
  // the control comparison, and room for an alternative explanation; the analyst decides.
  const lines: [string, string, number, number][] = [
    [`#01  ${SAMPLE_SKU} · ${SAMPLE_DAYS[SAMPLE_DAYS.length - 1]}`, INK, 500, 0.95],
    [`${s.owners} mustaqil ega · guruh ${fmtPct(s.groupMedian)}`, ACCENT, 400, 0.95],
    [`narx ${PRICE_RANGE}`, INK, 400, 0.7],
    [`nazorat ${fmtPct(s.controlMedian)} · d = ${fmtPp(s.d)}`, INK, 400, 0.7],
    ['muqobil izoh · tahlilchi qarori', INK, 400, 0.45],
  ]
  lines.forEach(([text, color, weight, alpha], i) => {
    ctx.font = `${weight} ${i === 0 ? m.font : m.small}px ${MONO}`
    ctx.fillStyle = `rgba(${color}, ${alpha * a})`
    ctx.fillText(scramble(text, g, f.glitchSeed + i), r.x + 12, top + 8 + i * lh)
  })

  // The rest of the queue, as empty outlines: no invented entries.
  for (let i = 0; i < 2; i++) {
    const y = top + cardH + 6 + i * (compact ? 14 : 18)
    ctx.strokeStyle = `rgba(${INK}, ${(0.16 - i * 0.06) * a})`
    ctx.strokeRect(Math.round(r.x) + 0.5, Math.round(y) + 0.5, Math.round(r.w) - 1, compact ? 10 : 12)
  }
}
