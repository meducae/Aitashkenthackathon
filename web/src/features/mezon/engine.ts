/**
 * Mezon's 3D engine in plain three.js (decision 74), loaded only in the lazy chunk. It parses the model built by
 * scripts/build-mezon.mjs (public/mezon/mezon.glb), lights it with a neutral room and one cobalt rim light, and draws
 * on demand: a frame only while a motion runs (motion.ts) or after a resize, never at rest, never off screen or in a
 * hidden tab. A failure at any point is reported once through onFatal; the wrapper then keeps the poster.
 */
import {
  Color,
  DirectionalLight,
  Group,
  type Material,
  Mesh,
  MeshStandardMaterial,
  NeutralToneMapping,
  type Object3D,
  PerspectiveCamera,
  PMREMGenerator,
  Scene,
  SRGBColorSpace,
  type Texture,
  WebGLRenderer,
} from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import { MezonMotion, stillPose, type MezonPose, type MezonState } from './motion'

export interface EngineOptions {
  /** The GLB's URL (same origin). */
  url: string
  /** Reduced motion or a poster: the state's final pose at once, no motion. */
  still: boolean
  /** The view's turn about the vertical axis in radians; the default shows the ring side in three-quarter. */
  yaw?: number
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
const FOCUS_GLOW = { smoked: 2.2, clear: 3.6 }
const FOCUS_OPACITY = { smoked: 0.72, clear: 1 }

interface Parts {
  root: Object3D
  ring: Object3D
  glass: Material & { opacity: number }
  focus: MeshStandardMaterial[]
}

function findParts(model: Object3D): Parts {
  const byName = (name: string) => {
    const found = model.getObjectByName(name)
    if (!found) throw new Error(`mezon.glb has no ${name}`)
    return found
  }
  const glassMesh = byName('glass') as Mesh
  const focus = ['focus_l', 'focus_r'].map((name) => {
    const mesh = byName(name) as Mesh
    // Each focus point gets its own material so the glow can change without touching the file's shared one. They are
    // drawn after the glass (which writes no depth), the way a lit point shows through smoked acrylic; blended over
    // it, the smoke would hide them.
    const material = (mesh.material as MeshStandardMaterial).clone()
    material.transparent = true
    mesh.material = material
    mesh.renderOrder = glassMesh.renderOrder + 1
    return material
  })
  byName('body')
  return { root: model, ring: byName('ring'), glass: glassMesh.material as Material & { opacity: number }, focus }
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
    void this.load()
  }

  /** The host changed the state or the selection: start its motion and draw until it ends. */
  wake(): void {
    if (!this.parts || this.disposed) return
    this.motion.enter(this.options.getState(), performance.now(), this.options.getSelectionKey())
    this.request()
  }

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
      this.motion.enter(this.options.getState(), performance.now(), this.options.getSelectionKey())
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
      const pose = this.options.still ? stillPose(this.options.getState()) : this.motion.poseAt(now)
      this.apply(this.parts, pose)
      this.renderer.render(this.scene, this.camera)
      this.stats.frames += 1
      if (!this.ready) {
        this.ready = true
        this.options.onReady()
      }
      if (!this.options.still && this.motion.busyAt(now)) this.request()
    } catch (error) {
      this.fail(error)
    }
  }

  private apply(parts: Parts, pose: MezonPose): void {
    parts.root.position.y = 0.03 * pose.breath
    parts.root.scale.set(1 - 0.008 * pose.breath, 1 + 0.02 * pose.breath, 1 - 0.008 * pose.breath)
    parts.ring.rotation.z = pose.ring
    parts.glass.opacity = SMOKED_OPACITY + (CLEAR_OPACITY - SMOKED_OPACITY) * pose.clarity
    for (const material of parts.focus) {
      material.emissiveIntensity = FOCUS_GLOW.smoked + (FOCUS_GLOW.clear - FOCUS_GLOW.smoked) * pose.clarity
      material.opacity = FOCUS_OPACITY.smoked + (FOCUS_OPACITY.clear - FOCUS_OPACITY.smoked) * pose.clarity
    }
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
