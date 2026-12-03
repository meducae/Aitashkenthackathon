// The demo QR code (directive 12 §29), only from the URL the supervisor verified live, then scanned back to prove it.
//
//   node presentation/tools/qr.mjs https://xray.86-106-181-114.sslip.io
//
// Writes assets/qr/demo-qr.svg (vector, for the deck) and assets/qr/demo-qr.png (1200 px, for checks): dark modules on
// white, error correction Q, a quiet zone of four modules. It then decodes the PNG with Apple's Vision framework
// (tools/qr-scan.swift, an independent decoder) and fails unless exactly one code decodes to exactly the URL.
import { execFileSync } from 'node:child_process'
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import QRCode from 'qrcode'

const here = dirname(fileURLToPath(import.meta.url))
const out = join(here, '..', 'assets', 'qr')
const url = process.argv[2]
if (!url || !/^https:\/\/[^\s]+$/.test(url)) throw new Error('usage: node presentation/tools/qr.mjs <verified https URL>')
mkdirSync(out, { recursive: true })

const options = { errorCorrectionLevel: 'Q', margin: 4, color: { dark: '#06142bff', light: '#ffffffff' } }
const svg = await QRCode.toString(url, { ...options, type: 'svg' })
writeFileSync(join(out, 'demo-qr.svg'), svg)
const png = join(out, 'demo-qr.png')
await QRCode.toFile(png, url, { ...options, width: 1200 })

const scanned = execFileSync('swift', [join(here, 'qr-scan.swift'), png], { encoding: 'utf8' })
const decoded = { values: scanned.split('\n').filter(Boolean) }
const ok = decoded.values?.length === 1 && decoded.values[0] === url
console.log(JSON.stringify({ url, svg: 'presentation/assets/qr/demo-qr.svg', png: 'presentation/assets/qr/demo-qr.png', decoded, ok }))
if (!ok) process.exit(1)
