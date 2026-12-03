import { Color, InstancedMesh, Mesh } from 'three'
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
  it('is voxels: unit cubes instanced per part, a few dozen draw calls', () => {
    const rig = buildRig(FALLBACK)
    let cubes = 0
    rig.root.traverse((o) => {
      if (o instanceof InstancedMesh) cubes += o.count
    })
    expect(cubes).toBeGreaterThan(200)
    expect(rig.drawCalls).toBeLessThan(40)
    rig.dispose()
  })

  it('shows the slate only while presenting', () => {
    for (const state of MASCOT_STATES) {
      const rig = settle(state)
      expect(rig.parts.slate.visible).toBe(state === 'presenting')
      rig.dispose()
    }
  })

  it('lights amber only in warning and red only in error; otherwise the cobalt accent', () => {
    const accent = new Color(emissive(FALLBACK.accent, 0.62, -18))
    const amber = new Color(emissive(FALLBACK.warning, 0.58))
    const critical = new Color(emissive(FALLBACK.critical, 0.5))
    for (const state of MASCOT_STATES) {
      const mouth = settle(state).lit.mouth.emissive
      const expected = state === 'warning' ? amber : state === 'error' ? critical : accent
      expect(mouth.getHex()).toBe(expected.getHex())
    }
  })

  it('error dims the lights below every other state and lowers the lids', () => {
    const glow = (s: MascotState) => settle(s).lit.antenna.emissiveIntensity
    for (const state of MASCOT_STATES.filter((s) => s !== 'error')) expect(glow('error')).toBeLessThan(glow(state))
    expect(settle('error').parts.lidL.visible).toBe(true)
    expect(settle('idle').parts.lidL.visible).toBe(false)
  })

  it('presenting lifts the right arm', () => {
    expect(settle('presenting').parts.armR.rotation.x).toBeLessThan(-0.5)
    expect(settle('idle').parts.armR.rotation.x).toBe(-0)
  })

  it('has eyes with pupils on the face screen', () => {
    const rig = settle('idle')
    expect(rig.parts.pupilL).toBeInstanceOf(Mesh)
    expect(rig.parts.pupilR.position.x).toBeGreaterThan(rig.parts.pupilL.position.x)
    rig.dispose()
  })
})
