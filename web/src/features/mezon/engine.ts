/**
 * Mezon's 3D engine in plain three.js (decision 74), loaded only in the lazy chunk. It parses the model built by
 * scripts/build-mezon.mjs (public/mezon/mezon.glb), lights it with a neutral room and one cobalt rim light, and draws
 * the motion (motion.ts) every frame while it is on screen: the idle loop never stops, so the model is never a still
 * picture. Nothing is drawn off screen or in a hidden tab (an IntersectionObserver and visibilitychange stop the loop),
 * and under reduced motion the wrapper never mounts it. On a desktop the gaze follows the pointer. A failure at any
 * point is reported once through onFatal; the wrapper then keeps the poster.
 */
import {
  Color,
  DirectionalLight,
  Group,
  Mesh,
  MeshPhysicalMaterial,
  MeshStandardMaterial,
  NeutralToneMapping,
  type Object3D,
  PerspectiveCamera,
  PMREMGenerator,
  Scene,
  SRGBColorSpace,
  type Texture,
  Vector3,
  WebGLRenderer,
} from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import { MezonMotion, stillPose, type Cue, type MezonPose, type MezonState } from './motion'

export interface EngineOptions {
  /** The GLB's URL (same origin). */
  url: string
  /** Reduced motion or a poster: the state's final pose at once, no motion. */
  still: boolean
  /** The view's turn about the vertical axis in radians; the default shows the ring side in three-quarter. */
  yaw?: number
  /** Lab only, with `still`: draw this pose instead of the state's rest pose (the motion's frame strips). */
  fixedPose?: MezonPose
  getState: () => MezonState
  getSelectionKey: () => unknown
  onReady: () => void
  onContextLost: () => void
  onFatal: (error: unknown) => void
}

export interface EngineStats {
  frames: number
}

/** The three-quarter view: the front turned a little to the left, so the ring's side and the depth show. */
export const DEFAULT_YAW = -0.5
const TILT = 0.14
const SMOKED_OPACITY = 0.76
const CLEAR_OPACITY = 0.14

/** A lit part drawn after the glass: its own material (so its glow can change) and its base place and size. */
interface Lit {
  mesh: Mesh
  material: MeshStandardMaterial
  base: Vector3
}

interface Parts {
  root: Object3D
  ring: Object3D
  glass: MeshPhysicalMaterial
  eyes: [Lit, Lit]
  trace: Lit
  mark: Lit
}

function findParts(model: Object3D): Parts {
  const byName = (name: string) => {
    const found = model.getObjectByName(name)
    if (!found) throw new Error(`mezon.glb has no ${name}`)
    return found
  }
  const glassMesh = byName('glass') as Mesh
  // The focus points, the trace and the mark are drawn after the glass (which writes no depth), the way a lit line
  // shows through smoked acrylic; blended under it, the smoke would hide them.
  const lit = (name: string): Lit => {
    const mesh = byName(name) as Mesh
    const material = (mesh.material as MeshStandardMaterial).clone()
    material.transparent = true
    mesh.material = material
    mesh.renderOrder = glassMesh.renderOrder + 1
    return { mesh, material, base: mesh.position.clone() }
  }
  byName('body')
  const glass = glassMesh.material as MeshPhysicalMaterial
  const ring = byName('ring') as Mesh
  glass.emissive.copy((ring.material as MeshStandardMaterial).color) // the pulse tints the lens cobalt
  return { root: model, ring, glass, eyes: [lit('focus_l'), lit('focus_r')], trace: lit('trace'), mark: lit('mark') }
}

export class MezonEngine {
  readonly stats: EngineStats = { frames: 0 }
  private readonly renderer: WebGLRenderer
  private readonly scene = new Scene()
  private readonly camera = new PerspectiveCamera(24, 1, 0.1, 20)
  private readonly stage = new Group()
  private readonly motion = new MezonMotion()
  private environment: Texture | null = null
  private parts: Parts | null = null
  private frame = 0
  private visible = true
  private disposed = false
  private ready = false
  private readonly observers: { disconnect: () => void }[] = []
  private fine = false
  private readonly host: HTMLElement
  private readonly options: EngineOptions

  constructor(host: HTMLElement, options: EngineOptions) {
    this.host = host
    this.options = options
    this.renderer = new WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'low-power', preserveDrawingBuffer: options.still })
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    this.renderer.outputColorSpace = SRGBColorSpace
    this.renderer.toneMapping = NeutralToneMapping
    this.renderer.setClearColor(0x000000, 0)
    const canvas = this.renderer.domElement
    canvas.addEventListener('webglcontextlost', this.onLost)
    canvas.addEventListener('webglcontextrestored', this.onRestored)
    host.appendChild(canvas)

    this.camera.position.set(0, 0.05, 4.4)
    this.camera.lookAt(0, 0, 0)
    this.stage.rotation.set(TILT, options.yaw ?? DEFAULT_YAW, 0)
    this.scene.add(this.stage)
    const key = new DirectionalLight(new Color(1, 1, 1), 1.4)
    key.position.set(-2, 3, 4)
    // The blue light of the mascot's area (directive 12 §1): a cobalt rim from behind on the ring's side.
    const rim = new DirectionalLight(new Color(0.35, 0.5, 1), 2.2)
    rim.position.set(3, 1.5, -2.5)
    this.scene.add(key, rim)
    this.buildEnvironment()

    this.resize()
    const resizer = new ResizeObserver(() => {
      this.resize()
      this.request()
    })
    resizer.observe(host)
    this.observers.push(resizer)
    if (typeof IntersectionObserver === 'function') {
      const watcher = new IntersectionObserver((entries) => {
        this.visible = entries.some((entry) => entry.isIntersecting)
        this.request()
      })
      watcher.observe(host)
      this.observers.push(watcher)
    }
    document.addEventListener('visibilitychange', this.onVisibility)
    // The gaze follows a mouse or a pen (not a touch: there is no hover), from anywhere on the page.
    this.fine = typeof window.matchMedia === 'function' && window.matchMedia('(hover: hover) and (pointer: fine)').matches
    if (this.fine && !options.still) {
      window.addEventListener('pointermove', this.onPointer, { passive: true })
      document.documentElement.addEventListener('pointerleave', this.onPointerLeave)
    }
    void this.load()
  }

  /** The host changed the state or the selection: start its motion. */
  wake(): void {
    if (!this.parts || this.disposed) return
    this.enterState()
    this.request()
  }

  private enterState(): void {
    const state = this.options.getState()
    // In Dalil tayyor it leans toward «Dalilni ochish», wherever the host's layout puts it.
    const toward = state === 'dalil_tayyor' ? this.cueOf(this.host.closest('[data-mezon-state]')?.querySelector('button') ?? null) : null
    this.motion.enter(state, performance.now(), this.options.getSelectionKey(), toward)
  }

  /** The direction from the model's centre to an element's centre or a point, each axis about -1..1. */
  private cueOf(target: Element | { x: number; y: number } | null): Cue | null {
    if (!target) return null
    const box = this.host.getBoundingClientRect()
    if (!box.width) return null
    const point = target instanceof Element ? target.getBoundingClientRect() : null
    const x = point ? point.left + point.width / 2 : (target as { x: number }).x
    const y = point ? point.top + point.height / 2 : (target as { y: number }).y
    const reachX = point ? box.width : Math.max(box.width, window.innerWidth / 2)
    const reachY = point ? box.height : Math.max(box.height, window.innerHeight / 2)
    return { x: (x - (box.left + box.width / 2)) / reachX, y: (y - (box.top + box.height / 2)) / reachY }
  }

  private readonly onPointer = (event: PointerEvent): void => {
    if (event.pointerType === 'touch') return
    this.motion.setPointer(this.cueOf({ x: event.clientX, y: event.clientY }))
  }

  private readonly onPointerLeave = (): void => this.motion.setPointer(null)

  private buildEnvironment(): void {
    const pmrem = new PMREMGenerator(this.renderer)
    const room = new RoomEnvironment()
    this.environment?.dispose()
    this.environment = pmrem.fromScene(room, 0.04).texture
    this.scene.environment = this.environment
    this.scene.environmentIntensity = 0.8 // a little less fill, so the glazed form reads against a white panel
    room.dispose()
    pmrem.dispose()
  }

  private async load(): Promise<void> {
    try {
      // Low priority: the page's prices come first (directive 12 §4).
      const response = await fetch(this.options.url, { priority: 'low' } as RequestInit)
      if (!response.ok) throw new Error(`mezon.glb: HTTP ${response.status}`)
      const buffer = await response.arrayBuffer()
      const gltf = await new GLTFLoader().parseAsync(buffer, '')
      if (this.disposed) return
      this.parts = findParts(gltf.scene)
      this.stage.add(gltf.scene)
      this.enterState()
      this.request()
    } catch (error) {
      this.fail(error)
    }
  }

  private resize(): void {
    const width = Math.max(1, this.host.clientWidth)
    const height = Math.max(1, this.host.clientHeight)
    this.camera.aspect = width / height
    this.camera.updateProjectionMatrix()
    this.renderer.setSize(width, height, false)
  }

  private request(): void {
    if (this.frame || this.disposed || !this.parts || !this.visible || document.hidden) return
    this.frame = requestAnimationFrame(this.draw)
  }

  private readonly draw = (now: number): void => {
    this.frame = 0
    if (this.disposed || !this.parts) return
    try {
      const { still, fixedPose } = this.options
      const pose = still ? (fixedPose ?? stillPose(this.options.getState())) : this.motion.advance(now)
      this.apply(this.parts, pose)
      this.renderer.render(this.scene, this.camera)
      this.stats.frames += 1
      if (!this.ready) {
        this.ready = true
        this.options.onReady()
      }
      if (!this.options.still) this.request() // the idle loop: the next frame, until off screen or hidden
    } catch (error) {
      this.fail(error)
    }
  }

  private apply(parts: Parts, pose: MezonPose): void {
    // The body: the float and the breaths lift and stretch it, the squash spring stretches it (volume kept), the lean
    // spring tips it, and the look-around, the pointer and the turns toward things turn and tilt it.
    const { idle } = pose
    const stretch = 0.02 * pose.breath + 0.03 * idle.breath + 0.25 * pose.squash
    parts.root.position.set(idle.shift, 0.03 * pose.breath + idle.bob, 0)
    parts.root.scale.set(1 - 0.45 * stretch, 1 + stretch, 1 - 0.45 * stretch)
    parts.root.rotation.set(0.6 * pose.lean + idle.pitch, idle.yaw, idle.roll)
    parts.ring.rotation.z = pose.ring + idle.spin
    parts.glass.opacity = SMOKED_OPACITY + (CLEAR_OPACITY - SMOKED_OPACITY) * pose.clarity
    parts.glass.emissiveIntensity = 0.35 * pose.pulse + 0.16 * idle.glint
    const blink = Math.max(pose.blink, idle.blink)
    parts.eyes.forEach((eye, i) => {
      const side = i === 0 ? -1 : 1
      eye.mesh.position.set(eye.base.x + pose.gazeX + idle.eyeX + side * pose.spread, eye.base.y + pose.gazeY - idle.eyeY, eye.base.z)
      eye.mesh.scale.set(pose.focus, pose.focus * (1 - 0.85 * blink), pose.focus)
      eye.material.emissiveIntensity = 2.2 + 1.4 * pose.clarity + 2 * pose.pulse + 1.2 * idle.glint
      eye.material.opacity = 0.72 + 0.28 * pose.clarity
    })
    parts.trace.material.opacity = 0.18 + 0.6 * pose.trace
    parts.trace.material.emissiveIntensity = 0.9 + 1.3 * pose.trace
    const mark = Math.max(0, pose.mark)
    parts.mark.mesh.visible = mark > 0.01
    parts.mark.mesh.scale.setScalar(mark)
    parts.mark.material.emissiveIntensity = 3.6 + 2 * pose.pulse
  }

  private readonly onVisibility = (): void => this.request()

  private readonly onLost = (event: Event): void => {
    event.preventDefault() // lets the browser restore the context
    cancelAnimationFrame(this.frame)
    this.frame = 0
    this.ready = false
    this.options.onContextLost()
  }

  private readonly onRestored = (): void => {
    try {
      this.buildEnvironment()
      this.request() // the first frame after the restore calls onReady again
    } catch (error) {
      this.fail(error)
    }
  }

  private fail(error: unknown): void {
    if (this.disposed) return
    this.dispose()
    this.options.onFatal(error)
  }

  dispose(): void {
    if (this.disposed) return
    this.disposed = true
    cancelAnimationFrame(this.frame)
    for (const observer of this.observers) observer.disconnect()
    document.removeEventListener('visibilitychange', this.onVisibility)
    window.removeEventListener('pointermove', this.onPointer)
    document.documentElement.removeEventListener('pointerleave', this.onPointerLeave)
    const canvas = this.renderer.domElement
    canvas.removeEventListener('webglcontextlost', this.onLost)
    canvas.removeEventListener('webglcontextrestored', this.onRestored)
    this.scene.traverse((object) => {
      if (object instanceof Mesh) {
        object.geometry.dispose()
        const materials = Array.isArray(object.material) ? object.material : [object.material]
        for (const material of materials) material.dispose()
      }
    })
    this.environment?.dispose()
    this.renderer.dispose()
    this.renderer.forceContextLoss()
    canvas.remove()
  }
}
