/**
 * Mezon's voxel design (the user's order of 2026-12-03: the pixel/voxel style of UZEX-final's KUBI, as a robot). One
 * source of truth for the 3D rig and the static picture: unit cubes in named parts, plus the flat details drawn on the
 * face screen (eyes with pupils and lids, a three-bar mouth). The approach follows KUBI's voxels.ts (boxes, layered
 * painting, hidden-voxel culling, a fixed three-quarter projection for the fallback); the robot itself is Mezon's own.
 * No three.js here: the static picture must not pull the 3D chunk into the page.
 *
 * Coordinates in voxels: x to the robot's left on screen is negative, y is up, +z is where the face looks. A voxel
 * occupies [x, x+1] × [y, y+1] × [z, z+1]. The rig scales voxels to model units (VOXEL).
 */
import type { MascotState } from './stateMachine'

/** Palette keys a voxel is painted with: the design tokens resolved by palette.ts (lit follows the state's accent). */
export type Paint = 'graphite' | 'navy' | 'trim' | 'lit'

export interface Voxel {
  x: number
  y: number
  z: number
  paint: Paint
}

export type PartId = 'legs' | 'body' | 'head' | 'antenna' | 'armL' | 'armR' | 'slate'

export interface Part {
  id: PartId
  /** Rotation centre, in voxels. */
  pivot: readonly [number, number, number]
  voxels: Voxel[]
}

/** Model units per voxel. */
export const VOXEL = 0.1

export function box(x: number, y: number, z: number, w: number, h: number, d: number, paint: Paint): Voxel[] {
  const out: Voxel[] = []
  for (let ix = x; ix < x + w; ix += 1)
    for (let iy = y; iy < y + h; iy += 1) for (let iz = z; iz < z + d; iz += 1) out.push({ x: ix, y: iy, z: iz, paint })
  return out
}

const key = (x: number, y: number, z: number) => `${x},${y},${z}`

/** Later voxels replace earlier ones at the same place, so a part is painted in layers. */
export function dedupe(voxels: readonly Voxel[]): Voxel[] {
  const at = new Map<string, Voxel>()
  for (const v of voxels) at.set(key(v.x, v.y, v.z), v)
  return [...at.values()]
}

const NEIGHBOURS = [
  [1, 0, 0],
  [-1, 0, 0],
  [0, 1, 0],
  [0, -1, 0],
  [0, 0, 1],
  [0, 0, -1],
] as const

/** Only voxels with a face that can be seen (within one part, since parts move apart). */
export function surfaceVoxels(voxels: readonly Voxel[]): Voxel[] {
  const occupied = new Set(voxels.map((v) => key(v.x, v.y, v.z)))
  return voxels.filter((v) => NEIGHBOURS.some(([dx, dy, dz]) => !occupied.has(key(v.x + dx, v.y + dy, v.z + dz))))
}

/** The front of the head, where the face screen's details sit. */
export const FACE_Z = 3

/** The robot: feet and legs, a torso with a chest screen and a lit core, a head with a dark face screen, ear pods and an antenna, two arms. */
export const PARTS: readonly Part[] = [
  {
    id: 'legs',
    pivot: [0, 4, 0],
    voxels: dedupe([...box(-4, 0, -2, 3, 1, 4, 'graphite'), ...box(1, 0, -2, 3, 1, 4, 'graphite'), ...box(-3, 1, -1, 2, 3, 2, 'trim'), ...box(1, 1, -1, 2, 3, 2, 'trim')]),
  },
  {
    id: 'body',
    pivot: [0, 4, 0],
    voxels: dedupe([
      ...box(-4, 4, -2, 8, 8, 4, 'navy'),
      ...box(-4, 4, -2, 8, 1, 4, 'graphite'), // belt
      ...box(-3, 6, 1, 6, 5, 1, 'graphite'), // chest screen
      ...box(-1, 7, 2, 2, 2, 1, 'lit'), // core
      ...box(-1, 12, -1, 2, 1, 2, 'trim'), // neck
    ]),
  },
  {
    id: 'head',
    pivot: [0, 13, 0],
    voxels: dedupe([
      ...box(-5, 13, -3, 10, 8, 6, 'navy'),
      ...box(-4, 14, 2, 8, 6, 1, 'graphite'), // face screen
      ...box(-6, 15, -1, 1, 3, 2, 'trim'), // ear pods
      ...box(5, 15, -1, 1, 3, 2, 'trim'),
      ...box(-4, 21, -2, 8, 1, 4, 'trim'), // crown
    ]),
  },
  { id: 'antenna', pivot: [0, 22, 0], voxels: dedupe([...box(-1, 22, -1, 2, 2, 2, 'trim'), ...box(-1, 24, -1, 2, 1, 2, 'lit')]) },
  { id: 'armL', pivot: [-5, 11, 0], voxels: dedupe([...box(-6, 5, -1, 2, 7, 2, 'navy'), ...box(-6, 4, -1, 2, 1, 2, 'graphite'), ...box(-6, 10, -1, 2, 1, 2, 'trim')]) },
  { id: 'armR', pivot: [5, 11, 0], voxels: dedupe([...box(4, 5, -1, 2, 7, 2, 'navy'), ...box(4, 4, -1, 2, 1, 2, 'graphite'), ...box(4, 10, -1, 2, 1, 2, 'trim')]) },
  // The evidence slate the right hand holds out while presenting: a blank lit panel (never numbers or a chart).
  { id: 'slate', pivot: [5, 4, 1], voxels: box(3, 3, 1, 5, 3, 1, 'lit') },
]

export const PART_PARENT: Record<PartId, PartId | 'root'> = {
  legs: 'root',
  body: 'root',
  head: 'body',
  antenna: 'head',
  armL: 'body',
  armR: 'body',
  slate: 'armR',
}

/** The eyes on the face screen, in voxels: the white, the pupil inside it and how far it may travel. */
export const EYES = {
  left: { cx: -2, cy: 17.6 },
  right: { cx: 2, cy: 17.6 },
  width: 2.4,
  height: 2.6,
  pupilWidth: 1.2,
  pupilHeight: 1.5,
  reachX: 0.55,
  reachY: 0.5,
} as const

/** The mouth: three short lit bars that bend into a smile or a frown, or draw into an "o". */
export const MOUTH = { cx: 0, cy: 15.4, segment: 1.3, thickness: 0.45, curve: 0.5, openHeight: 0.9 } as const

export interface Expression {
  /** -1 (frown) to 1 (smile). */
  smile: number
  /** 0 to 1, the "o" while thinking. */
  open: number
  /** 0 (open) to 1 (closed) lids. */
  lids: number
}

/** Each state's face, shared by the 3D rig (as the rest it blends towards) and the static picture. */
export const EXPRESSION: Record<MascotState, Expression> = {
  idle: { smile: 0.35, open: 0, lids: 0 },
  thinking: { smile: 0, open: 0.55, lids: 0.15 },
  presenting: { smile: 0.8, open: 0, lids: 0 },
  warning: { smile: -0.3, open: 0, lids: 0.3 },
  error: { smile: -0.85, open: 0, lids: 0.5 },
}

export interface Bar {
  x: number
  y: number
  width: number
  height: number
}

/** The mouth's three bars (centres and sizes): the outer ones shrink away as it opens, so it morphs with no jump. */
export function mouthBars(smile: number, open: number): [Bar, Bar, Bar] {
  const bend = Math.min(1, Math.max(-1, smile)) * MOUTH.curve
  const opening = Math.min(1, Math.max(0, open))
  const side = MOUTH.segment * (1 - opening)
  const y = MOUTH.cy + bend
  return [
    { x: MOUTH.cx - (MOUTH.segment + side) / 2, y, width: side, height: MOUTH.thickness },
    { x: MOUTH.cx, y: MOUTH.cy + (opening * MOUTH.openHeight) / 2, width: MOUTH.segment, height: MOUTH.thickness + opening * MOUTH.openHeight },
    { x: MOUTH.cx + (MOUTH.segment + side) / 2, y, width: side, height: MOUTH.thickness },
  ]
}

// --- The static picture's fixed view (close to the 3D camera's direction) ------------------------------------------

const AZIMUTH = (21 * Math.PI) / 180
const ELEVATION = (9 * Math.PI) / 180
const sinA = Math.sin(AZIMUTH)
const cosA = Math.cos(AZIMUTH)
const sinE = Math.sin(ELEVATION)
const cosE = Math.cos(ELEVATION)

export function project(x: number, y: number, z: number): { sx: number; sy: number; depth: number } {
  return {
    sx: x * cosA - z * sinA,
    sy: -(-x * sinE * sinA + y * cosE - z * sinE * cosA),
    depth: x * cosE * sinA + y * sinE + z * cosE * cosA,
  }
}

export type Facing = 'top' | 'front' | 'side'

export interface Face {
  points: string
  paint: Paint | 'eye' | 'pupil' | 'lid'
  facing: Facing
  part?: 'slate' | 'mouth'
}

const polygon = (corners: readonly (readonly [number, number, number])[]) =>
  corners
    .map(([x, y, z]) => {
      const p = project(x, y, z)
      return `${p.sx.toFixed(2)},${p.sy.toFixed(2)}`
    })
    .join(' ')

/** Visible faces of voxels, back to front: the top, the front and the side the camera sees (+x). */
function voxelFaces(voxels: readonly Voxel[], part?: Face['part']): Face[] {
  const occupied = new Set(voxels.map((v) => key(v.x, v.y, v.z)))
  const sorted = [...voxels].sort((a, b) => project(a.x + 0.5, a.y + 0.5, a.z + 0.5).depth - project(b.x + 0.5, b.y + 0.5, b.z + 0.5).depth)
  const faces: Face[] = []
  for (const { x, y, z, paint } of sorted) {
    if (!occupied.has(key(x + 1, y, z)))
      faces.push({ points: polygon([[x + 1, y, z + 1], [x + 1, y, z], [x + 1, y + 1, z], [x + 1, y + 1, z + 1]]), paint, facing: 'side', part })
    if (!occupied.has(key(x, y + 1, z)))
      faces.push({ points: polygon([[x, y + 1, z], [x + 1, y + 1, z], [x + 1, y + 1, z + 1], [x, y + 1, z + 1]]), paint, facing: 'top', part })
    if (!occupied.has(key(x, y, z + 1)))
      faces.push({ points: polygon([[x, y, z + 1], [x + 1, y, z + 1], [x + 1, y + 1, z + 1], [x, y + 1, z + 1]]), paint, facing: 'front', part })
  }
  return faces
}

const rect = (cx: number, cy: number, w: number, h: number, paint: Face['paint'], part?: Face['part']): Face => ({
  points: polygon([
    [cx - w / 2, cy - h / 2, FACE_Z],
    [cx + w / 2, cy - h / 2, FACE_Z],
    [cx + w / 2, cy + h / 2, FACE_Z],
    [cx - w / 2, cy + h / 2, FACE_Z],
  ]),
  paint,
  facing: 'front',
  part,
})

/**
 * The robot at rest in a state, as polygons painted back to front: the voxels (the slate only while presenting, held
 * out in front), then the face screen's details on top (they sit on the front plane, which nothing hides).
 */
export function projectRobot(state: MascotState): Face[] {
  const presenting = state === 'presenting'
  const voxels = PARTS.filter((p) => p.id !== 'slate').flatMap((p) => p.voxels)
  // Presenting: the slate stands in front of the right shoulder, raised, as the arm lifts it in 3D.
  const slate = presenting ? box(3, 8, 4, 5, 3, 1, 'lit') : []
  const faces = [...voxelFaces(voxels), ...voxelFaces(slate, 'slate')]
  const e = EXPRESSION[state]
  for (const eye of [EYES.left, EYES.right]) {
    faces.push(rect(eye.cx, eye.cy, EYES.width, EYES.height, 'eye'))
    faces.push(rect(eye.cx, eye.cy - 0.1, EYES.pupilWidth, EYES.pupilHeight, 'pupil'))
    if (e.lids > 0) {
      const h = EYES.height * e.lids
      faces.push(rect(eye.cx, eye.cy + EYES.height / 2 - h / 2, EYES.width + 0.1, h, 'lid'))
    }
  }
  for (const bar of mouthBars(e.smile, e.open)) if (bar.width > 0.01) faces.push(rect(bar.x, bar.y, bar.width, bar.height, 'lit', 'mouth'))
  return faces
}

/** The picture's bounds, for its viewBox. */
export function bounds(faces: readonly Face[]): { minX: number; minY: number; maxX: number; maxY: number } {
  let minX = Infinity
  let minY = Infinity
  let maxX = -Infinity
  let maxY = -Infinity
  for (const f of faces)
    for (const pair of f.points.split(' ')) {
      const [x, y] = pair.split(',').map(Number)
      minX = Math.min(minX, x)
      minY = Math.min(minY, y)
      maxX = Math.max(maxX, x)
      maxY = Math.max(maxY, y)
    }
  return { minX, minY, maxX, maxY }
}
