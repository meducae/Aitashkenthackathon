# The ASCII field behind the intro emblem

Directive 10 §02, §07 and §08; decision 57. Code: `web/src/intro/engine/asciiField.ts` (the shader chunk),
`composite.ts` (where it joins the stage colour), `timeline.ts` (`field`, `fieldTime`, `FIELD_LEVEL`, `fieldFlow`).

## Provenance and licence

Ported by hand from React Bits GradientASCII (`src/ts-default/Backgrounds/GradientASCII/GradientASCII.tsx` in
github.com/DavidHDev/react-bits at commit `9d9c687dc4f55b23539aa5417b703078047efa74`). The licence is MIT with the
Commons Clause: use inside our product is allowed, and the full notice is kept verbatim in the header of
`asciiField.ts`. The clause forbids redistributing the component itself, ported versions included. Serving it inside
the product's bundle is use. Publishing this repository with the port in it is a decision for the user: raise the
clause with them before any repository is made public. Nothing
from pro.reactbits.dev is used, and nothing was installed (no shadcn, no Tailwind).

**Taken:**
- the gradient noise and its domain warp;
- the eclipse shape, a dark disc with a corona of uneven reach;
- per-cell tone-to-glyph quantisation with its hash wobble and density thinning.

**Changed:**
- the disc is the emblem's projected bounds with a 14 % margin of negative space;
- the field is computed per cell inside the existing composite pass;
- it draws with the emblem's own digit atlas and cell grid, in the stage's steel ramp. The brightest cell is 6.9 %
  relative luminance in linear light, about 76/255 in sRGB, and most cells are dimmer.

**Left out:**
- its WebGL context, loop, and field, halo and blur passes;
- its colour ramp and default palette;
- its atlas, font and intro reveal;
- the cursor trail, scramble and click effects (`asciiField.test.ts` checks that none of those inputs exist).

## Phases

All four phases fit inside the existing timeline; nothing is added to the intro's 7.4 s.

| Phase | Time (s) | Field level | Pace |
|---|---|---|---|
| A, quiet | 0.15–1.2 | 0 → 0.12 | 0.35 |
| B, computational | 1.6 (first edge-on) – 2.7 (scan) | → 0.45, held through the scan | 1.0 |
| C, physical | 3.45 – 5.2 (resolve) | → 0.15 | → 0.25 |
| D, hand-over | 5.75 – 6.75 (travel) | → 0 | 0.25 |

The field's clock is the integral of its pace, so a change of pace never jumps the pattern. With the level at 0 the
frame is exactly as without the field. That covers the final frame, the static composition and the still.

**The sign-in rest (/kirish, the user's order of 2026-12-03 07:15).** `sampleRest` starts at the final frame exactly,
then fades the field in to 0.3 over 2.4 s at the quiet pace (0.35, `REST_FIELD`), below the computational 0.45, and
sways the emblem by at most 6° of yaw and 1.5° of pitch over the 16 s light period, eased in over its first half
(`REST_SWAY`; the fastest turn stays under 3°/s). The engine is the same one, at most 30 fps and paused when hidden or
off screen; reduced motion, Save-Data and no WebGL keep the still. After a sign-in the stage leaves with the field:
it fades, and from 1024 px narrows to the workspace rail's width and colour (`LoginPage.module.css`).

## Proof that the emblem is unchanged

- `rest.test.ts` hashes every frame of the sequence. Over the fields that existed before (every field except `field`
  and `fieldTime`), the digest equals the pin taken before decisions 55 and 57.
- In Chrome, comparing before and after (debug seek, 1440 and 390, at 0.5, 2.6, 4.4 and 5.6 s): none of the emblem's
  pixels changed (0.000 %, largest difference 0 of 255). Only 7–12 % of the empty stage's pixels changed. The final
  frame at 7.4 s is byte-identical.

## Performance (measured 2026-12-03)

Setup:
- Chrome on Apple M3 Pro (ANGLE Metal), device scale 2, the dev server on 5194, the whole sequence on `/`.
- Sources: the engine's own frame statistics, main-thread busy time (CDP `TaskDuration`) and GPU-process CPU (CDP
  `SystemInfo`).
- Three runs per width, with the machine shared (load average 25–30).

| | Frames | Mean / p95 frame time (ms) | Main thread | GPU-process CPU |
|---|---|---|---|---|
| 1440 × 900, before | 446, 446, 446 | 17.1–17.2 / 16.7–16.8 | 4.9–5.3 % | 10.3–11.7 % |
| 1440 × 900, after | 446, 431, 441 | 17.0–17.7 / 16.7–16.8 | 5.4–13.5 % | 10.9–13.3 % |
| 390 × 844, before | 446, 439, 446 | 16.8–17.7 / 16.7–16.8 | 4.9–6.1 % | 11.2–12.1 % |
| 390 × 844, after | 446, 446, 446 | 16.9 / 16.7–16.8 | 4.6–5.7 % | 10.6–11.2 % |

The sequence holds the display rate (p95 at 16.7–16.8 ms) before and after. The one high main-thread figure (13.5 %,
431 frames) came from a single run under load and did not repeat.

The field adds no GPU resources: no texture, render target, context or loop, only three uniforms. While the field is
above 0, every empty-stage pixel pays four noise evaluations and a few hashes. The atlas fetch happens only where a
glyph is present. At 0 the branch is skipped. GPU time itself is not measured,
since browsers do not expose timer queries; the GPU-process CPU is the proxy.

Unit tests check the timeline, the uniforms, the pass wiring and the licence. They cannot compile GLSL, so the shader
itself is checked in Chrome, as the rest of `composite.ts` is: no console errors at 1440, 768 and 390, and the pixel
comparison above.

## Lifecycle and fallbacks

- **Lifetime:** the field exists only inside the intro engine, so it is mounted while the intro runs and released with
  it.
- **Release, checked after the hand-over to /kirish:** both WebGL contexts the intro created are lost and their
  canvases have left the document. The sign-in emblem's context is the only live one.
- **Fallbacks:** reduced motion, Save-Data, no WebGL and `?intro=off` show the static composition or the still, where
  the field is 0, so nothing is drawn.
- **Weak graphics:** the engine's existing downgrade lowers the render resolution, and the field's cost scales with it.
