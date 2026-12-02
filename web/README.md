# Narxlar skriningi: homepage and cinematic intro

Working-title homepage for a price-screening and competition-analysis prototype. Its hero opens
with a 7.4 s WebGL sequence built around the State Emblem of Uzbekistan. Each state of the
emblem is a stage of the product's pipeline, and a product layer beside it (under it on narrow
screens) shows what the platform does on a labelled sample (NAMUNA):

| t (s)     | Stage                  | Emblem                                                   | Product layer                                  |
|-----------|------------------------|----------------------------------------------------------|------------------------------------------------|
| 0–1.6     | 01 Milliy bozor        | Steel relief turns out of darkness under a raking light  | n/a                                            |
| 1.6       | glitch                 | Edge-on: redrawn as digits sampled from its relief       | n/a                                            |
| 1.6–2.7   | 02 Raqamlashtirish     | Digit emblem                                             | Observation rows stream into a ledger          |
| 2.7–3.75  | 03 Kuzatuv             | Scan line turns digits back to metal, locks anchors      | Each ledger row is checked as the scan passes  |
| 3.75      | glitch                 | Second edge-on: heat view                                | n/a                                            |
| 3.75–5.2  | 04 Anomaliya           | Three sellers linked; local glitch on that region        | Signal rows flagged; synchronised-change chart |
| 5.2–7.4   | 05 Tekshiruv navbati   | Resolves to metal and travels into the hero              | Review-queue card; hero copy reveals           |

The sample (`src/intro/sample.ts`) follows the detector rules on /metodologiya, and the on-screen
figures are computed from it (tests check the rules). Anchor codes (`OBS-xxxx`) are abstract
identifiers; their coordinates are live screen positions. Days are relative (`1-kun`…`7-kun`),
not calendar dates, so the sample cannot be read as a real recent week.

Panel layout (`computeLayout` in `src/intro/engine/panels.ts`, covered by `layout.test.ts`): beside the
emblem on wide screens, under it on tablets and phones, and left out on screens too short for
either (landscape phones), where the emblem sequence plays alone.

## Commands

```sh
npm run dev           # dev server
npm run build         # type check + production build
npm run typecheck     # tsc -b
npm run lint          # oxlint
npm test              # vitest (policy, timeline, anchors, React lifecycle)
npm run assets:emblem # regenerate relief/normal textures + contour from assets-src/emblem
```

## Intro behaviour

- **Plays** on the first visit, at most once per session and once per 24 h.
- **Never replays** on in-app navigation back to `/`.
- **Static final frame** (no animation) for `prefers-reduced-motion` and Save-Data (even with
  `?intro=replay`), returning visitors, and deep links such as `/#jarayon`.
- **Pre-rendered still** when WebGL2 is unavailable, a texture fails to load, or the GPU context is lost.
- **Load budget**: if the engine is not ready within 3.2 s the page is shown and the emblem appears
  in its final pose once loaded.
- **Skip**: button, Esc/Enter/Space/arrow keys, wheel or touch scroll (after a 0.4 s grace period
  for trackpad inertia), or Tab into the page. Skipping jumps to the final frame; if the skip
  button had focus, focus moves to the hero heading.
- URL overrides: `?intro=replay`, `?intro=off`, and (dev only) `?intro=debug&t=2.1`, which opens a
  scrubber and exposes `window.__intro` (`seek`, `play`, `stats()`, `captureStill()`).

## Layout

- `src/intro/IntroExperience.tsx`: lifecycle, policy, skip, fallbacks, hero reveal variables.
- `src/intro/timeline.ts`: the single authoritative timeline (pure, unit-tested).
- `src/intro/engine/`: lazy chunk with three.js; relief mesh, studio light, post pass (glyphs,
  scan, heat, glitch, grade), 2D HUD and product panels.
- `scripts/`: offline asset pipeline (sharp, d3-contour; dev dependencies only).
- `assets-src/emblem/SOURCE.md`: provenance of the emblem artwork and the legal note on its use.

The emblem is displayed as national context for an independent prototype. The footer states
that the product is not endorsed by, or a service of, any state body. Confirm permission to
display the State Emblem before public deployment (see `assets-src/emblem/SOURCE.md`).
