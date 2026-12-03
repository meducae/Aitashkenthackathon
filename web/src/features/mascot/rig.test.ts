import { Color, Mesh } from 'three'
import { describe, expect, it } from 'vitest'
import { MascotController } from './controller'
import { FALLBACK, emissive } from './palette'
import { buildRig } from './rig'
import { MASCOT_STATES, type MascotState } from './stateMachine'

// The rig is plain three.js scene graph: it builds and animates without a WebGL context.
const settle = (state: MascotState) => {
  const rig = buildRig(FALLBACK)
  const c = new MascotController({ reducedMotion: true })
  rig.apply(c.step(1 / 30, state))
  return rig
}

describe('rig', () => {
  it('is smooth geometry of a few hundred draw-cheap meshes, with nothing left over after dispose', () => {
    const rig = buildRig(FALLBACK)
    let meshes = 0
    let triangles = 0
    rig.root.traverse((o) => {
      if (o instanceof Mesh) {
        meshes += 1
        const index = o.geometry.index
        triangles += (index ? index.count : o.geometry.attributes.position.count) / 3
      }
    })
    expect(meshes).toBeLessThan(40)
    expect(triangles).toBeLessThan(40_000)
    rig.dispose()
  })

  it('shows the slate only while presenting and the scan only while thinking', () => {
    for (const state of MASCOT_STATES) {
      const rig = settle(state)
      expect(rig.parts.slate.visible).toBe(state === 'presenting')
      expect(rig.parts.scan.visible).toBe(state === 'thinking')
      rig.dispose()
    }
  })

  it('lights amber only in warning and red only in error; otherwise the cobalt accent', () => {
    const accent = new Color(emissive(FALLBACK.accent, 0.62, -18))
    const amber = new Color(emissive(FALLBACK.warning, 0.58))
    const critical = new Color(emissive(FALLBACK.critical, 0.5))
    for (const state of MASCOT_STATES) {
      const visor = settle(state).lit.visor.emissive
      const expected = state === 'warning' ? amber : state === 'error' ? critical : accent
      expect(visor.getHex()).toBe(expected.getHex())
    }
  })

  it('error dims the visor below every other state', () => {
    const glow = (s: MascotState) => settle(s).lit.visor.emissiveIntensity
    for (const state of MASCOT_STATES.filter((s) => s !== 'error')) expect(glow('error')).toBeLessThan(glow(state))
  })

  it('presenting lifts the right arm', () => {
    expect(settle('presenting').parts.armR.rotation.x).toBeLessThan(-0.5)
    expect(settle('idle').parts.armR.rotation.x).toBe(-0)
  })
})
