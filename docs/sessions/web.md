# Session `web`: the workspace screens (directive 04, stage F)

Read `docs/sessions/_common.md` first. Lead session: `competition-xrayai-d2`. Branch `session/web`.

## Goal
The analyst's daily tool: a dense, precise UZEX/essential-goods monitoring matrix and a Monitoring Center. Then Market
DNA, Price Explanation, Local Markets and the Simulation Lab screens as their APIs land. All of it is mature
institutional software, not an AI dashboard.

## Your files
- `web/src/features/**`: every area folder, `routes.tsx` with its `ready` flag, pages and components. `registry.ts`
  is lead glue; do not edit it.
- `web/src/pages/HomePage.tsx` sections after the hero only, `web/src/pages/home/**` and `web/src/content.ts`.
- Do not change `web/src/intro/**`, `app/`, `workspace/`, `charts/`, `api/client.ts`, `lib/format.ts`,
  `design-system/{tokens.css,motion.ts}`. Those are lead-owned; ask for changes.

## Design (binding; see docs/directives/README.md)
- Learn from UZEX-final, read-only at `~/Desktop/UZEX-final`: `docs/DESIGN_SYSTEM.md`, `web/src/shared/design-system`,
  shell and feature screens, and the screenshots in `docs/design/screenshots`.
- Light and flat: no shadows, glows or gradients.
- The workspace uses compact density, with 4–8 px radii via tokens and dialogs at most 12 px.
- Tabular figures. Status is never shown by colour alone. Red only for documented monitoring conditions, always with
  an icon or text.
- Use the ported components in `web/src/design-system/components` and `<Icon>` from `design-system/icons`; no icon
  packages.
- Charts: `<Chart>`, `<ResultChart>` and `buildOption` in `web/src/charts`, ECharts only.
- Motion: `motion` with `MOTION_MS` tokens, functional only, with reduced motion respected.
- Uzbek Latin copy. Data-class badges:
  - "Kuzatilgan · ochiq manba" (observed_public), "Kuzatilgan · ruxsatli" (observed_authorized);
  - "Agregat kuzatuv" (aggregated_observations), "Baholangan" (estimated_parameters);
  - "Sintetik baholash" (synthetic_evaluation), "Simulyatsiya" (simulation_output).
  - Labels are in `DATA_CLASS_LABELS_UZ`; mirror them in a small module of yours.

## Screens, in order
1. **UZEX kuzatuvi** (`/uzex`), the centrepiece (04 area 2 and the frontend section). API: `contracts/surveillance.py`;
   TS types in `web/src/api/generated/contracts.ts` (`MatrixResponse`, `Episode`, `SurveillanceSignal`).
   - **Matrix:** enterprise × date, with sticky entity identifiers and date headers, virtualised rows and columns
     (`@tanstack/react-virtual`), conditional highlighting from the API's flags and legend, consecutive-episode
     grouping, inline sparklines from real data, sortable metrics, keyboard navigation and a linked detail inspector.
   - **Clicking an episode** opens its analytical detail: series chart, before and after prices, cumulative R, rule
     with threshold, evidence rows and the "create investigation" action once investigations exist. Not a generic
     modal.
   - **Filters:** registry, product, enterprise, dates, price type, episode mode, minimum move. All live in the URL.
   - **Export:** `matrix.xlsx` with the current filters.
   - **Upload:** a CSV verification panel (`POST /surveillance/verify-upload`) that shows the recomputed card with line
     numbers. This is the judge's path.
2. **Monitoring markazi** (`/monitoring`):
   - recent price events, ongoing increase episodes and supply changes where they exist;
   - economic indicators (USD/UZS) and investigation priorities;
   - data freshness and data classes.
   - Every figure comes from an API. There are no decorative KPI cards.
3. **Muhim tovarlar** (`/tovarlar`): the two registries (`/regulatory/*`) with legal source, edition date and
   coverage by observed datasets; product pages with observed wholesale and retail dynamics.
4. **Ma’lumot va metodologiya** (`/manbalar`):
   - source registry, inventory, quality, ingestion history and freshness;
   - registry versions, methods and parameter provenance;
   - integration status, including Soliq "awaiting authorization".
5. As APIs land: **Korxonalar va Market DNA**, **Narx izohi**, **Mahalliy bozorlar** (district level) and
   **Bozor simulyatori**.
   - The simulator layout: scenario editor and assumptions on the left; response charts and a playback of computed
     states on the right, with baseline-versus-scenario comparison. Playback never fabricates observations.
6. Public landing (`/`) after the intro: a few editorial moments only, with charts from real public APIs labelled
   with their observation period. The intro itself is untouched and its tests stay green.

## Working without the API yet
The backend endpoints arrive from sessions `data`, `surveillance`, `dna` and `simulation`. Until then:
- build against the generated types;
- test components with fixture objects in tests only;
- keep each area `ready = false`.

Set `ready = true` only when the screen shows real computed results from the merged API. Verify in a real browser at
desktop, tablet and mobile widths: run the API (`cd server && uv run xray serve`) and the web (`npm run dev`).

## Done when
For each screen:
- typecheck, lint, unit tests and build pass;
- verified in a browser with real data;
- empty, loading and error states are present, with keyboard access;
- desktop, tablet and mobile layouts work.

Commit per screen, then message the lead.
