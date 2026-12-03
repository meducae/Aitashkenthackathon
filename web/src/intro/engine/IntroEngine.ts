import * as THREE from 'three'
import { ANCHORS, CLUSTER } from '../anchors'
import { DURATION, sampleRest, sampleTimeline, type IntroFrame } from '../timeline'
import { createComposite } from './composite'
import { createRestLoop } from './restLoop'
import { EMBLEM_ASPECT, EMBLEM_HEIGHT, createEmblem, emblemToObject } from './emblem'
import { createGlyphAtlas } from './glyphs'
import { drawHud, type ProjectedAnchor } from './hud'
import { computeLayout, type PanelLayout } from './panels'
import { createStudioEnvironment } from './studio'

export type Quality = 'high' | 'medium'

export interface EngineOptions {
  /** Container the engine appends its WebGL and HUD canvases to (removed again on dispose). */
  container: HTMLElement
  /** Element whose box is the render area (the hero). */
  host: HTMLElement
  /** Layout placeholder for the emblem's final position in the hero. */
  slot: HTMLElement
  quality: Quality
  /** Receives every rendered frame (used to drive the DOM reveal outside React). */
  onFrame?: (frame: IntroFrame) => void
  onComplete?: () => void
  onFailure?: (reason: string) => void
}

export interface IntroEngine {
  play(fromTime?: number): void
  pause(): void
  seek(t: number): void
  /** Jump to the final state and complete. */
  finish(): void
  /**
   * The sign-in page's rest (decision 55): from the final frame, the light sweeps slowly across the relief (sampleRest),
   * at most 30 frames a second, stopped while the tab is hidden or the host is off screen. Play, seek, finish, pause and
   * dispose end it. The sequence on `/` never calls it.
   */
  rest(): void
  readonly time: number
  readonly playing: boolean
  stats(): { frames: number; meanFrameMs: number; p95FrameMs: number; pixelRatio: number; downgraded: boolean }
  /** Dev-only: renders the final pose alone into a transparent PNG (fallback still). */
  captureStill(size: number): string
  dispose(): void
}

const FOV = 24
const CAMERA_Z = 10
const ASSET_BASE = '/emblem/'

async function loadTexture(loader: THREE.TextureLoader, url: string, anisotropy: number) {
  const tex = await loader.loadAsync(url)
  tex.colorSpace = THREE.NoColorSpace
  tex.anisotropy = anisotropy
  tex.minFilter = THREE.LinearMipmapLinearFilter
  tex.generateMipmaps = true
  return tex
}

export async function createIntroEngine(opts: EngineOptions, signal?: AbortSignal): Promise<IntroEngine> {
  const { container, host, slot, quality } = opts
  const compactQuery = window.matchMedia('(max-width: 720px)')
  // Fresh canvases per engine: a canvas whose context was lost cannot get a new one.
  const glCanvas = document.createElement('canvas')
  const hudCanvas = document.createElement('canvas')
  glCanvas.className = 'intro-canvas intro-canvas--gl'
  hudCanvas.className = 'intro-canvas intro-canvas--hud'
  glCanvas.setAttribute('aria-hidden', 'true')
  hudCanvas.setAttribute('aria-hidden', 'true')

  const renderer = new THREE.WebGLRenderer({
    canvas: glCanvas,
    antialias: false,
    alpha: false,
    powerPreference: 'high-performance',
    preserveDrawingBuffer: false,
  })
  renderer.setClearColor(0x000000, 0)
  renderer.toneMapping = THREE.NoToneMapping
  const maxAniso = renderer.capabilities.getMaxAnisotropy()
  // HDR targets need a renderable half-float format; otherwise fall back to 8-bit (clipped highlights).
  const targetType =
    renderer.extensions.has('EXT_color_buffer_float') || renderer.extensions.has('EXT_color_buffer_half_float')
      ? THREE.HalfFloatType
      : THREE.UnsignedByteType

  // Listen for context loss from the start: it can happen while assets are still loading.
  let lostEarly = false
  let onLost: (e: Event) => void = (e) => {
    e.preventDefault()
    lostEarly = true
  }
  const contextLostListener = (e: Event) => onLost(e)
  glCanvas.addEventListener('webglcontextlost', contextLostListener)

  const disposeRenderer = () => {
    glCanvas.removeEventListener('webglcontextlost', contextLostListener)
    renderer.dispose()
    // Release the GPU context now rather than at GC; skip if the browser already took it.
    if (!renderer.getContext().isContextLost()) renderer.forceContextLoss()
    glCanvas.remove()
    hudCanvas.remove()
  }

  let textures: { relief: THREE.Texture; normal: THREE.Texture }
  let glyphs: Awaited<ReturnType<typeof createGlyphAtlas>>
  try {
    const loader = new THREE.TextureLoader()
    const normalSize = quality === 'high' ? 2048 : 1024
    const [relief, normal, atlas] = await Promise.all([
      loadTexture(loader, `${ASSET_BASE}relief-1024.webp`, Math.min(8, maxAniso)),
      loadTexture(loader, `${ASSET_BASE}normal-${normalSize}.webp`, Math.min(8, maxAniso)),
      createGlyphAtlas('"IBM Plex Mono", ui-monospace, Menlo, monospace'),
    ])
    textures = { relief, normal }
    glyphs = atlas
  } catch (err) {
    disposeRenderer()
    throw err
  }
  if (signal?.aborted || lostEarly) {
    textures.relief.dispose()
    textures.normal.dispose()
    glyphs.texture.dispose()
    disposeRenderer()
    throw signal?.aborted ? new DOMException('aborted', 'AbortError') : new Error('webgl-context-lost')
  }

  // From here on, anything that throws during construction tears down what was built so far.
  const cleanups: (() => void)[] = [
    () => textures.relief.dispose(),
    () => textures.normal.dispose(),
    () => glyphs.texture.dispose(),
  ]
  const teardown = () => {
    for (const fn of cleanups.reverse()) {
      try {
        fn()
      } catch {
        /* keep releasing the rest */
      }
    }
    cleanups.length = 0
    disposeRenderer()
  }
  try {
    return build()
  } catch (err) {
    teardown()
    throw err
  }

  function build(): IntroEngine {

    /* ---------------------------------------------------------------- scene */
    const scene = new THREE.Scene()
    const envTarget = createStudioEnvironment(renderer)
    cleanups.push(() => envTarget.dispose())
    scene.environment = envTarget.texture

    const camera = new THREE.PerspectiveCamera(FOV, 1, 0.1, 100)
    camera.position.set(0, 0, CAMERA_Z)

    const emblem = createEmblem(textures, quality === 'high' ? 320 : 200)
    cleanups.push(() => emblem.dispose())
    const pivot = new THREE.Group()
    pivot.add(emblem.group)
    scene.add(pivot)

    const key = new THREE.DirectionalLight(0xffffff, 0)
    const rim = new THREE.DirectionalLight(0xeef6ff, 1.4)
    rim.position.set(4, 5, -8)
    scene.add(key, rim)

    const sceneTarget = new THREE.WebGLRenderTarget(1, 1, {
      type: targetType,
      samples: 4,
      depthBuffer: true,
    })
    // Half-resolution "data view" (relief height) sampled by the glyph pass; rendered only while needed.
    const dataTarget = new THREE.WebGLRenderTarget(1, 1, { type: targetType, depthBuffer: true })
    cleanups.push(
      () => sceneTarget.dispose(),
      () => dataTarget.dispose(),
    )
    const composite = createComposite(sceneTarget.texture, dataTarget.texture, glyphs.texture, glyphs.count, glyphs.aspect)
    cleanups.push(() => composite.dispose())
    const hudCtx = hudCanvas.getContext('2d')
    if (!hudCtx) throw new Error('2D canvas unavailable')

    /* ---------------------------------------------------------------- layout */
    let width = 1
    let height = 1
    let pixelRatio = 1
    let maxPixelRatio = Math.min(window.devicePixelRatio || 1, quality === 'high' ? 2 : 1.75)
    let compact = compactQuery.matches
    const center = { x: 0, y: 0, h: 1 }
    const final = { x: 0, y: 0, h: 1 }
    const zero = { x: 0, y: 0, w: 0, h: 0 }
    const layout: PanelLayout = { mode: 'dock', left: { ...zero }, right: { ...zero }, dock: { ...zero }, flaggedRowsY: null }

    function measure() {
      // The stage is the hero clipped to the first viewport, so a tall stacked hero keeps the sequence on screen.
      const rect = container.getBoundingClientRect()
      width = Math.max(1, Math.round(rect.width))
      height = Math.max(1, Math.round(rect.height))
      compact = compactQuery.matches
      pixelRatio = maxPixelRatio
      renderer.setPixelRatio(pixelRatio)
      renderer.setSize(width, height, false)
      sceneTarget.setSize(Math.round(width * pixelRatio), Math.round(height * pixelRatio))
      dataTarget.setSize(Math.round((width * pixelRatio) / 2), Math.round((height * pixelRatio) / 2))
      hudCanvas.width = Math.round(width * Math.min(pixelRatio, 2))
      hudCanvas.height = Math.round(height * Math.min(pixelRatio, 2))
      camera.aspect = width / height
      camera.updateProjectionMatrix()
      composite.uniforms.uRes.value.set(width * pixelRatio, height * pixelRatio)
      const cellCss = compact ? 5 : width > 1700 ? 8 : 7
      composite.uniforms.uCellW.value = cellCss * pixelRatio
      composite.uniforms.uGlyphLod.value = Math.max(0, Math.log2(32 / (cellCss * pixelRatio)))

      // Pixel → world conversion on the z = 0 plane.
      const worldPerPx = (2 * CAMERA_Z * Math.tan(THREE.MathUtils.degToRad(FOV / 2))) / height
      // Centred composition for the sequence and the product-panel layout (see computeLayout).
      const plan = computeLayout(width, height, compact, EMBLEM_ASPECT)
      Object.assign(layout, plan.layout)
      const centredPx = plan.emblemPx
      center.y = plan.liftPx * worldPerPx
      center.h = centredPx * worldPerPx
      center.x = 0
      const s = slot.getBoundingClientRect()
      final.h = Math.max(1, s.height) * worldPerPx
      final.x = (s.left - rect.left + s.width / 2 - width / 2) * worldPerPx
      final.y = -(s.top - rect.top + s.height / 2 - height / 2) * worldPerPx
    }

    /* ---------------------------------------------------------------- frame */
    const tmp = new THREE.Vector3()
    const tmpN = new THREE.Vector3()
    const toCam = new THREE.Vector3()
    const toAnchor = new THREE.Vector3()
    const anchorLocal = ANCHORS.map((a) => emblemToObject(a.x, a.y, new THREE.Vector3()))
    const projected: ProjectedAnchor[] = ANCHORS.map(() => ({ x: 0, y: 0, facing: 0 }))
    const cornerLocal = [
      new THREE.Vector3(-0.5 * EMBLEM_ASPECT, -0.5, 0),
      new THREE.Vector3(0.5 * EMBLEM_ASPECT, -0.5, 0),
      new THREE.Vector3(-0.5 * EMBLEM_ASPECT, 0.5, 0),
      new THREE.Vector3(0.5 * EMBLEM_ASPECT, 0.5, 0),
    ]
    const bounds = { x0: 0, y0: 0, x1: 0, y1: 0, cx: 0, cy: 0 }

    function toScreen(v: THREE.Vector3, out: { x: number; y: number }) {
      tmp.copy(v).project(camera)
      out.x = (tmp.x * 0.5 + 0.5) * width
      out.y = (-tmp.y * 0.5 + 0.5) * height
    }

    function applyFrame(f: IntroFrame) {
      const h = THREE.MathUtils.lerp(center.h * f.zoom, final.h, f.travel)
      pivot.position.set(
        THREE.MathUtils.lerp(center.x, final.x, f.travel),
        THREE.MathUtils.lerp(center.y, final.y, f.travel),
        0,
      )
      pivot.scale.setScalar(h / EMBLEM_HEIGHT)
      pivot.rotation.set(f.pitch, f.yaw, f.roll, 'YXZ')
      pivot.updateMatrixWorld(true)

      scene.environmentRotation.set(0, f.envRotation, 0)
      scene.environmentIntensity = f.envIntensity
      const el = THREE.MathUtils.degToRad(28)
      key.position.set(Math.sin(f.keyAzimuth) * Math.cos(el), Math.sin(el), Math.cos(f.keyAzimuth) * Math.cos(el)).multiplyScalar(10)
      key.intensity = f.keyIntensity

      const u = composite.uniforms
      u.uAsciiIn.value = f.asciiIn
      u.uScanY.value = f.scanY
      u.uScanIntensity.value = f.scanIntensity
      u.uThermal.value = f.thermal
      u.uCool.value = f.coolGrade
      u.uGlitch.value = f.glitch
      u.uGlitchSeed.value = f.glitchSeed
      u.uGlitchLocal.value = f.glitchLocal
      u.uVignette.value = 0.55 * (1 - f.travel)
      u.uTime.value = f.t

      // Anchor projection for the HUD (object space → screen), with facing for either face.
      camera.getWorldPosition(toCam)
      for (let i = 0; i < anchorLocal.length; i++) {
        const local = anchorLocal[i]
        tmp.copy(local).applyMatrix4(pivot.matrixWorld)
        tmpN.set(0, 0, 1).transformDirection(pivot.matrixWorld)
        const front = tmpN.dot(toAnchor.copy(toCam).sub(tmp).normalize())
        if (front >= 0) {
          toScreen(tmp.copy(local).applyMatrix4(pivot.matrixWorld), projected[i])
          projected[i].facing = front
        } else {
          // Back face carries the same emblem rotated about Y: mirror x and z in object space.
          tmp.set(-local.x, local.y, -local.z).applyMatrix4(pivot.matrixWorld)
          toScreen(tmp, projected[i])
          projected[i].facing = -front
        }
      }
      bounds.x0 = Infinity
      bounds.y0 = Infinity
      bounds.x1 = -Infinity
      bounds.y1 = -Infinity
      const p = { x: 0, y: 0 }
      for (const c of cornerLocal) {
        toScreen(tmp.copy(c).applyMatrix4(pivot.matrixWorld), p)
        bounds.x0 = Math.min(bounds.x0, p.x)
        bounds.y0 = Math.min(bounds.y0, p.y)
        bounds.x1 = Math.max(bounds.x1, p.x)
        bounds.y1 = Math.max(bounds.y1, p.y)
      }
      toScreen(tmp.set(0, 0, 0).applyMatrix4(pivot.matrixWorld), p)
      bounds.cx = p.x
      bounds.cy = p.y

      const hot = [u.uHotA.value, u.uHotB.value, u.uHotC.value] as THREE.Vector2[]
      CLUSTER.forEach((id, i) => hot[i].set(projected[id].x / width, 1 - projected[id].y / height))
      u.uHotAmount.value = f.hudCluster

      // The ASCII field's eclipse follows the emblem: its centre and half-extent in render pixels, y up.
      u.uField.value = f.field
      u.uFieldTime.value = f.fieldTime
      const halfExtent = 0.5 * Math.max(bounds.x1 - bounds.x0, bounds.y1 - bounds.y0)
      ;(u.uFieldDisc.value as THREE.Vector3).set(bounds.cx * pixelRatio, (height - bounds.cy) * pixelRatio, halfExtent * pixelRatio)
    }

    function render(t: number, finalOnly = false) {
      return renderFrame(sampleTimeline(t), finalOnly)
    }

    function renderFrame(f: IntroFrame, finalOnly: boolean) {
      applyFrame(f)
      renderer.setRenderTarget(sceneTarget)
      renderer.clear()
      renderer.render(scene, camera)
      if (f.asciiIn > 0 && f.scanY < 1.1) {
        emblem.uniforms.uDataView.value = 1
        renderer.setRenderTarget(dataTarget)
        renderer.clear()
        renderer.render(scene, camera)
        emblem.uniforms.uDataView.value = 0
      }
      renderer.setRenderTarget(null)
      renderer.render(composite.scene, composite.camera)
      drawHud({
        ctx: hudCtx!,
        width,
        height,
        dpr: hudCanvas.width / width,
        frame: f,
        anchors: projected,
        bounds,
        compact,
        layout,
        finalOnly,
      })
      opts.onFrame?.(f)
      return f
    }

    /* ---------------------------------------------------------------- clock */
    let raf = 0
    let playing = false
    let startAt = 0
    let time = 0
    let lastNow = 0
    let disposed = false
    let completed = false
    const frameTimes: number[] = []
    let downgraded = false

    /** A render that throws (GPU out of memory, driver error) ends the intro via the fallback. */
    function safeRender(t: number, finalOnly = false) {
      try {
        return render(t, finalOnly)
      } catch (err) {
        playing = false
        cancelAnimationFrame(raf)
        if (import.meta.env.DEV) console.warn('[intro] render failed:', err)
        opts.onFailure?.('render-error')
        return null
      }
    }

    function tick(now: number) {
      if (!playing || disposed) return
      if (lastNow) {
        const dt = now - lastNow
        frameTimes.push(dt)
        maybeDowngrade()
      }
      lastNow = now
      time = (now - startAt) / 1000
      const f = safeRender(time)
      if (!f) return
      if (f.done) {
        playing = false
        complete()
        return
      }
      raf = requestAnimationFrame(tick)
    }

    /* ---------------------------------------------------------------- rest (the sign-in page) */
    /** Draws one rest frame; a failure ends the rest and reports, as a failed sequence frame does. */
    function drawRest(s: number) {
      try {
        renderFrame(sampleRest(s), true)
        return true
      } catch (err) {
        if (import.meta.env.DEV) console.warn('[intro] rest render failed:', err)
        opts.onFailure?.('render-error')
        return false
      }
    }
    const restLoop = createRestLoop({ draw: drawRest, host })
    cleanups.push(() => restLoop.dispose())

    function maybeDowngrade() {
      // Adaptive quality: if the first ~24 frames run slow, drop the render resolution once.
      if (downgraded || frameTimes.length !== 24) return
      const sorted = [...frameTimes].sort((a, b) => a - b)
      const median = sorted[12]
      if (median > 26 && maxPixelRatio > 1) {
        downgraded = true
        maxPixelRatio = Math.max(1, maxPixelRatio * 0.66)
        measure()
      }
    }

    function complete() {
      if (completed) return
      completed = true
      opts.onComplete?.()
    }

    function onVisibility() {
      if (!playing) return
      if (document.hidden) {
        cancelAnimationFrame(raf)
        time = (performance.now() - startAt) / 1000
      } else {
        startAt = performance.now() - time * 1000
        lastNow = 0
        raf = requestAnimationFrame(tick)
      }
    }
    document.addEventListener('visibilitychange', onVisibility)

    const resizeObserver = new ResizeObserver(() => {
      measure()
      if (restLoop.active) restLoop.redraw()
      else if (!playing) safeRender(time, completed)
    })
    resizeObserver.observe(host)
    resizeObserver.observe(container)
    resizeObserver.observe(slot) // a late font swap can move the slot without resizing the hero
    compactQuery.addEventListener('change', onCompactChange)
    function onCompactChange() {
      measure()
      if (restLoop.active) restLoop.redraw()
      else if (!playing) safeRender(time, completed)
    }
    cleanups.push(() => {
      resizeObserver.disconnect()
      compactQuery.removeEventListener('change', onCompactChange)
      document.removeEventListener('visibilitychange', onVisibility)
    })

    onLost = (e: Event) => {
      e.preventDefault()
      playing = false
      restLoop.stop()
      cancelAnimationFrame(raf)
      opts.onFailure?.('webgl-context-lost')
    }

    container.append(glCanvas, hudCanvas)
    measure()
    // Compile shaders and upload textures before the clock starts, so frame 1 does not stall.
    renderer.compile(scene, camera)
    renderer.compile(composite.scene, composite.camera)
    render(0)

    const engine: IntroEngine = {
      play(fromTime = 0) {
        if (disposed) return
        restLoop.stop()
        cancelAnimationFrame(raf)
        completed = false
        time = fromTime
        startAt = performance.now() - fromTime * 1000
        lastNow = 0
        playing = true
        raf = requestAnimationFrame(tick)
      },
      pause() {
        playing = false
        restLoop.stop()
        cancelAnimationFrame(raf)
      },
      seek(t: number) {
        if (disposed) return
        playing = false
        restLoop.stop()
        cancelAnimationFrame(raf)
        time = Math.min(Math.max(t, 0), DURATION)
        safeRender(time)
      },
      finish() {
        if (disposed) return
        playing = false
        restLoop.stop()
        cancelAnimationFrame(raf)
        time = DURATION
        if (safeRender(DURATION, true)) complete()
      },
      rest() {
        if (disposed) return
        playing = false
        cancelAnimationFrame(raf)
        restLoop.start() // the final frame at once; the sweep follows
      },
      get time() {
        return time
      },
      get playing() {
        return playing
      },
      stats() {
        const sorted = [...frameTimes].sort((a, b) => a - b)
        const mean = sorted.reduce((a, b) => a + b, 0) / Math.max(1, sorted.length)
        return {
          frames: sorted.length,
          meanFrameMs: +mean.toFixed(2),
          p95FrameMs: +(sorted[Math.floor(sorted.length * 0.95)] ?? 0).toFixed(2),
          pixelRatio,
          downgraded,
        }
      },
      captureStill(size: number) {
        // Render the final pose alone, centred, on a transparent background.
        const f = sampleTimeline(DURATION)
        if (targetType !== THREE.HalfFloatType) throw new Error('captureStill needs half-float render targets')
        const target = new THREE.WebGLRenderTarget(size, size, { type: THREE.HalfFloatType, samples: 4 })
        const cam = new THREE.PerspectiveCamera(FOV, 1, 0.1, 100)
        cam.position.set(0, 0, CAMERA_Z)
        const prevPos = pivot.position.clone()
        const prevScale = pivot.scale.clone()
        applyFrame(f)
        const worldH = 2 * CAMERA_Z * Math.tan(THREE.MathUtils.degToRad(FOV / 2))
        pivot.position.set(0, 0, 0)
        pivot.scale.setScalar((worldH * 0.94) / EMBLEM_HEIGHT)
        pivot.updateMatrixWorld(true)
        renderer.setRenderTarget(target)
        renderer.clear()
        renderer.render(scene, cam)
        const buf = new Uint16Array(size * size * 4)
        renderer.readRenderTargetPixels(target, 0, 0, size, size, buf)
        renderer.setRenderTarget(null)
        target.dispose()
        pivot.position.copy(prevPos)
        pivot.scale.copy(prevScale)
        const out = document.createElement('canvas')
        out.width = size
        out.height = size
        const ctx = out.getContext('2d')!
        const img = ctx.createImageData(size, size)
        const half = (h: number) => THREE.DataUtils.fromHalfFloat(h)
        const aces = (x: number) => Math.min(1, Math.max(0, (x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14)))
        const srgb = (c: number) => (c <= 0.0031308 ? c * 12.92 : 1.055 * c ** (1 / 2.4) - 0.055)
        for (let y = 0; y < size; y++) {
          for (let x = 0; x < size; x++) {
            const si = ((size - 1 - y) * size + x) * 4
            const di = (y * size + x) * 4
            const a = Math.min(1, half(buf[si + 3]))
            for (let c = 0; c < 3; c++) {
              const v = a > 0 ? aces(half(buf[si + c])) / a : 0
              img.data[di + c] = Math.round(srgb(Math.min(1, v)) * 255)
            }
            img.data[di + 3] = Math.round(a * 255)
          }
        }
        ctx.putImageData(img, 0, 0)
        safeRender(time, completed)
        return out.toDataURL('image/png')
      },
      dispose() {
        if (disposed) return
        disposed = true
        playing = false
        restLoop.stop()
        cancelAnimationFrame(raf)
        key.dispose()
        rim.dispose()
        hudCtx?.clearRect(0, 0, hudCanvas.width, hudCanvas.height)
        teardown()
      },
    }
    return engine
  }
}
