# Draft: hypweb's rows for GAPS.md and PROGRESS.md (final round F1)

The supervisor merges every session's draft into `docs/directives/GAPS.md` and `docs/PROGRESS.md` in one pass. This file
rewrites only xray-hypweb's rows to match the code on `final/hypweb`, which is cut from `platform/v1` 877b019. It edits
neither document directly. Unbuilt items are marked **next stage**.

## GAPS.md, final status table (replaces the rows of 2026-12-03 13:35)

| Area | Status | Evidence and what is missing | Owner |
|---|---|---|---|
| 07.R1-R7 | done except R6 | `/tekshiruvlar/:id/gipotezalar` is a case sub-route. It is mounted unconditionally (`app/router.tsx`) and needs no `ready` flag. Six regions are on the page: event summary, observed against expected on PriceChart (the «N ta davr» caption), hypothesis matrix, evidence inspector, factor explanation and action queue. Every number comes from the hypotheses, explanation and surveillance APIs over the current snapshot. Method, model and methodology are shown by Uzbek name and version; the raw ids appear only in tooltips (F1). **Next stage:** R6, the counterfactual laboratory, as its own region (today a drawer); the residual path drawn on the observed-against-expected chart; factor contributions overlaid on PriceChart. | hypweb |
| 07.VIS | partial | Tokens, density, market colours (up and down) and PriceChart. Live audit on 877b019: 0 console errors and 0 failed requests at 1440 and 390 on all three demo cases; nothing wider than the screen at 390. **Next stage:** the one-screen layout. The page is 6 to 7 screens tall at 1440 and about 10 at 390. | hypweb |
| 09.UZEX, 09.CANVAS | partial / next stage | Engine, matrix, episode page and context exist (surveillance). **Next stage:** the matrix cell opening the inspector; one unified investigation canvas on the case workspace, with hypweb's blocks on PriceChart. | surveillance, hypweb |
| 11.REPLAY | hidden in the final; next stage | Built: `GET /surveillance/replay` (surveillance) with the replay block, controller and mode at `/qayta-korish`, driven by the terminal state's keys. Review's live verdict on 877b019 was hide (`docs/PRODUCT.md`): `ready = false`, so the terminal's mode switch lists it in development only; the event strip's «Bozorni takrorlash» link is removed; code and route stay, reachable by URL. **Next stage**, already on `session/hypweb` and not in F1: the event link opens 14 days before the event (6a37bc9; live, 4–21 recorded dates instead of 1); a plain Uzbek empty state (ec0393d). Still to build: entry from `/grafik`'s default range price type (today a 422 `unknown_series`); map frames in the replay (atlas). | hypweb, surveillance, atlas |

## GAPS.md, detailed requirement rows

| Area | Status | Owner | Evidence |
|---|---|---|---|
| 07.R1 to 07.R5, 07.R7 | done: real API on the deployed demo (three demo cases, the sugar case TK-2026-0003 included) | xray-hypweb | `docs/presentation/evidence/hypotheses-workspace.md` |
| 07.R6 | partial: the counterfactual laboratory is a drawer from the matrix. **Next stage:** its own region | xray-hypweb | `web/src/features/hypotheses/CounterfactualLab.tsx` |
| 07.VIS | partial: tokens, density, colours, PriceChart. **Next stage:** one-screen layout | xray-hypweb | |
| 11.REPLAY | hidden in the final (`ready = false`, no core link). **Next stage:** see the final status row | xray-hypweb (mode and dock), xray-surveillance (frames), xray-atlas (map frames) | README decision 46 |
| 09.CANVAS | **next stage:** the unified investigation canvas with market replay | xray-surveillance, xray-hypweb | README decision 46 |

## PROGRESS.md

- **Merged screens:** the line «`/tekshiruvlar` with the hypotheses workspace» stays. Add: «`/qayta-korish` (the
  terminal's Replay mode) is hidden in the final: `ready = false`, reachable by URL, next stage.»
- **Readiness table:** the `hypotheses` row stays `false`. That flag now governs only `/qayta-korish`
  (`features/registry.ts`). `/tekshiruvlar/:id/gipotezalar` is a case sub-route, mounted unconditionally and shown with
  `cases`.
