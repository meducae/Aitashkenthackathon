#!/usr/bin/env node
/**
 * Builds the relief maps used by the WebGL intro from the authentic emblem SVG.
 * Nothing is redrawn: the SVG geometry is rasterised as-is and only the fills are
 * remapped to heights. Each colour region becomes a raised plateau and the black base
 * layer becomes the engraved grooves between regions.
 *
 * Outputs (public/emblem/):
 *   relief-1024.webp         R = height, G = coverage mask (lossless; cavity is derived from mips at runtime)
 *   normal-{2048,1024}.webp  tangent-space normal map (OpenGL convention, +Y up)
 *   src/intro/engine/emblem-contour.json  silhouette polygons in texture UV space (y down)
 *
 * Usage: node scripts/build-emblem-assets.mjs [--preview]
 */
import fs from 'node:fs/promises'
import path from 'node:path'
import sharp from 'sharp'
import { contours } from 'd3-contour'

const ROOT = path.resolve(import.meta.dirname, '..')
const SRC = path.join(ROOT, 'assets-src/emblem/Emblem_of_Uzbekistan.svg')
const OUT = path.join(ROOT, 'public/emblem')
const PREVIEW = process.argv.includes('--preview')

const SIZE = 2048 // square working resolution
const FRAME = 0.94 // emblem height as a fraction of the texture height
const VIEW_W = 14279.34
const VIEW_H = 14528.31

/* ------------------------------------------------------------------ heights */

// Plateau heights per element, chosen from the SVG's document order and fill class.
// The comments name what each range draws (verified by rendering the ranges in isolation).
function plateauFor(index, cls) {
  if (cls === 'fil6') return null // fill:none
  if (index <= 208) return 0.34 // sun rays
  if (index === 209) return 0.37 // sun halo
  if (index === 210) return 0.43 // sun disc
  if (index === 211) return 0.27 // valley base
  if (index <= 213) return 0.33 // mountains
  if (index <= 215) return 0.22 // river, engraved below the valley
  if (index <= 392) return 0.37 // trees in the valley
  if (index === 393) return 0.56 // octagram
  if (index === 395) return 0.5 // octagram inner panel
  if (index <= 397) return 0.76 // crescent and star
  if (index === 398) return 0.16 // black base layer, becomes the grooves
  if (index <= 763) {
    if (index === 720 || index === 721) return 0.6 // the two wing arcs
    return cls === 'fil10' ? 0.8 : 0.72 // Humo bird feathers
  }
  switch (cls) {
    case 'fil14':
      return 0.82 // O'ZBEKISTON lettering
    case 'fil1':
      return 0.67 // cotton bolls, white ribbon bands
    case 'fil0':
      return 0.63 // wheat grains, cotton calyx
    case 'fil7':
      return 0.6 // blue ribbon bands
    case 'fil12':
      return 0.56 // red ribbon lines
    case 'fil3':
      return 0.6 // green ribbon bands, leaves
    case 'fil13':
      return 0.55 // shaded leaves
    case 'fil5':
      return 0.63 // leaf veins
    default:
      return 0.6
  }
}

const FIELD = 0.0 // enclosed background (between rays, between wings and wreath)

function buildHeightSvg(svg) {
  let index = -1
  const replaced = svg.replace(
    /<(polygon|path)\s+class="([^"]+)"/g,
    (_m, tag, cls) => {
      index += 1
      const h = plateauFor(index, cls)
      if (h === null) return `<${tag} fill="none"`
      const v = Math.round(h * 255)
      const hex = v.toString(16).padStart(2, '0')
      const rule = cls === 'fil14' || cls === 'fil11' ? ' fill-rule="nonzero"' : ''
      return `<${tag} fill="#${hex}${hex}${hex}"${rule}`
    },
  )
  if (index !== 977) throw new Error(`Unexpected element count ${index + 1}; source SVG changed?`)
  // Drop the class palette so only the injected fills apply.
  return replaced.replace(/<style[\s\S]*?<\/style>/, '')
}

async function rasterise(svgText, size) {
  const emblemH = Math.round(size * FRAME)
  const emblemW = Math.round((emblemH * VIEW_W) / VIEW_H)
  // density 300 rasterises this SVG at ~7000 px tall: ~3.6x supersampling for the 2048 target.
  const { data, info } = await sharp(Buffer.from(svgText), { density: 300 })
    .resize({ width: emblemW, height: emblemH, fit: 'fill' })
    .extend({
      top: Math.floor((size - emblemH) / 2),
      bottom: Math.ceil((size - emblemH) / 2),
      left: Math.floor((size - emblemW) / 2),
      right: Math.ceil((size - emblemW) / 2),
      background: { r: 0, g: 0, b: 0, alpha: 0 },
    })
    .ensureAlpha()
    .raw()
    .toBuffer({ resolveWithObject: true })
  if (info.width !== size || info.height !== size) throw new Error('raster size mismatch')
  return { data, emblemW, emblemH }
}

/* ------------------------------------------------------------------ image ops */

function floodOutside(alpha, n) {
  // Marks transparent pixels connected to the border. Enclosed transparent pixels become field.
  const outside = new Uint8Array(n * n)
  const stack = []
  const push = (x, y) => {
    const i = y * n + x
    if (outside[i] || alpha[i] >= 0.5) return
    outside[i] = 1
    stack.push(i)
  }
  for (let k = 0; k < n; k++) {
    push(k, 0)
    push(k, n - 1)
    push(0, k)
    push(n - 1, k)
  }
  while (stack.length) {
    const i = stack.pop()
    const x = i % n
    const y = (i / n) | 0
    if (x > 0) push(x - 1, y)
    if (x < n - 1) push(x + 1, y)
    if (y > 0) push(x, y - 1)
    if (y < n - 1) push(x, y + 1)
  }
  return outside
}

/**
 * The sun window and the gaps between wings and wreath are open to the outside through
 * hairline gaps, so a plain flood fill treats them as background. Close the topology with
 * a morphological closing (radius r), then fill only the large near-enclosed regions it
 * reveals. Narrow notches along the true outer silhouette are left untouched.
 */
function solidifyEnclosures(alpha, n) {
  const r = 10 * (n / 2048)
  const minArea = 1500 * (n / 2048) ** 2
  const solid = new Uint8Array(n * n)
  for (let i = 0; i < n * n; i++) solid[i] = alpha[i] >= 0.5 ? 1 : 0
  const distToSolid = distanceTransform(solid, n)
  const dilatedSolid = new Float32Array(n * n)
  for (let i = 0; i < n * n; i++) dilatedSolid[i] = distToSolid[i] <= r ? 1 : 0
  const outsideClosed = floodOutside(dilatedSolid, n)
  const distToOutside = distanceTransform(outsideClosed, n)

  const outside = floodOutside(alpha, n)
  const candidate = new Uint8Array(n * n)
  for (let i = 0; i < n * n; i++) candidate[i] = outside[i] && distToOutside[i] > r + 0.5 ? 1 : 0

  // Label candidate components; keep the large ones as enclosed field.
  const label = new Int32Array(n * n)
  let filled = 0
  let next = 1
  for (let s = 0; s < n * n; s++) {
    if (!candidate[s] || label[s]) continue
    const stack = [s]
    const members = []
    label[s] = next
    while (stack.length) {
      const i = stack.pop()
      members.push(i)
      const x = i % n
      const y = (i / n) | 0
      for (const j of [x > 0 ? i - 1 : -1, x < n - 1 ? i + 1 : -1, y > 0 ? i - n : -1, y < n - 1 ? i + n : -1]) {
        if (j >= 0 && candidate[j] && !label[j]) {
          label[j] = next
          stack.push(j)
        }
      }
    }
    if (members.length >= minArea) {
      for (const i of members) outside[i] = 0
      filled += members.length
    }
    next++
  }
  // A filled region keeps a thin open channel where it met the outside; close it so the
  // field is one piece, but only within the closing radius of that region.
  const fieldSeed = new Uint8Array(n * n)
  for (let i = 0; i < n * n; i++) fieldSeed[i] = !outside[i] && alpha[i] < 0.5 ? 1 : 0
  const distToField = distanceTransform(fieldSeed, n)
  for (let i = 0; i < n * n; i++) if (outside[i] && !outsideClosed[i] && distToField[i] <= r + 1) outside[i] = 0
  console.log(`enclosed field         ${filled} px filled (${next - 1} candidate regions)`)
  return outside
}

// Felzenszwalb & Huttenlocher exact squared Euclidean distance transform.
function edt1d(f, n, d, v, z) {
  let k = 0
  v[0] = 0
  z[0] = -Infinity
  z[1] = Infinity
  for (let q = 1; q < n; q++) {
    let s = (f[q] + q * q - (f[v[k]] + v[k] * v[k])) / (2 * q - 2 * v[k])
    while (s <= z[k]) {
      k--
      s = (f[q] + q * q - (f[v[k]] + v[k] * v[k])) / (2 * q - 2 * v[k])
    }
    k++
    v[k] = q
    z[k] = s
    z[k + 1] = Infinity
  }
  k = 0
  for (let q = 0; q < n; q++) {
    while (z[k + 1] < q) k++
    d[q] = (q - v[k]) * (q - v[k]) + f[v[k]]
  }
}

function distanceTransform(seed, n) {
  const INF = 1e20
  const grid = new Float64Array(n * n)
  for (let i = 0; i < n * n; i++) grid[i] = seed[i] ? 0 : INF
  const f = new Float64Array(n)
  const d = new Float64Array(n)
  const v = new Int32Array(n)
  const z = new Float64Array(n + 1)
  for (let x = 0; x < n; x++) {
    for (let y = 0; y < n; y++) f[y] = grid[y * n + x]
    edt1d(f, n, d, v, z)
    for (let y = 0; y < n; y++) grid[y * n + x] = d[y]
  }
  for (let y = 0; y < n; y++) {
    for (let x = 0; x < n; x++) f[x] = grid[y * n + x]
    edt1d(f, n, d, v, z)
    for (let x = 0; x < n; x++) grid[y * n + x] = Math.sqrt(d[x])
  }
  return grid
}

function gaussianBlur(src, n, sigma) {
  const r = Math.ceil(sigma * 3)
  const k = new Float32Array(2 * r + 1)
  let sum = 0
  for (let i = -r; i <= r; i++) sum += k[i + r] = Math.exp(-(i * i) / (2 * sigma * sigma))
  for (let i = 0; i < k.length; i++) k[i] /= sum
  const tmp = new Float32Array(n * n)
  const out = new Float32Array(n * n)
  for (let y = 0; y < n; y++) {
    for (let x = 0; x < n; x++) {
      let acc = 0
      for (let i = -r; i <= r; i++) acc += src[y * n + Math.min(n - 1, Math.max(0, x + i))] * k[i + r]
      tmp[y * n + x] = acc
    }
  }
  for (let y = 0; y < n; y++) {
    for (let x = 0; x < n; x++) {
      let acc = 0
      for (let i = -r; i <= r; i++) acc += tmp[Math.min(n - 1, Math.max(0, y + i)) * n + x] * k[i + r]
      out[y * n + x] = acc
    }
  }
  return out
}

/* ------------------------------------------------------------------ contour */

function simplifyDP(points, tol) {
  if (points.length < 4) return points
  const keep = new Uint8Array(points.length)
  keep[0] = keep[points.length - 1] = 1
  const stack = [[0, points.length - 1]]
  const tol2 = tol * tol
  while (stack.length) {
    const [a, b] = stack.pop()
    const [ax, ay] = points[a]
    const [bx, by] = points[b]
    const dx = bx - ax
    const dy = by - ay
    const len2 = dx * dx + dy * dy || 1e-12
    let maxD = -1
    let idx = -1
    for (let i = a + 1; i < b; i++) {
      const [px, py] = points[i]
      const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / len2))
      const ex = ax + t * dx - px
      const ey = ay + t * dy - py
      const d2 = ex * ex + ey * ey
      if (d2 > maxD) {
        maxD = d2
        idx = i
      }
    }
    if (maxD > tol2) {
      keep[idx] = 1
      stack.push([a, idx], [idx, b])
    }
  }
  return points.filter((_, i) => keep[i])
}

function ringArea(ring) {
  let a = 0
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) a += (ring[j][0] + ring[i][0]) * (ring[j][1] - ring[i][1])
  return a / 2
}

function buildContour(mask, n, outN) {
  // Downsample the coverage mask, then trace the 0.5 iso-line.
  const s = n / outN
  const small = new Float64Array(outN * outN)
  for (let y = 0; y < outN; y++) {
    for (let x = 0; x < outN; x++) {
      let acc = 0
      for (let j = 0; j < s; j++) for (let i = 0; i < s; i++) acc += mask[(y * s + j) * n + x * s + i]
      small[y * outN + x] = acc / (s * s)
    }
  }
  const [geom] = contours().size([outN, outN]).thresholds([0.5])(small)
  const polygons = []
  let points = 0
  for (const poly of geom.coordinates) {
    const rings = poly
      .map((ring) => simplifyDP(ring.slice(0, -1), 0.45))
      .filter((ring) => ring.length >= 3 && Math.abs(ringArea(ring)) > 6)
    if (!rings.length) continue
    points += rings.reduce((a, r) => a + r.length, 0)
    polygons.push(rings.map((ring) => ring.map(([x, y]) => [+(x / outN).toFixed(5), +(y / outN).toFixed(5)])))
  }
  return { polygons, points }
}

/* ------------------------------------------------------------------ main */

async function main() {
  const t0 = performance.now()
  const svg = await fs.readFile(SRC, 'utf8')
  const n = SIZE
  const { data, emblemW, emblemH } = await rasterise(buildHeightSvg(svg), n)

  const alpha = new Float32Array(n * n)
  const plateau = new Float32Array(n * n)
  for (let i = 0; i < n * n; i++) {
    const a = data[i * 4 + 3] / 255
    alpha[i] = a
    // sharp returns straight (non-premultiplied) colour; anti-aliased edges blend toward the field.
    plateau[i] = (data[i * 4] / 255) * a + FIELD * (1 - a)
  }

  const outside = solidifyEnclosures(alpha, n)
  // Solid inside the silhouette (enclosed gaps become field); keep anti-aliased coverage on the outer edge.
  const mask = new Float32Array(n * n)
  for (let i = 0; i < n * n; i++) mask[i] = outside[i] ? 0 : !isBoundary(i) ? 1 : alpha[i]
  function isBoundary(i) {
    const x = i % n
    const y = (i / n) | 0
    return (
      (x > 0 && outside[i - 1]) || (x < n - 1 && outside[i + 1]) || (y > 0 && outside[i - n]) || (y < n - 1 && outside[i + n])
    )
  }

  // Region edges: any step in plateau height.
  const edge = new Uint8Array(n * n)
  for (let y = 1; y < n - 1; y++) {
    for (let x = 1; x < n - 1; x++) {
      const i = y * n + x
      const p = plateau[i]
      const g = Math.max(
        Math.abs(p - plateau[i - 1]),
        Math.abs(p - plateau[i + 1]),
        Math.abs(p - plateau[i - n]),
        Math.abs(p - plateau[i + n]),
      )
      if (g > 0.012 || outside[i]) edge[i] = 1
    }
  }
  const dist = distanceTransform(edge, n)

  // Pillow profile: a rounded shoulder that saturates after R pixels.
  const R = 10 * (n / 2048)
  const height = new Float32Array(n * n)
  for (let i = 0; i < n * n; i++) {
    if (outside[i]) continue
    const p = plateau[i]
    const amp = p < 0.05 ? 0 : p < 0.2 ? 0.035 : 0.15
    const x = Math.min(dist[i] / R, 1)
    const shoulder = Math.sqrt(1 - (1 - x) * (1 - x))
    height[i] = p + amp * shoulder
  }
  const smooth = gaussianBlur(height, n, 0.9 * (n / 2048))
  const broad = gaussianBlur(smooth, n, 7 * (n / 2048))

  // Normals (Sobel). Strength is artistic: it exaggerates the displaced depth for crisp highlights.
  const STRENGTH = 9.0 * (n / 2048)
  const nrm = Buffer.alloc(n * n * 3)
  const rel = Buffer.alloc(n * n * 3)
  const cavity = new Float32Array(n * n) // preview only
  const H = (x, y) => smooth[Math.min(n - 1, Math.max(0, y)) * n + Math.min(n - 1, Math.max(0, x))]
  let hMax = 0
  for (let i = 0; i < n * n; i++) hMax = Math.max(hMax, smooth[i])
  for (let y = 0; y < n; y++) {
    for (let x = 0; x < n; x++) {
      const i = y * n + x
      const gx = H(x + 1, y - 1) + 2 * H(x + 1, y) + H(x + 1, y + 1) - H(x - 1, y - 1) - 2 * H(x - 1, y) - H(x - 1, y + 1)
      const gy = H(x - 1, y + 1) + 2 * H(x, y + 1) + H(x + 1, y + 1) - H(x - 1, y - 1) - 2 * H(x, y - 1) - H(x + 1, y - 1)
      // Image rows grow downward; the texture is uploaded with flipY, so +Y up = -gy.
      let nx = -gx * STRENGTH * 0.25
      let ny = gy * STRENGTH * 0.25
      let nz = 1
      const l = Math.hypot(nx, ny, nz)
      nx /= l
      ny /= l
      nz /= l
      nrm[i * 3] = Math.round((nx * 0.5 + 0.5) * 255)
      nrm[i * 3 + 1] = Math.round((ny * 0.5 + 0.5) * 255)
      nrm[i * 3 + 2] = Math.round((nz * 0.5 + 0.5) * 255)
      rel[i * 3] = Math.round((smooth[i] / hMax) * 255)
      rel[i * 3 + 1] = Math.round(mask[i] * 255)
      cavity[i] = Math.max(-1, Math.min(1, (smooth[i] - broad[i]) * 6))
    }
  }

  await fs.mkdir(OUT, { recursive: true })
  const write = async (buf, channels, size, name, opts) => {
    let img = sharp(buf, { raw: { width: n, height: n, channels } })
    if (size !== n) img = img.resize(size, size, { kernel: 'lanczos3' })
    const file = path.join(OUT, name)
    await img.webp(opts).toFile(file)
    const st = await fs.stat(file)
    console.log(`${name.padEnd(22)} ${(st.size / 1024).toFixed(0).padStart(6)} KB`)
  }
  await write(rel, 3, 1024, 'relief-1024.webp', { lossless: true, effort: 6 })
  for (const size of [2048, 1024]) {
    await write(nrm, 3, size, `normal-${size}.webp`, { quality: 94, smartSubsample: true, effort: 6 })
  }

  const contour = buildContour(mask, n, 1024)
  const meta = {
    source: 'assets-src/emblem/Emblem_of_Uzbekistan.svg',
    texture: { frame: FRAME, emblemAspect: VIEW_W / VIEW_H, emblemPx: [emblemW, emblemH], size: n },
    polygons: contour.polygons,
  }
  await fs.writeFile(path.join(ROOT, 'src/intro/engine/emblem-contour.json'), JSON.stringify(meta))
  console.log(`contour.json           ${contour.polygons.length} polygons, ${contour.points} points`)

  if (PREVIEW) {
    const dir = path.join(ROOT, 'node_modules/.cache/emblem-preview')
    await fs.mkdir(dir, { recursive: true })
    const gray = Buffer.alloc(n * n)
    for (let i = 0; i < n * n; i++) gray[i] = rel[i * 3]
    await sharp(gray, { raw: { width: n, height: n, channels: 1 } }).resize(1024).png().toFile(path.join(dir, 'height.png'))
    await sharp(nrm, { raw: { width: n, height: n, channels: 3 } }).resize(1024).png().toFile(path.join(dir, 'normal.png'))
    // Quick lit preview: one raking light from the upper left.
    const lit = Buffer.alloc(n * n)
    const L = [-0.55, 0.55, 0.63]
    for (let i = 0; i < n * n; i++) {
      const nx = nrm[i * 3] / 127.5 - 1
      const ny = nrm[i * 3 + 1] / 127.5 - 1
      const nz = nrm[i * 3 + 2] / 127.5 - 1
      const d = Math.max(0, nx * L[0] + ny * L[1] + nz * L[2])
      const cav = cavity[i] * 0.5 + 0.5
      lit[i] = mask[i] > 0.5 ? Math.min(255, Math.round(255 * (0.08 + 0.92 * Math.pow(d, 2.2)) * (0.6 + 0.8 * cav))) : 0
    }
    await sharp(lit, { raw: { width: n, height: n, channels: 1 } }).resize(1024).png().toFile(path.join(dir, 'lit.png'))
    console.log('preview →', dir)
  }
  console.log(`done in ${((performance.now() - t0) / 1000).toFixed(1)}s`)
}

main().catch((err) => {
  console.error(err)
  process.exit(1)
})
