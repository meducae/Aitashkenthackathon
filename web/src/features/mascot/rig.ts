/**
 * Mezon's 3D model, built from the voxel design in robot.ts (the user's order of 2026-12-03: KUBI's pixel/voxel style,
 * as a robot). As in KUBI's rig, one shared unit cube is instanced per part and material, so each part is a controllable
 * group and the whole robot stays at a few dozen draw calls; flat Lambert materials and a darker seam towards each
 * cube's edges keep the voxel look. The face screen's details (eye whites, pupils, lids, the three-bar mouth) are thin
 * planes just in front of the screen. Navy shell, graphite screen and joints, the state's accent on the lit voxels:
 * cobalt, amber only in warning, red only in error.
 */
import {
  BoxGeometry,
  Color,
  Group,
  InstancedMesh,
  Matrix4,
  Mesh,
  MeshBasicMaterial,
  MeshLambertMaterial,
  PlaneGeometry,
  type BufferGeometry,
  type Material,
  type Object3D,
} from 'three'
import type { Frame } from './controller'
import { emissive, type Palette } from './palette'
import { EYES, FACE_Z, PART_PARENT, PARTS, VOXEL, mouthBars, surfaceVoxels, type Paint, type PartId } from './robot'

/** Where the camera aims and how tall a frame it must hold, in model units. */
export const FOCUS_Y = 1.36
export const VIEW_HEIGHT = 3.2

/** How far in front of the face screen each detail floats, in voxels (closer and the screen's grid shows through). */
const LAYER = { white: 0.14, pupil: 0.18, lid: 0.22, mouth: 0.14 } as const

export interface Rig {
  root: Group
  apply(frame: Frame): void
  dispose(): void
  /** For tests and measurements. */
  readonly parts: Readonly<Record<'head' | 'armR' | 'slate' | 'ring' | 'lidL' | 'lidR' | 'pupilL' | 'pupilR', Object3D>>
  readonly lit: Readonly<Record<'antenna' | 'core' | 'mouth' | 'slate' | 'ring', MeshLambertMaterial>>
  readonly drawCalls: number
}

/** Darkens each cube's face towards its edges with no extra geometry (KUBI's seams): it shows the model is cubes. */
function withSeams<T extends MeshLambertMaterial>(material: T): T {
  material.onBeforeCompile = (shader) => {
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vCubePosition;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvCubePosition = position;')
    shader.fragmentShader = shader.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vCubePosition;').replace(
      '#include <opaque_fragment>',
      `vec3 cubeEdge = 0.5 - abs(vCubePosition);
      float edgeDistance = cubeEdge.x + cubeEdge.y + cubeEdge.z - max(max(cubeEdge.x, cubeEdge.y), cubeEdge.z) - min(min(cubeEdge.x, cubeEdge.y), cubeEdge.z);
      outgoingLight *= mix(0.8, 1.0, smoothstep(0.0, 0.09, edgeDistance));
      #include <opaque_fragment>`,
    )
  }
  material.customProgramCacheKey = () => 'mezon-seams'
  return material
}

export function buildRig(palette: Palette): Rig {
  const geometries: BufferGeometry[] = []
  const materials: Material[] = []
  const keep = <T extends Material>(m: T): T => {
    materials.push(m)
    return m
  }
  const accent = new Color(emissive(palette.accent, 0.62, -18))
  const amber = new Color(emissive(palette.warning, 0.58))
  const critical = new Color(emissive(palette.critical, 0.5))

  const cube = new BoxGeometry(1, 1, 1)
  const plane = new PlaneGeometry(1, 1)
  geometries.push(cube, plane)
  const body = keep(withSeams(new MeshLambertMaterial()))
  const litMaterial = () => keep(withSeams(new MeshLambertMaterial({ color: accent.clone(), emissive: accent.clone(), emissiveIntensity: 0.6 })))
  const lit = { antenna: litMaterial(), core: litMaterial(), mouth: litMaterial(), slate: litMaterial(), ring: litMaterial() }
  const paints: Record<Exclude<Paint, 'lit'>, Color> = {
    graphite: new Color(palette.graphite),
    navy: new Color(palette.navy),
    trim: new Color(palette.trim),
  }
  const eyeWhite = keep(new MeshBasicMaterial({ color: new Color(palette.light) }))
  const pupil = keep(new MeshBasicMaterial({ color: new Color(palette.graphite) }))
  const lidMaterial = keep(new MeshBasicMaterial({ color: new Color(palette.graphite) }))
  const shadowMaterial = keep(new MeshBasicMaterial({ color: new Color(palette.graphite), transparent: true, opacity: 0.14, depthWrite: false }))

  const root = new Group()
  root.scale.setScalar(VOXEL)
  const robot = new Group()
  root.add(robot)
  // The shadow stays on the floor while the robot floats, which is what shows that it hovers.
  const shadow = new Mesh(plane, shadowMaterial)
  shadow.rotation.x = -Math.PI / 2
  shadow.scale.set(9, 5, 1)
  shadow.position.set(0, -0.6, 0)
  root.add(shadow)

  const groups = new Map<PartId, Group>()
  const matrix = new Matrix4()
  let drawCalls = 1
  const litFor: Partial<Record<PartId, MeshLambertMaterial>> = { body: lit.core, antenna: lit.antenna, slate: lit.slate }
  for (const part of PARTS) {
    const group = new Group()
    groups.set(part.id, group)
    const visible = surfaceVoxels(part.voxels)
    const plain = visible.filter((v) => v.paint !== 'lit')
    const glowing = visible.filter((v) => v.paint === 'lit')
    const place = (mesh: InstancedMesh, index: number, v: { x: number; y: number; z: number }) => {
      matrix.makeTranslation(v.x + 0.5 - part.pivot[0], v.y + 0.5 - part.pivot[1], v.z + 0.5 - part.pivot[2])
      mesh.setMatrixAt(index, matrix)
    }
    if (plain.length) {
      const mesh = new InstancedMesh(cube, body, plain.length)
      plain.forEach((v, i) => {
        place(mesh, i, v)
        mesh.setColorAt(i, paints[v.paint as Exclude<Paint, 'lit'>])
      })
      mesh.frustumCulled = false
      group.add(mesh)
      drawCalls += 1
    }
    if (glowing.length) {
      const mesh = new InstancedMesh(cube, litFor[part.id] ?? lit.core, glowing.length)
      glowing.forEach((v, i) => place(mesh, i, v))
      mesh.frustumCulled = false
      group.add(mesh)
      drawCalls += 1
    }
  }
  // Hierarchy: a child sits at its pivot relative to its parent's pivot.
  for (const part of PARTS) {
    const parent = PART_PARENT[part.id]
    const pp = parent === 'root' ? [0, 0, 0] : (PARTS.find((p) => p.id === parent)?.pivot ?? [0, 0, 0])
    const group = groups.get(part.id) as Group
    group.position.set(part.pivot[0] - pp[0], part.pivot[1] - pp[1], part.pivot[2] - pp[2])
    if (parent === 'root') robot.add(group)
    else (groups.get(parent) as Group).add(group)
  }
  const head = groups.get('head') as Group
  const armR = groups.get('armR') as Group
  const slate = groups.get('slate') as Group
  slate.scale.z = 0.4

  // The face screen's details, in the head's coordinates (its pivot is the origin).
  const headPivot = PARTS.find((p) => p.id === 'head')!.pivot
  const detail = (material: Material, cx: number, cy: number, w: number, h: number, layer: number) => {
    const m = new Mesh(plane, material)
    m.scale.set(w, h, 1)
    m.position.set(cx - headPivot[0], cy - headPivot[1], FACE_Z + layer - headPivot[2])
    head.add(m)
    drawCalls += 1
    return m
  }
  const eyes = [EYES.left, EYES.right].map((eye) => ({
    eye,
    white: detail(eyeWhite, eye.cx, eye.cy, EYES.width, EYES.height, LAYER.white),
    pupil: detail(pupil, eye.cx, eye.cy, EYES.pupilWidth, EYES.pupilHeight, LAYER.pupil),
    lid: detail(lidMaterial, eye.cx, eye.cy, EYES.width + 0.1, EYES.height, LAYER.lid),
  }))
  const bars = mouthBars(0, 0).map((b) => detail(lit.mouth, b.x, b.y, b.width, b.height, LAYER.mouth))

  // Data cubes orbiting the robot (the orbit ring's place): three small lit voxels.
  const ringTilt = new Group()
  ringTilt.position.y = 9
  const spin = new Group()
  ringTilt.add(spin)
  for (let i = 0; i < 3; i += 1) {
    const a = (i * Math.PI * 2) / 3
    const node = new Mesh(cube, lit.ring)
    node.scale.setScalar(0.8)
    node.position.set(Math.cos(a) * 8.5, 0, Math.sin(a) * 8.5)
    spin.add(node)
    drawCalls += 1
  }
  root.add(ringTilt)

  const tint = new Color()
  const setLit = (m: MeshLambertMaterial, intensity: number, f: Frame) => {
    tint.copy(accent).lerp(amber, f.amber).lerp(critical, f.alarm)
    m.color.copy(tint)
    m.emissive.copy(tint)
    m.emissiveIntensity = Math.max(0, intensity)
  }

  return {
    root,
    drawCalls,
    parts: { head, armR, slate, ring: spin, lidL: eyes[0].lid, lidR: eyes[1].lid, pupilL: eyes[0].pupil, pupilR: eyes[1].pupil },
    lit,
    apply(f: Frame) {
      robot.position.y = f.y / VOXEL
      robot.rotation.x = f.lean
      head.rotation.set(f.headPitch, f.headYaw, f.headRoll)
      const dim = 1 - 0.55 * f.alarm
      setLit(lit.antenna, (0.35 + 0.9 * f.visorGlow) * dim, f)
      setLit(lit.core, (0.3 + 1.0 * f.coreGlow) * dim, f)
      setLit(lit.mouth, (0.4 + 0.8 * f.visorGlow) * dim, f)
      setLit(lit.ring, (0.25 + 0.6 * f.coreGlow) * dim, f)
      setLit(lit.slate, 0.9 * f.slate * dim, f)
      // The face follows the pose: a smile when presenting, an "o" while a tool runs (the scan), a frown and heavier
      // lids in warning and error; a short blink once per orbit.
      const smile = 0.35 + 0.45 * f.slate - 0.65 * f.amber - 1.2 * f.alarm
      const open = 0.6 * f.scan
      const orbit = (((f.ringAngle / (Math.PI * 2)) % 1) + 1) % 1
      const blink = orbit > 0.96 ? Math.sin(((orbit - 0.96) / 0.04) * Math.PI) : 0
      const lids = Math.min(1, Math.max(0.3 * f.amber + 0.5 * f.alarm + 0.15 * f.scan, blink))
      const gazeX = Math.max(-1, Math.min(1, f.scanAt * f.scan + f.headYaw * 2))
      const gazeY = Math.max(-1, Math.min(1, -f.headPitch * 2))
      for (const { eye, pupil: p, lid } of eyes) {
        p.position.x = eye.cx + gazeX * EYES.reachX - headPivot[0]
        p.position.y = eye.cy + gazeY * EYES.reachY - 0.1 - headPivot[1]
        lid.visible = lids > 0.02
        lid.scale.y = Math.max(0.0001, EYES.height * lids)
        lid.position.y = eye.cy + EYES.height / 2 - (EYES.height * lids) / 2 - headPivot[1]
      }
      mouthBars(smile, open).forEach((b, i) => {
        const bar = bars[i]
        bar.visible = b.width > 0.01
        bar.scale.set(Math.max(0.0001, b.width), b.height, 1)
        bar.position.set(b.x - headPivot[0], b.y - headPivot[1], FACE_Z + LAYER.mouth - headPivot[2])
      })
      // The right arm lifts the slate forward; the slate unfolds from nothing.
      armR.rotation.x = -1.2 * f.armRaise
      armR.rotation.z = 0.1 * f.armRaise
      const s = Math.max(0.0001, f.slate)
      slate.scale.set(s, s, 0.4 * s)
      slate.rotation.x = 1.2 * f.armRaise
      slate.visible = f.slate > 0.02
      ringTilt.rotation.x = f.ringTilt
      spin.rotation.y = f.ringAngle
    },
    dispose() {
      for (const g of geometries) g.dispose()
      for (const m of materials) m.dispose()
      root.traverse((o) => {
        if (o instanceof InstancedMesh) o.dispose()
      })
    },
  }
}
