/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { MOTION_MS } from './motion'

const css = readFileSync(fileURLToPath(new URL('./tokens.css', import.meta.url)), 'utf8')

function rootValue(name: string): string | undefined {
  // The first declaration of the token is the :root one; reduced-motion blocks come later.
  const match = css.match(new RegExp(`--tz-motion-${name}:\\s*([0-9.]+)ms`))
  return match?.[1]
}

describe('motion tokens', () => {
  it('tokens.css and motion.ts declare the same durations', () => {
    for (const [name, ms] of Object.entries(MOTION_MS)) {
      expect(rootValue(name), `--tz-motion-${name}`).toBe(String(ms))
    }
  })

  it('every motion token is zeroed for reduced motion (OS setting and user setting)', () => {
    const media = css.slice(css.indexOf('@media (prefers-reduced-motion: reduce)'))
    const user = css.slice(css.indexOf(":root[data-reduced-motion='true']"))
    for (const name of Object.keys(MOTION_MS)) {
      expect(media).toMatch(new RegExp(`--tz-motion-${name}:\\s*0ms`))
      expect(user).toMatch(new RegExp(`--tz-motion-${name}:\\s*0ms`))
    }
  })

  it('durations follow the agreed scale', () => {
    expect(MOTION_MS).toEqual({ instant: 110, hover: 150, control: 180, panel: 240, layout: 300, chart: 400 })
  })
})
