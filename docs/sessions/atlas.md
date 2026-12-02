# Session `atlas`: directive 06, «Narx nazorati»: the district map workspace, the evidence path and the design document

Read `docs/sessions/_common.md` first. Then read:
- `docs/directives/06-narx-nazorati-visual-brief.md`: the user's brief, verbatim, in Uzbek;
- README decisions 12 (directive 06; the map; libraries; persona) and 13 (uzex.uz open window);
- `docs/directives/02-motion-and-generative-analytics.md` §2, §3 and §6;
- `docs/design/DESIGN_SYSTEM.md`;
- `server/src/xray/contracts/{dna,observations}.py`: geographic markets and observed series;
- `data/reference/SOURCES.md`.

`~/Desktop/hackathonuzdec2` (BURILISH.md, app.py, market.py) is a read-only parity reference. Never copy its data.

The lead session is `competition-xrayai-d2`.

## You own

- **The local-markets workspace (`/hududlar`)** in its feature folder under `web/src/features/`; check `app/router.tsx`
  for the folder name. Session dna built the API (`/geographic-markets`) and keeps the Market DNA and price-explanation
  screens.
- **One selection model** binding the map, the date strip, the chart and the evidence sheet, exported for reuse.
- **Map assets:** `web/public/geo/**`, local GeoJSON with a provenance file (source, date, licence, sha256), plus an
  optional PMTiles extract with local glyphs and sprites.
- **`docs/design/NARX-NAZORATI.md`,** the brief's deliverable.
- **New dependencies** (MapLibre GL JS, pmtiles) need the lead's approval. Send:
  - the official release link;
  - the licence, verified rather than assumed;
  - the bundle impact. They load lazily, and the index chunk stays ≤ 400 kB.

## Order (48 hours, riskiest dependency first)

1. **District geometry.**
   - Candidates: OSM admin boundaries (ODbL, attribution) or geoBoundaries ADM2. Verify each licence; never assume it.
   - Check each contour's Uzbek name, source, date, licence and geographic fit for Mirobod, Yashnobod and Chilonzor
     (then every Tashkent district).
   - Store the GeoJSON with provenance.
   - If none is usable, the dated district table is the product.
   - No store points without verified coordinates.
2. **The original narxtahlil Excel rows.**
   - narxtahlil.uz's robots.txt disallows `/api/` for bots, so a person downloads the three files in a browser and
     uploads them through session data's manual path, recording sheet, row and column («Шакар»).
   - Until then, the evidence says plainly that the original row is not yet available. Never show it as available.
3. **The selection model,** built on the table fallback first, then the map.
4. **Offline basemap** (optional; boundaries on a paper background are enough).
5. **Evidence:** Yashnobod sugar 11, 18 and 25 November 2026 = 13 000, 13 000 and 12 917 so‘m. «−83 so‘m» is recomputed
   from the source rows with lineage. Selecting another district updates both the value and the source. Unobserved
   days between weeks are never animated as prices.
6. **`docs/design/NARX-NAZORATI.md`:**
   - a 90-second demo in 5–6 frames: each frame's action, the real value from the API, its purpose and its
     verification path;
   - desktop and narrow compositions, data layers, assets and accessibility;
   - the 48-hour order;
   - each technology with its official release or doc, terms of use and working fallback: MapLibre GL JS v6.20.0,
     PMTiles with MapLibre, Rive agents, Apple SHARP.
7. **Rive and SHARP, last.**
   - Rive only if `motion` cannot do the date strip → evidence sheet transition.
   - SHARP is an optional experiment, off the demo path, labelled «AI rekonstruksiyasi», with nothing derived from it.

The other frames have other owners; coordinate with them:
- frame 3, the UZEX episode jump: xray-web. It waits for the user's decision on uzex.uz history (decision 13).
- frame 4, store DNA as a decision history: xray-dna.
- frame 5, simulator controls and result together: xray-simweb.

## Acceptance (the supervisor runs these in a browser)

- −83 recomputed from the source rows.
- Another district updates both value and source.
- Mismatched periods are shown openly (SIAT monthly against narxtahlil weekly).
- The synthetic store label stays on every view.
- With the network off, the main observation opens from the local copy, with no external tile, font or script requests.
- Keyboard only, and reduced motion, both reach the same observation.

## Rules

- No CDN.
- Classes are never mixed in one number.
- Red only for an openable rule; direction by sign and number, not colour alone; tabular figures.
- The persona ("Raqobat qo‘mitasi tahlilchisi") is not branding: no committee or state identity in the UI.

## Done

The full checks (`_common.md`, Commits), plus browser checks at 1440, 768 and 390, with reduced motion and offline.
Then message the lead: commits, what works, what doesn't, licences found, and any dependency or contract requests.
