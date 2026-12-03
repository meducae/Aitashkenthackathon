// The budget guard for Mezon's model (decision 74, f2-plan): the committed GLB built by scripts/build-mezon.mjs has the
// separate parts the engine needs, at most 15 000 triangles and 1.5 MB, and needs no decoder; the posters exist.
import { readFileSync, statSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

const DIR = resolve(__dirname, '../../../public/mezon')
const glb = readFileSync(resolve(DIR, 'mezon.glb'))

interface Gltf {
  nodes: { name?: string; mesh?: number }[]
  meshes: { primitives: { indices?: number; attributes: Record<string, number>; mode?: number }[] }[]
  accessors: { count: number }[]
  materials: { name?: string; alphaMode?: string }[]
  extensionsUsed?: string[]
  extensionsRequired?: string[]
  buffers: { uri?: string }[]
}

function parse(buffer: Buffer): Gltf {
  expect(buffer.readUInt32LE(0)).toBe(0x46546c67) // 'glTF'
  expect(buffer.readUInt32LE(4)).toBe(2)
  expect(buffer.readUInt32LE(8)).toBe(buffer.byteLength)
  const length = buffer.readUInt32LE(12)
  expect(buffer.readUInt32LE(16)).toBe(0x4e4f534a) // 'JSON'
  return JSON.parse(buffer.subarray(20, 20 + length).toString('utf8')) as Gltf
}

describe('mezon.glb', () => {
  const gltf = parse(glb)

  it('stays within the budget: 1.5 MB and 15 000 triangles', () => {
    expect(glb.byteLength).toBeLessThanOrEqual(1_500_000)
    let triangles = 0
    for (const mesh of gltf.meshes) {
      for (const primitive of mesh.primitives) {
        expect(primitive.mode ?? 4).toBe(4) // triangles
        const accessor = primitive.indices ?? primitive.attributes.POSITION!
        triangles += gltf.accessors[accessor]!.count / 3
      }
    }
    expect(triangles).toBeLessThanOrEqual(15_000)
  })

  it('has the body, the glass, the ring, two focus points, the price trace and the evidence point as separate meshes', () => {
    const meshOf = new Map(gltf.nodes.filter((n) => n.mesh !== undefined).map((n) => [n.name, n.mesh]))
    for (const name of ['body', 'glass', 'ring', 'focus_l', 'focus_r', 'trace', 'mark']) expect(meshOf.has(name), name).toBe(true)
    expect(new Set([meshOf.get('body'), meshOf.get('glass'), meshOf.get('ring')]).size).toBe(3)
    expect(gltf.materials.find((m) => m.name === 'smoked_glass')?.alphaMode).toBe('BLEND')
  })

  it('is self-contained and needs no decoder (no Draco, no KTX2, no external buffer)', () => {
    expect(gltf.extensionsRequired ?? []).toEqual([])
    expect(gltf.extensionsUsed ?? []).not.toContain('KHR_draco_mesh_compression')
    expect(gltf.extensionsUsed ?? []).not.toContain('KHR_texture_basisu')
    expect(gltf.buffers.every((b) => b.uri === undefined)).toBe(true)
  })

  it('has both posters, rendered from the model, and they are small', () => {
    for (const file of ['poster-kutish.webp', 'poster-dalil.webp']) {
      const bytes = statSync(resolve(DIR, file)).size
      expect(bytes).toBeGreaterThan(1000)
      expect(bytes).toBeLessThan(100_000)
    }
  })
})
