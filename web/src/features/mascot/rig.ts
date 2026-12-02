/**
 * Mezon's 3D model: a semi-stylised hard-surface analyst robot built procedurally from smooth three.js geometry (no
 * asset file). It hovers rather than stands: a tapered torso over a thruster ring, a satin navy head with a dark visor
 * band whose lit line is its only "face", a chest core, two jointed arms, an orbit ring with three data nodes, and an
 * evidence slate the right hand holds out while presenting (a blank lit panel: it never shows numbers or a chart).
 * Matte graphite body, satin navy shell, cobalt/cyan emission; amber only in the warning state, red only in error.
 *
 * KUBI (UZEX-final) was a voxel creature with eyes, ears and a tail; none of its geometry is reused.
 */
import {
  CapsuleGeometry,
  CircleGeometry,
  Color,
  CylinderGeometry,
  Group,
  LatheGeometry,
  Mesh,
  MeshStandardMaterial,
  SphereGeometry,
  TorusGeometry,
  Vector2,
  type BufferGeometry,
  type Material,
} from 'three'
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js'
import type { Frame } from './controller'
import { emissive, type Palette } from './palette'

/** Where the camera aims and how tall a frame it must hold, in model units. */
export const FOCUS_Y = 1.18
export const VIEW_HEIGHT = 2.75

/** The visor: a dark glass plate across the face, its lit line, and how far the scan travels either side. */
const VISOR = { width: 0.5, height: 0.17, z: 0.262, line: 0.42, travel: 0.19 } as const

export interface Rig {
  root: Group
  apply(frame: Frame): void
  dispose(): void
  /** For tests and measurements. */
  readonly parts: Readonly<Record<'head' | 'armR' | 'forearmR' | 'slate' | 'ring' | 'scan', Group | Mesh>>
  readonly lit: Readonly<Record<'visor' | 'core' | 'ring' | 'thruster' | 'slate' | 'scan', MeshStandardMaterial>>
}

export function buildRig(palette: Palette): Rig {
  const geometries: BufferGeometry[] = []
  const materials: Material[] = []
  const geo = <T extends BufferGeometry>(g: T): T => {
    geometries.push(g)
    return g
  }
  const mat = (m: MeshStandardMaterial): MeshStandardMaterial => {
    materials.push(m)
    return m
  }
  const mesh = (g: BufferGeometry, m: Material, x = 0, y = 0, z = 0) => {
    const out = new Mesh(g, m)
    out.position.set(x, y, z)
    return out
  }

  const accent = new Color(emissive(palette.accent, 0.62, -18))
  const amber = new Color(emissive(palette.warning, 0.58))
  const critical = new Color(emissive(palette.critical, 0.5))

  // Matte graphite body, satin navy shell (the brand navy toned 40 % towards graphite so it never reads as electric
  // blue), brushed trim and a glossy dark visor glass.
  const navy = new Color(palette.navy).lerp(new Color(palette.graphite), 0.4)
  const body = mat(new MeshStandardMaterial({ color: palette.graphite, roughness: 0.58, metalness: 0.18 }))
  const shell = mat(new MeshStandardMaterial({ color: navy, roughness: 0.46, metalness: 0.3 }))
  const trim = mat(new MeshStandardMaterial({ color: palette.trim, roughness: 0.42, metalness: 0.5 }))
  const glass = mat(new MeshStandardMaterial({ color: palette.graphite, roughness: 0.12, metalness: 0.4 }))
  const lit = (intensity: number) =>
    mat(new MeshStandardMaterial({ color: palette.graphite, roughness: 0.4, metalness: 0, emissive: accent.clone(), emissiveIntensity: intensity }))
  const litVisor = lit(1)
  const litCore = lit(1)
  const litRing = lit(0.6)
  const litThruster = lit(0.6)
  const litSlate = lit(0.8)
  const litScan = lit(0)

  const root = new Group()
  root.name = 'mezon'
  const bodyGroup = new Group()
  root.add(bodyGroup)

  // --- Torso: a lathe profile, broad at the shoulders and narrow at the waist, flattened front to back. -------------
  const profile = [
    [0, 0.5],
    [0.2, 0.5],
    [0.27, 0.56],
    [0.31, 0.68],
    [0.38, 0.9],
    [0.47, 1.14],
    [0.52, 1.3],
    [0.5, 1.42],
    [0.38, 1.5],
    [0.16, 1.54],
    [0, 1.55],
  ].map(([x, y]) => new Vector2(x, y))
  const torso = mesh(geo(new LatheGeometry(profile, 48)), body)
  torso.scale.z = 0.7
  bodyGroup.add(torso)

  // Pelvis cap and the thruster ring it floats on.
  bodyGroup.add(mesh(geo(new CylinderGeometry(0.2, 0.15, 0.16, 32)), trim, 0, 0.44, 0))
  const thruster = mesh(geo(new TorusGeometry(0.17, 0.022, 12, 48)), litThruster, 0, 0.35, 0)
  thruster.rotation.x = Math.PI / 2
  bodyGroup.add(thruster)

  // Chest plate and core.
  const plate = mesh(geo(new RoundedBoxGeometry(0.46, 0.34, 0.08, 3, 0.05)), shell, 0, 1.17, 0.3)
  plate.rotation.x = -0.12
  bodyGroup.add(plate)
  const core = new Group()
  core.position.set(0, 1.17, 0.35)
  core.rotation.x = -0.12
  core.add(mesh(geo(new TorusGeometry(0.075, 0.016, 10, 40)), litCore))
  core.add(mesh(geo(new CircleGeometry(0.05, 32)), litCore, 0, 0, 0.004))
  bodyGroup.add(core)

  // --- Arms: shoulder sphere, upper arm, elbow, forearm, hand. The right one lifts the slate. -----------------------
  const upperGeo = geo(new CapsuleGeometry(0.1, 0.26, 8, 20))
  const foreGeo = geo(new CapsuleGeometry(0.09, 0.24, 8, 20))
  const handGeo = geo(new RoundedBoxGeometry(0.15, 0.16, 0.12, 3, 0.045))
  const shoulderGeo = geo(new SphereGeometry(0.16, 32, 20))
  const arm = (side: 1 | -1) => {
    const shoulder = new Group()
    shoulder.position.set(0.53 * side, 1.36, 0)
    shoulder.add(mesh(shoulderGeo, shell))
    const upper = mesh(upperGeo, body, 0, -0.24, 0)
    shoulder.add(upper)
    const elbow = new Group()
    elbow.position.set(0, -0.44, 0)
    elbow.add(mesh(foreGeo, trim, 0, -0.2, 0))
    const hand = new Group()
    hand.position.set(0, -0.42, 0)
    hand.add(mesh(handGeo, shell))
    elbow.add(hand)
    shoulder.add(elbow)
    shoulder.rotation.z = 0.1 * side
    elbow.rotation.x = -0.18 // forearms rest slightly forward, not hanging straight
    bodyGroup.add(shoulder)
    return { shoulder, elbow, hand }
  }
  arm(-1)
  const right = arm(1)

  // The evidence slate, held in the right hand: a lit frame behind a dark glass face, blank by design.
  const slate = new Group()
  slate.position.set(-0.08, -0.12, 0.2)
  slate.add(mesh(geo(new RoundedBoxGeometry(0.52, 0.34, 0.016, 2, 0.012)), litSlate))
  slate.add(mesh(geo(new RoundedBoxGeometry(0.49, 0.31, 0.026, 2, 0.01)), glass, 0, 0, 0.004))
  right.hand.add(slate)

  // --- Neck and head. -------------------------------------------------------------------------------------------------
  bodyGroup.add(mesh(geo(new CylinderGeometry(0.09, 0.11, 0.16, 24)), trim, 0, 1.6, 0))
  const head = new Group()
  head.position.set(0, 1.66, 0)
  bodyGroup.add(head)
  head.add(mesh(geo(new RoundedBoxGeometry(0.6, 0.46, 0.5, 6, 0.17)), shell, 0, 0.27, 0))
  // Visor: a dark glass plate across the face and the lit line in it, its only "face". The line narrows towards its
  // centre as visorWidth falls; the scan highlight travels along it while a tool runs.
  const visorAt = 0.25
  head.add(mesh(geo(new RoundedBoxGeometry(VISOR.width, VISOR.height, 0.06, 3, 0.05)), glass, 0, visorAt, VISOR.z - 0.03))
  const visorLine = mesh(geo(new RoundedBoxGeometry(VISOR.line, 0.026, 0.012, 1, 0.006)), litVisor, 0, visorAt, VISOR.z + 0.004)
  head.add(visorLine)
  const scan = mesh(geo(new RoundedBoxGeometry(0.05, 0.04, 0.014, 2, 0.007)), litScan, 0, visorAt, VISOR.z + 0.008)
  head.add(scan)
  // Side sensor pods with lit rims.
  for (const side of [-1, 1] as const) {
    const pod = mesh(geo(new CylinderGeometry(0.075, 0.075, 0.06, 24)), trim, 0.315 * side, 0.27, -0.02)
    pod.rotation.z = Math.PI / 2
    head.add(pod)
    const rim = mesh(geo(new TorusGeometry(0.06, 0.008, 8, 32)), litRing, 0.347 * side, 0.27, -0.02)
    rim.rotation.y = Math.PI / 2
    head.add(rim)
  }

  // --- Orbit ring with three data nodes. --------------------------------------------------------------------------------
  const ringTilt = new Group()
  ringTilt.position.y = 0.95
  const ring = new Group()
  ring.add(new Mesh(geo(new TorusGeometry(0.86, 0.005, 8, 128)), litRing))
  const nodeGeo = geo(new SphereGeometry(0.028, 16, 12))
  for (let i = 0; i < 3; i += 1) {
    const a = (i * Math.PI * 2) / 3
    const node = new Mesh(nodeGeo, litRing)
    node.position.set(Math.cos(a) * 0.86, Math.sin(a) * 0.86, 0)
    ring.add(node)
  }
  ring.rotation.x = Math.PI / 2
  const spin = new Group()
  spin.add(ring)
  ringTilt.add(spin)
  root.add(ringTilt)

  const tint = new Color()
  const setLit = (m: MeshStandardMaterial, intensity: number, f: Frame) => {
    tint.copy(accent).lerp(amber, f.amber).lerp(critical, f.alarm)
    m.emissive.copy(tint)
    m.emissiveIntensity = Math.max(0, intensity)
  }

  return {
    root,
    parts: { head, armR: right.shoulder, forearmR: right.elbow, slate, ring: spin, scan },
    lit: { visor: litVisor, core: litCore, ring: litRing, thruster: litThruster, slate: litSlate, scan: litScan },
    apply(f: Frame) {
      bodyGroup.position.y = f.y
      bodyGroup.rotation.x = f.lean
      head.rotation.set(f.headPitch, f.headYaw, f.headRoll)
      const dim = 1 - 0.55 * f.alarm
      setLit(litVisor, (0.4 + 2.2 * f.visorGlow) * dim, f)
      visorLine.scale.x = Math.max(0.3, f.visorWidth)
      setLit(litCore, (0.3 + 2.4 * f.coreGlow) * dim, f)
      setLit(litRing, (0.25 + 0.9 * f.coreGlow) * dim, f)
      setLit(litThruster, (0.35 + 1.2 * f.coreGlow) * dim, f)
      // Scan highlight: travels along the visor while a tool runs, invisible otherwise.
      scan.position.x = f.scanAt * VISOR.travel
      scan.visible = f.scan > 0.02
      setLit(litScan, 4 * f.scan * dim, f)
      // The right arm lifts the slate forward; the slate unfolds from nothing.
      right.shoulder.rotation.x = -0.75 * f.armRaise
      right.shoulder.rotation.z = 0.08 + 0.12 * f.armRaise
      right.elbow.rotation.x = -0.18 - 0.97 * f.armRaise
      const s = Math.max(0.0001, f.slate)
      slate.scale.set(s, s, s)
      slate.rotation.x = 1.05 * f.armRaise
      slate.visible = f.slate > 0.02
      setLit(litSlate, 1.4 * f.slate * dim, f)
      ringTilt.rotation.x = f.ringTilt
      spin.rotation.y = f.ringAngle
    },
    dispose() {
      for (const g of geometries) g.dispose()
      for (const m of materials) m.dispose()
    },
  }
}
