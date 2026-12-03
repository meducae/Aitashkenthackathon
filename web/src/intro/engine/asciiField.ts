import { FIELD_LEVEL } from '../timeline'

/**
 * The ASCII field behind the emblem (directive 10 §02, decision 57): a GLSL chunk of the intro's composite pass, which
 * adds it to the stage colour wherever the scene is empty. It draws in the emblem's own cell grid with the emblem's own
 * digit atlas (glyphs.ts), so foreground and background read as one system, and in the stage's own steel ramp, at most
 * 6.9 % relative luminance in linear light. Its strength and pace come from the timeline (IntroFrame.field, IntroFrame.fieldTime); at 0
 * the frame is exactly as without it.
 *
 * Ported by hand from React Bits GradientASCII (https://reactbits.dev/backgrounds/gradient-ascii; source
 * github.com/DavidHDev/react-bits, src/ts-default/Backgrounds/GradientASCII/GradientASCII.tsx at commit
 * 9d9c687dc4f55b23539aa5417b703078047efa74). Taken: the gradient noise and its domain warp, the eclipse shape (a dark
 * disc with a corona of uneven reach) and the per-cell tone-to-glyph quantisation with its hash wobble and density
 * thinning. Changed: the disc is the emblem's projected bounds with a margin of negative space, and the field is
 * computed per cell inside one existing pass. Left out: its own WebGL context and loop, the field, halo and blur
 * passes, the colour ramp and its default palette, its glyph atlas and font, the intro reveal, and the cursor trail,
 * scramble and click effects (none of those inputs exist here).
 *
 * React Bits licence, kept whole and verbatim with the ported code as it requires (LICENSE.md at that commit):
 *
 *   MIT + Commons Clause License Condition v1.0
 *
 *   Copyright (c) 2026 David Haz
 *
 *   Permission is hereby granted, free of charge, to any person obtaining a copy
 *   of this software and associated documentation files (the "Software"), to deal
 *   in the Software without restriction, including without limitation the rights
 *   to use, copy, modify, merge, publish, and distribute the Software **as part of an application, website, or product**, subject to the following conditions:
 *
 *   The above copyright notice and this permission notice shall be included in all
 *   copies or substantial portions of the Software.
 *
 *   ## Commons Clause Restriction
 *
 *   You may use this Software, including for any commercial purpose, **so long as you do not sell, sublicense, or redistribute the components themselves-whether alone, in a bundle, or as a ported version.**
 *
 *   The same restriction covers the React Bits tools (Background Studio, Texture Lab, Shape Magic, Center Stage, Sound Lab and any tools added later) and the sounds in the sound library. **You may not sell, sublicense, or redistribute the tools or the sounds themselves, or offer the tools or a substantially similar copy of them as a hosted service-whether alone, in a bundle, or as a ported version.**
 *
 *   What you make with the tools is yours to use. You can use exported code, images, videos, and audio files in any personal or commercial application, website, or product, including paid ones. **You may not sell or redistribute the exports on their own, either individually or as the product itself, such as a sound, texture, background, or template pack.**
 *
 *   ## No Warranty
 *
 *   THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 *   IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 *   FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 *   AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 *   LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 *   OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 *   SOFTWARE.
 */

/** Uniforms the chunk reads, besides the composite's own (tGlyphs, uRes, uGlyphCount, uGlyphLod). */
export const FIELD_UNIFORMS = ['uField', 'uFieldTime', 'uFieldDisc'] as const

/** The disc's margin over the emblem's half-extent: the negative space between the emblem and the corona. */
export const FIELD_MARGIN = 1.14

export const asciiFieldChunk = /* glsl */ `
uniform float uField;      // visibility, 0..1 (IntroFrame.field)
uniform float uFieldTime;  // the field's own clock in seconds (IntroFrame.fieldTime)
uniform vec3 uFieldDisc;   // the emblem's centre (render pixels, y up) and half-extent (render pixels)

vec2 fieldHash22(vec2 p) {
  vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.103, 0.0973));
  q += dot(q, q.yzx + 33.33);
  return fract((q.xx + q.yz) * q.zy) * 2.0 - 1.0;
}

float fieldHash12(vec2 p) {
  vec3 q = fract(vec3(p.xyx) * 0.1031);
  q += dot(q, q.yzx + 33.33);
  return fract((q.x + q.y) * q.z);
}

// Gradient noise, quintic fade, in 0..1.
float fieldNoise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
  float a = dot(fieldHash22(i), f);
  float b = dot(fieldHash22(i + vec2(1.0, 0.0)), f - vec2(1.0, 0.0));
  float c = dot(fieldHash22(i + vec2(0.0, 1.0)), f - vec2(0.0, 1.0));
  float d = dot(fieldHash22(i + vec2(1.0, 1.0)), f - vec2(1.0, 1.0));
  return 0.5 + 0.5 * mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

// The field's colour (linear) for the cell under frag; zero where uField is 0.
vec3 asciiField(vec2 frag, vec2 cellSize) {
  vec2 cell = floor(frag / cellSize);
  vec2 centre = (cell + 0.5) * cellSize;
  float time = uFieldTime;

  // Eclipse: distance from the emblem in units of its half-extent, warped a little by noise.
  vec2 p = (centre - uFieldDisc.xy) / max(uFieldDisc.z, 1.0);
  vec2 warp = vec2(fieldNoise(p * 1.6 + vec2(0.0, time * 0.3)), fieldNoise(p * 1.6 + vec2(4.3, -time * 0.24))) - 0.5;
  p += warp * 0.08;
  float angle = atan(p.y, p.x + 1e-5);
  float rays = fieldNoise(vec2(cos(angle), sin(angle)) * 2.2 + time * 0.08) * 0.8 + 0.6;
  float d = length(p) - ${FIELD_MARGIN.toFixed(2)};
  float corona = smoothstep(-0.02, 0.08, d) * exp(-max(d, 0.0) / (0.34 * rays));

  // A sparse quiet field over the rest of the stage, kept out of the disc too.
  float ambient = 0.16 * smoothstep(0.66, 0.9, fieldNoise(centre / uRes.y * 3.2 + vec2(time * 0.05, -time * 0.03)));
  float value = max(corona, ambient * smoothstep(0.0, 0.25, d));

  // Tone to glyph: the atlas is ordered by ink coverage, so a denser glyph reads as a brighter cell.
  float level = fieldHash12(cell * 1.73 + 4.1);
  float tick = floor(time * 9.0 + level * 9.0);
  float wobble = (fieldHash12(cell * 2.31 + tick * 17.7) - 0.5) * 0.12 + (level - 0.5) * 0.1;
  float tone = clamp(pow(value, 0.75) + wobble, 0.0, 1.0);
  float present = step(fieldHash12(cell + 7.31), 0.6 * mix(1.0, 0.3 + tone * 1.1, 0.55)) * smoothstep(0.07, 0.18, value);
  if (present <= 0.0) return vec3(0.0);
  float idx = min(floor(tone * (uGlyphCount - 1.0) + 0.5), uGlyphCount - 1.0);
  vec2 local = fract(frag / cellSize);
  float g = textureLod(tGlyphs, vec2((idx + clamp(local.x, 0.04, 0.96)) / uGlyphCount, local.y), uGlyphLod).r;

  // The stage's steel ramp, held low: at full strength the brightest cell, stage colour included, is 6.9 % relative
  // luminance in linear light (about 76/255 in sRGB); most cells are dimmer by their level and glyph coverage.
  vec3 ink = mix(vec3(0.0015, 0.008, 0.014), vec3(0.62, 0.84, 0.98), 0.02 + 0.055 * tone);
  return ink * g * present * (0.35 + 0.65 * level) * uField / ${FIELD_LEVEL.computational.toFixed(2)};
}
`
