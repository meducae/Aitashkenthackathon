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
  if (state.scrollTo) {
    await page.getByText(state.scrollTo).first().scrollIntoViewIfNeeded().catch(() => {})
    await page.waitForTimeout(1500)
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
    errors,
    failed,
  }
  console.log(JSON.stringify({ name, found, snapshot, errors: errors.length, failed }))
  await page.close()
}
await browser.close()
writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`)
