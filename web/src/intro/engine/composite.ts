import * as THREE from 'three'
import { asciiFieldChunk } from './asciiField'

/**
 * Single full-screen pass over the HDR scene render. Every representation change happens here,
 * driven by timeline uniforms, so all states share one render of one object:
 *   - glyphs: per-cell luminance of the live render picks a glyph from the density-ordered atlas
 *   - scan line: rows it has passed leave the glyph state (surveillance resolving the data)
 *   - analytical heat field: perceptual palette over the render's luminance
 *   - steel grade, vignette, grain
 *   - the ASCII field behind the emblem (asciiField.ts), added to the stage colour where the scene is empty
 *   - glitch bursts at every change of state: macro-block displacement, horizontal tears, channel
 *     split and posterised blocks; optionally confined to the flagged region (anomaly detected)
 * Tone mapping (ACES fit) and sRGB encoding are done here as well.
 */
const vertexShader = /* glsl */ `
in vec3 position;
out vec2 vUv;
void main() {
  vUv = position.xy * 0.5 + 0.5;
  gl_Position = vec4(position.xy, 0.0, 1.0);
}
`

const fragmentShader = /* glsl */ `
precision highp float;
uniform sampler2D tScene;
uniform sampler2D tData;
uniform sampler2D tGlyphs;
uniform vec2 uRes;
uniform float uTime;
uniform float uExposure;
uniform float uAsciiIn;
uniform float uScanY;
uniform float uScanIntensity;
uniform float uThermal;
uniform float uCool;
uniform float uGlitch;
uniform float uGlitchSeed;
uniform float uGlitchLocal;
uniform float uCellW;
uniform float uCellAspect;
uniform float uGlyphCount;
uniform float uGlyphLod;
uniform float uVignette;
uniform float uGrain;
uniform vec3 uBg;
uniform vec3 uScanColor;
uniform vec2 uHotA;
uniform vec2 uHotB;
uniform vec2 uHotC;
uniform float uHotAmount;
in vec2 vUv;
out vec4 outColor;

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
vec3 aces(vec3 x) {
  return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
}
float luma(vec3 c) { return dot(c, vec3(0.2126, 0.7152, 0.0722)); }
vec3 toSRGB(vec3 c) {
  c = clamp(c, 0.0, 1.0);
  return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}
vec4 sceneAt(vec2 uv) {
  vec4 s = texture(tScene, uv);
  return vec4(aces(s.rgb * uExposure), s.a);
}
// Perceptual heat palette (dark violet -> crimson -> amber -> bone), linear values.
vec3 heat(float x) {
  x = clamp(x, 0.0, 1.0) * 4.0;
  vec3 c0 = vec3(0.002, 0.002, 0.004);
  vec3 c1 = vec3(0.022, 0.012, 0.045);
  vec3 c2 = vec3(0.24, 0.022, 0.03);
  vec3 c3 = vec3(0.78, 0.26, 0.035);
  vec3 c4 = vec3(0.97, 0.88, 0.66);
  if (x < 1.0) return mix(c0, c1, x);
  if (x < 2.0) return mix(c1, c2, x - 1.0);
  if (x < 3.0) return mix(c2, c3, x - 2.0);
  return mix(c3, c4, x - 3.0);
}

// Signed distance to a triangle (Inigo Quilez).
float sdTriangle(vec2 p, vec2 p0, vec2 p1, vec2 p2) {
  vec2 e0 = p1 - p0, e1 = p2 - p1, e2 = p0 - p2;
  vec2 v0 = p - p0, v1 = p - p1, v2 = p - p2;
  // max() guards a degenerate triangle (two anchors projected onto one point).
  vec2 pq0 = v0 - e0 * clamp(dot(v0, e0) / max(dot(e0, e0), 1e-8), 0.0, 1.0);
  vec2 pq1 = v1 - e1 * clamp(dot(v1, e1) / max(dot(e1, e1), 1e-8), 0.0, 1.0);
  vec2 pq2 = v2 - e2 * clamp(dot(v2, e2) / max(dot(e2, e2), 1e-8), 0.0, 1.0);
  float s = sign(e0.x * e2.y - e0.y * e2.x);
  vec2 d = min(min(vec2(dot(pq0, pq0), s * (v0.x * e0.y - v0.y * e0.x)),
                   vec2(dot(pq1, pq1), s * (v1.x * e1.y - v1.y * e1.x))),
                   vec2(dot(pq2, pq2), s * (v2.x * e2.y - v2.y * e2.x)));
  return -sqrt(d.x) * sign(d.y);
}

${asciiFieldChunk}

void main() {
  float rowTop = 1.0 - vUv.y; // 0 at the top of the screen
  vec2 asp = vec2(uRes.x / uRes.y, 1.0);
  float dTri = sdTriangle(vUv * asp, uHotA * asp, uHotB * asp, uHotC * asp);

  // Glitch: the decoder stutters at every change of state. Everything below samples through the
  // displaced coordinate, so glyphs, heat and scan line break up together with the metal.
  vec2 uv = vUv;
  float g = 0.0;     // local glitch strength
  float hit = 0.0;   // 1 inside a displaced block or tear
  if (uGlitch > 0.0) {
    float near = 1.0 - smoothstep(0.0, 0.2, dTri);
    g = uGlitch * mix(1.0, near, uGlitchLocal);
    // Macro-blocks jump sideways; block size changes from burst frame to burst frame.
    vec2 grid = mix(vec2(9.0, 20.0), vec2(28.0, 54.0), hash(vec2(uGlitchSeed, 2.0)));
    vec2 blk = floor(vec2(vUv.x * grid.x, rowTop * grid.y));
    float blockHit = step(1.0 - 0.3 * g, hash(blk + uGlitchSeed * 1.73));
    uv += blockHit * vec2(hash(blk + uGlitchSeed + 7.1) - 0.5, (hash(blk + uGlitchSeed + 3.3) - 0.5) * 0.1) * 0.15 * g;
    // Thin horizontal tears across the frame.
    float band = floor(rowTop * 96.0);
    float tear = step(1.0 - 0.2 * g, hash(vec2(band, uGlitchSeed + 9.0)));
    uv.x += tear * (hash(vec2(band * 1.7, uGlitchSeed + 3.0)) - 0.5) * 0.11 * g;
    // Whole-frame vertical hop on the strongest frames.
    uv.y += step(0.75, g) * (hash(vec2(uGlitchSeed, 5.0)) - 0.5) * 0.012;
    hit = max(blockHit, tear);
  }
  vec2 frag = uv * uRes;
  float ca = (0.0025 + 0.011 * hit) * g;
  vec4 s = sceneAt(uv);
  vec3 col = vec3(sceneAt(uv + vec2(ca, 0.0)).r, s.g, sceneAt(uv - vec2(ca, 0.0)).b);
  float alpha = s.a;
  float L = luma(col) / max(alpha, 1e-3);

  // Steel grade: cool duotone of the physical render.
  vec3 steel = mix(vec3(0.0015, 0.008, 0.014), vec3(0.62, 0.84, 0.98), pow(smoothstep(0.02, 0.9, L), 1.35)) * alpha;
  col = mix(col, steel, uCool);
  // Analytical heat field.
  // Heat concentrates on the flagged pattern: the region spanned by the three linked anchors.
  float hot = 1.0 - smoothstep(-0.02, 0.17, dTri);
  float heatL = L * mix(1.0, mix(0.32, 2.1, hot), uHotAmount) + hot * uHotAmount * 0.16;
  col = mix(col, heat(smoothstep(0.015, 0.62, heatL)) * alpha, uThermal);

  // Glyph representation.
  vec2 cellSize = vec2(uCellW, uCellW * uCellAspect);
  vec2 cell = floor(frag / cellSize);
  vec2 cellUv = (cell + 0.5) * cellSize / uRes;
  float cellRow = 1.0 - cellUv.y;
  float jitter = hash(vec2(cell.y, 11.0)) * 0.035;
  float inGlyphs = step(cellRow + jitter, uAsciiIn) * step(uScanY, cellRow - jitter * 0.6);
  if (inGlyphs > 0.0) {
    // Density comes from the data view (relief height), so the emblem's structure survives.
    vec2 o = cellSize * 0.25 / uRes;
    // Explicit LOD: implicit derivatives are undefined inside this non-uniform branch.
    vec4 a = 0.25 * (textureLod(tData, cellUv + vec2(-o.x, -o.y), 0.0) + textureLod(tData, cellUv + vec2(o.x, -o.y), 0.0) +
                     textureLod(tData, cellUv + vec2(-o.x, o.y), 0.0) + textureLod(tData, cellUv + vec2(o.x, o.y), 0.0));
    float l = smoothstep(0.04, 0.95, a.r / max(a.a, 0.05));
    float present = smoothstep(0.08, 0.35, a.a);
    float idx = min(floor(pow(l, 1.15) * uGlyphCount), uGlyphCount - 1.0);
    vec2 local = fract(frag / cellSize);
    vec2 guv = vec2((idx + clamp(local.x, 0.04, 0.96)) / uGlyphCount, local.y);
    float g = textureLod(tGlyphs, guv, uGlyphLod).r;
    vec3 ink = mix(vec3(0.16, 0.165, 0.17), vec3(0.93, 0.92, 0.88), smoothstep(0.0, 0.85, l));
    col = ink * g * present;
    alpha = g * present;
  }

  // Scan line: thin and exact, brighter where it reads the object; a short wake above it.
  if (uScanIntensity > 0.0) {
    float px = (rowTop - uScanY) * uRes.y;
    float line = exp(-px * px / 2.0);
    float wake = px < 0.0 ? exp(px / (uRes.y * 0.045)) : 0.0;
    float onObject = smoothstep(0.02, 0.4, s.a);
    vec3 add = uScanColor * (line * (0.22 + 0.9 * onObject) + wake * 0.07 * onObject);
    col += add * uScanIntensity;
    alpha = max(alpha, line * 0.3 * uScanIntensity);
  }

  // Glitched blocks: posterised, cold-shifted, with a faint row of dead pixels at their edge.
  if (hit > 0.0) {
    vec3 poster = floor(col * 7.0 + 0.5) / 7.0;
    col = mix(col, poster * vec3(0.7, 1.02, 1.12), 0.6 * hit * g);
    float dead = step(0.92, hash(vec2(floor(frag.x / 3.0), floor(frag.y / 2.0) + uGlitchSeed)));
    col += uScanColor * dead * 0.05 * hit * g * step(0.05, alpha);
  }

  // Background: page colour, optional vignette (only during the intro so the hero edge stays exact).
  vec2 q = vUv - 0.5;
  q.x *= uRes.x / uRes.y;
  float vig = 1.0 - uVignette * smoothstep(0.35, 1.25, length(q));
  // The ASCII field joins the stage colour, so it shows only where the scene is empty; at uField 0 nothing changes.
  vec3 bg = uBg;
  if (uField > 0.0) bg += asciiField(frag, cellSize);
  vec3 outc = bg * vig * (1.0 - clamp(alpha, 0.0, 1.0)) + col;

  vec3 srgb = toSRGB(outc);
  srgb += (hash(frag + fract(uTime) * 61.0) - 0.5) * uGrain;
  outColor = vec4(srgb, 1.0);
}
`

export function createComposite(
  sceneTexture: THREE.Texture,
  dataTexture: THREE.Texture,
  glyphs: THREE.Texture,
  glyphCount: number,
  glyphAspect: number,
) {
  const bg = new THREE.Color(0x060708).convertSRGBToLinear()
  const scanColor = new THREE.Color(0xd8f1ff).convertSRGBToLinear()
  const material = new THREE.RawShaderMaterial({
    glslVersion: THREE.GLSL3,
    vertexShader,
    fragmentShader,
    depthTest: false,
    depthWrite: false,
    uniforms: {
      tScene: { value: sceneTexture },
      tData: { value: dataTexture },
      tGlyphs: { value: glyphs },
      uRes: { value: new THREE.Vector2(1, 1) },
      uTime: { value: 0 },
      uExposure: { value: 1 },
      uAsciiIn: { value: 0 },
      uScanY: { value: -1 },
      uScanIntensity: { value: 0 },
      uThermal: { value: 0 },
      uCool: { value: 0 },
      uGlitch: { value: 0 },
      uGlitchSeed: { value: 0 },
      uGlitchLocal: { value: 0 },
      uCellW: { value: 14 },
      uCellAspect: { value: glyphAspect },
      uGlyphCount: { value: glyphCount },
      uGlyphLod: { value: 1 },
      uVignette: { value: 0 },
      uGrain: { value: 0.012 },
      uBg: { value: new THREE.Vector3(bg.r, bg.g, bg.b) },
      uField: { value: 0 },
      uFieldTime: { value: 0 },
      uFieldDisc: { value: new THREE.Vector3(0, 0, 1) },
      uScanColor: { value: new THREE.Vector3(scanColor.r, scanColor.g, scanColor.b) },
      uHotA: { value: new THREE.Vector2(0.5, 0.5) },
      uHotB: { value: new THREE.Vector2(0.5, 0.5) },
      uHotC: { value: new THREE.Vector2(0.5, 0.5) },
      uHotAmount: { value: 0 },
    },
  })
  // One oversized triangle covers the screen.
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute([-1, -1, 0, 3, -1, 0, -1, 3, 0], 3))
  const mesh = new THREE.Mesh(geometry, material)
  mesh.frustumCulled = false
  const scene = new THREE.Scene()
  scene.add(mesh)
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1)
  return {
    scene,
    camera,
    uniforms: material.uniforms,
    dispose() {
      geometry.dispose()
      material.dispose()
    },
  }
}
