# Presentation (directive 12)

The deck for the FairTech AI-11 pitch, owned by xray-landing. The directive is `var/directives/12-presentation.md`, and
the lead's scope is `var/directives/12-lead-scope.md`.
- Evidence comes only from `docs/presentation/evidence/<area>.md`. No number appears on a slide without its source.
- The Uzbek script, speaker notes, demo guide and Q&A live in `docs/presentation/`.

## Formats

The user's order (3 Dec 2026, relayed by the supervisor): the deck is in Uzbek (Latin script), and **the PDF is the
deliverable; no PPTX**.

| Deliverable | How it is made |
|---|---|
| Editable source | `deck/deck.html` + `deck/deck.css`: one `<section class="slide">` per slide at 1920 × 1080, plain HTML and CSS |
| PDF (the deliverable) | `tools/render.mjs`, Chrome through Playwright: vector text, fonts embedded, one 1920 × 1080 page per slide |
| PNG | The same script: every slide at 2× (3840 × 2160), for review |
| Web (optional) | `deck/deck.html?present` opened full screen: arrow keys move between slides; every slide is complete without motion |

## Art direction

**Idea: the evidence ledger.**
- The product turns fragmented observations into investigations, so the deck shows the same discipline. Every claim
  carries its proof line: a monospace citation naming the endpoint, snapshot, run or test it comes from.
- That line is the one recurring motif, and it is functional, not decorative.
- Compositions vary slide by slide: full-bleed product screens, oversized statements, one dominant chart, a cinematic
  Mezon frame, a minimal diagram.
- No cards everywhere, no bento grids, no glass, no gradients, no glow, no stock imagery.

**Typography.** There are two families, both already in the product, both under the SIL OFL 1.1 licence, with provenance in
`web/public/fonts/PROVENANCE.md`. Fonts are referenced from `web/public/fonts` and never copied without their licences.
- **Onest** (variable, 100–900): display and text.
  - Measured coverage: Uzbek Latin ʻ ʼ (U+02BB, U+02BC), Uzbek Cyrillic, and `tnum` tabular figures for every number.
  - Display sizes are set heavy and tight (800, −0.04 em).
  - Text is set at 400–500, never below 24 px on a 1920 slide.
- **JetBrains Mono**: the proof lines, provenance labels, endpoints, run ids and units in tables. Set in small caps
  style, with wide tracking.

**Colour.** Taken from the product tokens (`web/src/design-system/tokens.css`) and the FairTech site, which was inspected
on 3 Dec 2026: night #05152b and #040e2e, ice #74d8ff, cobalt #0755c9, peach #a9541f, gold #ffd479.
- Night `#06142B` dominates the opening, the terminal, the twin and the close.
- Paper `#F3F6FB` carries the analytical slides.

| Role | Light slide | Dark slide |
|---|---|---|
| Ink | `#0E1A2E` | `#F5F9FF` |
| Secondary ink | `#3A4A63` | `#A9B8CF` |
| Metadata | `#6B7C96` | `#7D8FAA` |
| Rules | `#C9D5E6` | `#22395E` |
| Ours, interaction (product cobalt) | `#1F4FD0` | `#74D8FF` (ice) |
| Attention, synthetic data | `#A9541F` (copper) | `#FFD479` (gold) |
| Price up / down (charts only) | `#00874F` / `#D12C3A` | `#3DD68C` / `#FF6B76` |

**Provenance encoding** (directive §9). The same in every chart and diagram, and never colour alone: the pattern and
the label also carry the class. The labels are the product's own (`DATA_CLASS_LABELS_UZ`).

| Class | Label | Mark |
|---|---|---|
| observed (public, authorized) | Kuzatilgan | solid fill |
| aggregated observations | Agregat kuzatuv | solid, lighter tint |
| estimated parameters | Baholangan | outline only |
| synthetic evaluation | Sintetik baholash | copper or gold diagonal hatching |
| simulation output | Simulyatsiya | dashed outline |

**State Emblem.** It is shown only as national context, never as a mark of a state service or of UZEX.
- It always carries its credit line: "Davlat gerbi tasviri: Wikimedia Commons, jamoat mulki."
- Permission is confirmed before any public deployment (`web/assets-src/emblem/SOURCE.md`).
- The product is never presented as a state or UZEX service.

**Mezon.** The actual model is rendered from the product (`web/src/features/mascot`), with a transparent background, at
2048 px or more. Mezon appears on three slides at most: the AI analyst, the transition into the investigation, and the
demo invitation.

## Working outline (v0, before the evidence files)

The investigation thread runs through every slide. The lead picks the example after the evidence lands; sugar is the
candidate.

| # | Purpose | Composition |
|---|---|---|
| 01 | Opening: competition intelligence for consumer prices | night, oversized title, emblem relief as context |
| 02 | The analyst's manual UZEX workflow (stakeholder context, no invented figures) | typographic chain on paper |
| 03 | Beyond monitoring: OBSERVE → UNDERSTAND → INVESTIGATE → SIMULATE → ACT | one line across the slide |
| 04 | Market intelligence terminal | full-bleed screenshot with callouts |
| 05 | Data foundation and provenance (real counts per class) | provenance bars |
| 06 | Cartel screening: rules, the guard, a common shock against a subset | one dominant worked-example chart |
| 07 | Market DNA (observed against estimated) | profile close-up |
| 08 | Investigation hypothesis engine (the major section) | evidence ledger: supports, contradicts, missing, next action |
| 09 | Market digital twin: structure and baseline against scenario | trajectories on night |
| 10 | Scientific validation: the metrics actually computed | large numbers with their method |
| 11 | AI analyst and Mezon | cinematic split |
| 12 | Differentiation and architecture | restrained matrix, minimal diagram |
| 13 | Live demo: QR code and URL | night, Mezon, QR code |

## Build

```sh
node presentation/tools/render.mjs [deck|plates]   # → exports/<name>/png/slide-NN.png (2×) and exports/<name>/<name>.pdf
```

- `render.mjs` and `mezon.mjs` use the Playwright already installed in `web/node_modules`.
- The QR code uses one tool the lead approved on 3 Dec 2026, installed in `presentation/tools` only and never in
  `web/` or `server/`. It is pinned exactly in `tools/package.json` and its lockfile, the release is more than two
  weeks old, and the transitive versions were resolved with `npm install --before=2026-11-19`. (`pptxgenjs` was
  approved too and then dropped when the user ruled out the PPTX.)

| Package | Version | Licence | Use |
|---|---|---|---|
| `qrcode` | 1.5.4 (5 Aug 2024) | MIT | `tools/qr.mjs`: the QR code, only from the URL the supervisor verified |

`tools/qr.mjs` then decodes its own PNG with Apple's Vision framework (`tools/qr-scan.swift`, an independent decoder)
and fails unless exactly one code reads exactly the URL. `swift presentation/tools/qr-scan.swift <slide.png>` checks a
rendered slide the same way.

```sh
cd presentation/tools && npm ci --ignore-scripts
```

## Assets

| File | What | How it was made |
|---|---|---|
| `assets/mezon/mezon-{idle,presenting,thinking}.png` | The product's Mezon, 2160 px, transparent | `tools/mezon.mjs` against a temporary dev server: the mascot lab's 3D rig with a 1440 px box at pixel ratio 1.5 |
| `assets/qr/demo-qr.{svg,png}` | The demo QR code for `https://xray.86-106-181-114.sslip.io` (verified live by the supervisor, 3 Dec 2026): night modules on white, error correction Q, four-module quiet zone | `node presentation/tools/qr.mjs <url>`; decoded back to the exact URL |
| `assets/emblem/emblem-relief-2048.webp` | The intro's final emblem relief, 2048 px, transparent | The intro's own `window.__intro.captureStill(2048)` at `/?intro=debug&t=4.4` (the method in `web/scripts/build-emblem-still.mjs`), converted to WebP. The geometry is the Commons SVG, unmodified (`web/assets-src/emblem/SOURCE.md`) |
