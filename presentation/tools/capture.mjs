// Phase B screenshots (directive 12 §21, the lead's scope): the deployed product at 1920 × 1080 (2× pixels), signed in
// only through a one-tap judge persona on /kirish, read-only. Nothing is typed into a form, uploaded or changed.
//
//   node presentation/tools/capture.mjs <state ...>      # names from STATES below; no argument = every state
//
// Writes presentation/screens/<state>.png and presentation/screens/manifest.json: per state the URL, the capture time,
// the snapshot id the server reports, console errors and failed requests. A state with an error, a failed request or
// a missing expected text is reported, not hidden: such a shot is never used on a slide.
import { mkdirSync, readFileSync, writeFileSync, existsSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from '../../web/node_modules/playwright/index.mjs'

const BASE = 'https://xray.86-106-181-114.sslip.io'
const PERSONA = /Tahlilchi/
const here = dirname(fileURLToPath(import.meta.url))
const out = join(here, '..', 'screens')
mkdirSync(out, { recursive: true })

// expect: a text that must be on the page before the shot (the evidence files' verified states).
// open: button texts to press before the shot. settle: extra wait in ms (the market read model is slow on first load).
// Legal-form prefixes of seller names (Latin and Cyrillic) and the worked example's seller.
const SELLERS = /maksam|максам|trimard|internet|planeta|oilchem|davr global|(^|[^a-zа-яёўқғҳ])(ao|ooo|oaj|mchj|xk|qk|aj|ип|ао|ооо|оао|зао|чп|мчж|хк|ф\/х)(?=[^a-zа-яёўқғҳ]|$)/i

const STATES = {
  kirish: { path: '/kirish', signedOut: true, expect: 'Hakamlar uchun' },
  'grafik-sugar': {
    path: '/grafik?product_key=sugar~25740219&dataset_id=narxstat_weekly&price_type=average_market',
    expect: 'Shakar',
  },
  'hududlar-change': { path: '/hududlar?product_key=sugar~25740219&layer=data.price_change', expect: 'Toshkent shahri' },
  'hududlar-yashnobod': {
    path: '/hududlar?product_key=sugar~25740219&region=1726&district=1726290',
    expect: 'Yashnobod',
    open: ['Manbadagi satr'],
  },
  'tovarlar-sugar': { path: '/tovarlar/01a23a6c-8422-7d34-89dc-236c33a95903', expect: 'Shakar', scrollTo: 'Ulgurji va birja' },
  simulyator: { path: '/simulyator', expect: 'Simulyatsiya natijasi' },
  'ai-analyst-sugar': { path: '/ai-analyst/01a23b1a-720a-79f6-9282-16b6c0d3d7fe', expect: '11 895 000' },
  // Seller names are masked on every state that shows signals next to them: a signal is a lead, never a finding.
  monitoring: { path: '/monitoring', expect: 'Monitoring markazi', settle: 12000, mask: SELLERS },
  'monitoring-map': { path: '/monitoring', expect: 'Monitoring markazi', center: 'canvas', settle: 14000, mask: SELLERS },
  // The worked example of the screening slide. The seller's name is blurred, never a value (the lead's order 14:20).
  'uzex-episode': {
    path: '/uzex/MAKSAM%20CHIRCHIK?dataset=uzex_monitoring&product=ammonium_nitrate~78f38dfe&price_type=range_max&episode=3d3b6369a0d36ed5602fcd0c03c83d65',
    expect: 'Narx izohi',
    mask: SELLERS,
    settle: 8000,
  },
  'uzex-matrix': { path: '/uzex?dataset=uzex_monitoring', expect: 'Kuzatilgan', mask: SELLERS, settle: 8000 },
  'dna-sample': {
    path: '/korxonalar/S-0561706e?dataset=uzex_registry_sample&product=aluminium_profile~ca4dfbc0&eval=1&price_type=executed',
    expect: 'Sintetik',
    settle: 8000,
  },
}

const wanted = process.argv.slice(2).length ? process.argv.slice(2) : Object.keys(STATES)
for (const name of wanted) if (!STATES[name]) throw new Error(`unknown state ${name}`)

const manifestPath = join(out, 'manifest.json')
const manifest = existsSync(manifestPath) ? JSON.parse(readFileSync(manifestPath, 'utf8')) : {}

const browser = await chromium.launch({ channel: 'chrome', args: ['--use-angle=metal', '--enable-gpu'] })
const options = { viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 2, locale: 'uz-UZ', timezoneId: 'Asia/Tashkent' }
const signedIn = await browser.newContext(options)
const signedOut = await browser.newContext(options)

{
  const page = await signedIn.newPage()
  await page.goto(`${BASE}/kirish`, { waitUntil: 'domcontentloaded' })
  await page.getByRole('button', { name: PERSONA }).first().click()
  await page.waitForURL(/\/monitoring/, { timeout: 30000 })
  await page.close()
}

for (const name of wanted) {
  const state = STATES[name]
  const page = await (state.signedOut ? signedOut : signedIn).newPage()
  const errors = []
  const failed = []
  page.on('pageerror', (e) => errors.push(String(e).slice(0, 200)))
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text().slice(0, 200)))
  page.on('response', (r) => r.status() >= 400 && failed.push(`${r.status()} ${r.url().replace(BASE, '')}`))
  await page.goto(`${BASE}${state.path}`, { waitUntil: 'domcontentloaded' })
  let found = true
  try {
    await page.getByText(state.expect).first().waitFor({ timeout: 45000 })
  } catch {
    found = false
  }
  await page.waitForTimeout(state.settle ?? 6000)
  for (const label of state.open ?? []) {
    const buttons = page.getByRole('button', { name: label })
    for (let i = 0; i < (await buttons.count()); i += 1) await buttons.nth(i).click().catch(() => {})
    await page.waitForTimeout(800)
  }
  if (state.center) {
    await page.locator(state.center).first().evaluate((el) => el.scrollIntoView({ block: 'center' })).catch(() => {})
    await page.waitForTimeout(state.settle ?? 6000)
  }
  if (state.scrollTo) {
    await page.getByText(state.scrollTo).first().scrollIntoViewIfNeeded().catch(() => {})
    await page.waitForTimeout(1500)
  }
  let masked = 0
  if (state.mask) {
    masked = await page.evaluate((source) => {
      const pattern = new RegExp(source, 'i')
      const hits = new Set()
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        if (pattern.test(node.textContent ?? '') && node.parentElement) hits.add(node.parentElement)
      }
      for (const el of document.querySelectorAll('[title],[aria-label]')) {
        if (pattern.test(el.getAttribute('title') ?? '') || pattern.test(el.getAttribute('aria-label') ?? '')) el.removeAttribute('title')
      }
      for (const el of hits) el.style.filter = 'blur(7px)'
      return hits.size
    }, state.mask.source)
    await page.waitForTimeout(300)
  }
  const file = join(out, `${name}.png`)
  await page.screenshot({ path: file })
  const snapshot = state.signedOut ? null : await page.evaluate(async () => {
    const r = await fetch('/api/v1/observations/market-watch?registry=essential_goods', { credentials: 'include' })
    const m = (await r.text()).match(/snp_[0-9A-Za-z_]+/)
    return m ? m[0] : null
  })
  manifest[name] = {
    url: `${BASE}${state.path}`,
    captured_at: new Date().toISOString(),
    persona: state.signedOut ? null : 'Tahlilchi (hakam)',
    snapshot,
    expect: state.expect,
    found,
    masked,
    errors,
    failed,
  }
  console.log(JSON.stringify({ name, found, snapshot, errors: errors.length, failed }))
  await page.close()
}
await browser.close()
writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`)
