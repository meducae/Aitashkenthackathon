import { ANCHORS, CLUSTER, EDGES } from '../anchors'
import { SAMPLE_SELLERS, fmtPct, fmtPrice, lastChange } from '../sample'
import { DURATION, PHASE, STAGES, clamp01, easeOutCubic, type IntroFrame } from '../timeline'
import { ACCENT, INK, MONO, drawProductPanels, rand, scramble, type PanelLayout, type Rect } from './panels'

/**
 * Technical annotation layer, drawn on a 2D canvas above the WebGL canvas. Every marker is an
 * anchor on the emblem projected through the live 3D transform; the coordinates printed next
 * to it are its actual normalised screen position. Readouts (time, yaw, pitch) are the
 * animation's own values. The product panels (panels.ts) show a labelled illustrative sample.
 */
export interface ProjectedAnchor {
  x: number
  y: number
  /** >0 when the face carrying this anchor points at the camera. */
  facing: number
}

export interface HudInput {
  ctx: CanvasRenderingContext2D
  width: number
  height: number
  dpr: number
  frame: IntroFrame
  anchors: ProjectedAnchor[]
  /** Projected emblem bounds and centre (CSS px). */
  bounds: { x0: number; y0: number; x1: number; y1: number; cx: number; cy: number }
  compact: boolean
  /** Where the product panels go: beside the emblem, or docked under it on narrow screens. */
  layout: PanelLayout
  /** Final static hero composition (no intro chrome). */
  finalOnly: boolean
}


export function drawHud(input: HudInput) {
  const { ctx, width: w, height: h, dpr, frame: f, anchors, bounds, compact, layout, finalOnly } = input
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.clearRect(0, 0, w, h)
  ctx.lineCap = 'butt'
  ctx.textBaseline = 'top'
  const inset = compact ? 16 : 28

  if (!finalOnly && f.hudFrame > 0.001) drawFrame(ctx, w, h, inset, f, compact)
  if (!finalOnly && f.hudAnchors > 0.001) drawAnchors(ctx, w, h, f, anchors, bounds, compact, layout)
  if (!finalOnly) drawProductPanels(ctx, layout, f, compact)
  if (!finalOnly && f.glitch > 0.2 && f.glitchLocal < 0.5) drawTears(ctx, w, h, f)
  if (f.hudFinal > 0.001) drawFinal(ctx, bounds, f.hudFinal, compact)
}

function drawFrame(ctx: CanvasRenderingContext2D, w: number, h: number, inset: number, f: IntroFrame, compact: boolean) {
  const a = f.hudFrame
  ctx.strokeStyle = `rgba(${INK}, ${0.5 * a})`
  ctx.lineWidth = 1
  const len = 12
  const corners: [number, number, number, number][] = [
    [inset, inset, 1, 1],
    [w - inset, inset, -1, 1],
    [inset, h - inset, 1, -1],
    [w - inset, h - inset, -1, -1],
  ]
  ctx.beginPath()
  for (const [x, y, sx, sy] of corners) {
    ctx.moveTo(x + 0.5, y + sy * len + 0.5)
    ctx.lineTo(x + 0.5, y + 0.5)
    ctx.lineTo(x + sx * len + 0.5, y + 0.5)
  }
  ctx.stroke()

  // Stage label, typed on; it scrambles while the frame glitches.
  const stage = STAGES[f.stage]
  const typed = stage.label.slice(0, Math.ceil(stage.label.length * f.stageTyping))
  const label = scramble(typed, f.glitch * (1 - f.glitchLocal), f.glitchSeed)
  const top = inset + 22
  ctx.font = `500 ${compact ? 10 : 11}px ${MONO}`
  ctx.fillStyle = `rgba(${INK}, ${0.42 * a})`
  ctx.fillText(`${stage.code} / 05`, inset, top)
  ctx.fillStyle = `rgba(${INK}, ${0.92 * a})`
  ctx.fillText(label, inset, top + 16)
  // Stage ticks: five segments, filled up to the current stage.
  const segW = compact ? 14 : 18
  for (let i = 0; i < 5; i++) {
    ctx.fillStyle = `rgba(${INK}, ${(i <= f.stage ? 0.85 : 0.18) * a})`
    ctx.fillRect(inset + i * (segW + 4), top + 36, segW, 1)
  }

  // Live readouts: elapsed time and the emblem's actual orientation.
  const yawDeg = (((f.yaw * 180) / Math.PI) % 360 + 360) % 360
  const pitchDeg = (f.pitch * 180) / Math.PI
  ctx.font = `400 ${compact ? 9 : 10}px ${MONO}`
  ctx.fillStyle = `rgba(${INK}, ${0.5 * a})`
  const base = h - inset - (compact ? 40 : 44)
  ctx.fillText(`T+${f.t.toFixed(3)} / ${DURATION.toFixed(3)}`, inset, base)
  ctx.fillText(`YAW ${yawDeg.toFixed(1).padStart(5, '0')}°  PITCH ${pitchDeg >= 0 ? '+' : '−'}${Math.abs(pitchDeg).toFixed(1)}°`, inset, base + 14)
}

function anchorReveal(f: IntroFrame, y: number, h: number) {
  // An anchor is detected when the scan line passes it; it then locks on over ~0.18 s.
  if (f.t > PHASE.scanEnd + 0.05) return 1
  if (f.scanY < -0.5) return 0
  const passed = f.scanY - y / h
  return clamp01(passed / 0.12)
}

function drawAnchors(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  f: IntroFrame,
  anchors: ProjectedAnchor[],
  bounds: HudInput['bounds'],
  compact: boolean,
  layout: PanelLayout,
) {
  const global = f.hudAnchors
  const cluster = new Set<number>(CLUSTER)
  const reveal = anchors.map((p) => anchorReveal(f, p.y, h))
  const vis = anchors.map((p, i) => reveal[i] * clamp01((p.facing - 0.12) / 0.25) * global)
  const clusterA = f.hudCluster * global
  const placed: Rect[] = []

  // Constellation edges.
  if (f.hudNetwork > 0.001) {
    ctx.lineWidth = 1
    for (const [ia, ib] of EDGES) {
      const a = anchors[ia]
      const b = anchors[ib]
      const v = Math.min(vis[ia], vis[ib]) * f.hudNetwork
      if (v < 0.01) continue
      const inCluster = cluster.has(ia) && cluster.has(ib)
      ctx.strokeStyle = `rgba(${INK}, ${0.22 * v * (1 - 0.6 * clusterA * (inCluster ? 0 : 1))})`
      const p = easeOutCubic(f.hudNetwork)
      ctx.beginPath()
      ctx.moveTo(a.x, a.y)
      ctx.lineTo(a.x + (b.x - a.x) * p, a.y + (b.y - a.y) * p)
      ctx.stroke()
    }
  }

  // Cluster: three features moving together, linked and bracketed.
  if (clusterA > 0.001) {
    const pts = CLUSTER.map((i) => anchors[i])
    const v = Math.min(...CLUSTER.map((i) => vis[i])) / Math.max(global, 1e-3)
    const a = clusterA * v
    if (a > 0.01) {
      ctx.strokeStyle = `rgba(${ACCENT}, ${0.95 * a})`
      ctx.lineWidth = 1.25
      ctx.beginPath()
      pts.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)))
      ctx.closePath()
      ctx.stroke()
      const pad = compact ? 14 : 22
      const x0 = Math.min(...pts.map((p) => p.x)) - pad
      const x1 = Math.max(...pts.map((p) => p.x)) + pad
      const y0 = Math.min(...pts.map((p) => p.y)) - pad
      const y1 = Math.max(...pts.map((p) => p.y)) + pad
      brackets(ctx, x0, y0, x1, y1, compact ? 8 : 12, `rgba(${ACCENT}, ${0.9 * a})`, easeOutCubic(f.hudCluster))
      // The caption describes the illustrative sample, so it shows only with the sample (timeline SAMPLE_PANELS).
      const captionA = a * f.sample
      if (captionA > 0.01) {
        ctx.font = `500 ${compact ? 9 : 10}px ${MONO}`
        const text = 'SINXRON SIGNAL · 3 MUSTAQIL EGA · NAMUNA'
        const tw = ctx.measureText(text).width
        const tx = Math.min(Math.max(x0, 8), w - tw - 14)
        // Caption sits under the bracket: the top of the frame already carries anchor labels.
        ctx.fillStyle = `rgba(4, 12, 16, ${0.75 * captionA})`
        ctx.fillRect(tx, y1 + 8, tw + 10, 16)
        placed.push({ x: tx, y: y1 + 8, w: tw + 10, h: 16 })
        ctx.fillStyle = `rgba(${ACCENT}, ${captionA})`
        ctx.fillText(scramble(text, f.glitch * f.glitchLocal, f.glitchSeed), tx + 5, y1 + 11)
      }

      // Trace back to the flagged rows in the ledger: the pattern on the emblem is those rows.
      if (layout.mode === 'side' && f.ledgerFlag > 0.01 && layout.flaggedRowsY !== null) {
        const sx = layout.left.x + layout.left.w + 6
        const sy = layout.flaggedRowsY
        const ex = x0 - 4
        const ey = (y0 + y1) / 2
        const p = f.ledgerFlag
        const mx = sx + (ex - sx) * 0.45
        ctx.strokeStyle = `rgba(${ACCENT}, ${0.55 * a * f.ledger})`
        ctx.lineWidth = 1
        ctx.beginPath()
        ctx.moveTo(sx, sy)
        if (p < 0.45) ctx.lineTo(sx + (mx - sx) * (p / 0.45), sy)
        else {
          ctx.lineTo(mx, sy)
          const q = (p - 0.45) / 0.55
          ctx.lineTo(mx + (ex - mx) * q, sy + (ey - sy) * q)
        }
        ctx.stroke()
      }
    }
  }

  // Markers and labels. Labels placed earlier in the frame (and the cluster caption) push later
  // ones down, so close anchors (the seller cluster on narrow screens) never print over each other.
  const size = compact ? 6 : 7
  for (const def of ANCHORS) {
    const p = anchors[def.id]
    const v = vis[def.id]
    if (v < 0.01) continue
    const inCluster = cluster.has(def.id)
    const dim = inCluster ? 1 : 1 - 0.55 * clusterA
    const lock = easeOutCubic(reveal[def.id])
    const s = size + (1 - lock) * 16
    const color = inCluster && clusterA > 0.01 ? ACCENT : INK
    ctx.strokeStyle = `rgba(${color}, ${0.9 * v * dim})`
    ctx.lineWidth = 1
    ctx.strokeRect(Math.round(p.x - s / 2) + 0.5, Math.round(p.y - s / 2) + 0.5, Math.round(s), Math.round(s))
    ctx.fillStyle = `rgba(${color}, ${v * dim})`
    ctx.fillRect(Math.round(p.x) - 1, Math.round(p.y) - 1, 2, 2)

    // Flagged anchors carry the sample sellers' names and figures only while the sample is shown; otherwise they are
    // observation points like the rest.
    const clusterLabel = inCluster && clusterA > 0.05 && f.sample > 0.05
    if (!clusterLabel && (!def.label || compact)) continue
    const dx = p.x - bounds.cx
    const dy = p.y - bounds.cy
    const len = Math.hypot(dx, dy) || 1
    const reach = compact ? 18 : 30
    const ex = p.x + (dx / len) * reach
    const ey = p.y + (dy / len) * reach
    const dir = dx >= 0 ? 1 : -1
    const tail = 10

    // Flagged anchors are the three sellers of the sample signal; the rest are observation points.
    const seller = clusterLabel ? SAMPLE_SELLERS[CLUSTER.indexOf(def.id as (typeof CLUSTER)[number])] : null
    const line1 = seller ? seller.id : def.code
    const line2 = seller
      ? `${fmtPct(lastChange(seller))}  ${fmtPrice(seller.prices[seller.prices.length - 1])}`
      : `X${(p.x / w).toFixed(3)} Y${(p.y / h).toFixed(3)}`
    ctx.font = `500 ${compact ? 9 : 10}px ${MONO}`
    const w1 = ctx.measureText(line1).width
    ctx.font = `400 ${compact ? 8 : 9}px ${MONO}`
    const w2 = ctx.measureText(line2).width
    const bw = Math.max(w1, w2) + 10
    // Keep labels inside the frame on narrow screens.
    const bx = Math.min(Math.max(dir > 0 ? ex + dir * tail + 2 : ex + dir * tail - 2 - bw, 6), w - bw - 6)
    let by = Math.min(Math.max(ey - 9, 6), h - 33)
    for (let pass = 0; pass < placed.length; pass++) {
      const hit = placed.find((r) => bx < r.x + r.w && bx + bw > r.x && by < r.y + r.h + 2 && by + 27 > r.y - 2)
      if (!hit) break
      by = Math.min(hit.y + hit.h + 3, h - 33)
    }
    placed.push({ x: bx, y: by, w: bw, h: 27 })
    // Leader: marker → elbow → label, ending at the label's first line even if it was pushed down.
    const ly = by + 9
    ctx.strokeStyle = `rgba(${color}, ${0.55 * v * dim})`
    ctx.beginPath()
    ctx.moveTo(p.x + (dx / len) * (s / 2 + 2), p.y + (dy / len) * (s / 2 + 2))
    ctx.lineTo(ex, ly)
    ctx.lineTo(ex + dir * tail, ly)
    ctx.stroke()
    const typed = clamp01((reveal[def.id] - 0.3) / 0.7)
    ctx.fillStyle = `rgba(4, 5, 6, ${0.62 * v * dim})`
    ctx.fillRect(bx, by, bw, 27)
    ctx.font = `500 ${compact ? 9 : 10}px ${MONO}`
    ctx.fillStyle = `rgba(${color}, ${0.95 * v * dim})`
    ctx.fillText(line1.slice(0, Math.ceil(line1.length * typed)), bx + 5, by + 3)
    ctx.font = `400 ${compact ? 8 : 9}px ${MONO}`
    ctx.fillStyle = `rgba(${INK}, ${0.5 * v * dim})`
    ctx.fillText(line2.slice(0, Math.ceil(line2.length * typed)), bx + 5, by + 15)
  }
}

/** A few thin accent tears across the HUD during full-frame glitch bursts. */
function drawTears(ctx: CanvasRenderingContext2D, w: number, h: number, f: IntroFrame) {
  const n = 2 + Math.floor(f.glitch * 4)
  for (let i = 0; i < n; i++) {
    const y = Math.round(rand(f.glitchSeed * 13 + i * 3) * h)
    const x = Math.round(rand(f.glitchSeed * 7 + i) * w * 0.6)
    const len = Math.round(w * (0.08 + 0.3 * rand(f.glitchSeed + i * 5)))
    ctx.fillStyle = i % 3 === 0 ? `rgba(${ACCENT}, ${0.35 * f.glitch})` : `rgba(${INK}, ${0.12 * f.glitch})`
    ctx.fillRect(x, y, len, 1 + (i % 2))
  }
}

function drawFinal(ctx: CanvasRenderingContext2D, b: HudInput['bounds'], a: number, compact: boolean) {
  const pad = compact ? 12 : 22
  brackets(ctx, b.x0 - pad, b.y0 - pad, b.x1 + pad, b.y1 + pad, compact ? 8 : 12, `rgba(${INK}, ${0.32 * a})`, a)
}

function brackets(
  ctx: CanvasRenderingContext2D,
  x0: number,
  y0: number,
  x1: number,
  y1: number,
  len: number,
  stroke: string,
  progress: number,
) {
  const l = len * progress
  ctx.strokeStyle = stroke
  ctx.lineWidth = 1
  ctx.beginPath()
  const X0 = Math.round(x0) + 0.5
  const X1 = Math.round(x1) + 0.5
  const Y0 = Math.round(y0) + 0.5
  const Y1 = Math.round(y1) + 0.5
  ctx.moveTo(X0, Y0 + l)
  ctx.lineTo(X0, Y0)
  ctx.lineTo(X0 + l, Y0)
  ctx.moveTo(X1 - l, Y0)
  ctx.lineTo(X1, Y0)
  ctx.lineTo(X1, Y0 + l)
  ctx.moveTo(X0, Y1 - l)
  ctx.lineTo(X0, Y1)
  ctx.lineTo(X0 + l, Y1)
  ctx.moveTo(X1 - l, Y1)
  ctx.lineTo(X1, Y1)
  ctx.lineTo(X1, Y1 - l)
  ctx.stroke()
}
