# Draft GAPS rows: xray-web (final round, 2026-12-03)

A draft for the supervisor to merge into `docs/directives/GAPS.md`; this file never edits GAPS.md or PROGRESS.md
itself. Each row is xray-web's own reading of its code on branch final/xray-web (cut from platform/v1 877b019).
Unbuilt parts are marked **next stage**.

## Rows for the final-integration table (Area | Status | Built, and what is missing | Owner)

| Area | Status | Built, and what is missing | Owner |
|---|---|---|---|
| 11.SHELL, 11.SYNC | partial | One `TerminalLayout` and one URL state (19 keys, `web/src/workspace/terminal/state.ts:63`) drive /grafik and /issiqlik: market watch, price chart, heatmap, regional map, top movers and the Market DNA inspector. A selection is a history entry; Back and Forward restore it (verified live on 2026-12-03). The mode switch lists only ready areas (`modes.ts:35-37`). **Next stage:** /monitoring on the shell (it stays a long page); replay feeding `frame` to /grafik; browser sync tests (review). | web |
| 11.LWC | partial | PriceChart on TradingView Lightweight Charts 5.3 on /grafik, /tovarlar/:productId, the /uzex enterprise series (episodes shaded, the previous price as a level, signal markers), /monitoring's price card, the hypotheses' observed-against-expected chart and the simulator. Min–max as a band (never candles), intervals, crosshair shared with the other views, PNG, a table of values; the price axis in the Uzbek number format. **Next stage:** benchmark or expected bands fed on /grafik; the replay frame line fed by a page. | web |
| 08.S3 | not built | **Next stage:** the /tovarlar list redesign. | web |

## Rows for the section 11 table (# | Requirement | Status | Owner | Evidence)

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 11.SHELL | One terminal shell with seven mode routes, panels that collapse, resize and go fullscreen, phone and tablet compositions | partial: /grafik and /issiqlik on the shell; **next stage:** /monitoring on the shell | xray-web | `web/src/workspace/terminal/TerminalLayout.tsx`; README decision 61 |
| 11.LWC | PriceChart on Lightweight Charts with primitives, intervals and interactions | partial: done on the core screens; **next stage:** expected bands and the replay frame fed by pages | xray-web | `web/src/charts/price/PriceChartView.tsx`; README decisions 63, 67 |
| 11.SYNC | Map, market watch, charts, heatmap and inspector synchronised | partial: done on /grafik and /issiqlik through the URL state; **next stage:** browser sync tests | xray-web (state), every view owner; xray-review (browser tests) | `web/src/workspace/terminal/useTerminalState.ts`; README decision 62 |
