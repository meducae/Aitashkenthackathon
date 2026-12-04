# GAPS.md rows from session atlas (final round, 2026-12-03)

A draft for the supervisor's merge into `docs/directives/GAPS.md`; GAPS.md itself is not edited here. Each row below
replaces the row with the same id in the named table of GAPS.md, word for word. Anything that is not built is marked
**next stage**, per `docs/PRODUCT.md` (final-round rule 4). Evidence is on `platform/v1` 877b019 and the branch
`final/atlas`. For rows that other sessions share, only atlas's part is stated; their parts stay as their owners
report them.

## Summary table (top of GAPS.md)

| # | Status | Note | Owner |
|---|---|---|---|
| 06.1, 06.2 | done | District maps of all 14 regions with lineage; the −83 evidence sheet with both source lines; NARX-NAZORATI §9 passes on the live demo (accept06, f9f5936). | atlas, narx06, accept06 |
| 06.6 | partial | Tabular numbers and sign arrows; exact differences in Uzbek notation. Deviation by the user's 12:58 order: red marks falls on the change layer and the 3D map; levels stay neutral (decision 65). | atlas, narx06 |
| 06.7 | partial | MapLibre GL JS 6.20.0 adopted and lazy, OSM boundaries checked by sha256, no tiles or external requests. Next stage: Rive and SHARP evaluations. | atlas |
| 06.9 | partial | Keyboard and reduced-motion drill-down verified; −83 recomputed from the source rows. Next stage: an offline local copy of the main observation; a store layer. | atlas |
| 09.LOC | partial | Districts of all 14 regions on real OSM boundaries (201 drawn; 5 district-level cities without an OSM boundary are listed, not drawn). Next stage: mahalla aggregation and store catchments (no data carries mahalla codes; no verified store locations, decision 52). | atlas |
| 11.MAP, 11.HEAT | partial | 3D market map of Uzbekistan on /monitoring (height by the weekly change, colour by sign, labels, fly-to, fullscreen, 2D fallback); the level and change layers on /hududlar through the layer registry; the map dock on /grafik and /issiqlik; intl's product heatmap. Next stage: /hududlar as the single full-viewport 3D view; district, intl and fiscal layers; a colour scale across the whole series; enterprise cells. | atlas, intl, surveillance |

## 11: spatial market intelligence and financial terminal

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 11.MAP | Full-viewport 3D map: real boundaries, pitch, bearing, fly-to, drill-down, layer registry, extrusion, fullscreen, 2D fallback | partial: the 3D map on /monitoring (pitch 45°, rotate, fly-to then /hududlar, extrusion by the weekly change, fullscreen, 2D fallback without WebGL); the layer registry on /hududlar. Next stage: /hududlar as the single full-viewport 3D instance with drill-down inside the map | xray-atlas | README decisions 63-65; `docs/design/NARX-NAZORATI.md` §13.5 |
| 11.HEAT | Product, regional and enterprise heatmaps with drill-down | partial (atlas's part): the regional change layer on /hududlar (diverging, zero as its own class, «kuzatuv yo‘q» without a value) with the drill-down to districts. Next stage (atlas): district-level layers | xray-landing (mode and product tiles), xray-atlas (regional map), xray-surveillance (enterprise cells) | README decision 68 |
| 11.REPLAY | Market time machine across charts and map on recorded frames | atlas's part: next stage (map frames in the replay are not built) | xray-hypweb (mode and dock), xray-surveillance (frames), xray-atlas (map frames) | README decision 46 |

## 09: master optimization

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 09.LOC | Local market intelligence on authentic geography | partial: districts of all 14 regions on real OSM boundaries, republic → region → district with lineage. Next stage: mahalla aggregation (no data carries mahalla codes) and estimated catchments from verified store locations (none verified); honest empty states until then (decision 52) | xray-atlas, xray-dna | `web/public/geo/tumanlar/PROVENANCE.md` |

## 08: UI/UX repositioning

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 08.S6 | Local Market Intelligence, map-led | done: `/hududlar` in production (`ready = true`), map-led at every level, on narxstat_weekly's region and district averages; the price-type defect is fixed | xray-atlas | `web/src/features/local/routes.tsx`; NARX-NAZORATI §9.2 |

## 06: «Narx nazorati» visual brief

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 06.1 | Tashkent district map: paper basemap, Uzbek district names, «Shakar · 25-noyabr 2026», per-district values, separate legends for level and weekly change, quiet hatching without data; geometry checked for name, source, date, licence and fit; dated district table without WebGL | done: in production (`ready = true`); MapLibre 6.20.0 (lazy) on local OSM district geometry (ODbL, relation versions and sha256), no tiles or external requests; hatching reads «kuzatuv yo‘q» | xray-atlas (UI), xray-data (boundaries and licences) | `web/public/geo/PROVENANCE.md`; NARX-NAZORATI §9.2 |
| 06.2 | Region → evidence: Yashnobod sugar 13 000 / 13 000 / 12 917, «−83 so‘m», source, date, district and column leading to the original row; one selection for map, strip, note and chart; no animation of unobserved days | done: the evidence sheet with «−83 so‘m», both source rows via lineage (file, line, sha256) and the agree check, on the shared snapshot and the live demo | xray-atlas, xray-data | NARX-NAZORATI §9.2 |
| 06.6 | Visual language: atlas, product label, price journal; tabular numbers; red only for an openable rule; direction by sign and number besides colour | partial: as in the summary row (the user's 12:58 order puts red on falls on the change layer and the 3D map) | xray-atlas, xray-web | `docs/design/DESIGN_SYSTEM.md` |
| 06.7 | Technology evaluations with official docs, terms and fallbacks: MapLibre GL JS and local GeoJSON, PMTiles, Rive (only if `motion` cannot), Apple SHARP (optional, labelled) | partial: MapLibre GL JS 6.20.0 adopted (BSD-3-Clause; lazy chunk); PMTiles not needed; OSM geometry accepted, two other boundary sets rejected for misfit. Next stage: Rive and SHARP evaluations | xray-atlas | NARX-NAZORATI §8 |
| 06.8 | Deliverable `docs/design/NARX-NAZORATI.md` | done: kept in step with the code; §13.5 lists what is built and §14 the next stage; §2 and §10 are history after `docs/PRODUCT.md` | xray-atlas | `docs/design/NARX-NAZORATI.md` |
| 06.9 | Acceptance: −83 recomputed from source rows; another district updates value and source; mismatched periods shown openly; synthetic store label on every view; offline main observation from a local copy; keyboard-only and reduced motion reach the same observation | partial: all checks but the offline copy pass on the live demo (NARX-NAZORATI §9.2). Next stage: the offline local copy | xray-atlas, supervisor | NARX-NAZORATI §9.2 |
