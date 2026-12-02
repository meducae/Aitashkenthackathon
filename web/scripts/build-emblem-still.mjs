/**
 * Converts the engine's final-frame capture into the WebGL-unavailable fallback still.
 *   1. Open /?intro=debug&t=4.4 in the dev server and save window.__intro.captureStill(1024) to a file.
 *   2. node scripts/build-emblem-still.mjs <capture-file> public/emblem/emblem-still-1024.webp
 */
import { readFileSync } from 'node:fs'
import sharp from 'sharp'
const raw = readFileSync(process.argv[2], 'utf8')
const m = raw.match(/data:image\/png;base64,([A-Za-z0-9+/=]+)/)
if (!m) throw new Error('no PNG data URL found')
const png = Buffer.from(m[1], 'base64')
const meta = await sharp(png).metadata()
const info = await sharp(png).webp({ quality: 86, alphaQuality: 90, effort: 6 }).toFile(process.argv[3])
console.log(meta.width, meta.height, meta.hasAlpha, info.size)
