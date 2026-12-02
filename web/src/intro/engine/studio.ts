import * as THREE from 'three'

/**
 * A black product-photography studio for image-based lighting: dark room, a few HDR softboxes.
 * Rendered once into a PMREM so the metal relief gets controlled, believable reflections
 * without shipping an HDR file.
 */
export function createStudioEnvironment(renderer: THREE.WebGLRenderer) {
  const scene = new THREE.Scene()
  const disposables: { dispose(): void }[] = []
  const add = (geo: THREE.BufferGeometry, mat: THREE.Material) => {
    disposables.push(geo, mat)
    const mesh = new THREE.Mesh(geo, mat)
    scene.add(mesh)
    return mesh
  }

  add(new THREE.SphereGeometry(30, 32, 16), new THREE.MeshBasicMaterial({ color: 0x030304, side: THREE.BackSide }))

  const panel = (w: number, h: number, intensity: number, pos: THREE.Vector3Tuple, tint = 0xffffff) => {
    const mat = new THREE.MeshBasicMaterial({ color: new THREE.Color(tint).multiplyScalar(intensity), side: THREE.DoubleSide })
    const mesh = add(new THREE.PlaneGeometry(w, h), mat)
    mesh.position.set(...pos)
    mesh.lookAt(0, 0, 0)
  }

  panel(10, 6, 3.4, [-9, 7, 7]) // key softbox, upper left front
  panel(1.6, 14, 5.5, [10, 0.5, 4], 0xf2f6ff) // tall strip, right
  panel(16, 1.4, 4.2, [0, 11, -3]) // overhead strip, slightly behind
  panel(1.3, 12, 3.2, [-7, 1, -10], 0xeaf3ff) // rim strip behind left
  panel(6, 3, 1.1, [4, -7, 8], 0xfff4e8) // low warm bounce card
  panel(30, 30, 0.06, [0, -14, 0]) // floor
  panel(18, 12, 0.22, [0, 1.5, 16], 0xf4f6f8) // broad diffuser behind the camera: satin base tone

  const pmrem = new THREE.PMREMGenerator(renderer)
  const target = pmrem.fromScene(scene, 0.0)
  pmrem.dispose()
  for (const d of disposables) d.dispose()
  return target
}
