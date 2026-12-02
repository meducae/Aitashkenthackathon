import * as THREE from 'three'
import contour from './emblem-contour.json'

/**
 * The emblem as one physical object: a struck metal plate with the relief on both faces.
 *  - Faces: dense grids displaced by the height map (real parallax when rotating) and shaded by
 *    a normal map derived from the SVG; the coverage mask cuts the exact silhouette.
 *  - Edge: side walls extruded from the traced silhouette contour, visible when edge-on.
 * The back face is the front rotated 180° about Y, so the emblem reads correctly from behind.
 *
 * World units: the emblem is 1.0 tall at scale 1.
 */
export const EMBLEM_HEIGHT = 1
const FRAME: number = contour.texture.frame
/** Side length of the square the relief textures cover. */
export const PLANE_SIZE = EMBLEM_HEIGHT / FRAME
export const EMBLEM_ASPECT: number = contour.texture.emblemAspect
export const THICKNESS = 0.042
export const RELIEF_DEPTH = 0.026

/** Emblem image coordinates (0..1, y down) → object space on the front face. */
export function emblemToObject(x: number, y: number, out: THREE.Vector3) {
  const [w, h] = contour.texture.emblemPx
  const size = contour.texture.size
  const u = 0.5 + (x - 0.5) * (w / size)
  const v = 0.5 + (y - 0.5) * (h / size)
  return out.set((u - 0.5) * PLANE_SIZE, (0.5 - v) * PLANE_SIZE, THICKNESS / 2 + RELIEF_DEPTH * 0.6)
}

export interface EmblemTextures {
  relief: THREE.Texture
  normal: THREE.Texture
}

export interface EmblemUniforms {
  uCavityGain: { value: number }
  uCavityMin: { value: number }
  uRoughLow: { value: number }
  uRoughHigh: { value: number }
  uDispLod: { value: number }
  /** 1 = output relief height instead of shading (feeds the glyph pass). */
  uDataView: { value: number }
}

function createFaceMaterial(tex: EmblemTextures, uniforms: EmblemUniforms) {
  const mat = new THREE.MeshStandardMaterial({
    color: new THREE.Color(0xd2d0cb),
    metalness: 1,
    roughness: 0.3,
    normalMap: tex.normal,
    normalScale: new THREE.Vector2(1, 1),
    displacementMap: tex.relief,
    displacementScale: RELIEF_DEPTH,
    alphaMap: tex.relief, // three reads alphaMap.g, which holds the coverage mask
    alphaTest: 0.5,
    alphaToCoverage: true,
  })
  mat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms)
    // Displace from a slightly blurred height so the coarse grid follows the macro form only;
    // fine detail comes from the normal map.
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nuniform float uDispLod;')
      .replace(
        '#include <displacementmap_vertex>',
        `#ifdef USE_DISPLACEMENTMAP
          transformed += normalize( objectNormal ) * ( textureLod( displacementMap, vDisplacementMapUv, uDispLod ).x * displacementScale + displacementBias );
        #endif`,
      )
    shader.fragmentShader = shader.fragmentShader
      .replace(
        '#include <common>',
        '#include <common>\nuniform float uCavityGain;\nuniform float uCavityMin;\nuniform float uRoughLow;\nuniform float uRoughHigh;\nuniform float uDataView;',
      )
      .replace(
        '#include <roughnessmap_fragment>',
        `float reliefH = texture2D( alphaMap, vAlphaMapUv ).r;
        float reliefBroad = textureLod( alphaMap, vAlphaMapUv, 2.6 ).r;
        float cavity = clamp( ( reliefH - reliefBroad ) * uCavityGain + 0.5, 0.0, 1.0 );
        // Raised tops are burnished, the field is satin, grooves stay rough and dark.
        float roughnessFactor = mix( uRoughHigh, uRoughLow, smoothstep( 0.18, 0.9, reliefH ) );
        roughnessFactor = mix( roughnessFactor, uRoughHigh + 0.12, 1.0 - smoothstep( 0.2, 0.5, cavity ) );`,
      )
      .replace(
        '#include <aomap_fragment>',
        `float cavityAO = mix( uCavityMin, 1.0, smoothstep( 0.18, 0.62, cavity ) );
        reflectedLight.indirectDiffuse *= cavityAO;
        reflectedLight.indirectSpecular *= cavityAO;
        reflectedLight.directSpecular *= mix( 0.55, 1.0, cavityAO );`,
      )
      .replace(
        '#include <dithering_fragment>',
        `#include <dithering_fragment>
        if ( uDataView > 0.5 ) {
          // Data view: brightness = relief height, lightly modelled by a fixed view-space light.
          float lam = clamp( dot( normal, normalize( vec3( -0.35, 0.45, 0.82 ) ) ), 0.0, 1.0 );
          float d = mix( 0.05, 1.0, smoothstep( 0.03, 0.85, reliefH ) ) * mix( 0.5, 1.0, lam );
          gl_FragColor = vec4( vec3( d ), gl_FragColor.a );
        }`,
      )
  }
  return mat
}

/** Side walls along the silhouette, with smooth normals except at sharp corners. */
function createWallGeometry() {
  const positions: number[] = []
  const normals: number[] = []
  const zf = THICKNESS / 2
  const toWorld = ([u, v]: number[]) => new THREE.Vector2((u - 0.5) * PLANE_SIZE, (0.5 - v) * PLANE_SIZE)
  for (const polygon of contour.polygons) {
    for (const ringRaw of polygon) {
      const ring = ringRaw.map(toWorld)
      // Orient counter-clockwise so outward normals are (dy, -dx).
      let area = 0
      for (let i = 0; i < ring.length; i++) {
        const a = ring[i]
        const b = ring[(i + 1) % ring.length]
        area += a.x * b.y - b.x * a.y
      }
      if (area < 0) ring.reverse()
      const n = ring.length
      const segN = ring.map((a, i) => {
        const b = ring[(i + 1) % n]
        return new THREE.Vector2(b.y - a.y, -(b.x - a.x)).normalize()
      })
      for (let i = 0; i < n; i++) {
        const a = ring[i]
        const b = ring[(i + 1) % n]
        const sn = segN[i]
        const vertexNormal = (other: THREE.Vector2) => {
          const blended = sn.clone().add(other)
          return sn.dot(other) > 0.6 && blended.lengthSq() > 1e-6 ? blended.normalize() : sn.clone()
        }
        const na = vertexNormal(segN[(i - 1 + n) % n])
        const nb = vertexNormal(segN[(i + 1) % n])
        const quad = [
          [a, na, zf],
          [a, na, -zf],
          [b, nb, -zf],
          [a, na, zf],
          [b, nb, -zf],
          [b, nb, zf],
        ] as const
        for (const [p, nn, z] of quad) {
          positions.push(p.x, p.y, z)
          normals.push(nn.x, nn.y, 0)
        }
      }
    }
  }
  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3))
  geo.setAttribute('normal', new THREE.Float32BufferAttribute(normals, 3))
  return geo
}

export function createEmblem(tex: EmblemTextures, gridSegments: number) {
  const uniforms: EmblemUniforms = {
    uCavityGain: { value: 5.5 },
    uCavityMin: { value: 0.32 },
    uRoughLow: { value: 0.22 },
    uRoughHigh: { value: 0.44 },
    uDispLod: { value: 1.2 },
    uDataView: { value: 0 },
  }
  const faceGeo = new THREE.PlaneGeometry(PLANE_SIZE, PLANE_SIZE, gridSegments, gridSegments)
  const faceMat = createFaceMaterial(tex, uniforms)
  const front = new THREE.Mesh(faceGeo, faceMat)
  front.position.z = THICKNESS / 2
  const back = new THREE.Mesh(faceGeo, faceMat)
  back.rotation.y = Math.PI
  back.position.z = -THICKNESS / 2

  const wallGeo = createWallGeometry()
  const wallMat = new THREE.MeshStandardMaterial({ color: 0xc9c8c4, metalness: 1, roughness: 0.34 })
  const walls = new THREE.Mesh(wallGeo, wallMat)

  const group = new THREE.Group()
  group.add(front, back, walls)

  return {
    group,
    uniforms,
    dispose() {
      faceGeo.dispose()
      faceMat.dispose()
      wallGeo.dispose()
      wallMat.dispose()
    },
  }
}
