# «Narx nazorati»: the district price workspace (directive 06)

Deliverable of directive 06 (`docs/directives/06-narx-nazorati-visual-brief.md`) under README decisions 12 and 13.
Owner: session atlas (`/hududlar`, `web/src/features/local`, `web/public/geo`). Frames 3–5 belong to other sessions
and are described here only so the 90 seconds hold together.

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

`web/src/features/local/selection.ts` holds the selection: product key (`mahsulot`), period (`davr`) and district by
SOATO code (`tuman`), plus the synthetic mode flag (`eval`). It lives in the URL, so the map, the date strip, the
chart, the table and the evidence sheet read the same value, and a copied link reproduces the observation. Other
screens use `localHref()` to link to an observation and `useLocalSelection()` to read it. The date strip moves only between observed periods. A missing week stays
a visible gap and is never interpolated.

## 6. Assets

| Asset | Licence | Size | Notes |
|---|---|---|---|
| `web/public/geo/toshkent-tumanlari.osm.geojson` | ODbL 1.0 | 151 kB (gzip about 50 kB) | Verbatim, with sha256, relation versions and the fit check in `PROVENANCE.md` |
| SOATO → OSM key table, `web/src/features/local/districts.ts` | — | — | 12 codes from the narx.stat.uz files, cross-checked with OCHA COD-AB pcodes |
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

## 10. 48-hour order (riskiest dependency first)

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
| `routes.tsx`, `pages.tsx` | Route `/hududlar`, lazily loaded. `ready` stays false until the browser checks of §9 pass on the merged stack. |
| `LocalMarketsPage.tsx` | Composition (§3): product picker, headline with the as-of day, map and date strip, evidence sheet, dated table, SIAT panel, limitations. |
| `api.ts` | `narxstat_weekly` only (`MAP_DATASET_ID`); `GET /geographic-markets/observations` with `region_id=toshkent_shahri`; datasets and series. Lineage goes through the shared `features/shared/sourcesApi.ts`. |
| `model.ts` | Rows of the observations table by column name; the shown value (published text and unit label) and change (`published_change`, else `change`); level classes. One basis per compared set: a period (map, legend, table) or a series (sheet, chart) is shown in its published unit only when every row has one and it is the same, otherwise all in the snapshot unit. No client-computed figure. |
| `selection.ts` | The one selection (§5). A product named in the link that is malformed or that the dataset does not have gets «So‘ralgan mahsulot topilmadi» (no other product shown in its place, one button to the default); a week without observations, a `davr` that is no calendar day (2026-13-45, 2026-02-30) and a malformed or unknown district code each get a notice line saying what is shown instead. Rejected link values are shown back verbatim (cut at 40 characters, never inside one; control and direction characters shown as «�»; escaped by React) and never sent to a service. A rejected value stays in the link until that value itself is changed, as a valid but absent one does, so an unrelated click never erases it or its notice. Never a silent swap. |
| `districts.ts` | SOATO → OSM relation key table and the name fallback (§1). |
| `MapArea.tsx`, `DistrictMap.tsx`, `geometry.ts`, `colors.ts` | WebGL check and lazy map; local GeoJSON checked against its sha256; feature-state fills; HTML label buttons placed inside each district; attribution. |
| `choropleth.ts`, `mapSupport.tsx`, `webgl.ts` | The map core shared by the district and region maps (lazy chunks only): boundary file loaded and checked against its sha256, level fill, hatch for no data, ink selection on a paper casing, hover and focus outline, OSM attribution, no tiles or glyphs. Outside the chunk: the WebGL check, the error boundary and the attribution line. |
| `regions.ts`, `RegionMap.tsx`, `RegionMapCanvas.tsx` | The national heat view for the command center (directive 08, mounted by xray-web on /monitoring): the 14 units by SOATO code (`viloyat_saoto`, line-cited) with OSM relations and the server's region ids (paired through ISO 3166-2; `soatoByRegionId`). Props: values per code (host-formatted texts), title (accessible name and caption), legend, selection, data class, `tableLayout` below or beside from 1280 px. Height from the host's `--region-map-height`. The ranked table is the keyboard path and the view without WebGL; only a region with a value can be selected, from the table or the map. The pointer tooltip opens toward the map's centre. Boundaries: `public/geo/uzbekiston-viloyatlari.osm.geojson` (PROVENANCE.md). |
| `DateStrip.tsx` | Radio group over observed periods; gaps as text. |
| `DistrictTable.tsx` | The dated table (all 12 districts), the no-WebGL path. |
| `EvidenceSheet.tsx` | Value, change and rounding rule, observed-weeks chart (a tick at every observed week; dates for the selected week and every k-th week from it, at most four, `labelledIndices`), both source rows and the row check. Under the change: hypweb's `HypothesisEntry` («Tekshiruv ochish», decision 16), hidden without `cases.create`, creating a case only after confirmation with one dataset, the region, the product key and the two periods behind the change; the district is also passed as `entity_ids: ['narxstat:<SOATO>']` (the stat agency's district aggregate, never the city row `narxstat:1726`) and `market_id: 'district:toshkent_shahri:<SOATO>'` (the pinned GeographicMarket form), and named in the title and summary. |
| `CityContext.tsx` | SIAT 3780 monthly context with the period mismatch stated. |

Tests: `model.test.ts` (decimals, formatting, rows, changes, joins), `districts.test.ts` (key table against the stored
GeoJSON and its sha256, label points, selection), `LocalMarketsPage.test.tsx` (the §9 checks on the dna contract shape
with the real rows, lines and sha256 of the three files; the quarantined dataset is never requested).
