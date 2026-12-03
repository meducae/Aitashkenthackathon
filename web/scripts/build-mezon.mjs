// Mezon, the optical instrument (decision 74, directive 12 §4): builds the model in plain three.js and writes
// public/mezon/mezon.glb. Run from web/: `node scripts/build-mezon.mjs`. The same inputs give the same bytes (no clock,
// no randomness); the sha256 it prints is recorded in docs/design/MASCOT.md. The colours come from the design tokens
// (src/design-system/tokens.css), so rerun the script after a token change and record the new sha256.
//
// The parts are separate meshes, named for the runtime engine (src/features/mezon/engine.ts):
//   body             a glazed white shell, a rounded box (superellipsoid), the front a little flatter than a sphere;
//   glass            a smoked visor on the front, a shallow dome with a thin rim sunk into the body;
//   focus_l, focus_r two cobalt focus points under the glass, lit from inside so they show through the smoke;
//   trace            a cobalt price line under the glass, below the focus points: a quiet series, one sudden step up;
//   mark             the evidence point at the top of the step, hidden until Dalil tayyor;
//   ring             a cobalt half-ring round the optical axis (Z), on the right side at rest, with a measuring scale
//                    of ticks ("Mezon" is a measure). It turns about Z.
// The shape's numbers live in src/features/mezon/shape.ts, shared with the motion (Node strips its types).
// The model faces +Z, Y is up, and it fits in a 1.6 unit cube. Budget (f2-plan): at most 15 000 triangles and 1.5 MB.
import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { GLTFExporter } from 'three/examples/jsm/exporters/GLTFExporter.js'
import { mergeGeometries, mergeVertices } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import { BODY, bodyFront, EYES, MARK, RING, TRACE, TRACE_TUBE, VISOR } from '../src/features/mezon/shape.ts'

const WEB = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const OUT = resolve(WEB, 'public/mezon/mezon.glb')
export const MAX_TRIANGLES = 15_000
export const MAX_BYTES = 1_500_000

// --- Colours from the tokens -------------------------------------------------------------------------------------

/** The first (root) value of each custom property in tokens.css, with var() references followed to a hex colour. */
function tokenColour(css, name, seen = new Set()) {
  if (seen.has(name)) throw new Error(`token cycle at ${name}`)
  seen.add(name)
  const match = new RegExp(`${name}\\s*:\\s*([^;]+);`).exec(css)
  if (!match) throw new Error(`token ${name} not found in tokens.css`)
  const value = match[1].trim()
  const ref = /^var\((--[\w-]+)\)$/.exec(value)
  if (ref) return tokenColour(css, ref[1], seen)
  if (!/^#[0-9a-f]{6}$/i.test(value)) throw new Error(`token ${name} is not a hex colour: ${value}`)
  return value.toLowerCase()
}

const tokens = readFileSync(resolve(WEB, 'src/design-system/tokens.css'), 'utf8')
const COLOURS = {
  glaze: tokenColour(tokens, '--tz-color-surface'), // the warm white panel
  cobalt: tokenColour(tokens, '--tz-color-primary'), // the one accent
  ink: tokenColour(tokens, '--tz-color-ink'), // the smoke of the glass
}

// --- Shapes ------------------------------------------------------------------------------------------------------

function bodyGeometry() {
  // A unit sphere pushed out radially onto the superellipsoid; the poles' duplicate vertices are merged so the
  // normals are smooth everywhere.
  const sphere = new THREE.SphereGeometry(1, 64, 40)
  sphere.deleteAttribute('uv')
  sphere.deleteAttribute('normal')
  const pos = sphere.getAttribute('position')
  const v = new THREE.Vector3()
  for (let i = 0; i < pos.count; i++) {
    v.fromBufferAttribute(pos, i).normalize()
    const k = (Math.abs(v.x / BODY.a) ** BODY.p + Math.abs(v.y / BODY.b) ** BODY.p + Math.abs(v.z / BODY.c) ** BODY.p) ** (-1 / BODY.p)
    pos.setXYZ(i, v.x * k, v.y * k, v.z * k)
  }
  const merged = mergeVertices(sphere, 1e-6)
  merged.computeVertexNormals()
  return merged
}

function visorOutline(theta) {
  const c = Math.cos(theta)
  const s = Math.sin(theta)
  return [VISOR.w * Math.sign(c) * Math.abs(c) ** (2 / VISOR.q), VISOR.h * Math.sign(s) * Math.abs(s) ** (2 / VISOR.q)]
}

function glassGeometry() {
  // Rings from the centre to the rim, each following the body's front at a small gap with a dome on top, and one last
  // ring sunk into the body so the edge has a visible thickness from the side.
  const RINGS = 10
  const SEGMENTS = 64
  const positions = []
  const index = []
  const at = (x, y, lift) => positions.push(x, VISOR.cy + y, bodyFront(x, VISOR.cy + y) + lift)
  at(0, 0, VISOR.gap + VISOR.rise)
  for (let r = 1; r <= RINGS; r++) {
    const s = r / RINGS
    for (let j = 0; j < SEGMENTS; j++) {
      const [ox, oy] = visorOutline((j / SEGMENTS) * Math.PI * 2)
      at(s * ox, s * oy, VISOR.gap + VISOR.rise * (1 - s * s))
    }
  }
  for (let j = 0; j < SEGMENTS; j++) {
    const [ox, oy] = visorOutline((j / SEGMENTS) * Math.PI * 2)
    at(ox, oy, -VISOR.sink)
  }
  const ring = (r) => 1 + (r - 1) * SEGMENTS // the first vertex of ring r (1-based); ring RINGS + 1 is the rim
  for (let j = 0; j < SEGMENTS; j++) index.push(0, ring(1) + j, ring(1) + ((j + 1) % SEGMENTS))
  for (let r = 1; r <= RINGS; r++) {
    for (let j = 0; j < SEGMENTS; j++) {
      const a = ring(r) + j
      const b = ring(r) + ((j + 1) % SEGMENTS)
      const c = ring(r + 1) + j
      const d = ring(r + 1) + ((j + 1) % SEGMENTS)
      index.push(a, c, b, b, c, d)
    }
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3))
  geometry.setIndex(index)
  geometry.computeVertexNormals()
  return geometry
}

/** A focus point, centred on its own origin so the engine can move and scale it; the node carries its place. */
function focusGeometry() {
  const geometry = new THREE.SphereGeometry(EYES.r, 20, 14)
  geometry.deleteAttribute('uv')
  geometry.scale(1, 1, EYES.flat)
  return geometry
}

/** Where a point drawn on the body's front under the glass sits: on the surface, a little above it. */
const onFront = (x, y, lift) => new THREE.Vector3(x, y, bodyFront(x, y) + lift)

function traceGeometry() {
  // The price trace as a thin tube along straight segments, lying on the body's front under the glass.
  const path = new THREE.CurvePath()
  for (let i = 1; i < TRACE.length; i++) {
    const [x0, y0] = TRACE[i - 1]
    const [x1, y1] = TRACE[i]
    path.add(new THREE.LineCurve3(onFront(x0, y0, TRACE_TUBE), onFront(x1, y1, TRACE_TUBE)))
  }
  const geometry = new THREE.TubeGeometry(path, 120, TRACE_TUBE, 6, false)
  geometry.deleteAttribute('uv')
  return geometry
}

/** The evidence point, centred on its own origin so the engine can scale it from nothing. */
function markGeometry() {
  const geometry = new THREE.SphereGeometry(MARK.r, 16, 12)
  geometry.deleteAttribute('uv')
  geometry.scale(1, 1, 0.6)
  return geometry
}

function ringGeometry() {
  // The half-ring spans the right side at rest, from the bottom to the top, with rounded ends and a measuring scale:
  // ticks standing out from its outer edge, the middle one longer. They turn with it.
  const arc = new THREE.TorusGeometry(RING.radius, RING.tube, 14, 56, Math.PI)
  arc.rotateZ(-Math.PI / 2)
  const caps = [-1, 1].map((end) => {
    const cap = new THREE.SphereGeometry(RING.tube, 12, 8)
    cap.translate(0, end * RING.radius, 0)
    return cap
  })
  const ticks = []
  for (let i = 0; i < RING.ticks; i++) {
    const phi = -Math.PI / 2 + (Math.PI * (i + 0.5)) / RING.ticks
    const major = i === (RING.ticks - 1) / 2
    const length = major ? RING.major : RING.tick
    const tick = new THREE.BoxGeometry(length, RING.tickWidth, RING.tube * 1.2)
    const from = RING.radius + RING.tube * 0.6 // rooted inside the tube, so no seam shows
    tick.translate(from + length / 2, 0, 0)
    tick.rotateZ(phi)
    ticks.push(tick)
  }
  for (const part of [arc, ...caps, ...ticks]) {
    part.deleteAttribute('uv')
  }
  return mergeGeometries([arc, ...caps, ...ticks])
}

// --- Materials ---------------------------------------------------------------------------------------------------

const materials = {
  glaze: new THREE.MeshPhysicalMaterial({
    name: 'glaze',
    color: COLOURS.glaze,
    roughness: 0.34,
    metalness: 0,
    clearcoat: 1,
    clearcoatRoughness: 0.08,
  }),
  cobalt: new THREE.MeshPhysicalMaterial({
    name: 'cobalt',
    color: COLOURS.cobalt,
    roughness: 0.3,
    metalness: 0.2,
    clearcoat: 0.6,
    clearcoatRoughness: 0.12,
  }),
  smoke: new THREE.MeshPhysicalMaterial({
    name: 'smoked_glass',
    color: COLOURS.ink,
    roughness: 0.06,
    metalness: 0,
    transparent: true,
    opacity: 0.76,
    clearcoat: 1,
    clearcoatRoughness: 0.03,
  }),
  trace: new THREE.MeshStandardMaterial({
    name: 'trace',
    color: COLOURS.cobalt,
    emissive: COLOURS.cobalt,
    emissiveIntensity: 1,
    roughness: 0.5,
    metalness: 0,
  }),
  mark: new THREE.MeshStandardMaterial({
    name: 'mark',
    color: COLOURS.cobalt,
    emissive: COLOURS.cobalt,
    emissiveIntensity: 1,
    roughness: 0.4,
    metalness: 0,
  }),
  focus: new THREE.MeshStandardMaterial({
    name: 'focus',
    color: COLOURS.cobalt,
    emissive: COLOURS.cobalt,
    emissiveIntensity: 1,
    roughness: 0.4,
    metalness: 0,
  }),
}

// --- Scene -------------------------------------------------------------------------------------------------------

function mesh(name, geometry, material) {
  const made = new THREE.Mesh(geometry, material)
  made.name = name
  return made
}

export function buildMezon() {
  const root = new THREE.Group()
  root.name = 'mezon'
  const ring = mesh('ring', ringGeometry(), materials.cobalt)
  ring.position.z = RING.z
  const eyes = [-1, 1].map((side) => {
    const eye = mesh(side < 0 ? 'focus_l' : 'focus_r', focusGeometry(), materials.focus)
    eye.position.copy(onFront(side * EYES.x, EYES.y, 0.004))
    return eye
  })
  const mark = mesh('mark', markGeometry(), materials.mark)
  mark.position.copy(onFront(MARK.x, MARK.y, TRACE_TUBE))
  root.add(
    mesh('body', bodyGeometry(), materials.glaze),
    mesh('trace', traceGeometry(), materials.trace),
    mark,
    ...eyes,
    mesh('glass', glassGeometry(), materials.smoke),
    ring,
  )
  return root
}

function triangles(root) {
  let count = 0
  root.traverse((object) => {
    if (object.isMesh) count += (object.geometry.index?.count ?? object.geometry.getAttribute('position').count) / 3
  })
  return count
}

// GLTFExporter reads its blobs through FileReader, which Node does not have; Blob.arrayBuffer does the same.
class NodeFileReader {
  result = null
  onloadend = null
  readAsArrayBuffer(blob) {
    void blob.arrayBuffer().then((buffer) => {
      this.result = buffer
      this.onloadend?.()
    })
  }
}

async function main() {
  globalThis.FileReader ??= NodeFileReader
  const root = buildMezon()
  const tris = triangles(root)
  const glb = Buffer.from(await new GLTFExporter().parseAsync(root, { binary: true }))
  if (tris > MAX_TRIANGLES) throw new Error(`${tris} triangles, over the budget of ${MAX_TRIANGLES}`)
  if (glb.byteLength > MAX_BYTES) throw new Error(`${glb.byteLength} bytes, over the budget of ${MAX_BYTES}`)
  mkdirSync(dirname(OUT), { recursive: true })
  writeFileSync(OUT, glb)
  const sha = createHash('sha256').update(glb).digest('hex')
  console.log(`mezon.glb: ${glb.byteLength} bytes, ${tris} triangles, colours ${JSON.stringify(COLOURS)}`)
  console.log(`sha256 ${sha}`)
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) await main()
