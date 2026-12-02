import * as THREE from 'three'

/**
 * Glyph atlas for the computational state. Mostly digits: the emblem is redrawn from numbers,
 * the way the product redraws a market from price observations. Glyphs are ordered by measured
 * ink coverage, so rendered luminance maps to visual density.
 */
const CANDIDATES = ['.', ':', '-', '=', '+', '1', '7', '4', '2', '3', '5', '9', '6', '0', '8']
const GLYPH_W = 32
const GLYPH_H = 48

export async function createGlyphAtlas(fontFamily: string) {
  const font = `500 ${Math.round(GLYPH_H * 0.74)}px ${fontFamily}`
  try {
    await document.fonts?.load(font, '0123456789')
  } catch {
    /* fall back to the system monospace face */
  }
  const canvas = document.createElement('canvas')
  canvas.width = GLYPH_W * CANDIDATES.length
  canvas.height = GLYPH_H
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  if (!ctx) throw new Error('2D canvas unavailable')
  ctx.font = font
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillStyle = '#fff'

  // Measure coverage per glyph, then draw again in density order.
  const coverage = CANDIDATES.map((ch) => {
    ctx.clearRect(0, 0, GLYPH_W, GLYPH_H)
    ctx.fillText(ch, GLYPH_W / 2, GLYPH_H / 2 + 1)
    const data = ctx.getImageData(0, 0, GLYPH_W, GLYPH_H).data
    let sum = 0
    for (let i = 3; i < data.length; i += 4) sum += data[i]
    return { ch, sum }
  })
  coverage.sort((a, b) => a.sum - b.sum)
  ctx.clearRect(0, 0, canvas.width, canvas.height)
  coverage.forEach(({ ch }, i) => ctx.fillText(ch, i * GLYPH_W + GLYPH_W / 2, GLYPH_H / 2 + 1))

  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.NoColorSpace
  texture.minFilter = THREE.LinearMipmapLinearFilter
  texture.magFilter = THREE.LinearFilter
  texture.generateMipmaps = true
  texture.needsUpdate = true
  return { texture, count: CANDIDATES.length, aspect: GLYPH_H / GLYPH_W }
}
