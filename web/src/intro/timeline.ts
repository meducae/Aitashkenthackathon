/**
 * The single authoritative intro timeline. `sampleTimeline(t)` is a pure function of time,
 * so the sequence can be seeked frame-exactly (debug scrubber, tests, skip-to-end).
 *
 * Each state is a stage of the product's pipeline; every change of representation happens
 * while the emblem passes edge-on, under a glitch burst:
 *   01 Milliy bozor       0 → E1     physical relief revealed by a raking light (the market itself)
 *   02 Raqamlashtirish    E1 → S0    flips edge-on (yaw 90°) into digits; observation rows stream into a ledger
 *   03 Kuzatuv            S0 → E2    a scan line resolves the digits back to metal, locks onto features,
 *                                    and checks each ledger row
 *   04 Anomaliya          E2 → R0    flips edge-on again (yaw 270°) into a heat field; three sellers move
 *                                    together, the region glitches, the synchronised-change chart draws
 *   05 Tekshiruv navbati  R0 → end   the signal becomes a review-queue card; the emblem travels into the hero
 */

export const DURATION = 7.4

type Key = readonly [t: number, v: number, slope?: number]

/** Cubic Hermite track with Fritsch–Carlson limiting (monotone keys never overshoot). */
export function track(keys: readonly Key[]) {
  const n = keys.length
  const ts = keys.map((k) => k[0])
  const vs = keys.map((k) => k[1])
  const secant = (i: number) => (vs[i + 1] - vs[i]) / (ts[i + 1] - ts[i])
  const m = keys.map((k, i) => {
    if (k[2] !== undefined) return k[2]
    if (i === 0 || i === n - 1) return 0
    const a = secant(i - 1)
    const b = secant(i)
    return a * b <= 0 ? 0 : (a + b) / 2
  })
  for (let i = 0; i < n - 1; i++) {
    const d = secant(i)
    if (d === 0) {
      m[i] = 0
      m[i + 1] = 0
      continue
    }
    const a = m[i] / d
    const b = m[i + 1] / d
    const s = a * a + b * b
    if (s > 9) {
      const tau = 3 / Math.sqrt(s)
      m[i] = tau * a * d
      m[i + 1] = tau * b * d
    }
  }
  return (t: number) => {
    if (t <= ts[0]) return vs[0]
    if (t >= ts[n - 1]) return vs[n - 1]
    let i = 0
    while (t > ts[i + 1]) i++
    const h = ts[i + 1] - ts[i]
    const s = (t - ts[i]) / h
    const s2 = s * s
    const s3 = s2 * s
    return (
      (2 * s3 - 3 * s2 + 1) * vs[i] +
      (s3 - 2 * s2 + s) * h * m[i] +
      (-2 * s3 + 3 * s2) * vs[i + 1] +
      (s3 - s2) * h * m[i + 1]
    )
  }
}

export const clamp01 = (x: number) => (x < 0 ? 0 : x > 1 ? 1 : x)
export const win = (t: number, a: number, b: number) => clamp01((t - a) / (b - a))
export const easeOutCubic = (x: number) => 1 - (1 - x) ** 3
export const easeInOutCubic = (x: number) => (x < 0.5 ? 4 * x * x * x : 1 - (-2 * x + 2) ** 3 / 2)
export const easeOutExpo = (x: number) => (x >= 1 ? 1 : 1 - 2 ** (-10 * x))
const DEG = Math.PI / 180

/* ------------------------------------------------------------ motion tracks */

// One decisive flip: ~408° of yaw, with frontal holds for the data and analysis states.
export const yawDeg = track([
  [0.0, -62, 12],
  [1.0, -44, 34],
  [1.6, 90, 330],
  [2.15, 172, 45],
  [3.3, 196, 30],
  [3.75, 270, 290],
  [4.3, 326, 55],
  [5.6, 343, 8],
  [6.7, 346, 0],
])

const pitchDeg = track([
  [0.0, 13],
  [1.3, 7],
  [2.2, -5],
  [3.2, 3.5],
  [4.4, -2],
  [5.9, 1.5],
])

const rollDeg = track([
  [0.0, -5],
  [1.5, 2],
  [3.3, -1.5],
  [5.6, 0],
])

const zoom = track([
  [0.0, 0.9],
  [1.8, 1.0],
  [5.2, 1.035],
])

const envRotation = track([
  [0.0, -1.9],
  [1.5, -0.3],
  [3.4, 0.35],
  [5.9, 0.1],
])

const envIntensity = track([
  [0.0, 0],
  [0.35, 0.04],
  [1.35, 1],
])

// The raking key light strikes first, so the opening is the rim and relief edges only.
const keyIntensity = track([
  [0.0, 0],
  [0.45, 3.2],
  [1.5, 1.5],
  [5.9, 1.1],
])

const keyAzimuthDeg = track([
  [0.0, -84],
  [1.4, -38],
  [5.9, -30],
])

function solveYaw(target: number) {
  let a = 0
  let b = DURATION
  for (let i = 0; i < 40; i++) {
    const mid = (a + b) / 2
    if (yawDeg(mid) < target) a = mid
    else b = mid
  }
  return (a + b) / 2
}

/** Times at which the emblem is exactly edge-on: representation changes happen here. */
export const EDGE_1 = solveYaw(90)
export const EDGE_2 = solveYaw(270)

/** Phase boundaries (seconds). */
export const PHASE = {
  edge1: EDGE_1,
  ledgerStart: EDGE_1 + 0.15,
  ledgerEnd: EDGE_1 + 1.0,
  scanStart: 2.7,
  scanEnd: 3.45,
  edge2: EDGE_2,
  /** The three sellers are linked: the anomaly is detected. */
  detect: EDGE_2 + 0.38,
  chartStart: EDGE_2 + 0.45,
  chartEnd: EDGE_2 + 1.2,
  resolve: 5.2,
  cardStart: 5.28,
  travelStart: 5.75,
  travelEnd: 6.75,
  revealStart: 6.0,
} as const

export const STAGES = [
  { code: '01', label: 'MILLIY BOZOR', start: 0 },
  { code: '02', label: 'RAQAMLASHTIRISH', start: PHASE.edge1 },
  { code: '03', label: 'KUZATUV', start: PHASE.scanStart },
  { code: '04', label: 'ANOMALIYA', start: PHASE.edge2 },
  { code: '05', label: 'TEKSHIRUV NAVBATI', start: PHASE.resolve },
] as const

/**
 * Hero content reveal, staggered (seconds from intro start). `light` is the hand-over from the dark stage to the
 * light landing: it starts once the emblem rests in its final pose (travelEnd), so the page can crossfade the stage
 * into the identical still of that pose while the hero turns light.
 */
export const REVEAL_ITEMS = [
  { key: 'nav', start: 6.0, length: 0.6 },
  { key: 'eyebrow', start: 6.05, length: 0.65 },
  { key: 'line1', start: 6.11, length: 0.7 },
  { key: 'line2', start: 6.17, length: 0.7 },
  { key: 'line3', start: 6.23, length: 0.7 },
  { key: 'lede', start: 6.37, length: 0.65 },
  { key: 'actions', start: 6.49, length: 0.65 },
  { key: 'light', start: PHASE.travelEnd, length: DURATION - PHASE.travelEnd },
] as const

/**
 * Opacity of the corner brackets around the emblem in its final hero pose. 0: no frame around the emblem
 * (directive 05: "logodagi frame kerak emas"); the stage corners (hudFrame) are already gone by then.
 */
export const FINAL_FRAME = 0

export type RevealKey = (typeof REVEAL_ITEMS)[number]['key']

/**
 * Opacity of the intro's illustrative sample (NAMUNA): the product layer's panels (observation ledger,
 * synchronised-change chart, review-queue card), the caption under the emblem's cluster and the sample sellers' names
 * and figures on the flagged anchors. 0: hidden, by the user's answers of 2026-12-03 ("NAMUNA ni yashir", then option A:
 * the caption and the seller figures go with the panels), so the intro shows no invented number; the emblem story plays
 * centred, as it already does on screens too short for panels (computeLayout reads this too). 1 shows the sample again;
 * its timing below is unchanged.
 */
export const SAMPLE_PANELS = 0

/**
 * Glitch bursts: every change of representation, plus a burst confined to the flagged region
 * when the anomaly is detected. Short, local displacement and channel split; no full-frame flashes.
 */
// Bursts start just before the edge-on moment and run on after it, so they break up the new
// representation as it comes into view (pre/post in seconds).
export const GLITCHES = [
  { at: PHASE.edge1, pre: 0.08, post: 0.26, amp: 1, local: 0 },
  { at: PHASE.scanStart, pre: 0.05, post: 0.06, amp: 0.4, local: 0 },
  { at: PHASE.edge2, pre: 0.08, post: 0.28, amp: 1, local: 0 },
  { at: PHASE.detect, pre: 0.1, post: 0.16, amp: 0.9, local: 1 },
  { at: PHASE.resolve, pre: 0.05, post: 0.14, amp: 0.6, local: 0 },
] as const

/**
 * Glitch frames step at 15 Hz, like a stuttering decoder; deterministic in t. Kept well below
 * video rate so the block pattern does not strobe (it never flashes the whole frame either).
 */
const GLITCH_RATE = 15
const hash1 = (n: number) => {
  const x = Math.sin(n * 127.1 + 311.7) * 43758.5453
  return x - Math.floor(x)
}

export interface IntroFrame {
  t: number
  /** Radians. */
  yaw: number
  pitch: number
  roll: number
  zoom: number
  /** 0 = centred intro composition, 1 = final pose inside the hero slot. */
  travel: number
  envRotation: number
  envIntensity: number
  keyIntensity: number
  keyAzimuth: number
  /** Glyph representation: rows above asciiIn are glyphs (0..1 screen height, top→bottom). */
  asciiIn: number
  /** Scan line position (0..1 screen height). Rows above it have left the glyph state. */
  scanY: number
  scanIntensity: number
  thermal: number
  coolGrade: number
  glitch: number
  glitchSeed: number
  /** 0 = burst over the whole frame, 1 = confined to the flagged region. */
  glitchLocal: number
  hudFrame: number
  hudAnchors: number
  hudNetwork: number
  hudCluster: number
  hudFinal: number
  /** Product layer: observation ledger (visibility, rows streamed, rows checked, signal rows flagged). */
  ledger: number
  ledgerRows: number
  ledgerChecked: number
  ledgerFlag: number
  /** Synchronised-change chart (visibility, line progress). */
  chart: number
  chartDraw: number
  /** Review-queue card. */
  card: number
  /** The illustrative sample's visibility (SAMPLE_PANELS): the cluster caption and the sellers' names and figures. */
  sample: number
  /** The ASCII field's visibility behind the emblem (0 = none: the frame is exactly as without the field). */
  field: number
  /** The ASCII field's own clock in seconds (its motion slows and speeds with the phases, without jumps). */
  fieldTime: number
  stage: number
  stageTyping: number
  reveal: Record<RevealKey, number>
  done: boolean
}

/** Number of observation rows in the ledger (two days × five owners). */
export const LEDGER_ROWS = 10

/*
 * The ASCII field behind the emblem (directive 10 §02, decision 57). Four phases on the existing timeline, no time
 * added: A a quiet field before the emblem digitises; B rising with the computational emblem; C calming as it turns
 * physical; D dissolving as the emblem travels to its rest, gone before the hand-over.
 */
export const FIELD_LEVEL = { quiet: 0.12, computational: 0.45, physical: 0.15 } as const

function fieldLevel(t: number) {
  const P = PHASE
  const a = FIELD_LEVEL.quiet * easeOutCubic(win(t, 0.15, 1.2))
  const b = (FIELD_LEVEL.computational - FIELD_LEVEL.quiet) * easeInOutCubic(win(t, P.edge1, P.scanStart))
  const c = (FIELD_LEVEL.computational - FIELD_LEVEL.physical) * easeInOutCubic(win(t, P.scanEnd, P.resolve))
  const d = 1 - easeInOutCubic(win(t, P.travelStart, P.travelEnd))
  return (a + b - c) * d
}

/** The field's pace while quiet (phase A, and the sign-in page's rest). */
export const FIELD_FLOW_QUIET = 0.35

/** How fast the field moves: slow while quiet, full while computational, slower again as the emblem turns physical. */
export function fieldFlow(t: number) {
  const P = PHASE
  return FIELD_FLOW_QUIET + (1 - FIELD_FLOW_QUIET) * easeInOutCubic(win(t, P.edge1, P.scanStart)) - 0.75 * easeInOutCubic(win(t, P.scanEnd, P.resolve))
}

/** The field's own clock, the integral of fieldFlow, so a change of pace never jumps the pattern (1/240 s steps). */
const FIELD_STEP = 1 / 240
const FIELD_CLOCK = (() => {
  const n = Math.ceil(DURATION / FIELD_STEP) + 1
  const clock = new Float64Array(n)
  for (let i = 1; i < n; i++) clock[i] = clock[i - 1] + 0.5 * (fieldFlow((i - 1) * FIELD_STEP) + fieldFlow(i * FIELD_STEP)) * FIELD_STEP
  return clock
})()

function fieldClock(t: number) {
  const x = t / FIELD_STEP
  const i = Math.min(Math.floor(x), FIELD_CLOCK.length - 2)
  return FIELD_CLOCK[i] + (FIELD_CLOCK[i + 1] - FIELD_CLOCK[i]) * (x - i)
}

export function sampleTimeline(tIn: number, samplePanels: number = SAMPLE_PANELS): IntroFrame {
  const t = Math.min(Math.max(tIn, 0), DURATION)
  const P = PHASE

  // Representation. Glyphs enter as the emblem passes edge-on and leave under the scan line.
  const asciiIn = t < P.edge1 - 0.03 ? 0 : easeOutCubic(win(t, P.edge1 - 0.03, P.edge1 + 0.09)) * 1.15
  const scanP = win(t, P.scanStart, P.scanEnd)
  const scanY = t < P.scanStart ? -1 : t > P.scanEnd ? 2 : -0.05 + easeInOutCubic(scanP) * 1.1
  const scanIntensity = t < P.scanStart || t > P.scanEnd ? 0 : Math.sin(Math.PI * scanP) ** 0.6
  const thermalOn = t >= P.edge2 ? 1 : 0
  const thermal = thermalOn * (1 - easeInOutCubic(win(t, P.resolve - 0.05, P.resolve + 0.4)))
  const coolGrade = win(t, P.scanStart, P.scanStart + 0.3) * (1 - win(t, P.edge2 - 0.05, P.edge2))

  let glitch = 0
  let glitchLocal = 0
  const step = Math.floor(t * GLITCH_RATE)
  for (const g of GLITCHES) {
    const env = clamp01(1 - (t < g.at ? (g.at - t) / g.pre : (t - g.at) / g.post))
    if (env <= 0) continue
    const v = g.amp * env * (0.35 + 0.65 * hash1(step + g.at * 13))
    if (v > glitch) {
      glitch = v
      glitchLocal = g.local
    }
  }

  const stage = STAGES.reduce((acc, s, i) => (t >= s.start ? i : acc), 0)
  const stageTyping = win(t, STAGES[stage].start, STAGES[stage].start + 0.28)

  const reveal = {} as Record<RevealKey, number>
  for (const item of REVEAL_ITEMS) reveal[item.key] = easeOutCubic(win(t, item.start, item.start + item.length))

  const panelsOut = 1 - easeInOutCubic(win(t, P.travelStart, P.travelStart + 0.4))
  const chartIn = easeOutCubic(win(t, P.chartStart - 0.15, P.chartStart + 0.15))

  return {
    t,
    yaw: yawDeg(t) * DEG,
    pitch: pitchDeg(t) * DEG,
    roll: rollDeg(t) * DEG,
    zoom: zoom(t),
    travel: easeInOutCubic(win(t, P.travelStart, P.travelEnd)),
    envRotation: envRotation(t),
    envIntensity: envIntensity(t),
    keyIntensity: keyIntensity(t),
    keyAzimuth: keyAzimuthDeg(t) * DEG,
    asciiIn,
    scanY,
    scanIntensity,
    thermal,
    coolGrade,
    glitch,
    glitchSeed: glitch > 0 ? step : 0,
    glitchLocal,
    hudFrame: easeOutCubic(win(t, 0.05, 0.45)) * (1 - easeInOutCubic(win(t, P.travelStart, P.travelStart + 0.4))),
    hudAnchors: 1 - easeInOutCubic(win(t, P.resolve + 0.05, P.resolve + 0.35)),
    hudNetwork: easeOutCubic(win(t, P.edge2 + 0.08, P.edge2 + 0.45)),
    hudCluster: easeOutCubic(win(t, P.detect - 0.06, P.detect + 0.34)),
    hudFinal: FINAL_FRAME * easeOutCubic(win(t, P.travelEnd - 0.4, P.travelEnd + 0.3)),
    ledger:
      samplePanels *
      easeOutCubic(win(t, P.edge1 + 0.05, P.edge1 + 0.3)) *
      (1 - easeInOutCubic(win(t, P.resolve, P.resolve + 0.35))),
    ledgerRows: LEDGER_ROWS * win(t, P.ledgerStart, P.ledgerEnd),
    ledgerChecked: LEDGER_ROWS * win(t, P.scanStart + 0.05, P.scanEnd),
    ledgerFlag: easeOutCubic(win(t, P.detect, P.detect + 0.3)),
    chart: samplePanels * chartIn * (1 - easeInOutCubic(win(t, P.resolve - 0.15, P.resolve + 0.08))),
    chartDraw: easeInOutCubic(win(t, P.chartStart, P.chartEnd)),
    card: samplePanels * easeOutCubic(win(t, P.cardStart, P.cardStart + 0.35)) * panelsOut,
    sample: samplePanels,
    field: fieldLevel(t),
    fieldTime: fieldClock(t),
    stage,
    stageTyping,
    reveal,
    done: t >= DURATION,
  }
}

/* ---------------------------------------------------------------- rest (the sign-in page, decision 55) */

/** One slow pass of the light across the relief and back, in seconds. */
export const REST_PERIOD = 16

/** How far the pass carries the light from where the sequence leaves it. */
export const REST_SWEEP = { keyAzimuthDeg: 56, envRotation: 0.5, keyIntensity: 0.25 } as const

/**
 * The ASCII field behind the resting emblem (the user's order of 07:15, decision 57): it fades in from nothing over
 * `fadeIn` seconds to `level` and moves at the intro's quiet pace, so it reads as the same field the intro ends with.
 */
export const REST_FIELD = { level: 0.3, fadeIn: 2.4, pace: FIELD_FLOW_QUIET } as const

/**
 * The emblem's slow sway at rest: a few degrees of turn and tilt, eased in from stillness over `easeIn` seconds (half a
 * period, so it never turns faster while starting than while swaying: about 2.4 degrees a second at most).
 */
export const REST_SWAY = { yawDeg: 6, pitchDeg: 1.5, easeIn: REST_PERIOD / 2 } as const

const REST_BASE = sampleTimeline(DURATION)

/**
 * The emblem at rest beside the sign-in form: the sequence's final frame, then
 * - the key light, the studio reflections and a little of the key's strength swept slowly across the relief and back
 *   (an eased cosine, period REST_PERIOD);
 * - the emblem swaying a few degrees in turn and tilt on the same period, eased in from stillness;
 * - the ASCII field fading in behind it and moving at the intro's quiet pace.
 * At s = 0 it is the final frame exactly, so the rest continues from the sequence without a jump; the size, the place
 * and every overlay stay as the sequence ends. `s` is seconds of rest shown, paused time excluded.
 */
export function sampleRest(s: number): IntroFrame {
  const phase = (2 * Math.PI * s) / REST_PERIOD
  const w = (1 - Math.cos(phase)) / 2
  const sway = easeInOutCubic(clamp01(s / REST_SWAY.easeIn))
  return {
    ...REST_BASE,
    reveal: { ...REST_BASE.reveal },
    yaw: REST_BASE.yaw + REST_SWAY.yawDeg * DEG * sway * Math.sin(phase),
    pitch: REST_BASE.pitch + REST_SWAY.pitchDeg * DEG * sway * Math.sin(phase + Math.PI / 2),
    keyAzimuth: REST_BASE.keyAzimuth + REST_SWEEP.keyAzimuthDeg * DEG * w,
    envRotation: REST_BASE.envRotation + REST_SWEEP.envRotation * w,
    keyIntensity: REST_BASE.keyIntensity + REST_SWEEP.keyIntensity * w,
    field: REST_FIELD.level * easeOutCubic(clamp01(s / REST_FIELD.fadeIn)),
    fieldTime: REST_BASE.fieldTime + REST_FIELD.pace * Math.max(0, s),
  }
}
