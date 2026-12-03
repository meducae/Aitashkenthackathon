# «Narx nazorati»: the district price workspace (directive 06)

Deliverable of directive 06 (`docs/directives/06-narx-nazorati-visual-brief.md`) under README decisions 12 and 13.
Owner: session atlas (`/hududlar`, `web/src/features/local`, `web/public/geo`). Frames 3–5 belong to other sessions
and are described here only so the 90 seconds hold together.

**Final round (2026-12-03):** the product is defined by `docs/PRODUCT.md`. /hududlar is a supporting screen on real
narx.stat.uz data, and the demo follows the chain Observe → Explain → Investigate → Simulate → Evaluate. §2 (the
90-second demo) and §10 (the 48-hour order) are kept as history. §13.5 lists what is built, and §14 what is left for
the next stage.

The persona is a «Raqobat qo‘mitasi tahlilchisi». It is a user, not branding: the interface carries no committee,
state or UZEX identity, and the footer disclaimer stays.

The question every frame answers: **where, which product, which price, how much it changed between which two dates,
and which source line proves it.**

## 1. Sources (verified, real)

| Source | Class | What the workspace uses | Checked |
|---|---|---|---|
| narx.stat.uz weekly district prices, the user's browser downloads `narxtahlil-2026-10-07.csv` … `narxtahlil-2026-11-25.csv` (`;`-separated, header line 1). Ingested by session data as dataset `narxstat_weekly`. | `aggregated_observations` | District averages (`daraja` = tuman) per product code and week; the city row (`daraja` = viloyat, SOATO 1726) is a separate series | Lines below re-read from the files on 2026-12-02 |
| SIAT dataset 3780 (`data/reference/siat-3780-2026-11-16.csv`) | `aggregated_observations` | Monthly Tashkent city averages as context. Never merged with weekly district values. | `data/reference/SOURCES.md` |
| OpenStreetMap district relations (`web/public/geo/toshkent-tumanlari.osm.geojson`) | geometry, ODbL 1.0 | 12 Tashkent city district contours | `web/public/geo/PROVENANCE.md` |
| uzex.uz monitoring | `observed_public` | Frame 3 only: the open 28-day window (decision 13) | session web |

The demo observation, read from the stored files (sugar is `mahsulot_kodi` 174, `birlik` kg, column `narx_som`):

| Published day | File | sha256 (first 16) | Line | Yashnobod tumani (1726290) | Mirobod tumani (1726273) | Chilonzor tumani (1726294) | Toshkent shahri (1726, city row) |
|---|---|---|---|---|---|---|---|
| 2026-11-11 | `narxtahlil-2026-11-11.csv` | 6b814ec2fbefc63c | 4527 / 4522 / 4528 / 4517 | 13000 | 11966.666666666666 | 12600 | 12301.08225108225 |
| 2026-11-18 | `narxtahlil-2026-11-18.csv` | 943c22bc6791072d | 4522 / 4517 / 4523 / 4512 | 13000 | 12250 | 12400 | 12335.930735930737 |
| 2026-11-25 | `narxtahlil-2026-11-25.csv` | 6da1e8441ca08dd5 | 4515 / 4510 / 4516 / 4505 | 12916.666666666666 | 12250 | 12400 | 12419.264069264069 |

Yashnobod's last weekly change is 12916.666666666666 − 13000 = −83.333333333334 so‘m/kg. The service computes it
(`published_change` of `GET /geographic-markets/observations`, labelled «manba qatorlaridan qayta hisoblangan»); the
client computes no figure. The screen prints **«−83 so‘m»**, with the exact difference and the rounding rule beside it
(whole so‘m, half to even, as `lib/format.ts` rounds every exact decimal). The published text and the published unit
label are shown verbatim. The source publishes a float that it has already rounded, and the screen does not make it
look more precise than that.

The older narxtahlil.uz extract (`narxtahlil_districts`, `data/reference/tuman-kuzatuv.csv`) is quarantined and never
in a snapshot. The workspace reads `narxstat_weekly` only, for values and for lineage.

District rows join the map on **SOATO codes**. Until the snapshot carries the `soato` column (contract 2.4.0), a row
without a code joins by its exact district name in the stat agency's spelling («Yashnobod tumani»; one apostrophe
form, single spaces). A code that is not a Tashkent district never falls back to a name.

## 2. The 90-second demo (6 frames)

History: the directive 06 demo. The final's demo follows the chain in `docs/PRODUCT.md`.

Each frame lists the analyst's action, the value on screen with the API that serves it, why the frame exists, and how
a judge verifies it. Values come from the current snapshot at demo time. The figures below are the ones the files
hold today.

| # | Time | Action | On screen (real value, API) | Purpose | Verification path |
|---|---|---|---|---|---|
| 1 | 0–15 s | Open `/hududlar`. | «Shakar · 25-noyabr 2026». The Tashkent map on a paper background, 12 districts by name, each observed district with its value. Yashnobod 12 917 and Chilonzor 12 400 (so‘m/kg). Legend A is the price level, legend B the weekly change (▲ ▼ = with a number). Districts without data are hatched. Source: `GET /geographic-markets/observations?dataset_id=narxstat_weekly&product_key=…` | Start from geography: where is the price? | The dated district table under the map lists the same rows with the source date and line. The «© OpenStreetMap contributors» attribution and the data-class badge «Agregat kuzatuv» are visible. |
| 2 | 15–35 s | Click Yashnobod (or Tab to its label and press Enter). | The border is highlighted. The evidence sheet opens: «Shakar, Yashnobod», the chart of the observed weeks 11, 18 and 25 Nov (13 000, 13 000, 12 917), «−83 so‘m» between the last two points, and the source: file, published day, district (SOATO 1726290), product code 174, column `narx_som`, line 4515, sha256. | Go from the region to the evidence. | The sheet shows both verbatim source rows from `GET /sources/lineage` and checks that the service's change equals the difference of their two `narx_som` texts (agreement or mismatch is shown, never hidden). A judge can run `sed -n 4515p narxtahlil-2026-11-25.csv` and `shasum -a 256` on the file. |
| 3 | 35–50 s | Step the date strip back with ← to 18 Nov, then select Chilonzor. | One selection drives the map, the note, the chart and the sheet. 18 Nov shows Yashnobod at 13 000 with change 0 (=). Chilonzor shows 12 400, line 4523 of the 18 Nov file. The SIAT panel says plainly that its months do not match the weekly district periods (its last month is Oct 2026). | Show that every number has one selection and one source, and that period mismatches are visible. | The URL carries the selection (`?davr=2026-11-16&tuman=1726294`), so reloading reproduces it. No day between weeks is drawn or tweened as a price. |
| 4 | 50–65 s | Jump to the exchange: «Birjada shakar». | Session web, decision 13 (final): the frame runs on the open 28-day uzex.uz window only. The July 2024 exchange history lies in uzex.uz's paid subscription range, so the product does not use it. The CBU USD/UZS archive for July 2024 (directive 06, row 4) is public and separate, and it is not tied to any exchange episode. No supply flow and no causal link between the exchange and district retail is drawn. | Which price type changed: exchange min/max per seller is not retail. | uzex.uz source link, contract, grade, packing, unit and seller on the episode. The xlsx export has no formulas. |
| 5 | 65–80 s | Open a store's DNA. | Session dna: a decision history (change days, up/down frequency, typical step, observed period, documented events). Without uploads: «Bu do‘kon uchun kuzatuv yuklanmagan» with an upload action. No store policy is built from district averages. | A store's behaviour needs store data. | Source rows behind every change day. |
| 6 | 80–90 s | Change one simulator parameter. | Session simweb: observed price solid, scenario dashed; USD change, local cost and store adjustment tied to the model; affected stores listed with baseline, assumption and new value. «Mahalliy xarajat» is never called official inflation. Labelled «Simulyatsiya». | What-if, never mixed with observations. | The scenario spec and the run id; the observed series' lineage. |

## 3. Composition

The map is the largest element. The date strip sits under it, and the evidence sheet is bound to the selection.

```
1440 px (content max 1440, gutter 32)
┌────────────────────────────────────────────────────────────────────────────┐
│ Mahalliy bozorlar · [Shakar ▾]  «Agregat kuzatuv»  narx.stat.uz · 25.11.2026│
├───────────────────────────────────────────────┬────────────────────────────┤
│                                               │ Evidence sheet             │
│   Map (paper, 12 districts, HTML labels)      │  Shakar, Yashnobod         │
│   legend A: level   legend B: weekly change   │  12 917 so‘m/kg  ▼ −83     │
│                                               │  chart: observed weeks only │
├───────────────────────────────────────────────┤  source: file · line · hash │
│ Date strip: 07.10 … 18.11 [25.11]  (← →)      │  raw rows, row check       │
├───────────────────────────────────────────────┴────────────────────────────┤
│ Dated district table (the same selection; the fallback without WebGL)      │
│ SIAT 3780 context (monthly, city) with the period mismatch stated           │
└────────────────────────────────────────────────────────────────────────────┘

Below 1024 px the map and the sheet stack.
768 px: map full width (416 px high), date strip, evidence sheet full width, table.
390 px: map 320 px high (scroll zoom off; drag and the + − buttons work; the labels stay buttons), the date strip
scrolls sideways, then the evidence sheet; the table scrolls sideways inside its frame.
```

## 4. Data layers (bottom to top)

1. Paper background (`--tz-color-canvas`, resolved at runtime because WebGL paint cannot read CSS variables). No
   street tiles (§8, PMTiles).
2. District fill: the price level of the selected week in 5 classes between the observed minimum and maximum
   (`--tz-chart-seq-low` → `--tz-chart-seq-high`). Districts without an observation get the quiet hatch pattern
   (`--tz-color-border-strong`).
3. District outlines (hairline). The selected district gets a 2.5 px `--tz-color-ink` line on a 6 px paper casing, so it
   stays visible on the lightest and the darkest fill.
4. HTML labels (buttons): name, value and the change mark (▲ ▼ =) with its number; districts without data get a
   smaller dashed name label underneath the observed ones (the selected and the focused label on top). They are
   keyboard-focusable and need no glyph server. No two full labels overlap and none is cut at the frame's edge: the
   selected label always shows in full, then larger districts first; the others shrink to a dot that is still a
   button with the full accessible name and shows in full on hover or focus (`labelLayout.ts`, laid out again on
   load, move, zoom, resize and every value change; each layout measures every label at full size first, so a dot
   neither grows back nor flickers as the map moves). The table is the complete list.
   Two choices are deliberate. A dot stays the same 12 px at every zoom: a larger one would cover the full labels'
   text, which is what the layout protects. A dot is a smaller pointer target than 24 px, but the table row buttons
   are the equivalent control for every district (WCAG 2.2, 2.5.8 «equivalent» exception), and the dot shows the
   whole label on hover or focus.
5. Attribution: «© OpenStreetMap contributors», always visible.

Red (`--tz-status-negative`) is reserved for a documented monitoring rule that can be opened. Falls are drawn with
▼ and a minus sign in neutral ink. Rises use ▲ and a plus sign. Direction is never carried by colour alone. All
figures are tabular.

## 5. One selection

The selection is the workspace's terminal state: directive 11, decision 62, `useTerminalState` in
`web/src/workspace/terminal`. Its keys:
- `product_key`;
- `frame`: an observed period's first day;
- `region`: a 4-digit SOATO code;
- `district`: a 7-digit SOATO code; it sets its region;
- `origin`;
- `dataset_id`.

The level shown follows from it (§12). The state lives in the URL, so the map, the date strip, the chart, the table and
the evidence sheet read the same value, and a copied link reproduces the observation.

Other views link with `useTerminalHref()`. Older links (`mahsulot`, `davr`, `viloyat`, `tuman`, `eval=1`) are read as
these keys and rewritten once.

History:
- A selection (a product, a region or a district) adds a history entry.
- A week on the date strip is scrubbing, so it replaces the entry.

The date strip moves only between observed periods. A missing week stays a visible gap and is never interpolated
(`selection.ts`).

## 6. Assets

| Asset | Licence | Size | Notes |
|---|---|---|---|
| `web/public/geo/toshkent-tumanlari.osm.geojson` | ODbL 1.0 | 151 kB (gzip about 50 kB) | Verbatim, with sha256, relation versions and the fit check in `PROVENANCE.md` |
| SOATO → OSM key table, `web/src/features/local/districts.ts` | — | — | 12 codes from the narx.stat.uz files, cross-checked with OCHA COD-AB pcodes |
| `web/public/geo/tumanlar/NNNN.osm.geojson`, 13 regions | ODbL 1.0 | 774 kB in all (gzip about 219 kB); only the opened region's file is loaded | Simplified once nationally so a shared border is one line; sha256 per file in `nationalDistricts.ts`; `tumanlar/PROVENANCE.md` |
| National key table, `web/src/features/local/nationalDistricts.ts` | — | — | 206 narx.stat.uz district codes, 201 with an OSM relation; 5 district-level cities without one are listed, never drawn |
| maplibre-gl 6.20.0 | BSD-3-Clause | 301 kB + 159 kB worker (gzip) | Lazy chunk; the worker file is emitted locally |
| Market photograph | — | — | None with known rights. No photo is used. |

There is no CDN, no tile server, no glyph or sprite server and no external font. With the network off, the page,
the boundaries and the stored observations all come from the local server.

## 7. Accessibility

- Keyboard: Tab reaches the product picker, the date strip (a radio group: ← → Home End), every district label on the
  map and every observed table row. Enter selects. The headline «Shakar · 25-noyabr 2026» is a polite live region;
  the evidence sheet is a labelled landmark headed by the selected district.
- Reduced motion: the sheet transition (`Swap`) is instant; the map never animates (it is fitted once, without
  animation); the result is the same.
- Without WebGL, the map area says so, and the dated table carries the same selection and evidence path.
- Contrast is WCAG 2.2 AA from the tokens. Figures are tabular, and there is no text under 12 px.

## 8. Technology evaluations

| Technology | Official release or doc | Terms | Decision | Working fallback |
|---|---|---|---|---|
| MapLibre GL JS v6.20.0 | https://github.com/maplibre/maplibre-gl-js/releases/tag/v6.20.0 (2026-11-27) | BSD-3-Clause. LICENSE.txt also carries the BSD-3 notices of mapbox-gl-js ≤ 1.13 and d3-color, and the MIT notice of glfx.js. | Used, approved by the lead. Loaded only on `/hududlar` by dynamic import, with the worker URL set to a locally emitted asset. | Dated district table |
| PMTiles with MapLibre | https://docs.protomaps.com/pmtiles/maplibre, `pmtiles` 4.5.0 | Reference code BSD-3-Clause; the spec is public domain or CC0; basemap data from OSM is ODbL; Protomaps style CC0; fonts need their own (OFL) licence | Not used. Boundaries on paper are enough (brief step 4). Cost to add: a Tashkent bbox extract with `pmtiles extract`, local glyph PBFs for Latin and Cyrillic, and a sprite sheet. Size not measured; measure before deciding. | Paper background |
| Rive (CLI for agents, runtimes) | https://rive.app/agents; runtime `@rive-app/canvas` 2.56.0 | Runtimes MIT; the editor and CLI fall under Rive's terms of service | Not used. The design system's `Swap` does the selection → evidence sheet transition (the `panel` token, 240 ms, starting on selection; final state: the sheet shows the selected observation; reduced motion: instant). | `Swap` |
| Apple SHARP | https://machinelearning.apple.com/research/sharp-monocular-view; code at github.com/apple-aiml-research/ml-sharp | Code: Apple sample-code licence. Model weights: research use only (non-commercial scientific research). | Not used in the product. No market photo with known rights exists, and the weight licence limits use to research. An offline experiment would be labelled «AI rekonstruksiyasi», and nothing (stall, price tag, address or volume) would be derived from it. | None needed |

## 9. Acceptance (supervisor, in a browser)

| Check | How |
|---|---|
| −83 recomputed from the source rows | The evidence sheet shows both raw rows (lines 4522 and 4515 of their files) and the service's change, and states that the change equals the difference of the two raw texts. |
| Another district updates value and source | Select Chilonzor: the value, file, line and hash change together. |
| Mismatched periods shown openly | The SIAT panel states monthly against weekly, and the published day against the ISO week start. |
| Synthetic label on every view | With `?eval=1` the «Sintetik baholash rejimi» notice stays above every state of the page (loading, empty, error, data); district data itself is never synthetic and is never mixed with it. |
| Offline | Disable the network after the first load: the main observation opens from the local server with no external request (DevTools network log). |
| Keyboard and reduced motion | Reach Yashnobod and its source line with Tab, arrows and Enter only, with the OS reduced-motion setting on. |

### 9.1 Result: session accept06, 2026-12-03 12:15–12:30

The stack was the session's own: database `xray_accept06`, built with `xray migrate`, `xray sources seed`, `xray sources
ingest` of the nine `narxtahlil-2026-*.csv` downloads (`--source narxstat_weekly`), `xray regulatory load` and `xray
snapshot build --wait` (snapshot `snp_20261203T071712_dfc679`: `narxstat_weekly` 62,094 rows, `siat_3780` 5,481). The
code was `platform/v1` at `3518f43`, with API port 8770 and web port 5190. The browser was headless Chrome 1440×1000
driven by Playwright, with `reducedMotion: 'reduce'` (`matchMedia('(prefers-reduced-motion: reduce)')` was true) and
no pointer input in the keyboard checks. Screenshots are in `var/design/accept06/` (not in git).

| Check | Result | Evidence |
|---|---|---|
| −83 recomputed from the source rows | **pass** | `?region=1726&district=1726290`: 12 917 so‘m/kg, «▼ −83 so‘m», «Aniq farq: −83.333333333334 so‘m/kg (manba qatorlaridan qayta hisoblangan); butun so‘mgacha yaxlitlangan, yarmi juft songa». The sheet shows both files (`narxtahlil-2026-11-25.csv` line 4515, sha256 6da1e8441ca08dd5…; `narxtahlil-2026-11-18.csv` line 4522, 943c22bc6791072d…). Both «Manbadagi satr (o‘zgartirilmagan)» blocks open to the verbatim fields (`narx_som` 12916.666666666666 and 13000), and the sheet states «Farq shu ikki manba satridan olingan: 4515-satr 12916.666666666666 − 4522-satr 13000 = −83.333333333334 so‘m/kg». The lines and hashes match `sed -n 4515p` / `sed -n 4522p` and `shasum -a 256` on the files. `y1.png`, `y2.png` |
| Another district updates value and source | **pass** | Keyboard path: from Yashnobod (25 Nov), ← on the date strip gave `frame=2026-11-16`; Shift+Tab to Chilonzor, then Enter, gave `?region=1726&district=1726294&frame=2026-11-16`. The sheet then read 12 400 so‘m/kg, ▼ −200 against 11 Nov, `narxtahlil-2026-11-18.csv` line 4523, sha256 943c22bc6791072d…. Value, file, line and hash changed together. Chilonzor on 25 Nov reads 12 400 at line 4516 of the 25 Nov file, and its raw row matches `sed -n 4516p`. `k2-chilonzor18.png`, `c1.png` |
| Mismatched periods shown openly | **pass** | SIAT panel: «Davrlar mos emas: bu manba oylik (oxirgi oy okt 2026), tuman narxlari haftalik (tanlangan kuzatuv: 25-noyabr 2026). Ular bitta songa birlashtirilmaydi va bir-biridan hisoblanmaydi.» The sheet's «Davr» reads «manba sanasi 25.11.2026; tahlilda 23.11.2026 dan boshlanadigan hafta». `y1.png` |
| Synthetic label on every view | **pass** | `?eval=1` is rewritten to `origin=synthetic`. «Diqqat: Sintetik baholash rejimi» with «Sintetik do‘konlar va ularning narxlari bu sahifada yo‘q…» stands above the product picker in five states: data (district), republic, empty (unknown product: «So‘ralgan mahsulot topilmadi»), error (observations answered 500: alert «Tuman kuzatuvlari yuklanmadi», «Qayta urinish») and loading (observations held). District data stays `aggregated_observations`. `ev-*.png` |
| Offline | **pass (no external request)** | Twelve page loads requested nothing outside `localhost:5190`: page, boundary files, API and fonts are all local. The API calls were `auth/session`, `observations/datasets`, `geographic-markets/observations`, `observations/regions`, `observations/series` (SIAT), `sources/freshness` and `sources/lineage` ×2. A DevTools run with the network disabled was not repeated: the shared DevTools browser was in use by another session. |
| Keyboard and reduced motion | **pass** | From `/hududlar`: 26 × Tab to «Toshkent shahri», then Enter; focus moved to the section «Toshkent shahri». Then 3 × Tab to the map label «Yashnobod: 12 917 so‘m/kg, pasayish, −83 so‘m/kg», then Enter, gave `district=1726290`, with focus kept on the label. Then 18 × Tab to «Manbadagi satr (o‘zgartirilmagan)», then Enter, opened the source row. Arrows: ← on the date strip moved one observed week (above). `k1-after-source.png` |

Round 13 rerun (12:50), on `platform/v1` `fe72e22` with narx06's DemoPath and atlas merged, on the same stack: −83 with
lines 4515/4522 and the «Farq shu ikki manba satridan olingan» line unchanged; the checked week is visible on the date
strip; no request outside `localhost:5190`. «Keyingi tekshiruv» sits under the evidence and links to /korxonalar and
/simulyator/bir-oylik. The «Birjada shakar» link is absent here, as designed: this stack holds no observed exchange
dataset (uzex.uz is not fetched without network), and the link appears only when one lists the product. That case
was not checked here (`r13.png`).

Findings (none blocks a check):
- With 9 weeks, the date strip overflowed at 1440 px. On load the checked week (the newest) was outside the visible
  track, so a pointer user did not see which week was shown. Fixed in `DateStrip.tsx` (`stripScroll.ts`): the track
  alone scrolls the checked week into view, instantly, never the page. Re-checked in the browser: scrollLeft 341, with
  «25-noyabr» at the track's right edge. Tested in `DateStrip.test.tsx`.

### 9.2 Live run: the public demo, 2026-12-03 13:08–13:14

The demo was https://xray.86-106-181-114.sslip.io/hududlar, signed in with one tap as «Tahlilchi (hakam)» from
/kirish. The browser was headless Chrome with reduced motion, at 1440×1000 and 390×900. Screenshots are
`var/design/accept06/L1.png` and `live-*.png`.

| Check | Live result | Evidence |
|---|---|---|
| −83 recomputed from the source rows | **fail: no data** | `?region=1726&district=1726290` shows «Tuman darajasidagi kuzatuv yo‘q» and «Joriy snapshotda narx.stat.uz haftalik tuman narxlari yo‘q…». `GET /api/v1/observations/datasets` lists only `siat_3780` and `uzex_registry_sample`. `GET /api/v1/sources/freshness` gives `narxstat_weekly` status `never`. `GET /api/v1/geographic-markets/observations?dataset_id=narxstat_weekly…` answers 422 `unknown_dataset` (request_id ed2ac1597ebe4ec99a4da2af9e86b3d0). |
| Another district (Chilonzor) | **fail: no data** | Same cause: no district rows, so there is no map, table or evidence sheet. |
| Mismatched periods shown openly | **not reachable** | The SIAT panel belongs to the region level, which needs the district rows. |
| Keyboard only | **not reachable** | The empty state has no product picker, map, strip or table. Tab goes from the navigation to nothing on the page. |
| Width 390 and 1440 | **pass (empty state only)** | No horizontal page overflow: scrollWidth equals innerWidth (390, 1440). |
| Data classes | **pass** | The synthetic `uzex_registry_sample` is not shown on /hududlar. |

What fails on live but passes on the session's own stack: every district check. The code is the same (`platform/v1`). The
live snapshot never received `narxstat_weekly`. The nine narx.stat.uz downloads (§1, `docs/data/NARXSTAT.md`) are not
in git, and they were never ingested on the server. The fix is a data step on the live stack, which needs the user's
approval for the live demo: ingest each file with `xray sources ingest <file> --source narxstat_weekly`, then run
`xray snapshot build --wait`. The page itself behaves as designed without the data: it states what is missing and
where it comes from.

#### Rerun at 13:16–13:19 after the data step: **all checks pass on live**

The supervisor reported the nine files ingested on the server and snapshot `snp_20261203T081427_e94ec9` built at about
13:16. `/sources/freshness` then gave `narxstat_weekly` status `fresh`, coverage end 2026-11-23. Same browser and the
same judge sign-in.

| Check | Live result | Evidence |
|---|---|---|
| −83 recomputed from the source rows | **pass** | `?region=1726&district=1726290`: 12 917 so‘m/kg. «Aniq farq: −83.333333333334 so‘m/kg (manba qatorlaridan qayta hisoblangan)». Current row: `narxtahlil-2026-11-25.csv` line 4515, sha256 6da1e8441ca08dd5…. Previous row: `narxtahlil-2026-11-18.csv` line 4522, 943c22bc6791072d…. Both verbatim rows open (`narx_som` 12916.666666666666 and 13000), and the sheet reads «Farq shu ikki manba satridan olingan: 4515-satr 12916.666666666666 − 4522-satr 13000 = −83.333333333334 so‘m/kg». The same lines and hashes as on the session's own stack and in the files. `LY.png` |
| Another district (Chilonzor) | **pass** | By keyboard, ← on the date strip and then Chilonzor gave `?region=1726&district=1726294&frame=2026-11-16`: 12 400 so‘m/kg, ▼ −200. Current row: `narxtahlil-2026-11-18.csv` line 4523, 943c22bc6791072d…. Previous row: `narxtahlil-2026-11-11.csv` line 4528, 6b814ec2fbefc63c…. Value, file, line and hash changed together. `LK-chilonzor.png` |
| Mismatched periods shown openly | **pass** | «Davrlar mos emas: bu manba oylik (oxirgi oy okt 2026), tuman narxlari haftalik (tanlangan kuzatuv: 25-noyabr 2026)…». «Davr: manba sanasi 25.11.2026; tahlilda 23.11.2026 dan boshlanadigan hafta». |
| Keyboard only, reduced motion | **pass** | `prefers-reduced-motion: reduce` true. From `/hududlar`: 28 × Tab to «Toshkent shahri», then Enter. Then 3 × Tab to «Yashnobod: 12 917 so‘m/kg, pasayish, −83 so‘m/kg», then Enter. Then 15 × Tab to the date strip, ←. Then 13 × Shift+Tab to Chilonzor, then Enter. Then 16 × Tab to «Manbadagi satr (o‘zgartirilmagan)», then Enter, which opened it. |
| Widths 390 and 1440 | **pass** | No horizontal page overflow at either width (scrollWidth = innerWidth). The checked week «25-noyabr» is visible on the date strip at both. `live-390-data.png` |
| Synthetic label (`?eval=1`) | **pass** | Rewritten to `origin=synthetic`. «Sintetik baholash rejimi» stands above the content, with the district evidence beside it, unmixed. `live-1440-eval2.png` |
| No external request | **pass** | The Yashnobod and keyboard runs requested nothing outside the demo's own host. |

Noted: one run at about 13:18:30 got a burst of 502s for API calls and the `choropleth` CSS chunk, while the notice still
rendered. A rerun 30 s later had none. This looks like a short restart on the server, not a page fault. Frame 4
(«Birjada shakar») stays hidden on live, as designed, because the live snapshot holds no uzex.uz data.

## 10. 48-hour order (riskiest dependency first)

History: the order the work was done in.

1. District geometry: done. OSM accepted; COD-AB and geoBoundaries rejected for misfit.
2. Original source rows: the user's narx.stat.uz files (done by the user), ingested by session data as
   `narxstat_weekly` with line lineage. Pending merge.
3. The district observations endpoint with lineage: session dna, committed (`cd20a85`), pending merge. The `soato`,
   `source_column`, `source_sheet` and `source_url` columns wait for contract 2.4.0.
4. Selection model and dated table (atlas): done.
5. Map (atlas): done.
6. Evidence sheet with the source-row check (atlas): done.
7. This document: done. Browser checks at 1440, 768 and 390 px, offline, with reduced motion: after items 2 and 3 are
   merged, because the screen reads only `narxstat_weekly` through that endpoint.
8. Optional: PMTiles basemap. Rive and SHARP are not used (§8).

## 11. Implementation (`web/src/features/local`)

| File | Role |
|---|---|
| `routes.tsx`, `pages.tsx` | Route `/hududlar`, lazily loaded. `ready` is true since the §9 browser checks passed (§9.1, 2026-12-03), so the production nav lists it. |
| `LocalMarketsPage.tsx` | Composition (§3, §12): the level from the link (`resolveLevel`), breadcrumbs (O‘zbekiston › region › district), product picker, headline with the as-of day, then `RepublicLevel` or `RegionLevel`. |
| `RepublicLevel.tsx` | The 14 regions' own rows of one week on `RegionMap` with the table beside it; every region opens its districts. A week the link names without region rows: the newest, said so. A product published by district only (422 `unknown_series`): the map is a region chooser. |
| `RegionLevel.tsx` | One region: its districts' map, the date strip, the evidence sheet, the dated table with the region's own row as the benchmark, the line naming the undrawn cities, SIAT on Toshkent shahri only, limitations. |
| `levels.ts` | The level a link shows (§12) and what it cannot show: a malformed or unknown region (the republic instead), a district that is malformed, outside the region shown or behind a region that cannot be shown (none selected). One notice line each. |
| `api.ts` | `narxstat_weekly` only (`MAP_DATASET_ID`); `GET /geographic-markets/observations` with the shown region's `region_id`; `GET /observations/regions` for the stat agency's own region rows (republic map, region benchmark) with the dataset's region price type (`regionPriceType`: geography `region`); datasets and series. Lineage goes through the shared `features/shared/sourcesApi.ts`. |
| `model.ts` | Rows of the observations table by column name; the shown value (published text and unit label) and change on the same basis (`published_change` beside a published value, none without it; `change` beside a snapshot value; never one beside the other); level classes. One basis per compared set: a period (map, legend, table) or a series (sheet, chart) is shown in its published unit only when every row has one and it is the same, otherwise all in the snapshot unit. Joins only within the region shown. Region rows by column name (`parseRegionRows`; the published text, unit and days when the service gives them); `benchmarkOf` shows the region's row only on its districts' basis; `latestDay` for the header's day: the source's own day of the newest period, none when it is not known (a period's first day is never shown as an observation day). No client-computed figure. |
| `selection.ts`, `levels.ts` | The period rules and the level (§5, §12). The terminal state drops a value that does not parse: a product key, a date that is no calendar day (2026-13-45), a region that is not 4 digits, a district that is not 7, or a district outside the `region` given. Nothing is said about a dropped value (decision 62). A value that parses but cannot be shown is said, and never swapped for another:<ul><li>a product the dataset doesn't have gets «So‘ralgan mahsulot topilmadi», with one button to the default;</li><li>an unobserved week, an unknown region code and an unknown district code each get one notice line saying what is shown instead;</li><li>a `dataset_id` naming another source gets «Tanlangan manbada tuman narxlari yo‘q», with one button;</li><li>a synthetic or simulated `origin` gets a notice that only observed prices are shown here.</li></ul>Link values are shown back verbatim: cut at 40 characters, never inside a character; control and direction characters shown as «�»; escaped by React. They are never sent to a service. |
| `districts.ts` | Toshkent shahri's original key table (the provenance of its own file) and `normalizeName` (§1). |
| `nationalDistricts.ts`, `districtIndex.ts` | The generated national key table (206 codes, 201 relations, each region's file and sha256) and its index: a district by code or relation, a region's districts and file, a row's district within one region (by code; by exact name only without one). |
| `MapArea.tsx`, `DistrictMap.tsx`, `geometry.ts`, `colors.ts` | WebGL check and lazy map; the shown region's local GeoJSON (`file`: url and sha256) checked before drawing; feature-state fills; HTML label buttons placed inside each district; attribution. |
| `choropleth.ts`, `mapSupport.tsx`, `webgl.ts` | The map core shared by the district and region maps (lazy chunks only): boundary file loaded and checked against its sha256, level fill, hatch for no data, ink selection on a paper casing, hover and focus outline, OSM attribution, no tiles or glyphs. Outside the chunk: the WebGL check, the error boundary and the attribution line. |
| `regions.ts`, `RegionMap.tsx`, `RegionMapCanvas.tsx` | The national heat view for the command center (directive 08, mounted by xray-web on /monitoring): the 14 units by SOATO code (`viloyat_saoto`, line-cited) with OSM relations and the server's region ids (paired through ISO 3166-2; `soatoByRegionId`). Props: values per code (host-formatted texts), title (accessible name and caption), legend, selection, data class, `tableLayout` below or beside from 1280 px. Height from the host's `--region-map-height`. The ranked table is the keyboard path and the view without WebGL; only a region with a value can be selected, from the table or the map, unless the host sets `selectWithoutValue` (/hududlar: every region opens its districts). The legend's unit is optional (none for a chooser). The pointer tooltip opens toward the map's centre. Boundaries: `public/geo/uzbekiston-viloyatlari.osm.geojson` (PROVENANCE.md). |
| `DateStrip.tsx` | Radio group over observed periods; gaps as text. |
| `DistrictTable.tsx` | The dated table (every district of the region; the region's own row first, «· hudud satri», when on the districts' basis), the no-WebGL path. |
| `EvidenceSheet.tsx` | Value, change and rounding rule, observed-weeks chart (a tick at every observed week; dates for the selected week and every k-th week from it, at most four, `labelledIndices`), both source rows and the row check. Under the change: hypweb's `HypothesisEntry` («Tekshiruv ochish», decision 16), hidden without `cases.create`, creating a case only after confirmation with one dataset, the region, the product key and the two periods behind the change; the district is also passed as `entity_ids: ['narxstat:<SOATO>']` (the stat agency's district aggregate, never a region row such as `narxstat:1726`) and `market_id: 'district:<region_id>:<SOATO>'` (the pinned GeographicMarket form), and named in the title and summary. |
| `CityContext.tsx` | SIAT 3780 monthly context with the period mismatch stated; Toshkent shahri only. |

Tests: `model.test.ts` (decimals, formatting, rows, changes, joins within a region, region rows, the benchmark's
basis, week names), `districts.test.ts` (key table against the stored GeoJSON and its sha256, label points, the
national index, selection), `levels.test.ts` (levels and link problems), `LocalMarketsPage.test.tsx` (the §9 checks
on the dna contract shape with the real rows, lines and sha256 of the three files; the quarantined dataset is never
requested; the §12 drill-down with real rows of Toshkent shahri, Andijon and Jizzax and the 14 region rows of
snapshot `snp_20261202T211902_36c47d`).

## 12. Republic, region, district (directive 09 §11)

One page, one selection (§5), three levels. The terminal state decides the level:
- neither `region` nor `district`: the republic;
- `region=1703`: that region;
- `district=1703202`: that district inside its region, which is the code's first four digits.

| Level | Map | Values (API) | Beside the map |
|---|---|---|---|
| Republic, `/hududlar` | The 14 regions (`RegionMap`, `uzbekiston-viloyatlari.osm.geojson`) | The stat agency's own region rows (`average_market`): `GET /observations/regions?dataset_id=narxstat_weekly&product_key=…&price_type=average_market[&period=…]` | The ranked regions; choosing one opens it |
| Region, `?region=1703` | Its districts (`tumanlar/1703.osm.geojson` through `DISTRICT_FILES`; Toshkent shahri keeps its own file) | `GET /geographic-markets/observations?…&region_id=andijon` | The dated table of all its districts, with the region's own row first as the benchmark |
| District, `?region=1703&district=1703202` | The same, the district selected | The same | The evidence sheet (§2, frame 2), case scope `district:<region id>:<SOATO>` |

- Every value is the source's own row for its unit. A region's number is the stat agency's region row, never computed
  from its districts.
- One basis per compared set (§11, `model.ts`). The region row is the benchmark only on the districts' basis (the same
  published unit, or both in the snapshot unit); otherwise it is not shown. The regions endpoint gives snapshot values
  (sugar in so‘m/t); the published text, unit and day were asked of session data on 2026-12-03, and the republic map
  and the benchmark take them by the same rule once served.
- Weeks. The region and district levels name a week by the source's published day (§1). The republic level names the
  week it shows as a week («23–29-noyabr 2026 haftasi») while the service gives only its first day, and has no date
  strip until the service lists the periods. The week chosen anywhere stays in `frame`, and every level shows it.
- narx.stat.uz publishes seven fuels (AI-91, AI-92, AI-95, AI-98, AI-100, metan, propan) by district only (`unknown_series` from the
  regions endpoint). The republic map then stays a region chooser with every region selectable and one line saying so.
- The five district-level cities without an OSM boundary (Jizzax, Termiz, Shirin, Urganch, Xiva shahri;
  `tumanlar/PROVENANCE.md`) are table rows with their values, never drawn; one line under the map names them.
- Breadcrumbs «O‘zbekiston › Andijon › Asaka» are links that keep the rest of the terminal state (`terminalHref`).
- History: choosing a region or a district adds a history entry, so Back goes back one choice; a week replaces the
  entry (§5).
- A level change that removes the focused control (a region, a breadcrumb, Back) moves focus to the level shown, a
  section named after it.
- What the link asked for that cannot be shown is said in every state that shows something: the data, the empty
  state, the error and the region chooser (without a week there, the line names only the value).
- The republic's change is the service's `change_pct` with its own arrow; the arrow never comes from another field.
- A `region` code no region has gets a notice line and the republic is shown. A district code that the shown region
  doesn't have gets the district notice (§11, `levels.ts`), and no district is selected.
- SIAT 3780 (Tashkent city months) shows on Toshkent shahri only.
- Mahalla level: points only, labelled demo data in its own panel (decision 53), after session data's demo interface.

## 13. The spatial map (directive 11, row atlas)

`web/src/features/local/spatial/` holds the workspace's only map (directive 11 §4). /hududlar shows it at full size;
other views embed it (§13.4). Its steps: one instance, camera and controls (this section); the layer registry and
extrusions; the embed; the terminal state keys. Each step is committed with its own checks.

### 13.1 One instance

- `SpatialMap` is the host: the fallback, tooltip and legend. `SpatialCanvas` is a lazy chunk: MapLibre through `engine.ts`.
- On /hududlar the page owns the map. The republic, a region and a district change its sources and camera and never
  remount it: one WebGL context, and the regions file is read and checked once.
- The levels (`useRepublicLevel`, `useRegionLevel`) give the page:
  - their map input;
  - the panel beside the map (the ranked regions table, or the evidence sheet);
  - the content under it.
- Sources:
  - `regions`: the 14 units, always loaded.
  - `districts`: the opened region's file, loaded and checked when the region opens; empty at the republic.
- A district file that fails, or doesn't match its sha256, leaves the regions on the map and says so over it.
- Each area has one fill (feature state `fill`):
  - `value`: the layer's class.
  - `none`: observed absent; hatched, «kuzatuv yo‘q».
  - `neutral`: no claim. The area is loading or failed, or the product isn't published at this level (fuels at the republic).
  - `context`: the other regions while one is open. Quiet, with no value; a click opens that region.
- The opened region gets a strong outline. Selection, hover and focus are drawn as in §4.
- Level of detail:
  - district geometry only inside an opened region;
  - the republic shows regions only;
  - no enterprise or point layer at national zoom. A layer's resolution (§13.3) decides where it is offered.

### 13.2 Camera, controls, labels, size

- Each level has a framing: the national bounds, or the opened region's bounds. Padding is 16 px on phones and 40 px from 768 px.
- Opening a region or going back moves the camera there in 900 ms. Under reduced motion the move is instant (MapLibre's
  rule for non-essential moves).
- Choosing a district doesn't move the camera. Reset returns to the level's framing.
- 2D: pitch 0 and no rotation.
- 3D: pitch 45° at a framing. To rotate and tilt, drag with the right button or with Ctrl, use two fingers, or press
  Shift + arrows. The compass shows the bearing and turns the map back to north.
- The 2D or 3D choice is kept per browser. 2D is the default until a layer extrudes; then 3D is the default from 768 px.
- Controls sit over the map at the top right. They are design-system buttons with `<Icon>`:
  - zoom in and zoom out;
  - north (3D only);
  - «2D | 3D»;
  - reset;
  - fullscreen (the map with its legend). It is hidden where the browser has no element fullscreen.
- The canvas is focusable: arrows pan, and + and − zoom.
- Labels are HTML buttons, as in §4, at both levels:
  - at the republic, the 14 regions (name, value and change); Enter opens the region;
  - inside an opened region, its districts.
  The collapse rule of §4 applies to both.
- Size on /hududlar:
  - from 1024 px, the map fills the viewport under the page header (`100dvh − 14rem`, at least 28rem);
  - from 1280 px, the panel sits beside it;
  - 26rem at 768 px, 22rem on phones.
- Mapping to web's TerminalLayout, once it lands:
  - canvas: the map;
  - watch: the table;
  - inspector: the evidence sheet;
  - dock: the date strip.
- Without WebGL the map says so once, and the tables carry every value and choice.
- The frame carries `data-level`, `data-zoom`, `data-pitch` and `data-bearing`, rounded and updated after each move,
  for the browser checks.

### 13.3 Layer registry (decision 65)

A layer is a typed entry. Fields:
- id, owner, title;
- method (one line), unit, source;
- period (the observation period shown);
- resolution (region, district) and coverage;
- scale: sequential for prices, diverging for changes, warning for signals. Unavailable areas are hatched;
- extrusion: a scale function and a height range in metres. None when the values are signed;
- missing-data behaviour, and the legend drawn from these fields.

Each layer gets its values from a provider hook, which returns:
- the values by SOATO code, with their texts;
- the unit, the period, the data class and the source;
- the domain.

The domain:
- One domain per layer and level, over every period of the series. That way a value gets the same colour and height in
  every region and week, and in hypweb's replay.
- It comes from data's series facts on `/observations/regions` (asked on 2026-12-03). Until they land, the legend says
  the scale covers the shown week.
- Heights start at zero, as bars do: a 5 % price difference is a 5 % height difference, and the colour classes carry
  the spread.

First layers:
- `data.price_level`: sequential, extruded.
- `data.price_change`: diverging on `change_pct`, flat.
- `intl.benchmark_deviation`: diverging, flat, Toshkent shahri only, demo rows with their badge.
- Surveillance and fiscal layers once their endpoints are named.

### 13.4 Embedding

Embedders pass `region`, `district`, `layer` and `frame` and get the selection back. They never pass their own
geometry or scale.
- /monitoring: the overview canvas, replacing `RegionMap`. Its props go to web before anything web mounts changes.
- /issiqlik: landing's regional tab.
- /qayta-korish: hypweb's replay. Frame-driven, on the fixed domain.
- Analyst's `regional_map` block.

### 13.5 Built (directive 11 11.HEAT, 11.MAP, 11.SYNC), as of the final round

- **Registry:** `spatial/layers/registry.ts` lists data's two region layers (`spatial/layers/data.ts`). Both read the republic level's own `/observations/regions` query, so they add no request:
  - `data.price_level`, «Narx»: sequential, on the neutral blue ramp (a higher price is never shown as bad, decision 65);
  - `data.price_change`, «O‘zgarish»: the service's change in per cent, diverging (red for a fall, green for a rise: the user's 12:58 order), with zero as the middle class and a non-zero value never in it; never extruded.
  - Regions without a value read «kuzatuv yo‘q», on every map. The scale covers the shown period, and the legend says so.
- **`spatial/RegionLayerMap.tsx` (the republic map of /hududlar):**
  - the picker «Xarita ko‘rsatkichi» writes `layer` as a selection; the default layer is never written;
  - a region click writes `region`, and a region set by another view is highlighted;
  - hover is shared in memory, never in the URL: the map writes `{ source: 'map', region }` and outlines what another view hovers;
  - a layer id the registry doesn't have is said, and the price is shown instead.
- **`spatial/TerminalMapPanel.tsx`:** web's dock panel on /grafik and /issiqlik, a default export with no props, reading and writing the terminal state only. Without a product, or for a source or product the map's dataset doesn't have, it shows a labelled empty state, never another product's values.
- **`spatial/Map3D.tsx` and `spatial/Map3DCanvas.tsx`: the 3D market map on /monitoring** (`spatial/LazyMonitoringMap3D.ts`):
  - height is the |weekly change|, linear from zero, so the tallest column is the week's largest move (`spatial/regions3d.ts`); colour is the sign;
  - one label per region; a label that would overlap a larger region's becomes a dot (`labelLayout.ts`);
  - a tooltip, and a click that flies to the region and then opens /hududlar on it (`spatial/links.ts`);
  - a product selector, the data-class badge, a legend, a camera reset and fullscreen;
  - without WebGL, the 2D change map (`spatial/MonitoringMapPanel.tsx`) shows the same values.
- **`RegionMap.tsx` layout:** the ranked table sits beside the map only on a wide screen and when the map's own container is at least 48 rem wide; otherwise it goes under the map. A narrow host panel on /monitoring once squeezed the map to 2 px.

## 14. Next stage (not built)

Recorded for the next stage. None of it is shown or claimed in the final:

- /hududlar as the single full-viewport 3D instance with drill-down inside the map (§13.1, §13.2). For now the 3D map lives on /monitoring and /hududlar keeps the flat map.
- District-level layers in the registry, and other owners' layers (intl's Tashkent benchmark, fiscal's receipts) once they serve region values.
- A colour and height scale across the whole series (data's series facts), instead of the shown week only.
- Map frames in the replay (11.REPLAY).
- The mahalla level and store catchments. No data carries mahalla codes, and no store locations are verified (decision 52).
- An offline local copy of the main observation (§9), and the Rive and SHARP evaluations (§8).
