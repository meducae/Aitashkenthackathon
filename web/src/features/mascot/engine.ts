/**
 * The WebGL side of Mezon, in plain three.js (no React Three Fiber): one renderer on one canvas, a frame-budgeted loop
 * (30 fps while active, 20 at rest, none under reduced motion once the pose has settled), paused while the mascot is
 * off screen or the tab is hidden, device pixel ratio capped at 1.5 and dropped to 1 on a slow GPU. A lost context
 * shows the static picture until the browser restores it. Loaded only in the lazy chunk.
 */
import {
  ACESFilmicToneMapping,
  Color,
  DirectionalLight,
  HemisphereLight,
  PerspectiveCamera,
  SRGBColorSpace,
  Scene,
  WebGLRenderer,
} from 'three'
import { MascotController } from './controller'
import { readPalette } from './palette'
import { FOCUS_Y, VIEW_HEIGHT, buildRig, type Rig } from './rig'
import type { MascotState } from './stateMachine'

export const MAX_DPR = 1.5
const FOV = 24
/** A three-quarter view from slightly above, as an analyst at a desk would be seen. */
const CAMERA_DIRECTION = [0.36, 0.16, 0.92] as const
const SLOW_FRAME_MS = 14 // CPU time of one render above this, sustained, means a weak device
const SLOW_FRAME_LIMIT = 45

export interface EngineStats {
  frames: number
  calls: number
  triangles: number
  dpr: number
  running: boolean
  renderMs: number
}

export interface EngineOptions {
  reducedMotion: boolean
  getState: () => MascotState
  onReady: () => void
  onContextLost: () => void
  onContextRestored: () => void
  /** The scene could not be drawn (a driver error in a frame): the host shows the static picture for good. */
  onFatal: (error: unknown) => void
}

export class MascotEngine {
  private readonly renderer: WebGLRenderer
  private readonly scene = new Scene()
  private readonly camera = new PerspectiveCamera(FOV, 1, 1, 30)
  private readonly rig: Rig
  private readonly controller: MascotController
  private readonly canvas: HTMLCanvasElement
  private readonly resize: ResizeObserver
  private readonly intersection: IntersectionObserver | null
  private onScreen = true
  private lost = false
  private disposed = false
  private timer: ReturnType<typeof setTimeout> | undefined
  private raf = 0
  private last = 0
  private ready = false
  private slowFrames = 0
  private dpr: number
  readonly stats: EngineStats = { frames: 0, calls: 0, triangles: 0, dpr: 1, running: false, renderMs: 0 }

  private readonly host: HTMLElement
  private readonly options: EngineOptions

  constructor(host: HTMLElement, options: EngineOptions) {
    this.host = host
    this.options = options
    const canvas = document.createElement('canvas')
    canvas.setAttribute('aria-hidden', 'true')
    canvas.tabIndex = -1
    this.canvas = canvas
    host.appendChild(canvas)
    this.renderer = new WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'low-power', stencil: false })
    try {
      this.rig = this.setUp(host)
    } catch (error) {
      // Nothing else holds the context yet: release it now rather than when the canvas is collected.
      this.renderer.dispose()
      this.renderer.forceContextLoss()
      canvas.remove()
      throw error
    }
    this.dpr = Math.min(window.devicePixelRatio || 1, MAX_DPR)
    this.renderer.setPixelRatio(this.dpr)
    this.stats.dpr = this.dpr
    this.controller = new MascotController({ reducedMotion: options.reducedMotion, initial: options.getState() })

    this.resize = new ResizeObserver(() => this.fit())
    this.resize.observe(host)
    this.intersection =
      typeof IntersectionObserver === 'function'
        ? new IntersectionObserver((entries) => {
            this.onScreen = entries.some((e) => e.isIntersecting)
            if (this.onScreen) this.wake()
          })
        : null
    this.intersection?.observe(host)
    document.addEventListener('visibilitychange', this.onVisibility)
    canvas.addEventListener('webglcontextlost', this.onLost)
    canvas.addEventListener('webglcontextrestored', this.onRestored)
    this.fit()
    this.wake()
  }

  private setUp(host: HTMLElement): Rig {
    this.renderer.setClearColor(0x000000, 0)
    this.renderer.outputColorSpace = SRGBColorSpace
    this.renderer.toneMapping = ACESFilmicToneMapping
    this.renderer.toneMappingExposure = 1.05

    const palette = readPalette(host)
    const rig = buildRig(palette)
    this.scene.add(rig.root)
    this.scene.add(new HemisphereLight(new Color(palette.light), new Color(palette.graphite), 1.5))
    const key = new DirectionalLight(new Color(palette.light), 2.4)
    key.position.set(-2.2, 3.2, 4)
    this.scene.add(key)
    const rim = new DirectionalLight(new Color(palette.accent), 2.2)
    rim.position.set(2.6, 1.6, -3.2)
    this.scene.add(rim)

    const [x, y, z] = CAMERA_DIRECTION
    const distance = VIEW_HEIGHT / 2 / Math.tan((FOV * Math.PI) / 360)
    this.camera.position.set(x * distance, FOCUS_Y + y * distance, z * distance)
    this.camera.lookAt(0, FOCUS_Y, 0)
    return rig
  }

  /** The state changed, the mascot came back on screen or the tab became visible: schedule a frame now. */
  wake = (): void => {
    if (this.disposed || this.lost) return
    clearTimeout(this.timer)
    if (!this.raf) this.raf = requestAnimationFrame(this.frame)
  }

  dispose(): void {
    this.disposed = true
    clearTimeout(this.timer)
    cancelAnimationFrame(this.raf)
    this.resize.disconnect()
    this.intersection?.disconnect()
    document.removeEventListener('visibilitychange', this.onVisibility)
    this.canvas.removeEventListener('webglcontextlost', this.onLost)
    this.canvas.removeEventListener('webglcontextrestored', this.onRestored)
    this.rig.dispose()
    this.renderer.dispose()
    this.renderer.forceContextLoss()
    this.canvas.remove()
  }

  private fit(): void {
    const width = Math.max(1, this.host.clientWidth)
    const height = Math.max(1, this.host.clientHeight)
    this.renderer.setSize(width, height, false)
    this.camera.aspect = width / height
    this.camera.updateProjectionMatrix()
    this.wake()
  }

  private readonly frame = (now: number): void => {
    this.raf = 0
    if (this.disposed || this.lost) return
    try {
      this.draw(now)
    } catch (error) {
      // A driver error mid-loop: stop for good and let the host show the static picture instead of a blank box.
      this.disposed = true
      clearTimeout(this.timer)
      this.stats.running = false
      this.options.onFatal(error)
    }
  }

  private draw(now: number): void {
    if (document.hidden || !this.onScreen) {
      this.stats.running = false
      this.last = 0 // the time away is skipped, not replayed
      return
    }
    const dt = this.last === 0 ? 0 : (now - this.last) / 1000
    this.last = now
    if (dt > 0.25) this.controller.skipTime(dt - 0.05)
    this.rig.apply(this.controller.step(dt, this.options.getState()))
    const t0 = performance.now()
    this.renderer.render(this.scene, this.camera)
    const spent = performance.now() - t0
    this.stats.frames += 1
    this.stats.calls = this.renderer.info.render.calls
    this.stats.triangles = this.renderer.info.render.triangles
    this.stats.renderMs = spent
    this.degradeIfSlow(spent)
    if (!this.ready) {
      this.ready = true
      this.options.onReady()
    }
    const delay = this.controller.nextFrameDelay()
    this.stats.running = delay !== null
    clearTimeout(this.timer)
    if (delay !== null) this.timer = setTimeout(this.wake, Math.max(0, delay - (performance.now() - now)))
  }

  private degradeIfSlow(spent: number): void {
    if (this.dpr <= 1) return
    this.slowFrames = spent > SLOW_FRAME_MS ? this.slowFrames + 1 : Math.max(0, this.slowFrames - 1)
    if (this.slowFrames > SLOW_FRAME_LIMIT) {
      this.dpr = 1
      this.stats.dpr = 1
      this.renderer.setPixelRatio(1)
      this.fit()
    }
  }

  private readonly onVisibility = (): void => {
    if (!document.hidden) this.wake()
  }

  private readonly onLost = (event: Event): void => {
    event.preventDefault() // without this the browser never offers to restore the context
    this.lost = true
    cancelAnimationFrame(this.raf)
    this.raf = 0
    clearTimeout(this.timer)
    this.options.onContextLost()
  }

  private readonly onRestored = (): void => {
    this.lost = false
    this.ready = false
    this.last = 0
    this.options.onContextRestored()
    this.wake()
  }
}
