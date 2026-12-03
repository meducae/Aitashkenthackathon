// Mascot: screenshots of every state, idle CPU (renderer main thread and GPU process) against a static baseline, the
// pauses (off screen, hidden tab), context loss and restore, and the fallbacks (no WebGL, reduced motion, narrow).
// Usage (from web/, with the dev server running): node src/features/mascot/lab/measure.mjs http://localhost:5173 <outDir> [gpu|swiftshader]
// Needs Chrome (Playwright channel 'chrome'). Writes screenshots and report.json to outDir. See docs/design/MASCOT.md.
import { chromium } from 'playwright'
import { mkdirSync, writeFileSync } from 'node:fs'

const [base = 'http://localhost:5194', out = '.', mode = 'gpu'] = process.argv.slice(2)
mkdirSync(out, { recursive: true })
const LAB = `${base}/src/features/mascot/lab/index.html`
const SAMPLE_S = 10
const report = { mode, scenarios: {}, checks: {} }
const gpuArgs = mode === 'gpu' ? ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=metal'] : ['--enable-unsafe-swiftshader', '--use-angle=swiftshader']

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const frames = (page) => page.evaluate(() => [...(window.__mascotStats ?? [])].reduce((s, e) => s + e.frames, 0))
// Frames and the page's own clock read together, so a rate divides by the real elapsed time, not the nominal sleep.
const clocked = (page) => page.evaluate(() => [[...(window.__mascotStats ?? [])].reduce((s, e) => s + e.frames, 0), performance.now()])
const box = (page) => page.locator('[data-testid="mascot"]').first()

async function open(browser, query, opts = {}) {
  const context = await browser.newContext({ viewport: opts.viewport ?? { width: 1280, height: 800 }, deviceScaleFactor: opts.dpr ?? 2, reducedMotion: opts.reducedMotion ?? 'no-preference' })
  const page = await context.newPage()
  const requested = []
  page.on('request', (r) => requested.push(r.url()))
  const errors = []
  page.on('pageerror', (e) => errors.push(String(e)))
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
  page.on('response', (r) => r.status() >= 400 && errors.push(`${r.status()} ${r.url()}`))
  await page.goto(`${LAB}${query}`, { waitUntil: 'networkidle' })
  return { context, page, requested, errors }
}

async function waitRenderer(page, value, timeout = 15000) {
  await page.waitForFunction((v) => document.querySelector('[data-testid="mascot"]')?.getAttribute('data-renderer') === v, value, { timeout })
}

async function sample(browser, page) {
  const cdp = await page.context().newCDPSession(page)
  await cdp.send('Performance.enable')
  const bcdp = await browser.newBrowserCDPSession()
  const task = async () => (await cdp.send('Performance.getMetrics')).metrics.find((m) => m.name === 'TaskDuration').value
  const procs = async () => (await bcdp.send('SystemInfo.getProcessInfo')).processInfo
  const [t0, p0, [f0, c0]] = [await task(), await procs(), await clocked(page)]
  await sleep(SAMPLE_S * 1000)
  const [t1, p1, [f1, c1]] = [await task(), await procs(), await clocked(page)]
  const cpu = (type) => {
    const sum = (ps) => ps.filter((p) => p.type === type).reduce((s, p) => s + p.cpuTime, 0)
    return +(((sum(p1) - sum(p0)) / SAMPLE_S) * 100).toFixed(1)
  }
  const stats = await page.evaluate(() => [...(window.__mascotStats ?? [])].map((e) => ({ ...e })))
  return {
    mainThreadBusyPct: +(((t1 - t0) / SAMPLE_S) * 100).toFixed(1),
    rendererProcessCpuPct: cpu('renderer'),
    gpuProcessCpuPct: cpu('GPU'),
    fps: +((f1 - f0) / ((c1 - c0) / 1000)).toFixed(1),
    engine: stats[0] ?? null,
  }
}

// --- With WebGL ---------------------------------------------------------------------------------------------------------
{
  const browser = await chromium.launch({ channel: 'chrome', args: gpuArgs })
  const bcdp = await browser.newBrowserCDPSession()
  const info = await bcdp.send('SystemInfo.getInfo')
  report.gpu = { webgl: info.gpu.featureStatus?.webgl2, devices: info.gpu.devices?.map((d) => d.deviceString || d.vendorString).filter(Boolean) }

  // Screenshots: the overview and each state alone, large.
  {
    const { context, page, errors } = await open(browser, '')
    await page.waitForFunction(() => [...document.querySelectorAll('[data-testid="mascot"]')].filter((e) => e.getAttribute('data-renderer') === 'webgl').length >= 3, null, { timeout: 30000 }) // MAX_LIVE_ENGINES
    await sleep(1500)
    report.renderer = await page.evaluate(() => {
      const gl = document.createElement('canvas').getContext('webgl2')
      const ext = gl?.getExtension('WEBGL_debug_renderer_info')
      return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl?.getParameter(gl.RENDERER)
    })
    await page.screenshot({ path: `${out}/overview.png`, fullPage: true })
    report.checks.overviewErrors = errors
    await context.close()
  }
  for (const state of ['idle', 'thinking', 'presenting', 'warning', 'error']) {
    const { context, page } = await open(browser, `?one=lg&state=${state}`)
    await waitRenderer(page, 'webgl')
    await sleep(2500)
    await box(page).screenshot({ path: `${out}/lg-${state}.png` })
    await context.close()
  }

  // Idle CPU: a static baseline (the same page, small static mascot), then the 3D mascot at rest and while thinking.
  for (const [name, query] of [
    ['baseline-static', '?one=sm'],
    ['lg-idle', '?one=lg&state=idle'],
    ['lg-thinking', '?one=lg&state=thinking'],
    ['md-idle', '?one=md&state=idle'],
  ]) {
    const { context, page } = await open(browser, query)
    if (name !== 'baseline-static') await waitRenderer(page, 'webgl')
    await sleep(3000)
    report.scenarios[name] = await sample(browser, page)
    await context.close()
  }

  // Pauses: off screen, hidden tab (document.hidden simulated, as headless pages are always visible); context loss.
  {
    const { context, page, errors } = await open(browser, '?one=lg&state=thinking')
    await waitRenderer(page, 'webgl')
    await sleep(1000)
    await page.evaluate(() => {
      const spacer = document.createElement('div')
      spacer.style.height = '4000px'
      document.body.appendChild(spacer)
      window.scrollTo(0, 3000)
    })
    await sleep(500)
    let f0 = await frames(page)
    await sleep(3000)
    report.checks.offScreenFrames3s = (await frames(page)) - f0
    await page.evaluate(() => window.scrollTo(0, 0))
    await sleep(500)
    f0 = await frames(page)
    await sleep(1000)
    report.checks.backOnScreenFrames1s = (await frames(page)) - f0

    await page.evaluate(() => {
      Object.defineProperty(document, 'hidden', { configurable: true, get: () => true })
      document.dispatchEvent(new Event('visibilitychange'))
    })
    await sleep(500)
    f0 = await frames(page)
    await sleep(3000)
    report.checks.hiddenFrames3s = (await frames(page)) - f0
    await page.evaluate(() => {
      Object.defineProperty(document, 'hidden', { configurable: true, get: () => false })
      document.dispatchEvent(new Event('visibilitychange'))
    })
    await sleep(500)
    f0 = await frames(page)
    await sleep(1000)
    report.checks.visibleAgainFrames1s = (await frames(page)) - f0

    await page.evaluate(() => {
      const canvas = document.querySelector('[data-testid="mascot"] canvas')
      window.__lose = (canvas.getContext('webgl2') ?? canvas.getContext('webgl')).getExtension('WEBGL_lose_context')
      window.__lose.loseContext()
    })
    await waitRenderer(page, 'lost')
    await sleep(800) // the static picture fades back in over --tz-motion-panel
    report.checks.lostShowsStatic = await page.evaluate(() => getComputedStyle(document.querySelector('[data-testid="mascot-static"]')).opacity)
    await page.evaluate(() => window.__lose.restoreContext())
    await waitRenderer(page, 'webgl')
    report.checks.restored = true
    report.checks.pauseErrors = errors
    await context.close()
  }

  // Narrow screen and reduced motion: static picture, and the 3D chunk is never requested.
  for (const [name, opts] of [
    ['narrow-390', { viewport: { width: 390, height: 844 } }],
    ['reduced-motion', { reducedMotion: 'reduce' }],
  ]) {
    const { context, page, requested } = await open(browser, '?one=lg&state=thinking', opts)
    await sleep(2500)
    report.checks[name] = {
      renderer: await box(page).getAttribute('data-renderer'),
      canvases: await page.locator('canvas').count(),
      chunkRequested: requested.some((u) => /MascotCanvas|engine|\/three/.test(u)),
      size: await box(page).evaluate((e) => [e.getBoundingClientRect().width, e.getBoundingClientRect().height]),
    }
    if (name === 'reduced-motion') await box(page).screenshot({ path: `${out}/static-thinking.png` })
    await context.close()
  }
  await browser.close()
}

// --- Without WebGL ------------------------------------------------------------------------------------------------------
{
  const browser = await chromium.launch({ channel: 'chrome', args: ['--disable-3d-apis', '--disable-webgl'] })
  const { context, page, requested } = await open(browser, '?one=lg&state=warning')
  await sleep(2500)
  report.checks['no-webgl'] = {
    renderer: await box(page).getAttribute('data-renderer'),
    canvases: await page.locator('canvas').count(),
    chunkRequested: requested.some((u) => /MascotCanvas|engine|\/three/.test(u)),
  }
  await box(page).screenshot({ path: `${out}/static-warning.png` })
  await context.close()
  await browser.close()
}

writeFileSync(`${out}/report.json`, JSON.stringify(report, null, 2))
console.log(JSON.stringify(report, null, 2))
