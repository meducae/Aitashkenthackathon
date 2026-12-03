// Renders the product's actual Mezon (web/src/features/mascot, the 3D rig) at high resolution with a transparent
// background, for the deck (README: Mezon, at most three slides). It drives the mascot lab on a running Vite dev
// server, so the picture is the product's own model and materials, not a redraw.
//
//   cd web && npx vite --port 5196 --strictPort      # temporary, stopped after rendering
//   node presentation/tools/mezon.mjs http://localhost:5196 [state ...]
//
// Writes presentation/assets/mezon/mezon-<state>.png (2160 px square; the engine caps the pixel ratio at 1.5, so a
// 1440 px box at 1.5 gives one canvas pixel per image pixel) and prints the renderer and pixel ratio per state.
import { mkdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from '../../web/node_modules/playwright/index.mjs'

const here = dirname(fileURLToPath(import.meta.url))
const out = join(here, '..', 'assets', 'mezon')
const [base, ...wanted] = process.argv.slice(2)
if (!base) throw new Error('usage: node presentation/tools/mezon.mjs <dev server url> [state ...]')
const states = wanted.length ? wanted : ['idle', 'presenting', 'thinking']
const BOX = 1440
const SCALE = 1.5
mkdirSync(out, { recursive: true })

const browser = await chromium.launch({ channel: 'chrome', args: ['--use-angle=metal', '--enable-gpu'] })
const report = []
for (const state of states) {
  const page = await browser.newPage({ viewport: { width: BOX + 160, height: BOX + 160 }, deviceScaleFactor: SCALE })
  const errors = []
  page.on('pageerror', (e) => errors.push(String(e)))
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
  await page.goto(`${base}/src/features/mascot/lab/index.html?one=lg&state=${state}`, { waitUntil: 'domcontentloaded' })
  await page.addStyleTag({
    content: `html, body, main { background: transparent !important; }
      main > div:first-child, output { display: none !important; }
      [data-testid="mascot"] { --mz-size: ${BOX}px !important; }`,
  })
  const box = page.locator('[data-testid="mascot"]').first()
  await box.waitFor({ timeout: 20000 })
  await page.waitForFunction(() => document.querySelector('[data-testid="mascot"]')?.getAttribute('data-renderer') === 'webgl', null, { timeout: 20000 })
  await page.waitForTimeout(3500)
  const stats = await page.evaluate(() => {
    const engines = [...(window.__mascotStats ?? [])]
    const canvas = document.querySelector('[data-testid="mascot"] canvas')
    return { dpr: engines[0]?.dpr, canvas: canvas ? [canvas.width, canvas.height] : null }
  })
  const file = join(out, `mezon-${state}.png`)
  await box.screenshot({ path: file, omitBackground: true })
  report.push({ state, file: `presentation/assets/mezon/mezon-${state}.png`, ...stats, errors: errors.slice(0, 3) })
  await page.close()
}
await browser.close()
console.log(JSON.stringify(report, null, 1))
