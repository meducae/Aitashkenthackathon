# Mezon, the AI analyst mascot

Name confirmed by the user on 2026-12-03 ("maskot nomi Mezon bo'lsin"). Decisions 30 and 31 (`docs/directives/README.md`),
directive 08 `<3d_mascot_requirement>` and directive 09 §15 apply. Code: `web/src/features/mascot/`.

## The optical instrument (decision 74, directive 12 §4)

Decision 74 gives Mezon a new form: a **small optical instrument** that helps check a price. The name stays. Code:
`web/src/features/mezon/`. The user's order of 4 December 2026 adds two requirements: the instrument must read as this
project's price screening, and it must move with the quality of the team's earlier mascot, KUBI in UZEX-final. KUBI
was the reference for the motion only; none of its code or assets was copied. The voxel robot described in the sections after this one remains only until its last
hosts have switched (analyst, and the simulator guide, which simweb removes). After that it is deleted, together with
those sections.

**Form.** A glazed white body (a rounded box) with a smoked glass visor on the front.
- Under the glass are two cobalt focus points, and below them a cobalt price trace: a quiet series, one sudden step up
  (the kind of move a signal flags), then a plateau.
- A cobalt half-ring passes along the right side. It carries a measuring scale of nine ticks, the middle one longer
  («Mezon» means measure).
- In Dalil tayyor the trace dims and one bright evidence point lights at the top of the step.
- The model has no text and no numbers.

The parts are separate meshes:

| Node | Material | Role |
|---|---|---|
| `body` | `glaze`: white, clearcoat | the shell |
| `glass` | `smoked_glass`: ink, alpha blend | the visor; it clears in Dalil tayyor |
| `focus_l`, `focus_r` | `focus`: cobalt, emissive | the two focus points; they look along the trace and lock on |
| `trace` | `trace`: cobalt, emissive | the price line under the glass |
| `mark` | `mark`: cobalt, emissive | the evidence point at the top of the step, shown only in Dalil tayyor |
| `ring` | `cobalt`: clearcoat | the focus ring with its scale; it turns about the optical axis in Tanlash |

The focus points, the trace and the mark are drawn after the glass, the way a lit line shows through smoked acrylic.

Seen from the side, the visor stands out from the body and the ring stands clear of it, so the depth shows.

**Files.**
- `web/public/mezon/mezon.glb`, the model, is served from the same origin, with no CDN and no decoder.
- `poster-kutish.webp` and `poster-dalil.webp` are the smoked-lens and clear-lens posters.

**Build.** Run from `web/`, and rerun both scripts after a change to the design tokens:
- `node scripts/build-mezon.mjs` builds the model in plain three.js and exports it with three's `GLTFExporter`, so no
  new dependency is needed.
  - The shape's numbers live in `src/features/mezon/shape.ts`, which the script imports (Node strips the types). The
    motion uses the same module, so the focus points look exactly where the trace is.
  - Colours come from the tokens `--tz-color-surface`, `--tz-color-primary` and `--tz-color-ink`.
  - The script fails if the model breaks the budget.
  - The same inputs give the same bytes.
- `node scripts/build-mezon-posters.mjs <dev-server-url>` renders the posters.
  - It uses the runtime engine itself, through the lab's still mode, in Chrome with SwiftShader.
  - It writes 400 px WebP, twice the largest box.
  - Its output also reproduces byte for byte.

| File | Size | sha256 |
|---|---|---|
| `mezon.glb` | 223 380 bytes, 11 180 triangles (budget 1.5 MB and 15 000) | `07a1ee3d9322393fedba3a956b93c4bee431ec4e3a4e9e9c4a2b5e6a8998c8b2` |
| `poster-kutish.webp` | 12 062 bytes | `b47a741bed6e81b48d5a8f036d00f92b42d661c5351e72195603d2f561c54c7a` |
| `poster-dalil.webp` | 10 758 bytes | `47237e0e3514ad343acbbf4eea845a9aff92858ac27982f20028483389c1484d` |

**API.**

```tsx
import { Mezon, type MezonState } from '../mezon'
<Mezon state={'kutish' | 'tanlash' | 'dalil_tayyor'} onOpenEvidence={…} selectionKey={…} size="compact" | "md" | "lg" />
```

| State | Motion (`motion.ts`) | The host sets it |
|---|---|---|
| Kutish | A breath, then the focus points scan the trace once, left to right, and blink. Rest by about 3.4 s | at the start, while loading, after an error, an empty result or a refusal |
| Tanlash | Held. The ring winds back, the body leans back and the points widen. Then one turn with overshoot, the body thrown forward, and the points lock on. A new `selectionKey` repeats it | when a district, signal or block is chosen |
| Dalil tayyor | The lens clears with a short cobalt pulse, the evidence point pops on, and the points turn to it. «Dalilni ochish» then fades in beside the model | only after real data has loaded, never on an error or an empty result |

**Motion craft** (`motion.ts`, pure and tested).
- Every pose value is a damped spring (stiffness and damping ratio) stepped at 240 Hz. Below critical damping, a
  spring overshoots and settles.
- **Anticipation:** velocity kicks before a move. The ring winds back before its turn, and the body leans back
  before it is thrown forward.
- **Secondary motion:** the body squashes and stretches (keeping its volume) and leans as the ring moves.
- **Eyes:** the focus points look along the trace, lock on (smaller and closer), and blink.
- **Timed curves:** the breath, the blink and the pulse.
- **Endings:** each state's events and springs end, and the motion reports `busy() === false`. The engine then stops
  drawing.
- **Long gaps:** after more than 600 ms (off screen, a hidden tab), the motion jumps to where it would be instead of
  simulating the gap.
- **Still pose:** under reduced motion the still pose is each state's rest pose. The posters are those poses.

- **The button.** «Dalilni ochish» is the design system's `Button`.
  - It is keyboard-operable and never takes focus by itself.
  - It works the same over the poster.
  - Without `onOpenEvidence` there is no button.
- **Accessibility.** The model is decorative (`aria-hidden`). A visually hidden `role="status"` says «Dalil tayyor».
- **Sizes.** The model's box is 64 px (`compact`, for a header row), 120 px (`md`) or 200 px (`lg`).
- **Hosts (agreed 2026-12-03).** Mezon is never placed over a map, chart or table:
  - web: the Monitoring queue, beside the chosen event;
  - atlas: `/hududlar`, in the source sheet's header;
  - analyst: `/ai-analyst`, in the header's actions slot.
  - The simulator has no evidence to open, so it has no Mezon.

**The AI analyst's states (directive 15 §20; agreed with xray-analyst on 2026-12-04).**
- **Single implementation:** `web/src/features/analyst/mascotState.ts`, owned by analyst. It is the only one; there
  is no copy in `features/mezon`.
- **Status:** analyst switches the file from the voxel robot's states to these once Mezon is on platform/v1.
- **Rule:** the ring turns once per real step and never almost continuously. §20: "must not continuously spin".

| §20 state | When | Mezon |
|---|---|---|
| Idle | no run and no answer on the canvas | `kutish` |
| Data retrieval | a run connecting or started, no tool step yet | `tanlash`, `selectionKey` = the run id |
| Analytics execution | a tool step is running | `tanlash`, `selectionKey` = that step's call id: one turn per real step |
| Evidence evaluation | a run active, blocks arriving | `tanlash`, `selectionKey` = `blocks:<run id>`: one turn when the first block arrives, not one per block (eight can land within 2 s) |
| Result presentation | the shown answer cites at least one stored result, every cited result has loaded with rows, and no limitation is blocking | `dalil_tayyor`, with `onOpenEvidence` |
| Insufficient information | an answer citing no result (a refusal, an unsupported question), a limitation of severity `blocking`, a run cancelled by a limit, or a cited result that loaded empty | `kutish` |
| Recoverable error | the run failed, a cited result failed to load, or the analyst is not configured | `kutish` |

- **Material limitations:** the severities are `info`, `material` and `blocking` (contracts/blocks.py). A `material`
  limitation does not hold back `dalil_tayyor`: the answer still has evidence to open, and the limitation shows on
  the canvas. Only `blocking` counts as insufficient information.
- **Inspector:** opening a block shows `tanlash` with the block's key. Returning to the whole answer goes back to the
  computed state.
- **Never `dalil_tayyor`** on an error, an empty result or a refusal.

**Loading and fallbacks.**
- **Loading order.** The wrapper adds about 2 kB to its host's chunk. three.js, `GLTFLoader` and the engine come in a
  lazy chunk, only after the page has loaded and is idle. The GLB is then fetched at low priority, so the prices come
  first.
- **When 3D runs.** Only on a screen at least 640 px wide, with motion allowed, WebGL present and one of three engine
  slots free.
- **Posters.** Otherwise, the poster for the state shows: on a phone, under reduced motion, without WebGL, when the
  slots are taken, after a lost context until it is restored, and after a failure, for good.
- **Drawing.** The engine draws only while a motion runs or after a resize. It draws nothing at rest, off screen or in
  a hidden tab.
- **Never:** sound, an automatic chat, an endless spin, or text and numbers in the model.

**Measured.** Chrome with the GPU, the lab at 1440 × 900, three engines:
- every state comes to rest within 4.5 s (tested);
- 0 frames in 2 s at rest, after the breath and the scan;
- 0 frames after a ring turn has ended;
- a new selection draws again;
- 0 frames off screen while the state changes;
- no console errors.

Proof images: `var/f2/mezon/v2/`:
- three-quarter and side views;
- a strip of ten exact frames per state;
- the component at every size.

The first form is in `var/f2/mezon/`.

**Tests.**
- `motion.test.ts`: the motion.
  - The scan's order and its blink.
  - Anticipation, overshoot and lock-on in Tanlash.
  - The pulse comes before the point in Dalil tayyor.
  - Every state rests within 4.5 s.
  - The jump after a gap.
  - Each state's still pose is its rest pose.
- `Mezon.test.tsx`: the button only in Dalil tayyor and only with a handler; the lazy hand-over; the posters for every
  fallback.
- `glb.test.ts` is the budget guard in the default suite. It checks the GLB's size, triangle count, separate meshes,
  that no decoder is needed, and that the posters exist.

**Lab.** The dev server serves it at `/src/features/mezon/lab/index.html`:
- every state at every size, a new-selection button and the frame counter;
- `?still=<state>&px=400[&yaw=-1.45]` gives one still render on a transparent page, used for the posters and the side
  view;
- `&at=<ms>[&from=kutish|none]` draws that render at the motion's exact pose that many milliseconds after the state was
  set (`lab/strip.ts`), for the frame strips.

## Provenance

The team's earlier project, UZEX-final, has an animated mascot, KUBI (`~/Desktop/UZEX-final/web/src/features/mascot/`,
read-only, about 3,400 lines). It is procedural code with no model file and no third-party art:

- **Geometry:** a voxel creature built from instanced unit cubes (`voxels.ts`, `kubiRig.ts`), with eyes, pupils, lids,
  a mouth, ears and a tail.
- **Materials:** Lambert (flat voxel look) and Basic.
- **Rendering:** React Three Fiber (`@react-three/fiber` 9.8.2) over three 0.187.
- **Motion:** a pure state machine, springs per pose value, a controller with a frame budget, caret tracking, hops and
  waves.
- **Licensing:** the code is the team's own; three.js is MIT.

**Ported** (the structure, rewritten for five states):

| KUBI file | Mezon file | What carried over |
|---|---|---|
| `stateMachine.ts` | `stateMachine.ts` | Thinking exists only while a request is pending, a late answer after a cancel is ignored, and result states settle on a timer. |
| `pose.ts` | `pose.ts` | A state names a target pose; springs (semi-implicit Euler, 1/120 s substeps) carry every value there, so any state can interrupt any other without a jump. |
| `kubiController.ts` | `controller.ts` | Frame values from springs plus deterministic motion, a frame budget, time skipped while paused, and reduced motion. |
| `KubiCanvas.tsx` | `engine.ts`, `MascotCanvas.tsx` | WebGL detection before any context, idle-time start, context loss and restore, and DPR degradation on slow frames. |
| `KubiStatic.tsx` | `MascotStatic.tsx` | A static picture drawn from the same silhouette. |
| `webgl.ts` | `webgl.ts` | Unchanged in behaviour. |
| tests | tests | `stateMachine`, `pose` and `controller` tests ported for the new states. |

**Changed:**

- **Rendering:** plain three.js; React Three Fiber is not used (decision 31). There is no drei, no gsap and no new
  dependency.
- **Geometry and materials, fully new:** a semi-stylised hard-surface analyst robot that hovers rather than stands.
  - Body: a tapered lathe torso over a lit thruster ring, and a rounded helmet.
  - Face: a dark glass visor plate whose lit line is the only face (no eyes or mouth).
  - Parts: a chest core, jointed capsule arms, an orbit ring with three data nodes, and an evidence slate held out
    while presenting. The slate is a blank lit panel: it never shows numbers or a chart.
  - Materials: MeshStandard, with a matte graphite body, a satin navy shell, brushed trim and glossy visor glass.
- **Dropped:** KUBI's voxels, eyes, pupils, lids, mouth, ears, tail, hops, waves, blinks and caret tracking.
- **Colours** come from the `--tz-*` tokens, read from the host element at mount (`palette.ts`; a test keeps the
  fallbacks equal to `tokens.css`). The palette's retuning carries over without code changes. Cobalt to cyan is the
  accent, amber appears only in the warning state, and red only in error. Nothing from UZEX is reused: no name, class,
  colour or mark.

## API and placement

```tsx
<Mascot state="idle" | "thinking" | "presenting" | "warning" | "error" size="sm" | "md" | "lg" label?="…" />
```

- **Sizes:** sm is 72 px and always the static picture; md is 160 px; lg is 280 px. The box reserves its exact square,
  so swapping the picture for the scene causes no layout shift, and there is no spinner.
- **Accessibility:** without `label` the mascot is decorative (`aria-hidden`); with one it is `role="img"` with that
  name. It takes no pointer or keyboard input and shows no text.
- **Test hooks:** `data-mascot-state` and `data-renderer` (`static`, `webgl` or `lost`).
- **Who drives the state:** the host, from real events. In `/ai-analyst` (agreed with xray-analyst):
  - thinking: a run is queued or running, or a tool is running;
  - error: the run failed or the connection was lost;
  - warning: a material or blocking limitation, a finding with missing evidence or an unresolved hypothesis, or an
    unresolved or unavailable factor;
  - presenting: 3 s after the run finishes, then idle.
  `MascotStateMachine` is exported for hosts that want the ported timing rules.
- **Placement:** never on dense operational screens. In `/ai-analyst`: lg in the empty-state hero (unmounted once the
  canvas has content, so at most one WebGL context), and sm in the orchestration strip and the inspector header.

## States

| State | Pose | Light |
|---|---|---|
| idle | Three-quarter look, slow float, a fixed four-step glance pattern (no randomness). | Accent at rest. |
| thinking | Leans in and looks down at the data, ring spins faster. | A scan highlight sweeps the visor; visor and core brighten. |
| presenting | Turns to the slate the right arm holds out. | The slate unfolds and lights. |
| warning | A measured head tilt, ring slows. | Amber accents, the narrower visor line. |
| error | Settles lower and looks down, ring stops. | Red accents, dimmed to 45 %. |

The static picture shows each state without motion: the visor colour (amber for warning, red for error), the visor
line's width and the slate while presenting. While thinking, the visor line pulses slowly; the pulse stops under reduced
motion.

## Fallback and pausing

The static picture renders at once (synchronously, also in jsdom) and stays when:

- the size is sm;
- the viewport is under 640 px;
- reduced motion is on (OS setting or `html[data-reduced-motion]`);
- WebGL is unavailable;
- more than three engines would run on the page (`MAX_LIVE_ENGINES`): later mascots keep the picture;
- the chunk, the engine's construction or a later frame fails (error boundary, `onFatal`): static for good;
- the WebGL context is lost, until it is restored.

In the first five cases three.js is never requested. After a failure or a lost context it is already loaded but idle.
WebGL is probed once per page and the result is cached, since every probe creates and loses a context.

The 3D chunk loads only after an idle callback once WebGL is detected. Rendering is limited as follows:

- the loop stops while the mascot is off screen (IntersectionObserver) or the tab is hidden;
- device pixel ratio is capped at 1.5 and drops to 1 after sustained slow frames;
- frame rate is capped at 30 fps while a state is changing and 20 fps at rest;
- the renderer uses `powerPreference: 'low-power'`.

## Performance (measured 2026-12-03)

**Setup:**

- Chrome on Apple M3 Pro (ANGLE Metal), 1280 × 800 viewport at device scale 2 (so the 1.5 DPR cap applies).
- The dev server on 5194 serving `web/src/features/mascot/lab/index.html`.
- Script: `web/src/features/mascot/lab/measure.mjs` (usage in its header).
- Each scenario: a 10 s sample after the scene is ready. Main-thread busy time comes from CDP `Performance.getMetrics`
  (TaskDuration); process CPU from CDP `SystemInfo.getProcessInfo`; frames/s from the engine's frame counter over the
  page's own clock.

| Scenario | Main thread busy | Renderer process CPU | GPU process CPU | Frames/s | Draw calls | Triangles |
|---|---|---|---|---|---|---|
| Static picture only (baseline) | 0 % | 0.1 % | 0 % | 0 | — | — |
| lg idle | 0.9 % | 2.0 % | 3.0 % | 21.8 | 26 | 17,128 |
| lg thinking | 1.4 % | 3.2 % | 4.3 % | 28.8 | 27 | 17,428 |
| md idle | 1.0 % | 2.3 % | 3.2 % | 21.2 | 26 | 17,128 |

These are 10 s samples, so they vary between runs. Earlier runs on the same machine gave lg idle between 1.1 and 2.2 %
main thread, 2.5 and 3.3 % renderer, and 3.3 and 4.0 % GPU process. Every 3D scenario stays under 5 % of one core. One
render takes 0.1 to 0.3 ms of main thread. Idle runs between 20 and 30 frames/s: 20 once the pose has settled, 30
during the glances.

**Pause and fallback checks** (same run):

- off screen: 0 frames in 3 s;
- tab hidden (`document.hidden` simulated, as headless pages are always visible): 0 frames in 3 s;
- after returning: 45 frames in 1.5 s, no two frames closer than 33 ms (the 30 fps cap);
- lost context: the static picture is shown at full opacity, and the restore returns to WebGL;
- at 390 px, under reduced motion and without WebGL: the static picture in its 280 × 280 box, no canvas, no chunk
  request.

**Chunk sizes** (Vite build of the lab page):

- the lazy `MascotCanvas` chunk with three.js bundled: 550.5 kB (138.4 kB gzip);
- Mezon's own code without three.js: 12.4 kB (5.1 kB gzip).

three.js is already a dependency, used by the intro, so in the app the bundler can share it between the two lazy chunks.
The index chunk does not change: the wrapper is imported only by the screens that mount it.

## Tests

`npx vitest run src/features/mascot` covers:

- `stateMachine`, `pose` and `controller`: ported from KUBI and rewritten for the five states.
- `rig`: the scene graph without WebGL. It checks the draw cost, the slate and scan per state, amber and red only in
  their states, and dispose.
- `palette`: the fallbacks equal `tokens.css`.
- `engine`: real three.js with a recording fake renderer. It checks the DPR cap, the frame budget, the hidden-tab and
  off-screen pauses, context loss and restore, dispose, a fatal frame, and a failed construction releasing its context.
- `Mascot`: the static picture first, in its box; no chunk without WebGL, on narrow screens or under reduced motion;
  md and lg only; the renderer states; the error boundary; the engine cap.

## Lab

`npm run dev`, then open `/src/features/mascot/lab/index.html`. It shows every state at every size and the live engine
counters (`window.__mascotStats`, development only). `?one=lg&state=thinking` mounts a single mascot, which is how the
measurements above were taken. The lab is not a build input.

## Known limits

- The model is procedural geometry, a first art pass reviewed only in screenshots. Further shaping (shell panelling, a
  softer torso) is possible without API changes.
- GPU time is not measured directly (browsers do not expose timer queries); the GPU process CPU is the proxy.
- The device pixel ratio is read when the engine starts. A window moved to a screen with another ratio keeps the old
  one until the mascot remounts.
- The 30 and 20 fps figures are caps: the next frame waits for the timer and then for the display, so measured rates
  run a little below them.
