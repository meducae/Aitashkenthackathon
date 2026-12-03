// Mezon's posters (decision 74): the model rendered by the runtime engine itself (src/features/mezon/engine.ts) in
// Chrome, in each lens state, on a transparent page, and saved as WebP in public/mezon. They are what a visitor sees
// without WebGL, under reduced motion, on a phone and until the 3D scene has drawn, so they must come from the model.
// Usage (from web/, with the dev server running): node scripts/build-mezon-posters.mjs http://localhost:5173 [outDir]
// Software rendering (SwiftShader) keeps the result independent of the GPU. Rerun after scripts/build-mezon.mjs.
import { createHash } from 'node:crypto'
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'
import sharp from 'sharp'

const WEB = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const [base = 'http://localhost:5173', outDir = resolve(WEB, 'public/mezon')] = process.argv.slice(2)
/** Twice the largest box (lg, 200 CSS px), so the poster is sharp on a 2x screen. */
const PX = 400
const POSTERS = [
  ['kutish', 'poster-kutish.webp'],
  ['dalil_tayyor', 'poster-dalil.webp'],
]

mkdirSync(outDir, { recursive: true })
const browser = await chromium.launch({ channel: 'chrome', args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] })
try {
  const page = await browser.newPage({ viewport: { width: PX, height: PX }, deviceScaleFactor: 1 })
  const errors = []
  page.on('pageerror', (error) => errors.push(String(error)))
  page.on('console', (message) => message.type() === 'error' && errors.push(message.text()))
  for (const [state, file] of POSTERS) {
    await page.goto(`${base}/src/features/mezon/lab/index.html?still=${state}&px=${PX}`, { waitUntil: 'networkidle' })
    await page.waitForSelector('body[data-ready], body[data-failed]', { timeout: 30_000 })
    if (await page.locator('body[data-failed]').count()) throw new Error(`the engine failed for ${state}: ${errors.join('; ')}`)
    const png = await page.locator('[data-testid="still"]').screenshot({ omitBackground: true })
    const webp = await sharp(png).webp({ quality: 90, alphaQuality: 100, effort: 6 }).toBuffer()
    writeFileSync(resolve(outDir, file), webp)
    console.log(`${file}: ${webp.byteLength} bytes, sha256 ${createHash('sha256').update(webp).digest('hex')}`)
  }
  if (errors.length) throw new Error(`console errors: ${errors.join('; ')}`)
} finally {
  await browser.close()
}
