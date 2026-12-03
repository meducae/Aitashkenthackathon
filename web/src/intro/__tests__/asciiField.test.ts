import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { FIELD_UNIFORMS, asciiFieldChunk } from '../engine/asciiField'
import { createComposite } from '../engine/composite'

const source = readFileSync(fileURLToPath(new URL('../engine/asciiField.ts', import.meta.url)), 'utf8')
const composite = () => createComposite(new THREE.Texture(), new THREE.Texture(), new THREE.Texture(), 15, 1.5)

describe('the ASCII field shader (decision 57)', () => {
  it('has no cursor, trail, scramble or click inputs: the intro takes no pointer effects', () => {
    expect(asciiFieldChunk).not.toMatch(/uTrail|uClick|uMouse|uPointer|uRadius|scramble/i)
    const declared = [...asciiFieldChunk.matchAll(/uniform\s+\w+\s+(\w+)/g)].map((m) => m[1])
    expect(declared).toEqual([...FIELD_UNIFORMS])
  })

  it('is part of the one composite pass, starts off, and leaves the frame untouched at 0', () => {
    const c = composite()
    const fragment = (c.scene.children[0] as THREE.Mesh<THREE.BufferGeometry, THREE.RawShaderMaterial>).material.fragmentShader
    expect(fragment).toContain('vec3 asciiField(vec2 frag, vec2 cellSize)')
    expect(fragment).toMatch(/if \(uField > 0\.0\) bg \+= asciiField\(frag, cellSize\);/)
    expect(fragment).toMatch(/vec3 outc = bg \* vig \* \(1\.0 - clamp\(alpha, 0\.0, 1\.0\)\) \+ col;/) // only where the scene is empty
    for (const name of FIELD_UNIFORMS) expect(c.uniforms[name]).toBeDefined()
    expect(c.uniforms.uField.value).toBe(0)
    c.dispose()
  })

  it('uses the emblem glyph atlas and cell grid, adding no texture or render target of its own', () => {
    expect(asciiFieldChunk).toContain('textureLod(tGlyphs')
    expect(asciiFieldChunk).not.toMatch(/uniform\s+sampler2D/)
    expect(source).not.toMatch(/new THREE\.|WebGLRenderTarget|createTexture|getContext/)
  })

  it('keeps the React Bits notice and names the commit it was ported from', () => {
    expect(source).toContain('MIT + Commons Clause License Condition v1.0')
    expect(source).toContain('Copyright (c) 2026 David Haz')
    expect(source).toContain('9d9c687dc4f55b23539aa5417b703078047efa74')
    // The whole notice, not just its first clause: the restriction, the tools and exports clauses and the warranty.
    for (const part of ['## Commons Clause Restriction', 'or as a ported version.**', 'as a hosted service', 'You may not sell or redistribute the exports', '## No Warranty', 'SOFTWARE.']) {
      expect(source).toContain(part)
    }
  })
})
