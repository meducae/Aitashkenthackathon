/**
 * The emblem still for small placements (the workspace loading screen, the methodology header; decision 55): the intro's
 * final-frame still (public/emblem/emblem-still-1024.webp, made by build-emblem-still.mjs) scaled to 400 px, about
 * twice the largest size it is shown at, so a loading screen does not wait on the 1024 px original.
 *   node scripts/derive-splash-still.mjs
 */
import sharp from 'sharp'
const SRC = 'public/emblem/emblem-still-1024.webp'
const OUT = 'public/brand/emblem-still-400.webp'
const { mkdirSync } = await import('node:fs')
mkdirSync('public/brand', { recursive: true })
const info = await sharp(SRC).resize({ width: 400 }).webp({ quality: 82, alphaQuality: 90, effort: 6 }).toFile(OUT)
console.log(OUT, info.width, info.height, info.size)
