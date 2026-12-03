// Renders presentation/deck/<file>.html: every .slide as a 2× PNG and the whole deck as one PDF (1920 × 1080 pages).
// Usage (from the repository root): node presentation/tools/render.mjs [deck|plates]
// Uses the Playwright already installed for the product's web checks (web/node_modules); Chrome must be installed.
import { mkdirSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { chromium } from '../../web/node_modules/playwright/index.mjs'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const name = process.argv[2] ?? 'deck'
const out = resolve(root, 'exports', name)
mkdirSync(resolve(out, 'png'), { recursive: true })

const browser = await chromium.launch({ channel: 'chrome' })
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 2 })
await page.goto(pathToFileURL(resolve(root, 'deck', `${name}.html`)).href, { waitUntil: 'networkidle' })
await page.evaluate(() => document.fonts.ready)
const slides = page.locator('section.slide')
const count = await slides.count()
for (let i = 0; i < count; i += 1) {
  const id = (await slides.nth(i).getAttribute('data-slide')) ?? String(i + 1).padStart(2, '0')
  await slides.nth(i).screenshot({ path: resolve(out, 'png', `slide-${id}.png`) })
}
// Text that leaves its slide is a defect: report any element whose box crosses the slide's edge.
const overflow = await page.evaluate(() =>
  [...document.querySelectorAll('section.slide')].flatMap((s) => {
    const b = s.getBoundingClientRect()
    return [...s.querySelectorAll('h1,h2,p,span,li,td,th,figcaption')]
      .filter((e) => {
        const r = e.getBoundingClientRect()
        return r.width > 0 && (r.right > b.right + 1 || r.bottom > b.bottom + 1 || r.left < b.left - 1)
      })
      .map((e) => `${s.dataset.slide}: ${e.tagName.toLowerCase()} «${e.textContent.trim().slice(0, 40)}»`)
  }),
)
// The proof line owns the bottom band: report any text that reaches into it, and any proof line wider than its slide.
const collisions = await page.evaluate(() =>
  [...document.querySelectorAll('section.slide')].flatMap((s) => {
    const proof = s.querySelector('.proof')
    if (!proof) return []
    const p = proof.getBoundingClientRect()
    const wide = proof.scrollWidth > proof.clientWidth + 1 ? [`${s.dataset.slide}: proof line wider than the slide`] : []
    return wide.concat(
      [...s.querySelectorAll('h1,h2,p,span,li,td,th,dd,dt,figcaption,small')]
        .filter((e) => !proof.contains(e))
        .filter((e) => {
          const r = e.getBoundingClientRect()
          return r.width > 0 && r.bottom > p.top - 8 && r.top < p.bottom && r.right > p.left && r.left < p.right
        })
        .map((e) => `${s.dataset.slide}: ${e.tagName.toLowerCase()} «${e.textContent.trim().slice(0, 40)}» reaches the proof line`),
    )
  }),
)
await page.pdf({ path: resolve(out, `${name}.pdf`), width: '1920px', height: '1080px', printBackground: true, preferCSSPageSize: true })
await browser.close()
console.log(JSON.stringify({ slides: count, pdf: `exports/${name}/${name}.pdf`, overflow, collisions }))
