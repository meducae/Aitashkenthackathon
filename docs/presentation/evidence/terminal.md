# Evidence: the market intelligence terminal (directive 12 §10)

Owners: xray-web (this file) with xray-atlas (section «Map (atlas)» at the end, pasted verbatim from atlas).
Read-only, 14:05–14:25 on 2026-12-03.

- **Code:** platform/v1 at 2fd1313, merged into session/web.
- **Live:** https://xray.86-106-181-114.sslip.io, signed in through the one-tap judge persona «Tahlilchi (hakam)» (`POST /api/v1/auth/judge-sign-in {"role":"analyst"}`, decision 51).
- **Snapshot:** `snp_20261203T082107_8e42ed`, built 2026-12-03T08:21:07Z (`GET /api/v1/sources/data-freshness`).
- **Browser:** Chrome through Playwright at 1920×1080.

Re-read every number after the round-2 deploy: a new snapshot changes them.

## What is built and live

### One terminal state in the URL (decision 62)

- **19 keys** (`web/src/workspace/terminal/state.ts:63`): product_id, product_key, region, district, entity, owner, range, from, to, dataset_id, price_type, market, origin, chart, layer, frame, event, case, run.
  - Every value is validated; an invalid one is dropped, never guessed.
  - Old keys (viloyat, tuman, davr, product, mahsulot, dataset, episode, signal_key, eval) are rewritten (`state.ts:196-216`, `:218`).
  - A district sets its region (`state.ts:168`).
- **History:** a selection is a history entry, so Back and Forward restore it; scrubbing replaces the entry (`useTerminalState.ts:62`).
  - Hover is shared in memory only, never in the URL (`web/src/workspace/terminal/hover.ts`).
- **Who reads and writes it:**
  - web's /grafik;
  - intl's market watch and heatmap;
  - atlas's map (region, layer);
  - dna's inspector (`MarketDnaPanel.tsx`: reads entity, product_key, dataset_id, price_type, origin, frame; writes origin);
  - the lead's /issiqlik.
- **Verified live (about 14:21, Playwright, persona «Tahlilchi»):**
  - On `/grafik?product_key=sugar~25740219&dataset_id=narxstat_weekly&price_type=average_market`, clicking the mover «Piyoz +17,57% 16.11–23.11» rewrote the URL to `product_key=onions~579be96c` (same dataset and price type) and the chart redrew.
  - Browser Back restored `product_key=sugar~25740219` and its chart. 0 page errors.
  - Verified locally at 13:01 with intl's «Mol go‘shti» watch row: the dataset switched to narxstat_weekly, the map filled, and Back restored it.

### Terminal shell (TerminalLayout, GAPS 11.SHELL)

- **Panels:** watch, canvas, dock and inspector around one dominant canvas, plus a ticker row and the mode switch (`web/src/workspace/terminal/TerminalLayout.tsx`).
  - Each panel folds, resizes by mouse or keyboard (`Splitter`, :110; arrows, Shift, Home/End, double-click resets) and fills the window (:268).
  - Sizes and folds are kept per browser.
  - Tablet stacks the canvas and dock; phone shows one panel at a time through «Ko‘rsatiladigan panel» (:144).
- **Mode switch live (about 14:18):** 7 modes, «Bozor sharhi · Hududlar · Grafiklar · Issiqlik xaritasi · Tekshiruv · Qayta ko‘rish · Simulyatsiya» (`web/src/workspace/terminal/modes.ts:24-31`).
  - Each mode carries the terminal keys across and drops the page's own keys.
  - In the first check of this session (about 14:12) the live switch listed 6 modes, without «Qayta ko‘rish»; a deploy came in between.
- **On the shell:** /grafik and /issiqlik both render as one screen at 1920×1080 (page height 1.0 viewport), with 0 page errors.

### /grafik, the price terminal (web; `web/src/features/terminal/ChartsTerminalPage.tsx`)

- **Toolbar:** dataset and price type, with the dataset's data-class badge.
- **Movers strip** (ticker row, :293): the dataset's 3 largest rises and 3 largest falls, in green and red with an arrow and the interval. Clicking one selects that product.
  - Source: `GET /api/v1/observations/market-watch?dataset_id=…&origin=observed`, the server's latest comparable change.
  - Live for uzex_monitoring: 277 rows, 107 with a comparable change. The largest rise is Portlandsement `cement~9a154c1d` +32.31% (24.11→02.12); the largest fall is Portlandsement `cement~29fca6f1` −13.09% (26.11→02.12).
- **Quote over the chart** (:176): the latest price, its unit (or «birlik ko‘rsatilmagan»), and the latest comparable change % coloured with its two dates.
- **Watch, compact rows** (:72): name, price and coloured change from the market read model's curated essential-goods rows.
  - Live: one group «Kuzatilgan narxlar», 246 rows, 221 curated. By dataset: uzex_monitoring 212, uzex_weekly_quotes 15, siat_3780 10, narxstat_weekly 9. 84 rows carry a comparable change (`…/market-watch?registry=essential_goods`).
  - intl's full table with filters (:30) and the dataset's own product list fold under it.
- **Canvas:** PriceChart (below).
  - Surveillance episodes appear as amber, labelled, per-enterprise events (:85; `web/src/features/shared/episodeMarkers.ts`), never as the market's own episode. Choosing one selects its enterprise for the DNA inspector.
  - A selection made by another panel that this chart cannot draw is kept and stated («Tanlangan narx qatori bu grafikda yo‘q», :135), never silently replaced.
- **Dock:** atlas's map, only for a dataset with regional values (:312). For uzex the chart takes the height instead.
- **Inspector:** dna's Market DNA, folded to a slim rail until an enterprise is selected (:326).
- **One data origin per analysis:** observed by default; the organizer sample only under `origin=synthetic`, labelled; simulations are refused with a labelled state (`web/src/features/terminal/model.ts`).

### PriceChart on TradingView Lightweight Charts (GAPS 11.LWC; `web/src/charts/price/PriceChartView.tsx`)

- **Library:** lightweight-charts ^5.3.0 (`web/package.json:25`, Apache-2.0), loaded lazily in its own chunk (`PriceChartView-*.js`, 193 557 B in the last local build). Features import `charts/PriceChart`, never the library.
- **Attribution:** the canvas logo is off (:211); every caption links «TradingView Lightweight Charts™».
- **Kinds:** line, area, baseline (from the period's first observation), step, and the reported min–max as a band (`RangeBand`, :265). Never candles: there is no authentic OHLC. A min–max series opens as the band.
- **Primitives:** increase-episode regions with the selected one stronger (:323), benchmark bands (:330), the replay frame line (:332), price levels, and event, signal, episode, data-quality and shock markers (:347). Markers are clickable and also listed as buttons for the keyboard.
- **Intervals:** offered only where two observations fall inside them (:172). An interval or kind it cannot honour is said aloud, not substituted.
- **Interaction:** crosshair hover is shared with the other views (:189); PNG export (:376); a «Qiymatlar jadvali» table of every value (:500).
- **Disclosure:** every chart states source · frequency · unit (null → «birlik ko‘rsatilmagan», :176) · period.
  - Live example: «Manba: narx.stat.uz: hudud va tuman o‘rtacha narxlari (haftalik) · haftalik · so‘m/t · 28.09.2026–23.11.2026 · TradingView Lightweight Charts™».
- **Where it runs live:**
  - /grafik;
  - /tovarlar/:productId (each observed series, min–max as a band);
  - /uzex/:enterprise series: the enterprise's episodes shaded, the previous price as a level, signals as markers, the drill-down opening on the episode window. Verified live at about 14:18: 7 canvases and the TradingView caption.
  - /monitoring's «Narx dinamikasi: Shakar» card (547e3cf). Verified live at about 14:21: 3 TradingView captions on /monitoring.

### /issiqlik, the heatmap mode (built by the lead; `web/src/features/heatmap/HeatmapTerminalPage.tsx`)

The shell with these panels:
- watch: intl's market watch;
- canvas: intl's MarketHeatmap, one equal tile per product coloured by its observed change;
- dock: atlas's map;
- inspector: the top movers.

`ready = true` (`heatmap/routes.tsx:7`). Live: one screen at 1920×1080, 0 page errors.

### Monitoring center and ticker

- /monitoring carries the market ticker (`MonitoringPage.tsx:162`, the ticker's `…/market-watch?registry=essential_goods`) and atlas's 3D map (:194; see «Map (atlas)»).
- Its panels live at about 14:21, in order: «Bozor issiqlik xaritasi», «Hududlar bo‘yicha narx: Shakar», «Narx dinamikasi: Shakar», «Bozor kuzatuvi», «Davom etayotgan o‘sish epizodlari», «Tekshiruv ustuvorliklari», «Maʼlumot yangiligi va sinflari», «Iqtisodiy ko‘rsatkichlar». 0 page errors.

### Surveillance numbers the terminal draws

Source: `GET /api/v1/surveillance/price-episodes` and `/signals` (`limit=1`, `total`), live.

| Dataset | Class | Episodes | Signals |
|---|---|---|---|
| uzex_monitoring | observed_public | 176 (all strict) | 510 |
| uzex_registry_sample | synthetic_evaluation | 112 512 | 60 931 |

The synthetic sample is the organizer's fictional exchange deals. It must never be presented next to, or added to, the observed figures.

Largest observed episode: TRIMARD BIZNES МЧЖ, `lpg~a0f4aa87` range_max, 13.11→17.11, R +35.04%.

### Datasets behind the terminal

Source: `GET /api/v1/observations/datasets`, live.

| Dataset | Class | Market | Frequency | Keys | Coverage | Freshness |
|---|---|---|---|---|---|---|
| uzex_monitoring | observed_public | exchange | day | 277 | 05.11–02.12.2026 | fresh |
| uzex_weekly_quotes | observed_public | exchange | week | 108 | 05.10–16.11.2026 | stale |
| narxstat_weekly | aggregated_observations | retail | week, regions | 37 | 28.09–23.11.2026 | fresh |
| siat_3780 | aggregated_observations | retail | month, city | 41 | 01.2013–10.2026 | stale |
| uzex_registry_sample | synthetic_evaluation | exchange | day | 178 | 01.2022–10.2026 | static |

Freshness comes from `GET /api/v1/sources/freshness`.

### Tests

- 84 pass in 12 files, under var/gate.lock at 547e3cf, covering:
  - `src/charts` (PriceChart with the library mocked, its model);
  - `src/workspace/terminal` (state, history, layout, modes);
  - `src/features/terminal` (/grafik sync, Back/Forward, band, movers, origin rules);
  - episode markers, the workspace rail and the router's error boundary.
- The /uzex series and goods tests assert the inputs PriceChart receives.

## Screenshot states (1920×1080, persona «Tahlilchi (hakam)»)

Wait about 15 s after each load: the market read model is slow on first call.

1. **Linked terminal, the dominant shot.** `/grafik?product_key=sugar~25740219&dataset_id=narxstat_weekly&price_type=average_market`
   - Sugar, narx.stat.uz weekly, 9 points: 12 655 261 so‘m/t on 28.09 down to 12 222 712 so‘m/t on 23.11 (the «Qiymatlar jadvali» on the page; product level = median across regions, per the method note).
   - The movers strip shows the dataset's largest moves; the top rise live was «Piyoz +17,57% 16.11–23.11».
   - Movers strip on top, compact watch with green and red changes, the map dock below, DNA rail on the right.
   - Callouts: the movers strip, the caption (source · frequency · unit · period), the mode switch.
2. **Selection drives every panel.** On state 1, click a region in the dock map, or a row in the watch. The URL gains `region=` (or a new `product_key=`), and the chart, map and watch follow. Press Back: the previous state returns. Two frames side by side.
3. **A mover on the exchange.** `/grafik` with uzex_monitoring, then click «Portlandsement +32,31%» in the movers strip. The quote is coloured and the chart shows the min–max band.
4. **Enterprise series with an episode.** On a slide, mask the seller as «Sotuvchi A» (user order 14:20). `/uzex/TRIMARD%20BIZNES?dataset=uzex_monitoring&product=lpg~a0f4aa87&price_type=range_max&episode=2b7ae1f7a550734fb44f075ecf48cfb9` shows the episode shaded on PriceChart, the previous price as a level, and signal markers.
5. **/issiqlik**, the heatmap mode: tiles by change, watch, map and top movers.
6. **/monitoring**, the ticker over the 3D map: see «Map (atlas)», states 1–3.

## Not done (honest)

- **/monitoring is not on the terminal shell.** It is a long page: 3.0 viewports at 1920×1080, live. Its mode-switch entry exists; its one-screen composition does not.
- **Replay (/qayta-korish, hypweb) is not on the terminal shell either.** PriceChart can draw a replay frame line, but no page feeds `frame` to /grafik yet.
- **No expected band on PriceChart.** The observed-against-expected band exists only per case (hypotheses' `…/cases/{id}/market-events/{id}/observed-expected`). No page passes benchmark bands to PriceChart yet.
- **Episodes only on daily surveillance datasets** (uzex). Weekly and monthly retail series have none by design.
- **No candles, volume or market cap.** No authentic source carries them.

## Risks a juror could raise

- **Short exchange window.** The open uzex.uz window is 05.11–02.12 (28 days), so many exchange series have 2–5 observations, and it has no sugar trades. Plain /grafik opens on an ammonium-nitrate contract whose latest min equals its max (378 182–378 182, 0,00%), so capture state 1 or 3 instead.
- **Units.**
  - Exchange lot prices without a unit say «birlik ko‘rsatilmagan» rather than guess one.
  - Retail series are normalised to so‘m/t: sugar reads 12 222 712 so‘m/t, i.e. 12 222.71 so‘m/kg. Say it aloud, or point to the caption.
- **Repeated names in the watch.** Several «Bug‘doy» rows are different contracts or specs. The compact row and its tooltip (product · dataset · price type, `ChartsTerminalPage.tsx:391`) do not tell them apart; the chart header names the contract once one is chosen (e.g. «… · shartnoma 463665»).
- **Changes are the server's, between comparable observations, with both dates shown.** A rise is not misconduct. Red marks a fall, which is good news for consumers.
- **First load of the market read model takes more than 6 s live.** Panels show skeletons meanwhile. Pre-load before presenting.
- **The DNA inspector stays folded until an enterprise is selected.** Choosing an episode marker on /grafik selects one.
- **Real seller names.** /uzex pages show the exchange's own enterprise names. Mask them on slides («Sotuvchi A»).
- **Sign-in is required.** Use the one-tap judge persona on /kirish.


## Map (atlas)

Written by xray-atlas, read-only, at 14:15. Code: platform/v1 628ab53 (the map code is unchanged since atlas b6195b5). Live: https://xray.86-106-181-114.sslip.io read as the judge persona «Tahlilchi» (decision 51), snapshot `snp_20261203T082107_8e42ed`.

### What is built and live

- **3D market map on /monitoring** (`LazyMonitoringMap3D`; MonitoringPage.tsx:41, :194 on platform/v1).
  - It draws the 14 regions from a local OSM file checked by sha256 (`web/public/geo/uzbekiston-viloyatlari.osm.geojson`; sha256 in `web/src/features/local/regions.ts:26`). There are no tiles and no external requests.
  - **Camera:** 45° pitch (`spatial/Map3DCanvas.tsx:18`), with rotate, pitch, compass, zoom, a camera reset and fullscreen.
  - **Height:** the |weekly price change|, linear from zero and never negative. The tallest column is the week's largest |change|, at 120 000 m (`spatial/regions3d.ts:11`).
  - **Colour:** rise in `--tz-color-up` (green), fall in `--tz-color-down` (red), unchanged in `--tz-chart-flat` (`Map3DCanvas.tsx:120-126`).
  - **No data:** no height, and the label reads «ma’lumot yo‘q». No value is ever filled in.
  - **Labels:** one per region, with the name and the change with its arrow. Labels that would overlap a larger region's become a dot (`Map3DCanvas.tsx:79`).
  - **Hover tooltip:** value, change, week and source.
  - **Click:** flies to the region, then opens /hududlar on it (`Map3DCanvas.tsx:108-109`; `spatial/links.ts:5`).
  - **Controls:** a product selector (sugar by default) and the source with its data-class badge «Agregat kuzatuv».
  - **Legend:** metric, method, height rule, colours, missing-data rule, source and week.
  - **Without WebGL:** a 2D choropleth with a ranked table.
- **/hududlar, regional and district drill-down:**
  - republic → region → district for all 14 regions;
  - 201 district polygons drawn: 13 files in `web/public/geo/tumanlar/` with 189 features, plus `toshkent-tumanlari.osm.geojson` with 12;
  - the source lists 206 district codes (`tumanlar/PROVENANCE.md:54`). Five district-level cities have no OSM boundary: listed in the table, not drawn (PROVENANCE.md:79).
  - Breadcrumbs. Back and Forward restore every choice.
  - The district evidence sheet links each value to its source line.
  - In the production navigation («Mahalliy bozorlar») and the mode switch («Hududlar»); `ready = true` at web/src/features/local/routes.tsx:9.
- **Map layer registry** (`spatial/layers/registry.ts:9`): two layers, `data.price_level` «Narx» (neutral blue ramp) and `data.price_change` «O‘zgarish» (red, amber, green), at `spatial/layers/data.ts:90` and `:103`.
  - The picker «Xarita ko‘rsatkichi» on /hududlar switches between them.
  - Regions without a value read «ma’lumot yo‘q».
- **Linked interactions (shared URL state, decision 62):**
  - A region click writes `region` (a history entry) and the picker writes `layer` (`spatial/RegionLayerMap.tsx:47`, `:63`). A region chosen in another view is highlighted on the map.
  - Hover is shared in memory, never in the URL: the map writes `{ source: 'map', region }` and outlines what another view hovers (`RegionLayerMap.tsx:33`, `:65`).
  - `TerminalMapPanel` (`spatial/TerminalMapPanel.tsx:14`, no props) is web's /grafik dock map. It reads and writes only the URL state.

### Numbers (live, `GET /api/v1/observations/regions?dataset_id=narxstat_weekly&product_key=sugar~25740219&price_type=average_market`)

- **Source:** «narx.stat.uz: hudud va tuman o‘rtacha narxlari (haftalik)», provenance `aggregated_observations`. Week of 23 Nov 2026 (period 2026-11-23, published 25 Nov), compared with 2026-11-16. Coverage 2026-09-28 to 2026-11-23.
- **Coverage:** 14 of 14 regions have a value (`quality.coverage`).
- **Toshkent shahri:** 12 419.26 so‘m/kg, +0.68% (+83.33 so‘m), the only rise of the week.
- **Falls:** the other 13 regions fell. The largest is Namangan at −1.16% (−146.88 so‘m), then Navoiy at −1.06%, so Namangan is the tallest column. The smallest fall is Toshkent viloyati at −0.09%.
- **Series facts** (the same response's `facts`, every period at region level): value min 11 697.29 and max 13 507.66 so‘m/kg (11 697 291.67 and 13 507 663.49 so‘m/t), largest |change| between consecutive weeks 1.8%.
- **District evidence, Yashnobod** (`GET /api/v1/geographic-markets/observations?…&region_id=toshkent_shahri&price_type=district_average`):
  - 13 000 so‘m/kg on 18 Nov, then 12 916.67 on 25 Nov: −83.33 so‘m (−0.64%);
  - source narx.stat.uz/data, line 4515 (previous line 4522), observation `1726290:174:2026-11-23:district_average`;
  - Toshkent shahri has 11 districts × 9 weeks = 99 observations.
- **Build** (platform/v1 628ab53): MapLibre GL JS 6.20.0 (`web/package.json:26`) in a lazy chunk of 1 093 231 B; the index chunk is 392 673 B (budget 400 000).
- **Tests:** 178 pass (24 files) across `src/features/local`, `src/features/monitoring` and `src/app` (vitest, under var/gate.lock, at platform/v1 628ab53).
  - `spatial/regions3d.test.ts`: heights linear from zero, sign.
  - `spatial/RegionLayerMap.test.tsx`: state write and highlight, hover both ways, layer switch, unknown layer.
  - `spatial/MonitoringMapPanel.test.tsx`: the 2D panel and the 3D map's fallback.
  - `LocalMarketsPage.test.tsx`: drill-down, history, link notices.
- **Browser** (Chromium, 1440 and 390, ± reduced motion): 14 labels, the tooltip, the click through to /hududlar, 0 console errors, 0 external requests.
- **Live, signed in at 390:** /monitoring renders the 3D map with 14 labels (10 as dots at that width); /hududlar renders the map and the picker; 0 console errors.

### Screenshot states (1920×1080, judge persona «Tahlilchi»)

1. **/monitoring, the 3D map as the dominant canvas.** Shakar, week of 23 Nov: one green column (Toshkent shahri), the rest red, Namangan the tallest. Wait until the labels show.
2. **Same view, hover on Toshkent shahri.** The tooltip shows the price, +0.68%, the week and the source.
3. **Fullscreen 3D.** Press «To‘liq ekran» at the map's top left. Rotate a little with the right mouse button to show depth.
4. **Change heatmap on /hududlar:** `/hududlar?product_key=sugar~25740219&layer=data.price_change` shows the 14 regions in red, amber and green with the ranked table.
5. **Drill-down:** click «Toshkent shahri» (or open `/hududlar?product_key=sugar~25740219&region=1726`) for its districts with labels. Then Yashnobod (`&district=1726290`) opens the evidence sheet with −83 so‘m and source line 4515.
6. **Linked interaction:** in the /grafik dock map, click a region. `region=` appears in the URL and the views that read it follow; web documents that side.

### Not done (honest)

- /hududlar itself is still the flat (2D) map. The single full-viewport 3D instance with in-map drill-down (design §13.1) is not built; the 3D map lives on /monitoring.
- No district-level layers. Intl's Tashkent benchmark and fiscal's layers are not in the registry yet.
- No mahalla level and no store catchments: there is no data with mahalla codes and no verified store locations.
- The map's colour and height scale is the shown week only. The series-wide facts (1.8%) are served but not yet used by the map.

### Risks a juror could raise

- **These are published weekly averages, not seller or transaction prices.** narx.stat.uz region and district averages (aggregated observations, 9 weeks). The API says so: «Qiymatlar manbaning hudud statistikasi (o‘rtacha narx), sotuvchi narxi emas».
- **The tallest column means "largest move this week", not "a large move".** This week's maximum is 1.16%; the series maximum is 1.8%. The legend names the maximum («eng baland ustun = 1,16%»).
- **Red marks a price fall** (market colours, the user's 12:58 order). For consumers a fall is good news, so say it aloud. Price levels use a neutral blue: a higher price is never shown as bad (decision 65).
- **Administrative boundaries are not market boundaries.** The district endpoint states this as its own limitation.
- **In the dense east, labels become dots at national zoom.** Values are in the tooltip, the ranked table and the hidden list.
- **WebGL is required for 3D.** Without it the 2D choropleth shows the same values.
- **The live site needs sign-in.** Use the one-tap judge persona.
