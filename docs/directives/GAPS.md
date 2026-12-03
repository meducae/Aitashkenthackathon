# Directive gaps (01–05): status of every requirement area

Directive 05, item 6 and README decision 8: nothing from 01–05 is silently dropped. Each row is one requirement area,
with its status, its owner session and the evidence on `platform/v1` at **a3c55e7**. The review session drafted the
table on 2026-12-02 (read-only) and checked the evidence it cites. Update a row whenever its status changes.

**Lead updates (2026-12-02, third pass, evening):** statuses and evidence after the merges of investigations, the fiscal connector, the landing's current numbers with proof, `/hududlar`, the decision history, the hypotheses workspace and the open-window rule; evidence ids are merge commits on `platform/v1`.

**Lead updates (2026-12-02, second pass):** rows 05.7 and 05.8 added (directive 05 item 7, fiscal context); statuses updated after the merges of web, simulation, data, DNA, analyst, simweb and landing. Earlier: 05.5 done (c8b919c); owners assigned for 01.F10, 01.ME, 01.MF and 04.AUC.

**Statuses:**
- **done**: implemented on `platform/v1`, with evidence checked by the review session.
- **in progress**: partly built; the missing part is named.
- **not started**: nothing on `platform/v1` yet.
- **not possible**: blocked by a missing external prerequisite, which the row names.

**Readiness.** No workspace area has `ready = true` on a3c55e7: all 12 `web/src/features/*/routes.tsx` export
`ready = false`. A screen therefore counts as in progress at best until its slice is verified on real data.

**Checks run on a3c55e7:**
- web: `npm run typecheck` ok; `vitest` 24 files, 170 tests passed.
- server: `pytest` result in the last section.

## Final status (2026-12-03, 13:35), from each owner's code-based report

Collected by the lead after the final integration (platform/v1 49c96fd and the docs commit that adds this section).
Each line is the owner's own reading of its code; rows not listed keep their status below. Live means the public demo
(xray.86-106-181-114.sslip.io) on the server's snapshot snp_20261203T082107_8e42ed.

| Area | Status | Built, and what is missing | Owner |
|---|---|---|---|
| 01.F4 | done | Superseded by 04.4: the market_dna module and screens. | dna |
| 01.F5 | done (code) | Signal lists and cards, cases queue with the demo badge, seed-demo. Live needs a surveillance run and seed-demo on the current snapshot (done on the server at 13:26). | surveillance |
| 01.F6 | partial | Cases, members, evidence, notes, reports, case page, demo cases. Missing: the case canvas on PriceChart with hypweb's blocks. | surveillance |
| 01.F7 | done (code) | Receipt checks and the authorized-export format. Real authorized data awaits access. | fiscal |
| 01.F9 | partial | AnalystContext resolved server-side, the chip, openAnalyst() and OpenAnalystLink. Missing: no view mounts the link yet. | analyst |
| 01.D1-D4 | done | Receipt rules FV01-FV12, duplicates FC01/FC02, three signal classes, eight reliability states with review UI. | fiscal |
| 01.D5 | partial | Fiscal analysis uses eligible receipts; other engines have no eligible-versus-all comparison. | fiscal, others |
| 01.D6 | done (as decided) | No cashback data stored; sampling bias stated per path. | fiscal |
| 01.MG | partial | Ranking by tier and magnitude, case priority with contributors. Missing: one combined queue across engines. | surveillance |
| 01.ME | not done | No ML model in server/src; the evaluation harness exists to measure one. | simulation |
| 01.MF | not done | No network module (contracts/network.py only). | dna |
| 02.4 | done | /ai-analyst with the typed block registry, evidence panel, exports, sessions; live run confirmed on the public demo. | analyst |
| 03.DoD | partial | Real tools, charts, evidence, sessions, modes, limits, audit; live run done. The public snapshot now has the uzex.uz datasets (13:23); a price question on them was not re-run. | analyst |
| 04.SRC | partial | Adapters, idempotent ingestion, drift, robots, the 28-day rule, daily collection on the dev machine. Missing: no collector on the server; its uzex.uz files were uploaded by hand (13:23). | data |
| 04.RET | partial | SIAT monthly and narx.stat.uz weekly (37 products, 14 regions, districts), live on the server. Missing: a store-level census. | data |
| 04.2 | done (code) | Matrix, filters, episodes, red only for documented conditions, source inspection, Excel export, cases from signals. | surveillance |
| 04.4 | done | /korxonalar master-detail, decision history, profiles and intervals. Promotion and availability parameters stay not identifiable until the retail contract feeds them. | dna |
| 04.5 | partial | Explanation backend and /narx-izohi request and run pages. Missing: a link from surveillance alerts and episodes. | dna |
| 04.CAL | done | Observed targets in independent windows, the admissibility gate, location_dispersion_sd. Markup and procurement dispersion stay labelled assumptions; the demo calibration is not built. | simulation |
| 04.DET | done | Production detectors run truth-blind with metrics. Missing: the per-period detector-response time axis. | simulation |
| 04.CI | done | Consumer impact with paired intervals. Consumer surplus is null under logit demand (stated); no weekly grouping. | simulation |
| 04.AUC | not done | No /auksion module. | surveillance |
| 05.1 | done | /simulyator runs the real engine and opens on the calibrated showcase. | simweb |
| 05.8 | partial | Fiscal connector, rules, states, receipt checks, export format. Missing: real authorized data; the builder does not call the fiscal snapshot hook. | fiscal, data |
| 06.1, 06.2 | done | District maps of all regions with lineage; the -83 evidence sheet; NARX-NAZORATI section 9 passes on the live demo (accept06, f9f5936). | atlas, narx06, accept06 |
| 06.4 | done | Change days, frequencies, typical step, observed period, documented events, the district entry. | dna |
| 06.5 | partial | One-month price scenario page and API are development-only (PRICE_SCENARIO_READY=false). | simweb |
| 06.6 | partial | Tabular numbers and sign arrows. Deviation by the user's 12:58 order: red marks falls on the change layer and the 3D map; levels stay neutral. | atlas, narx06 |
| 06.7 | partial | MapLibre adopted and lazy, OSM boundaries. Rive and SHARP not evaluated. | atlas |
| 06.9 | partial | Keyboard and reduced-motion drill-down verified. Missing: an offline local copy; a store layer. | atlas |
| 06.10 | partial | See its row below: four parity rows re-checked; collectors not equivalent. | accept06, data |
| 07.R1-R7 | done except R6 | Event summary, observed against expected on PriceChart, hypothesis matrix, evidence inspector, factor explanation, action queue. R6 (counterfactual laboratory) is a drawer, not its own region. | hypweb |
| 07.VIS | partial | Tokens, density, colours, PriceChart. /gipotezalar is still about 8.7 screens tall. | hypweb |
| 07.NXS | done | narx.stat.uz file import; the files are on the server. | data |
| 08.S1-S10 | mostly done | Monitoring centre with ticker, KPIs, top movers, heatmap, 3D map; uzex density; goods on PriceChart; DNA screens; /narx-izohi; /hududlar map-led; lab layout; analyst canvas; sources with the freshness board. Missing: the /tovarlar list redesign (08.S3) and the lineage workbench (08.S10). | web, landing, surveillance, dna, hypweb, atlas, simweb, analyst, data |
| 08.GEN | partial | 12 validated block types. Missing: regional_map, price_episode, simulation_comparison, dna_profile, investigation_action blocks; chart band and price levels. | analyst |
| 09.DATA | partial | Registry, immutable raw store, validation, quality queue, quarantine, deterministic snapshots. Missing: the canonical reader; farm-form seller resolution (B-3). | data |
| 09.DNA, 09.EXP | partial | Shared parameters with as-of, model comparison and the one-SE rule. Missing: chain and virtual-agent profiles; VIF-combined reporting. | dna |
| 09.R1-R6 | done except R1, R6 | Retail export, identity review, availability, promotions. R1: no automated collector without the user's confirmation. R6: the twin does not read retail substitutes. The builder does not write retail rows yet. | fiscal, data |
| 09.TWIN | partial | Twelve shock targets, replicates, consumer impact, virtual districts. Missing: promotion, availability and substitution shocks; per-district paths. | simulation |
| 09.UZEX, 09.CANVAS | partial / not done | Engine, matrix, episode page and context exist. Missing: the matrix cell opening the inspector; one unified investigation canvas. | surveillance, hypweb |
| 09.AI, 09.WF-E, 09.WF-F | done | Typed blocks, adaptive canvas, optimised tool use (-16 % time, -19 % cost); workflow E on the UI side; live runs. | analyst, simweb |
| 09.LOC | partial | Districts of all 14 regions on real OSM boundaries. Missing: mahalla aggregation; store catchments. | atlas |
| 10.NAV | done | The rail with spines, marker, groups, collapse, tooltips, focus trap; the lead's group rules and highlighted main screens. | web, lead |
| 10.SIM | partial | SimulationNavContext reads the real run. Missing: mounted in the workspace navigation. | simweb, web |
| 11.SHELL, 11.SYNC | partial | TerminalLayout with one URL state drives watch, chart, map and DNA on /grafik. Missing: /monitoring and other modes on the shell; /issiqlik as a mode; browser sync tests. | web |
| 11.LWC | partial | PriceChart with band, intervals, crosshair, PNG, primitives; on /grafik and /tovarlar/:product. Missing: episodes and bands fed by pages; /uzex series still on ECharts. | web |
| 11.MAP, 11.HEAT | partial | 3D market map of Uzbekistan on /monitoring (extrusion by change, labels, fly-to, 2D fallback); regional layers on /hududlar; intl's product heatmap. Missing: /hududlar as the single full-viewport 3D view; district and intl/fiscal layers; enterprise cells. | atlas, intl, surveillance |
| 11.TICK, 11.WATCH | done / partial | Market-watch read model, the ticker (stale rows dimmed), the watch panel, top movers. Missing: watchlists and export. | data, landing, intl, lead |
| 11.DNA, 11.SIM, 11.AI, 11.REPLAY | partial | DNA panel in the terminal; observed against simulated in the lab; analyst context; /qayta-korish. Missing: lag and asymmetry charts; the V-1..V-11 schematic and shared time axis; view links to the analyst; map frames in the replay. | dna, simweb, analyst, hypweb |
| 11.DQ | partial | Section 20 audit, one review queue fed by the build checks and surveillance's guard. Missing: the intl builder hook; a web review-queue screen. | data |
| 11.EVID, 11.BENCH | not done / partial | The generic evidence inspector is not built. Intl benchmark overview, series, quality flags and heatmap are built; the Tashkent map layer and the inspector block are not. | landing, intl |
| D51 | done | Judge personas with one-click sign-in, live on the demo; shared-state writes refused with the judge note. | fiscal, landing |

## 05: UI critique and market simulation in the dashboard

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 05.1 | Real market simulation shown in the dashboard and at `/simulyator`, as a working system | in progress: backend, `/simulyator` and the `/ish` panel merged; ready=true verified on simweb's own stack with the real snapshot data (22383ed, merging); lead check on the shared stack pending | xray-simweb (UI), xray-simulation (backend) | 5ece88e, 75e99fd (simweb); 1297fad, 9e0b640 (simulation); calibrated sugar showcase `xray.modules.simulation.showcase` |
| 05.2 | Apply directive 02 (new technologies and animations) | in progress: workspace functional motion merged (shared layout, tab, inspector, page and drill-down transitions, chart updates by identity, sliding values; reduced motion respected); landing motion merged with the landing; not yet reviewed in a browser by the lead | xray-web (P1.6), xray-landing (landing motion) | b698b44 (web 7d7ba20, ddac6de); fa0a4d4, 42ea6b0 (landing) |
| 05.3 | Remove the frame around the logo | done: no frame around the emblem at rest (timeline parameter), plain label | xray-landing (P0.1) | fa0a4d4 (landing 7a5665f); intro tests green |
| 05.4 | Landing page not black, boring or default: UZEX-final visual language | in progress: light landing on current real data merged (hero over the 4 open weekly-quote pages, base-rate tile, evidence section); open: the four browser checks, the emblem margin at six widths, the intro's sample panel (user decision pending) | xray-landing (P0.2) | fa0a4d4, 50083ba, 42ea6b0; `GET /api/v1/public/*` |
| 05.5 | UZEX-final corner radii (README decision 5) | done: the compact density keeps heights, paddings and text and no longer overrides radii; the six components with literal radii use tokens; checked in the browser on `/dizayn` and `/uzex` | lead | c8b919c: `web/src/design-system/tokens.css` (`[data-density='compact']`, `--tz-radius-none`, `--tz-radius-round`); `docs/design/DESIGN_SYSTEM.md` |
| 05.6 | Re-review 01–04 and list what was ignored | in progress: this file | lead (owner of the file), review (draft) | `docs/directives/GAPS.md` (this file) |
| 05.7 | Current percentages from current data, provable; a real product (item 7) | in progress. Done: open-window snapshot with current weekly quotes and base rate; CBU USD/UZS backfilled to 02.12.2026; landing numbers with stable `number_id`, `GET /public/evidence/{id}`, deterministic packs and `xray verify` (all three landing numbers confirmed from stored raw pages on snp_20261202T122955_35ed57); "holati" dates, stale flags and `#dalil` evidence on /monitoring and /uzex; hackathon wording removed. Open: the user's narx.stat.uz files in the shared snapshot, the scheduled daily refresh, Registry A exchange coverage | xray-landing, xray-web, xray-data, lead | 42ea6b0 (landing ce27b3b, a860bd4); 00f6304 (web 0cd7373); ac98fe0, dfb0172 (data) |
| 05.8 | Fiscal receipts as the production retail-price input (user context) | in progress: connector merged (canonical receipt and item model, integrity rules and reliability states, MXIK mapping with receipt evidence, authorized export import ready for access, manual receipt entry with link evidence) and `/cheklar` (ready=false); open: the snapshot hook and catalog row (data), real receipts entered by the user for the browser check | xray-fiscal | e15a8c9, a1c4cd1; `docs/data/FISCAL_RECEIPTS.md`; `server/tests/fiscal` |

## 11: spatial market intelligence and financial terminal

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 11.SHELL | One terminal shell with seven mode routes, panels that collapse, resize and go fullscreen, phone and tablet compositions | in progress: the decision 58 rail merged | xray-web | README decision 61 |
| 11.STATE | One URL-backed workspace state read and written by every view | not started | xray-web (implementation), every view owner | README decision 62; CONTRACTS.md |
| 11.MAP | Full-viewport 3D map: real boundaries, pitch, bearing, fly-to, drill-down, layer registry, extrusion, fullscreen, 2D fallback | in progress: regional and district boundaries exist | xray-atlas | README decisions 63-65 |
| 11.TICK | Market ticker from the registries, with cadence and dates and no simulated ticks | not started | xray-landing (ticker), xray-data (read model) | README decision 66 |
| 11.WATCH | Market watch: search, registry, market and region filters, sorting, watchlists, columns, export, density | not started | xray-web (table), xray-data (read model), xray-fiscal and xray-surveillance (providers) | README decision 66 |
| 11.LWC | PriceChart on Lightweight Charts with primitives, intervals and interactions | not started | xray-web | README decisions 63, 67 |
| 11.HEAT | Product, regional and enterprise heatmaps with drill-down | not started | xray-landing (mode and product tiles), xray-atlas (regional map), xray-surveillance (enterprise cells) | README decision 68 |
| 11.SYNC | Map, market watch, charts, heatmap and inspector synchronised | not started | xray-web (state), every view owner; xray-review (browser tests) | README decision 62 |
| 11.REPLAY | Market time machine across charts and map on recorded frames | in progress: replay endpoint and block exist | xray-hypweb (mode and dock), xray-surveillance (frames), xray-atlas (map frames) | README decision 46 |
| 11.INV | Investigation from market observations with a linked chart and evidence inspector | in progress | xray-surveillance (case canvas, episode context), xray-hypotheses (case inspector), xray-hypweb (inspector) |  |
| 11.DNA | Market DNA in the inspector, parameter and sensitivity views, model comparison | in progress: the shared parameters endpoint merged | xray-dna | README decision 42 |
| 11.SIM | Simulation mode: observed against simulated, the real engine, virtual geography only | in progress | xray-simweb, xray-simulation | README decision 64 |
| 11.AI | The analyst in context from charts, map, rankings, events, DNA and simulation, with typed blocks; Mezon docked | in progress | xray-analyst, xray-landing (Mezon) |  |
| 11.BENCH | Relative benchmark deviation: overview, series, map layer (Tashkent only), quality list | not started | xray-intl |  |
| 11.DQ | Data quality first: section 20 audit, one review workflow, guard issues fed into it | in progress: scale-break guard and the contract-identity fix merged | xray-data, xray-surveillance | README decision 69 |
| 11.EVID | Every number traceable: the evidence inspector opens the observations or computation behind a number | not started | xray-landing |  |
| 11.SKILL | TradingView agent skill audited before installation | not started | xray-review (audit), the user (approval) | README decision 70 |
| 11.PERF | Performance measured before and after: geometry, tiles, GPU, charts, tables, caching, memory | not started | xray-review (before and after sets), each owner (own surfaces) |  |
| 11.VER | Browser verification at 1920, 1440, 1280, tablet and phone widths, before and after screenshots, the section 23 checklist | not started | xray-review |  |

## 10: cinematic intro and signature navigation

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 10.ASCII | Gradient ASCII field behind the emblem, phases A-D on the timeline, one renderer, disposed on exit, fallbacks | not started | xray-landing | README decision 57 |
| 10.NAV | Signature sidebar: line spine, travelling active marker, workflow groups, collapse with persistence, keyboard and tooltips | not started | xray-web | README decision 58 |
| 10.SIM | Real against simulated context in navigation with real run state only | not started | xray-simweb (state component), xray-web (placement) | README decision 59 |
| 10.TRANS | One motion language from the intro into the workspace | not started | xray-landing, xray-web | README decision 60 |
| 10.VER | Real-browser checks at 390, 768 and 1440, reduced motion, keyboard, frame time and memory | not started | each owner; xray-review |  |

## User orders of 2026-12-03

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| U.49 | Intro skip control as an icon without a frame | in progress | xray-landing | README decision 49 |
| U.50 | Landing page removed; intro, sign-in, workspace; proof moved into the command center | in progress | xray-landing, xray-web | README decision 50 |
| U.51 | Judge logins: one fictional one-click account per role behind a flag, isolated, with reset and an end-to-end test | not started: designed; enabled when the system is finished | lead (IAM backend), xray-landing (sign-in cards) | README decision 51 |

## 09: master optimization

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 09.REF | Reference audit (PosoKanei, Keyvoto, Nasdaq Market Surveillance, the Hellenic Competition Commission; Uzbek platforms as references) translated into implementation decisions | not started | xray-fiscal (PosoKanei, Keyvoto), xray-surveillance (Nasdaq), xray-review (epant), xray-data (Uzbek platforms) | README decision 40 |
| 09.AUD | Implementation matrix from code inspection and execution | in progress: review session executing; data layer by xray-data | lead (docs/architecture/IMPLEMENTATION_STATE.md), xray-review, owners | README decision 45 |
| 09.DATA | Data foundation: registry, versions, immutable raw store, validation, normalization, enterprise resolution, dedupe, lineage, quality, incremental ingestion, freshness, quarantine, reproducible processing; one canonical contract | in progress: most parts exist; canonical reader and enterprise resolution planned | xray-data | README decision 41 |
| 09.R1 | Automated retail collection from verified sources | not started: discovery first | xray-fiscal | README decision 40 |
| 09.R2 | Canonical retail observation | not started | xray-fiscal (contract with the lead) |  |
| 09.R3 | Product identity engine with five relationship types and a review workflow | not started | xray-fiscal (on the catalogue of xray-data) |  |
| 09.R4 | Availability intelligence (failed collection never read as a stockout) | not started | xray-fiscal, xray-data (collection attempts stored) |  |
| 09.R5 | Promotion intelligence | not started; receipt promotion rule exists (yes or unknown, never no) | xray-fiscal | FISCAL_RECEIPTS.md §6 |
| 09.R6 | Substitution relationships (no elasticity from text) | not started: full relationship model, similarity kept apart from established substitution, twin integration with elasticity sensitivity (decision 52) | xray-fiscal (relationships), xray-simulation (twin integration) |  |
| 09.R7 | International benchmark | not started: full engine (matching, currency at the date, VAT, wholesale against retail, logistics, quality, PPP) with an ingestion path; real comparisons with verified official data, otherwise the honest state and the documented search (decisions 48, 52) | xray-intl | README decision 48 |
| 09.UZEX | UZEX surveillance optimization; matrix opens the episode's investigation context | in progress: engine and matrix exist; episode context planned; daily open-window data accrues | xray-surveillance, xray-web, xray-data | README decision 47 |
| 09.DNA | Market DNA as a shared asset with explicit parameter states | in progress: profiles and decision history exist; shared parameters endpoint planned | xray-dna | README decision 42 |
| 09.HYP | Hypothesis engine as the operational core | in progress: contract and engine merging; persistence and API next | xray-hypotheses, xray-hypweb |  |
| 09.EXP | Explanation and counterfactual modelling with chronological comparison against simple baselines | in progress: explanation exists; model comparison planned | xray-dna |  |
| 09.LOC | Local market intelligence on authentic geography | in progress: districts of Tashkent and the 14 regions; mahalla aggregation where data carries mahalla codes, real boundaries only, and estimated catchments from verified store locations only, otherwise honest empty states (decision 52) | xray-atlas, xray-dna |  |
| 09.TWIN | Market digital twin: scenarios, ensembles, detector evaluation, consumer impact | in progress: engine, calibration and impact exist; every section 12 factor (currency, inflation and cost, wholesale, supply disruption, promotion, availability, local demand, competitor entry and exit, substitution, synthetic detector events) with explicit dependencies (decision 52) | xray-simulation, xray-simweb |  |
| 09.CANVAS | Unified investigation canvas with market replay | not started: planned on the case workspace | xray-surveillance, xray-hypweb | README decision 46 |
| 09.AI | Adaptive analyst workspace with typed components and optimized tool use | in progress: tools and blocks exist; canvas planned | xray-analyst |  |
| 09.UI | Complete UI/UX optimization (see 08) | in progress | xray-web and screen owners | README decisions 28-36, 39 |
| 09.MOT | Motion with licence-checked references and one animation library | in progress | xray-web and screen owners |  |
| 09.PERF | Measured performance baselines and before/after results | in progress: baselines being captured | lead, xray-review, owners | README decision 44 |
| 09.SEC | Security and data governance verification | in progress: reviews of fiscal, investigations, public API done; route and role matrix planned | xray-review, owners | README decision 43 |
| 09.DUP | Remove duplication and complexity | not started: review audit lists candidates | lead (assignment), owners |  |
| 09.WF-A | Workflow A: retail intelligence | not started | xray-fiscal, xray-data, xray-dna |  |
| 09.WF-B | Workflow B: UZEX investigation on real data | not started: needs a real daily series | xray-data, xray-surveillance, xray-hypotheses, xray-hypweb | README decision 47 |
| 09.WF-C | Workflow C: product identity | not started | xray-fiscal |  |
| 09.WF-D | Workflow D: promotion and availability | not started | xray-fiscal, xray-data |  |
| 09.WF-E | Workflow E: simulation | in progress: baseline, scenario, comparison, detector evaluation and impact exist; clean calibration pending | xray-simulation, xray-simweb |  |
| 09.WF-F | Workflow F: Claude analyst | in progress: live run passed on 2026-12-02 (4 tools, 5 blocks); follow-up and independent numeric check pending | xray-analyst |  |
| 09.WF-G | Workflow G: visual and performance quality | not started: baselines first | xray-review, all screen owners |  |
| 09.DOD | Definition of done | not started | all; judged by the supervisor and the user |  |
| 09.REP | Final report | not started | lead |  |

## 08: UI/UX repositioning

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 08.SYS | Visual system: layout with asymmetric, content-aware regions; disciplined shapes; typography with tabular numerals; flat analytical surfaces | in progress: assigned, lands first | xray-web (tokens reviewed by the lead) | README decisions 28, 36 |
| 08.PAL | Palette derived from the FairTech site, with its URL and date recorded | in progress | xray-web | README decision 29 |
| 08.S1 | Monitoring Center as a market intelligence command center (KPI strip, regional heat, dominant chart, live signals and investigations, UZEX and comparison panels) | not started: follows the visual system | xray-web; region boundaries from xray-atlas; counts from xray-surveillance; freshness from xray-data | README decisions 27, 35 |
| 08.S2 | UZEX Surveillance as a dense operational matrix | in progress: matrix and episode jump exist; density pass follows the visual system | xray-web | 3cfedac |
| 08.S3 | Essential Goods, chart-first | in progress: `/tovarlar` ready on real data; redesign follows the visual system | xray-web | session report (slice on snp_20261202T153817_b0302f) |
| 08.S4 | Enterprises / Market DNA as a structured profile workspace | in progress: screens built on the old system; redesign planned (master-detail, dominant series with decision markers, lineage inspector, parameter matrix) | xray-dna | 09b7f18 |
| 08.S5 | Price Explanation as evidence plus model comparison | not started: planned (observed against expected with its band, contribution waterfall, evidence states, missing-evidence queue), sharing components with the hypotheses workspace | xray-dna, xray-hypweb (shared blocks) |  |
| 08.S6 | Local Market Intelligence, map-led | in progress: `/hududlar` built; a real-stack defect (wrong price type) being fixed; region boundaries for the command center | xray-atlas | 9c90729; lead check on the shared stack |
| 08.S7 | Market Simulator as a laboratory control room | in progress: simulator works on the shared stack (checked by the lead); control-room layout planned | xray-simweb, xray-simulation | lead check on the shared stack |
| 08.S8 | Investigations as a case workspace | in progress: queue and case page built on the old system; triage desk and case file planned; hypotheses workspace inside the case | xray-surveillance, xray-hypweb | 2f4d731, 4943fe2 |
| 08.S9 | AI Analyst as a generative research canvas (layout by analysis type, inspector, orchestration strip, command bar) | not started: planned | xray-analyst | README decision 32 |
| 08.S10 | Data & Methodology | in progress: `/manbalar` ready on the old system; provenance and lineage workbench planned after the data queue | xray-data | 4516e3c |
| 08.GEN | Generative UI architecture: typed registry and validated render pipeline with the ten block types | in progress: 12 validated block types exist; new types to be added as additive contract changes | xray-analyst (contract reviewed by the lead), xray-hypweb and xray-dna (shared components) | 697d5b5; README decision 32 |
| 08.MAS | Redesigned 3D mascot integrated in the AI Analyst | not started: assigned; source is UZEX-final's procedural KUBI, to be ported and fully re-art-directed | xray-landing (component), xray-analyst (integration) | README decisions 30, 31 |
| 08.MOT | Motion as an amplifier of meaning | in progress: workspace functional motion exists; tool-to-result continuity and simulation playback motion follow the screens | each screen owner | b698b44 |
| 08.VER | Verification in a real browser with screenshots, desktop and mobile, chart, layout, blocks, mascot and performance | not started for the redesign | each owner; xray-review (number provenance and screenshots); lead and supervisor on the shared stack |  |
| 08.DOD | Definition of done (ten points) | not started | all; judged by the supervisor and the user |  |

## 07: Investigation Hypothesis Engine

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 07.H01 | H01 Common wholesale cost shock | not started | xray-hypotheses | |
| 07.H02 | H02 Exchange rate transmission | not started | xray-hypotheses | |
| 07.H03 | H03 General inflationary pressure (INSUFFICIENT_DATA until official CPI, decision 19) | not started | xray-hypotheses | |
| 07.H04 | H04 Supply reduction or disruption (open UZEX window only, decision 18) | not started | xray-hypotheses | |
| 07.H05 | H05 Seasonal demand change | not started | xray-hypotheses | |
| 07.H06 | H06 Promotion expiration or commercial adjustment (manual receipts only, decision 20) | not started | xray-hypotheses | |
| 07.H07 | H07 Product composition or package change | not started | xray-hypotheses | |
| 07.H08 | H08 Centralized chain pricing | not started | xray-hypotheses | |
| 07.H09 | H09 Local competitive structure (no catchments on real data, decision 22) | not started | xray-hypotheses | |
| 07.H10 | H10 Price leadership and competitive response | not started | xray-hypotheses | |
| 07.H11 | H11 Unusual residual synchronization | not started | xray-hypotheses | |
| 07.H12 | H12 Enterprise-specific cost or pricing policy change (INSUFFICIENT_DATA with exact evidence requests) | not started | xray-hypotheses | |
| 07.H13 | H13 Auction mechanism and demand pressure (open UZEX window only) | not started | xray-hypotheses | |
| 07.H14 | H14 Data integrity or observation error | not started | xray-hypotheses | |
| 07.EVT | Market event normalization (`MarketEvent` contract) | not started | xray-hypotheses (contracts: lead) | |
| 07.REG | Versioned hypothesis registry (definitions, versions, methodology version) | in progress: contract revised after the audit (2 high, 6 medium, 5 low findings adopted); registry data for H01–H14 with loader and tests on the session branch; re-check pending | xray-hypotheses (contracts: lead) | session/hypotheses 04b4275; review-hypotheses-contract (xray-review) |
| 07.MTH | Analytical methodology: baseline, benchmark models, out-of-sample, unexplained movement, factor contribution, uncertainty | not started | xray-hypotheses (contracts: lead) | |
| 07.PRT | Evaluation protocol (12 steps) and the result contract (two status dimensions, no probabilities) | in progress: two status dimensions with a validator and no probability, confidence or score fields; as-of on a pinned snapshot with a known-by rule and retrospective labels; re-check pending | xray-hypotheses (contracts: lead) | session/hypotheses 04b4275 |
| 07.GRF | Evidence graph (relational, PostgreSQL) | not started | xray-hypotheses (contracts: lead) | |
| 07.ACT | Investigation action engine (evidence requests) | not started | xray-hypotheses (contracts: lead) | |
| 07.DNA | Market DNA integration (event against history) | not started | xray-dna | |
| 07.TWN | Digital twin integration (counterfactual from a scenario spec) | not started | xray-simulation | |
| 07.NXS | NarxStat integration (file import; no live API) | not started | xray-data | |
| 07.CLD | Claude integration (12 tools once the API exists; never changes a state) | not started | xray-analyst | |
| 07.API | Backend architecture, data model and API contract | in progress: contract draft and schema plan (`hyp`, migration 0009 after the case scope 0008); investigations service API merged as the single writer of `inv.*` | xray-hypotheses (contracts: lead) | session/hypotheses 04b4275; 2f4d731 (b9cfe66, f32f158) |
| 07.R1 | Workspace region 1: Event summary | in progress: built on the contract draft with contract-shaped fixtures (ready=false until the engine and a real stack exist) | xray-hypweb | 4943fe2 (0ba2b2d) |
| 07.R2 | Workspace region 2: Observed versus expected price | in progress: built on the contract draft with contract-shaped fixtures (ready=false until the engine and a real stack exist) | xray-hypweb | 4943fe2 (0ba2b2d) |
| 07.R3 | Workspace region 3: Hypothesis matrix | in progress: built on the contract draft with contract-shaped fixtures (ready=false until the engine and a real stack exist) | xray-hypweb | 4943fe2 (0ba2b2d) |
| 07.R4 | Workspace region 4: Evidence inspector | in progress: built on the contract draft with contract-shaped fixtures (ready=false until the engine and a real stack exist) | xray-hypweb | 4943fe2 (0ba2b2d) |
| 07.R5 | Workspace region 5: Factor explanation | in progress: built on the contract draft with contract-shaped fixtures (ready=false until the engine and a real stack exist) | xray-hypweb | 4943fe2 (0ba2b2d) |
| 07.R6 | Workspace region 6: Counterfactual laboratory | in progress: built on the contract draft with contract-shaped fixtures (ready=false until the engine and a real stack exist) | xray-hypweb | 4943fe2 (0ba2b2d) |
| 07.R7 | Workspace region 7: Investigation action queue | in progress: built on the contract draft with contract-shaped fixtures (ready=false until the engine and a real stack exist) | xray-hypweb | 4943fe2 (0ba2b2d) |
| 07.S01 | Validation scenario 1: Common wholesale shock | not started | xray-hypotheses | |
| 07.S02 | Validation scenario 2: Exchange-rate movement | not started | xray-hypotheses | |
| 07.S03 | Validation scenario 3: Repeated group-specific movement (synthetic) | not started | xray-hypotheses | |
| 07.S04 | Validation scenario 4: Same-owner branches (synthetic) | not started | xray-hypotheses | |
| 07.S05 | Validation scenario 5: Promotion expiration | not started | xray-hypotheses | |
| 07.S06 | Validation scenario 6: Missing internal cost data | not started | xray-hypotheses | |
| 07.S07 | Validation scenario 7: Product mismatch | not started | xray-hypotheses | |
| 07.S08 | Validation scenario 8: Geographic boundary (synthetic coordinates) | not started | xray-hypotheses | |
| 07.S09 | Validation scenario 9: Synthetic source contamination | not started | xray-hypotheses | |
| 07.S10 | Validation scenario 10: Multiple plausible explanations | not started | xray-hypotheses | |
| 07.S11 | Validation scenario 11: Unavailable fiscal data (INSUFFICIENT_DATA) | not started | xray-hypotheses | |
| 07.S12 | Validation scenario 12: Counterfactual observational equivalence (simulation) | not started | xray-hypotheses | |
| 07.S13 | Validation scenario 13: Future data leakage (as-of cutoff) | not started | xray-hypotheses | |
| 07.S14 | Validation scenario 14: Model uncertainty | not started | xray-hypotheses | |
| 07.S15 | Validation scenario 15: Evidence update | not started | xray-hypotheses | |
| 07.VIS | Visual direction (decisions 14 and 17) | not started | xray-hypweb | |
| 07.MET | Evaluation metrics | not started | xray-hypotheses | |
| 07.DOD | Definition of done | not started | xray-hypotheses, xray-hypweb, review | |

## 06: «Narx nazorati» visual brief

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 06.1 | Tashkent district map: paper basemap, Uzbek district names, «Shakar · 25-noyabr 2026», per-district values, separate legends for level and weekly change, quiet hatching without data; geometry checked for name, source, date, licence and fit; dated district table without WebGL | in progress: `/hududlar` merged: MapLibre 6.20.0 (lazy) on local OSM district geometry (ODbL, provenance with relation versions and sha256, fit checked), no tiles or external requests, dated district table without WebGL; ready=false until the real-stack check | xray-atlas (UI), xray-data (boundaries and licences) | 9c90729 (fd049c3, a4b177c); `web/public/geo/PROVENANCE.md` |
| 06.2 | Region → evidence: Yashnobod sugar 13 000 / 13 000 / 12 917, «−83 so‘m», source, date, district and column leading to the original Excel row; one selection for map, strip, note and chart; no animation of unobserved days | in progress: evidence sheet with «−83 so‘m» from the published texts, both source rows via lineage (file, line, sha256) and an agree/mismatch check, built on the user's narx.stat.uz files (lines 4527, 4522, 4515); open: ingestion into the shared snapshot and the real-stack check | xray-atlas, xray-data | 9c90729 (a4b177c); dfb0172 |
| 06.3 | UZEX episode jump «Birjada shakar · 8–10-iyul 2024» | in progress: the episode jump `/uzex/davr` merged on the open-window rule (sellers side by side on shared days and axis, first rise and run marked, evidence and Excel export); it shows an episode only when the open window has one | xray-web | 3cfedac (a7bae1a); README decision 13 |
| 06.4 | Store DNA as a decision history (change days, up/down frequency, typical step, observed period, documented events; «Bu do‘kon uchun kuzatuv yuklanmagan» with upload; no store policy from district averages) | in progress: decision-history API merged (change days, ups, downs, unchanged, typical step, gated parallel moves, documented events; published bounds labelled as bounds; aggregates refused); screens in progress | xray-dna (API and screen) | 0c6c0bd (ff613b5) |
| 06.5 | Simulator controls and result in one place (observed solid, scenario dashed; USD change, local cost and store adjustment tied to the model; «Mahalliy xarajat» never called official inflation) | in progress: one-month price scenario API (the reference formula, probed equal in 15 of 15 cases) and page merged, development-only until verified on the six-store synthetic set | xray-simweb | da5ac7f (516ad0f), d139e9e (c8c3f0f) |
| 06.6 | Visual language: atlas, product label, price journal; tabular numbers; red only for an openable rule; direction by sign and number besides colour | in progress | xray-atlas, xray-web | `docs/design/DESIGN_SYSTEM.md` |
| 06.7 | Technology evaluations with official docs, terms and fallbacks: MapLibre GL JS and local GeoJSON, PMTiles, Rive (only if `motion` cannot), Apple SHARP (optional, labelled) | in progress: MapLibre GL JS 6.20.0 adopted (BSD-3-Clause, verified; lazy chunk); PMTiles not needed (boundaries on a paper background); OSM geometry accepted and two other boundary sets rejected for misfit; Rive and SHARP not evaluated yet | xray-atlas | 9c90729; `docs/design/NARX-NAZORATI.md` §8 |
| 06.8 | Deliverable `docs/design/NARX-NAZORATI.md`: 90-second demo in 5–6 frames (action, real value, purpose, verification path), desktop and narrow compositions, data layers, assets, accessibility, 48-hour order by riskiest dependency | in progress: `docs/design/NARX-NAZORATI.md` merged with the screen; frames 3–5 described by their owners' work | xray-atlas | 9c90729 (a4b177c) |
| 06.9 | Acceptance: −83 recomputed from source rows; another district updates value and source; mismatched periods shown openly; synthetic store label on every view; offline main observation from a local copy; keyboard-only and reduced motion reach the same observation | not started; the supervisor runs them in the browser | xray-atlas, supervisor | |
| 06.10 | Parity with hackathonuzdec2 (upload cleaning counts, adjacent-day change, consecutive rises and start, one-month scenario formula, xlsx without formulas) | in progress: audited read-only (24 rows). Equivalent: duplicates, adjacent-day change, consecutive rises and start (with the calendar and floor stated), xlsx without formulas, the one-month scenario formula, typical-step rule and summary (15 of 15 probes). Now merged and awaiting re-probe: conflicting-price count and control characters (price CSV), decision history with ups, downs, unchanged and typical step. Still open: xlsx upload and template, same-day FX next to a move, factor-note events on screen, the public registry and daily-results collectors. Stated difference: red only for persistent increases (directives 04 and 06); the first rise is a neutral flag Open rows re-checked by xray-accept06 (2026-12-03, read-only against hackathonuzdec2): xlsx upload and template equivalent with different limits; factor-note events equivalent in content (listed in the decision history, not inline); same-day FX beside a move partial (on the store decision history, not on /uzex); collectors not equivalent (open offers from Trade/NewSpotTable are not collected, deals are not stored as price rows by choice). | xray-surveillance, xray-data, xray-simulation, xray-dna; audit xray-review | review parity table and update (probe_parity.py, probe_price_scenario.py); da5ac7f, 7672e80, 0c6c0bd |

## 01: master directive

### Frontend product areas (01 `frontend_product_architecture`; 04's areas supersede them for navigation)

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 01.F1 | Market Overview (now 04 area 1, Monitoring Center) | in progress: screen built, `ready = false` | xray-web | `web/src/features/monitoring/*` (merge 70139b3), `MonitoringPage.test.tsx` |
| 01.F2 | Market Explorer: filters that drive queries, linked charts and tables, export | in progress, partial: the observations series API exists; no explorer screen with region, merchant, wholesale/retail and export | xray-web (UI), xray-data (API) | `GET /observations/series` (merge 709ad01), `tests/sources/test_observations_api.py`; no explorer route in `web/src/features` |
| 01.F3 | Product Intelligence | in progress: `/tovarlar` and the position page (registry, legal source, coverage by class, observed dynamics), `ready = false` | xray-web | `web/src/features/goods/*` (70139b3), `GoodsPage.test.tsx` |
| 01.F4 | Seller Intelligence (now 04 area 4) | not started: DNA module not merged | xray-dna | `web/src/features/enterprises/routes.tsx` (placeholder); no `market_dna` module ("not present" at startup) |
| 01.F5 | Competition Intelligence: investigation queue | in progress: signals lists and signal cards on /monitoring and /uzex; the investigation queue merged with investigations (ready=false) | xray-surveillance (API), xray-web (UI) | 2f4d731 (investigations queue); `GET /surveillance/signals`, `GET /cases` |
| 01.F6 | Investigation Workspace | in progress: investigations merged (cases with states and members, evidence kinds incl. signal snapshots, observation sets and stored analyst results, append-only notes, priority assessed on read, reports, a stable service API; case data class fixed at creation, migration 0007); queue and case page built, ready=false until the browser check | xray-surveillance | 2f4d731 (7cf657e, 3fac524, b9cfe66, f32f158); `server/tests/investigations` |
| 01.F7 | Fiscal Receipt Integrity | in progress: built for real (see 05.8): authorized export import awaits access; analysts enter real receipts by hand from the official page (the server never reads receipt pages); `fiscal.read` covers both paths until the data-sharing terms set the access model | xray-fiscal | e15a8c9, a1c4cd1; README decision 11 |
| 01.F8 | Data Sources and Operations | done: `/manbalar` (sources, inventory and quality, ingestion history, legal sources, parameters and calibration, snapshots) verified on real data; fiscal shown as awaiting access | xray-data | 4516e3c; `tests/sources/test_sources_api.py`; web `features/sources` |
| 01.F9 | AI Analyst integrated in views (context-aware) | in progress: analyst merged (15 real tools, SSE, validation, evidence panel, /ai-analyst); review findings being fixed; the live model check waits for the user's key | xray-analyst (P1.7) | 697d5b5; `tests/analyst` |
| 01.F10 | Administration (not in the 1–9 list, added so it is not dropped) | in progress: `/boshqaruv` merged (users and roles with confirmed session-revoking changes, audit log with typed chain verification, system), verified on the builder's stack; menu entry for any admin permission; open: the lead's check on the shared stack, worker heartbeat (no worker registry yet) | lead (backend), xray-simweb (screen) | 56c9b46 (a947e55); d6707f8 |

### Data integrity engine (01 `data_integrity_engine` §1–6)

The directive writes these for fiscal receipts. Rows split the receipt part (not possible) from what exists for the
exchange registry and the observed sources.

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 01.D1 | Validation rules | in progress: 27 class-A and 3 class-C registry rules; price CSV rules incl. conflicting prices and control characters; receipt rules FV01–FV12 with line-numbered record errors | xray-data, xray-fiscal | `docs/data/QUALITY.md`; 7672e80 (price CSV); e15a8c9 (`modules/fiscal/integrity.py`) |
| 01.D2 | Duplicate resolution | in progress: idempotent ingestion by sha256; receipt duplicates (in-file, same file, re-delivery FC01, FM and number with another sign FC02); cashback-claim duplicates not possible (no cashback data, by decision) | xray-data, xray-fiscal | `tests/sources/test_ingest.py`; `server/tests/fiscal` |
| 01.D3 | Integrity anomaly detection (explainable, reason codes, review history) | in progress: class-C findings with reason codes and analyst decisions; receipt integrity in three signal classes with robust-z price and quantity outliers and review history | xray-data, xray-fiscal | `QUALITY.md` U01–U03; e15a8c9 |
| 01.D4 | Reliability states and immutable history | in progress: registry reliability states; eight receipt reliability states with append-only history and review decisions; review UI on `/cheklar` (ready=false) | xray-data, xray-fiscal | e15a8c9, a1c4cd1 |
| 01.D5 | Contamination-resistant analytics and sensitivity comparison | in progress: every engine reads eligible rows only; `/fiscal/impact` compares verified, eligible and all; no general eligible-versus-all comparison for the other datasets | xray-data, xray-fiscal, each engine owner | e15a8c9 (`/fiscal/impact`) |
| 01.D6 | Sampling bias of cashback receipts | in progress: cashback data is not stored (by decision); `/fiscal/sampling` states the sample's bias per input path | xray-fiscal | e15a8c9 (`/fiscal/sampling`) |

### Market intelligence engine (01 Modules A–G)

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 01.MA | A: market analytics (dynamics, dispersion, volatility, volume, regional, wholesale/retail, seasonality, concentration) | in progress, partial: `ana.*` aggregates from `norm.deals` and the observations series API exist; the `market` module (analytics REST) is not present | lead (aggregates), xray-data (observations), xray-dna (dispersion and seasonality via DNA) | `server/src/xray/warehouse/aggregates.py`; `GET /observations/series`; startup logs "module market not present" |
| 01.MB | B: statistical anomaly detection (robust z, MAD, IQR, rolling, change points, CUSUM, PELT) | in progress: methods implemented and routed; they run on `norm.deals` (synthetic registry) and in surveillance (PELT); no residual anomaly detection | lead (screening/stats) | `screening/stats/methods.py:51-189` (robust_z_returns, iqr_returns, rolling_mad_returns, pelt_piecewise_linear, cusum_returns); `GET /analysis/anomalies`, `/analysis/structural-changes`; `tests/screening/stats` |
| 01.MC | C: synchronized pricing | in progress: exchange and retail synchronization with ownership grouping; retail synchronization per price type (shelf prices and receipt lines as separate runs); residual correlation and parallel movements; cartel screens job; evaluated on simulated data | lead (screening/signals), xray-simulation (evaluation) | 1297fad, f620c19 (758eac9); `tests/screening/signals` |
| 01.MD | D: economic context and confounders (controls, alternatives tested/supported/unavailable/unresolved) | in progress: surveillance alternatives with four statuses; price explanation merged (macro drivers, seasonality, common shock; five evidence states) | xray-dna | d3fbb98, c9f71f5; `tests/explanation` |
| 01.ME | E: machine learning (only with measured incremental value) | not started: no scikit-learn or other ML model on `platform/v1`; the evaluation harness exists | xray-simulation (evaluation harness; models after the calibrated run, kept only with measured incremental value) | no ML imports under `server/src`; detector evaluation `GET /detector-evaluations` |
| 01.MF | F: network intelligence | not started: no `network` module | xray-dna (after its screens; contract `contracts/network.py` exists) | startup logs "module network not present" |
| 01.MG | G: investigation prioritisation (transparent, not probabilities) | in progress: surveillance ranks by tier then magnitude; case priority assessed on read with contributors, rule version and a separate reliability dimension (never a probability); no combined queue across engines yet | xray-surveillance (then investigations) | 2f4d731 (`PriorityAssessment`) |
| 01.AI | AI intelligence layer (grounded tools, permissions, injection defence, LLM-independent platform) | in progress: analyst merged with 15 real tools, limits and budgets, server-side block validation (consistency check, not verification), audited exports; live key configured by the user; live check pending the API restart | xray-analyst (P1.7) | 697d5b5, 4253174, 1819a01, fbb0bb6; `tests/analyst` |

## 02: motion and generative analytics

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 02.1 | Signature intro | done (README decision 1: IntroGerib, unchanged); frame removal tracked as 05.3 | xray-landing (P0.1 only) | `web/src/intro/*`; intro tests pass among the 170 web tests |
| 02.2 | Public landing page: selective editorial motion, real data with periods | in progress: landing with editorial motion on real current data merged; browser checks pending (see 05.4) | xray-landing (P0.2) | fa0a4d4, 42ea6b0 |
| 02.3 | Operational dashboard: functional motion (layout, chart updates, numbers, panels) | in progress: functional motion merged on the workspace screens (see 05.2); not yet reviewed in a browser by the lead | xray-web (P1.6) | b698b44 |
| 02.4 | Standalone Claude AI Analyst with a typed component registry | in progress: /ai-analyst with the typed 12-block registry, evidence panel and exports merged; review findings fixed; live model check pending | xray-analyst (P1.7) | 697d5b5, 4253174, fbb0bb6 |
| 02.5 | Streaming and execution motion (real tool rows, no simulated events) | in progress: real tool rows and streamed validated blocks merged | xray-analyst | 697d5b5 |
| 02.6 | Unified motion system (tokens, primitives, one library per job) | in progress: tokens with a TS mirror and parity test; motion primitives (Swap, Enter, SlidingValue, WorkspaceMotion) used by the workspace screens | lead (tokens), xray-web (adoption) | b698b44 (`design-system/motionPrimitives`) |
| 02.7 | Visual quality (no default AI patterns, professional radii) | in progress: design system learned from UZEX-final; radii decision 5 applied (c8b919c); no visual review recorded | lead (radii), xray-web, xray-landing | `docs/design/DESIGN_SYSTEM.md`; c8b919c |
| 02.8 | Verification in a real browser (desktop, tablet, mobile, reduced motion, chart accuracy) | in progress: each UI session checks its screens in a real browser at 1440, 768 and 390 with reduced motion (uzex, monitoring, tovarlar, simulyator, boshqaruv, hududlar and cheklar on their own stacks); the supervisor's independent checks on the shared stack wait for the rebuilt snapshot | each UI owner; review verifies | session reports; no browser record in the repository yet |

## 03: Claude AI market analyst (definition of done)

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 03.DoD | Items 1–15 of 03 `definition_of_done` | in progress: navigable feature, real tools, charts from results, evidence, persisted sessions, standard and deep modes, limits and audit merged; open: the live model run (key configured; pending the API restart) and the visual check | xray-analyst (P1.7) | 697d5b5, 4253174, fbb0bb6; `tests/analyst` (86 passed, 3 live skipped) |

## 04: strategic pivot

### Product areas (04 `product_information_architecture`)

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 04.1 | Monitoring Center | in progress: `/monitoring` merged with "holati" dates, stale flags and evidence links; ready=false until the slice passes on the rebuilt snapshot | xray-web | 70139b3, 00f6304 |
| 04.2 | UZEX Surveillance: matrix, filters, episodes, red only for documented conditions, source inspection, Excel export, investigation creation | in progress: engine with contract v3 and all review fixes merged; matrix, episode page and the episode jump (`/uzex/davr`) merged; observed uzex.uz monitoring has no rows in the open 4-week window yet (decision 13), so the observed matrix is empty until the public-registry discovery and the daily archive land; ready=false | xray-surveillance, xray-web | 2adc4f6, 3cfedac, ac98fe0 |
| 04.3 | Essential Goods: registries, wholesale and retail dynamics, regional differences, specifications, coverage | in progress: registries A and B; `/tovarlar` with weekly exchange quotes and legal sources; the user's narx.stat.uz weekly files as `narxstat_weekly` merged (ingestion into the shared snapshot pending); unproven 716 mappings (bread, fresh milk) demoted to needs_review | xray-data (registries, observations), xray-web (UI) | 70139b3, dfb0172 (426bc2d); `docs/data/NARXSTAT.md` |
| 04.4 | Enterprises and Market DNA | in progress: Market DNA backend with review fixes merged (no rigidity from published bounds, Kaplan–Meier durations); decision history merged; screens in progress | xray-dna | d3fbb98, c9f71f5, 0c6c0bd; `tests/market_dna` |
| 04.5 | Price Explanation (observed vs expected, drivers, residuals, alternatives, evidence; reachable from alerts) | in progress: price explanation backend merged (five evidence states, minor contributions in details); screens in progress | xray-dna | d3fbb98, c9f71f5; `tests/explanation` |
| 04.6 | Local Market Intelligence (district level) | in progress: district observations API with published values and SOATO merged; `/hududlar` merged (see 06.1), ready=false until the real-stack check; catchments not possible without store coordinates | xray-dna (API), xray-atlas (screen) | c9f71f5 (cd20a85); 9c90729 (a4b177c) |
| 04.7 | Market Simulator (editor, controls, population, DNA parameters, baseline, horizon, seed, uncertainty, runs, playback, comparison, sensitivity, detector evaluation, consumer impact) | in progress: simulator merged and ready (verified on the builder's stack); one-month price scenario API and page merged (page development-only until verified on an eligible dataset); calibration validation shows intervals and low-power passes | xray-simulation (backend), xray-simweb (UI, P0.4) | 5ece88e, 75e99fd, da5ac7f (516ad0f), d139e9e |
| 04.8 | Investigations | in progress: see 01.F6 | xray-surveillance | 2f4d731 |
| 04.9 | AI Analyst connected to the new engines | in progress: analyst tools over observations, surveillance, regulatory, screening and simulation merged; hypothesis tools follow the hypotheses API | xray-analyst | 697d5b5; tool list in the analyst registry |
| 04.10 | Data and Methodology (inventory, coverage, ingestion, quality, registry versions, model docs, calibration, parameter provenance) | done for the screen and API (see 01.F8); model documentation in `docs/methodology` | xray-data | 4516e3c; `docs/methodology/DNA_AND_EXPLANATION.md` |

### Engines and validation (other 04 sections)

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 04.REG | Regulatory registries A and B, versioned, from legal text | done for the backend, checked: stored text with URL, date and hash; Registry B verified from 716 Annex 1; Nizom point 3 requirement; CBU base-rate history | xray-data | `regulatory/{lexuz,documents,service}.py`; `tests/regulatory/test_registries.py`; `reg.reference_rates` (`cbu_base_rate`, 2,519 rows per `INVENTORY.md`) |
| 04.SRC | UZEX ingestion (scheduled, backfill, checksums, idempotent, drift, checkpoints, retries, provenance) | in progress: adapters, idempotent ingestion with drift detection, live refresh with checkpoints behind a setting, RFC 9309 robots handling, the uzex.uz open-window rule with quarantine; open: scheduled daily refresh, public-registry discovery for Registry A, further open sources | xray-data | 5f2480f, ac98fe0, dfb0172; `docs/data/LIVE_REFRESH.md` |
| 04.RET | Retail essential-goods monitoring | in progress: SIAT 3780 (monthly, Tashkent) and narx.stat.uz weekly prices (37 products, 14 regions, districts; file import, downloaded by a person) as aggregated observations; manual fiscal receipts as an analyst-submitted sample; no store-level census | xray-data, xray-fiscal | dfb0172; e15a8c9 |
| 04.CAL | Simulation calibration and validation | in progress: observed targets with independent windows; failed validations rejected; low-power passes labelled with intervals and detectable differences; open: parameters inherited from sources no longer admitted (fix in progress) | xray-simulation | 1297fad, da5ac7f (516ad0f); `tests/simulation/test_calibration.py` |
| 04.DET | Cartel screening and detector validation (hidden truth, matched seeds, metrics) | in progress: production detectors, including surveillance, evaluated truth-blind on artefact observations; truth boundary test | xray-simulation | `simulation/evaluation/*`; `tests/simulation/test_detector_evaluation.py`, `test_truth_boundary.py`, `test_scoring.py` (f1a7e81, 093526d) |
| 04.CI | Consumer impact engine | in progress: consumer impact API and its view in the simulator merged (simulation output only) | xray-simulation, xray-simweb | 5ece88e; `simulation/impact.py` |
| 04.AUC | Exchange auction intelligence (separate module; concentration, relationships, start-to-final, brokers, winner sequences; no bid-rigging claims without bid data) | in progress: spec agreed (six services over executed deals, synthetic evaluation only, no bid-rigging claims; area `/auksion`); built after investigations | xray-surveillance (after investigations) | lead approval 2026-12-02 |
| 04.VER | Mandatory verification (automated tests per engine; browser checks of the screens; builds, migrations, security, performance; no invented results) | in progress: 800+ server tests and 300+ web tests in one gate (lint, types, tests, build, bundle budget) run under a shared lock before every merge; independent reviews of surveillance, data, simulation, web, analyst, public API, DNA and the hypotheses contract with re-checks; open: the supervisor's browser acceptance on the shared stack | every owner; review verifies | gate scripts (lead); review reports (xray-review) |

## Server checks on a3c55e7

`XRAY_REGISTRY_DIR=… uv run pytest -q -rfs` in `server/`: 362 passed, 5 skipped, 0 failed (exit 0).
- 3 skipped: live Anthropic tests, which need `XRAY_LIVE_TESTS=1` and a key.
- 2 skipped: `tests/screening/stats/test_stats_dataset.py`, because no real snapshot with `uzex_registry_sample` was
  configured (`XRAY_SNAPSHOT_PATH`).
