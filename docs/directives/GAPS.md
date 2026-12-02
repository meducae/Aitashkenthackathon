# Directive gaps (01–05): status of every requirement area

Directive 05, item 6 and README decision 8: nothing from 01–05 is silently dropped. Each row is one requirement area,
with its status, its owner session and the evidence on `platform/v1` at **a3c55e7**. The review session drafted the
table on 2026-12-02 (read-only) and checked the evidence it cites. Update a row whenever its status changes.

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

## 05: UI critique and market simulation in the dashboard

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 05.1 | Real market simulation shown in the dashboard and at `/simulyator`, as a working system | in progress: backend, `/simulyator` and the `/ish` panel merged; ready=true verified on simweb's own stack with the real snapshot data (22383ed, merging); lead check on the shared stack pending | xray-simweb (UI), xray-simulation (backend) | 5ece88e, 75e99fd (simweb); 1297fad, 9e0b640 (simulation); calibrated sugar showcase `xray.modules.simulation.showcase` |
| 05.2 | Apply directive 02 (new technologies and animations) | in progress: `motion` and `echarts` installed; motion tokens tested; only `main.tsx` and `WorkspaceLayout.tsx` import `motion`, no feature screen does | xray-web (P1.6), xray-landing (landing motion) | `web/package.json` (`motion` ^12.43, `echarts` ^6.1); `web/src/design-system/motion.ts` and `motion.test.ts` |
| 05.3 | Remove the frame around the logo | done: no frame around the emblem at rest (timeline parameter), plain label | xray-landing (P0.1) | fa0a4d4 (landing 7a5665f); intro tests green |
| 05.4 | Landing page not black, boring or default: UZEX-final visual language | in progress: light landing on real data merged; fixes under way (emblem margin, current numbers with evidence, base-rate tile, accessible number, limitations) | xray-landing (P0.2) | fa0a4d4; `GET /api/v1/public/*` |
| 05.5 | UZEX-final corner radii (README decision 5) | done: the compact density keeps heights, paddings and text and no longer overrides radii; the six components with literal radii use tokens; checked in the browser on `/dizayn` and `/uzex` | lead | c8b919c: `web/src/design-system/tokens.css` (`[data-density='compact']`, `--tz-radius-none`, `--tz-radius-round`); `docs/design/DESIGN_SYSTEM.md` |
| 05.6 | Re-review 01–04 and list what was ignored | in progress: this file | lead (owner of the file), review (draft) | `docs/directives/GAPS.md` (this file) |
| 05.7 | Current percentages from current data, provable; a real product (item 7) | in progress: live refresh to 02.12.2026 run by the lead; landing headlines with `number_id`, evidence, pack and `xray verify`; workspace "holati" and stale states; daily scheduled refresh | xray-landing, xray-web, xray-data, lead | README decision 9 |
| 05.8 | Fiscal receipts as the production retail-price input (user context) | in progress: session started with its brief | xray-fiscal | `docs/sessions/fiscal.md`; README decision 11 |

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
| 07.REG | Versioned hypothesis registry (definitions, versions, methodology version) | not started | xray-hypotheses (contracts: lead) | |
| 07.MTH | Analytical methodology: baseline, benchmark models, out-of-sample, unexplained movement, factor contribution, uncertainty | not started | xray-hypotheses (contracts: lead) | |
| 07.PRT | Evaluation protocol (12 steps) and the result contract (two status dimensions, no probabilities) | not started | xray-hypotheses (contracts: lead) | |
| 07.GRF | Evidence graph (relational, PostgreSQL) | not started | xray-hypotheses (contracts: lead) | |
| 07.ACT | Investigation action engine (evidence requests) | not started | xray-hypotheses (contracts: lead) | |
| 07.DNA | Market DNA integration (event against history) | not started | xray-dna | |
| 07.TWN | Digital twin integration (counterfactual from a scenario spec) | not started | xray-simulation | |
| 07.NXS | NarxStat integration (file import; no live API) | not started | xray-data | |
| 07.CLD | Claude integration (12 tools once the API exists; never changes a state) | not started | xray-analyst | |
| 07.API | Backend architecture, data model and API contract | not started | xray-hypotheses (contracts: lead) | |
| 07.R1 | Workspace region 1: Event summary | not started | xray-hypweb | |
| 07.R2 | Workspace region 2: Observed versus expected price | not started | xray-hypweb | |
| 07.R3 | Workspace region 3: Hypothesis matrix | not started | xray-hypweb | |
| 07.R4 | Workspace region 4: Evidence inspector | not started | xray-hypweb | |
| 07.R5 | Workspace region 5: Factor explanation | not started | xray-hypweb | |
| 07.R6 | Workspace region 6: Counterfactual laboratory | not started | xray-hypweb | |
| 07.R7 | Workspace region 7: Investigation action queue | not started | xray-hypweb | |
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
| 06.1 | Tashkent district map: paper basemap, Uzbek district names, «Shakar · 25-noyabr 2026», per-district values, separate legends for level and weekly change, quiet hatching without data; geometry checked for name, source, date, licence and fit; dated district table without WebGL | not started: session started with its brief | xray-atlas (UI), xray-data (boundaries and licences) | `docs/sessions/atlas.md`; README decision 12 |
| 06.2 | Region → evidence: Yashnobod sugar 13 000 / 13 000 / 12 917, «−83 so‘m», source, date, district and column leading to the original Excel row; one selection for map, strip, note and chart; no animation of unobserved days | not started; the original narxtahlil Excel files must be downloaded by a person (robots.txt disallows `/api/` for bots) and uploaded through the manual path with sheet, row and column | xray-atlas, xray-data | README decision 12 |
| 06.3 | UZEX episode jump «Birjada shakar · 8–10-iyul 2024» | in progress: by the user's decision the exchange frame uses the open 4-week window; the July 2024 example is replaced by the most recent open-window episode, or the frame says none exists | xray-web | README decision 13 (final) |
| 06.4 | Store DNA as a decision history (change days, up/down frequency, typical step, observed period, documented events; «Bu do‘kon uchun kuzatuv yuklanmagan» with upload; no store policy from district averages) | not started | xray-dna (API and screen) | |
| 06.5 | Simulator controls and result in one place (observed solid, scenario dashed; USD change, local cost and store adjustment tied to the model; «Mahalliy xarajat» never called official inflation) | in progress: simulator merged; this composition not yet built | xray-simweb | 5ece88e |
| 06.6 | Visual language: atlas, product label, price journal; tabular numbers; red only for an openable rule; direction by sign and number besides colour | in progress | xray-atlas, xray-web | `docs/design/DESIGN_SYSTEM.md` |
| 06.7 | Technology evaluations with official docs, terms and fallbacks: MapLibre GL JS and local GeoJSON, PMTiles, Rive (only if `motion` cannot), Apple SHARP (optional, labelled) | not started | xray-atlas | README decision 12 |
| 06.8 | Deliverable `docs/design/NARX-NAZORATI.md`: 90-second demo in 5–6 frames (action, real value, purpose, verification path), desktop and narrow compositions, data layers, assets, accessibility, 48-hour order by riskiest dependency | not started | xray-atlas | |
| 06.9 | Acceptance: −83 recomputed from source rows; another district updates value and source; mismatched periods shown openly; synthetic store label on every view; offline main observation from a local copy; keyboard-only and reduced motion reach the same observation | not started; the supervisor runs them in the browser | xray-atlas, supervisor | |
| 06.10 | Parity with hackathonuzdec2 (upload cleaning counts, adjacent-day change, consecutive rises and start, one-month scenario formula, xlsx without formulas) | in progress: audited read-only (24 rows). Equivalent: duplicates, adjacent-day change, consecutive rises and start (with the calendar and floor stated), xlsx without formulas. Missing and assigned: conflicting-price count, the closed-form one-month scenario with per-seller typical step, factor-note columns, NewSpotTable and the public registry collectors, daily trade results; partial: xlsx upload and template, same-day peer list, same-day FX next to a move, up/down/unchanged split. Stated difference: red only for persistent increases (directives 04 and 06), the first rise is a neutral flag | xray-surveillance, xray-data, xray-simulation, xray-dna; audit xray-review | review parity table (24 rows, probe_parity.py) |

## 01: master directive

### Frontend product areas (01 `frontend_product_architecture`; 04's areas supersede them for navigation)

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 01.F1 | Market Overview (now 04 area 1, Monitoring Center) | in progress: screen built, `ready = false` | xray-web | `web/src/features/monitoring/*` (merge 70139b3), `MonitoringPage.test.tsx` |
| 01.F2 | Market Explorer: filters that drive queries, linked charts and tables, export | in progress, partial: the observations series API exists; no explorer screen with region, merchant, wholesale/retail and export | xray-web (UI), xray-data (API) | `GET /observations/series` (merge 709ad01), `tests/sources/test_observations_api.py`; no explorer route in `web/src/features` |
| 01.F3 | Product Intelligence | in progress: `/tovarlar` and the position page (registry, legal source, coverage by class, observed dynamics), `ready = false` | xray-web | `web/src/features/goods/*` (70139b3), `GoodsPage.test.tsx` |
| 01.F4 | Seller Intelligence (now 04 area 4) | not started: DNA module not merged | xray-dna | `web/src/features/enterprises/routes.tsx` (placeholder); no `market_dna` module ("not present" at startup) |
| 01.F5 | Competition Intelligence: investigation queue | in progress, partial: surveillance signals list API and the `/monitoring` and `/uzex` signal views; no queue with grouping or history | xray-surveillance (API), xray-web (UI) | `GET /surveillance/signals` (c4df678); screening `GET /analysis/*` |
| 01.F6 | Investigation Workspace | not started: no `investigations` module, `/tekshiruvlar` is a placeholder | xray-surveillance (after the surveillance fixes) | `app_modules.py` logs "module investigations not present"; `web/src/features/cases/routes.tsx` (placeholder) |
| 01.F7 | Fiscal Receipt Integrity | in progress: connector being built for real (authorized export import ready for access; public receipt check subject to the host's terms and robots.txt); no fabricated receipts, no claimed integration | xray-fiscal | `docs/sessions/fiscal.md`; README decision 11 |
| 01.F8 | Data Sources and Operations | done: `/manbalar` (sources, inventory and quality, ingestion history, legal sources, parameters and calibration, snapshots) verified on real data; fiscal shown as awaiting access | xray-data | 4516e3c; `tests/sources/test_sources_api.py`; web `features/sources` |
| 01.F9 | AI Analyst integrated in views (context-aware) | in progress: analyst merged (15 real tools, SSE, validation, evidence panel, /ai-analyst); review findings being fixed; the live model check waits for the user's key | xray-analyst (P1.7) | 697d5b5; `tests/analyst` |
| 01.F10 | Administration (not in the 1–9 list, added so it is not dropped) | in progress: backend done; screen assigned (users and roles, audit log with chain verification, system) | lead (backend), xray-simweb (screen, after P0.4) | `GET/POST /admin/*` (7 routes); `tests/test_foundation.py::test_role_change_revokes_sessions`, `::test_audit_chain_and_append_only`; `web/src/features/admin/routes.tsx` (placeholder) |

### Data integrity engine (01 `data_integrity_engine` §1–6)

The directive writes these for fiscal receipts. Rows split the receipt part (not possible) from what exists for the
exchange registry and the observed sources.

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 01.D1 | Validation rules | in progress: 27 class-A and 3 class-C rules on the registry, decimal amounts, half-even rounding; receipt rules not possible (no fiscal data) | xray-data; lead (fiscal docs) | `docs/data/QUALITY.md` (generated by `xray data report`); `server/src/xray/warehouse/build/registry.py` |
| 01.D2 | Duplicate resolution | in progress: ingestion is idempotent with sha256 per file and duplicate detection; receipt, cashback-claim and correction duplicates not possible | xray-data | `server/src/xray/modules/sources/ingest.py`, `tests/sources/test_ingest.py` |
| 01.D3 | Integrity anomaly detection (explainable, reason codes, review history) | in progress, partial: class-C findings recorded with reason codes and analyst decisions (`src.record_decisions`); no statistical integrity anomaly model; fiscal part not possible | xray-data | `QUALITY.md` U01–U03; `build/registry.py:446-505` |
| 01.D4 | Reliability states and immutable history | in progress: `reliability_state` per deal (quarantined, accepted, accepted_with_limitations; latest analyst decision wins); no review UI | xray-data | `build/registry.py:446-505`; `obs.price_observations.reliability_state`, `eligible` |
| 01.D5 | Contamination-resistant analytics and sensitivity comparison | in progress: every engine reads `eligible` rows only; no exposed eligible-versus-all sensitivity comparison | xray-data, each engine owner | `surveillance/data.py` (`AND o.eligible`); no sensitivity endpoint |
| 01.D6 | Sampling bias of cashback receipts | in progress: the receipt sample's bias is stated per input path (an analyst-submitted receipt check is a sample, not a census); cashback data does not exist | xray-fiscal | none |

### Market intelligence engine (01 Modules A–G)

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 01.MA | A: market analytics (dynamics, dispersion, volatility, volume, regional, wholesale/retail, seasonality, concentration) | in progress, partial: `ana.*` aggregates from `norm.deals` and the observations series API exist; the `market` module (analytics REST) is not present | lead (aggregates), xray-data (observations), xray-dna (dispersion and seasonality via DNA) | `server/src/xray/warehouse/aggregates.py`; `GET /observations/series`; startup logs "module market not present" |
| 01.MB | B: statistical anomaly detection (robust z, MAD, IQR, rolling, change points, CUSUM, PELT) | in progress: methods implemented and routed; they run on `norm.deals` (synthetic registry) and in surveillance (PELT); no residual anomaly detection | lead (screening/stats) | `screening/stats/methods.py:51-189` (robust_z_returns, iqr_returns, rolling_mad_returns, pelt_piecewise_linear, cusum_returns); `GET /analysis/anomalies`, `/analysis/structural-changes`; `tests/screening/stats` |
| 01.MC | C: synchronized pricing | in progress: exchange and retail synchronization detectors with ownership grouping; `GET /analysis/synchronization`; evaluated on simulated data | lead (screening/signals), xray-simulation (evaluation) | `screening/signals/{exchange_sync,retail_sync,ownership}.py`; `tests/screening/signals`; 093526d |
| 01.MD | D: economic context and confounders (controls, alternatives tested/supported/unavailable/unresolved) | in progress, partial: surveillance signals carry alternatives with those four statuses; the explanation engine is not merged | xray-dna | `surveillance/detectors.py:161-227`; no `explanation` module |
| 01.ME | E: machine learning (only with measured incremental value) | not started: no scikit-learn or other ML model on `platform/v1`; the evaluation harness exists | xray-simulation (evaluation harness; models after the calibrated run, kept only with measured incremental value) | no ML imports under `server/src`; detector evaluation `GET /detector-evaluations` |
| 01.MF | F: network intelligence | not started: no `network` module | xray-dna (after its screens; contract `contracts/network.py` exists) | startup logs "module network not present" |
| 01.MG | G: investigation prioritisation (transparent, not probabilities) | in progress, partial: surveillance ranks signals by tier then magnitude ("ehtimol emas"); no combined priority across engines | xray-surveillance (then investigations) | `surveillance/detectors.py:91-93`, `store.py:160-167` |
| 01.AI | AI intelligence layer (grounded tools, permissions, injection defence, LLM-independent platform) | in progress: provider (official SDK, retries, model verification, cost) and tool schemas; no tool registry wired to services, no router | xray-analyst (P1.7) | `analyst/provider.py`, `tool_schema.py`; `tests/analyst/test_analyst_provider.py`, `test_analyst_tool_schema.py` (live test skipped without a key) |

## 02: motion and generative analytics

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 02.1 | Signature intro | done (README decision 1: IntroGerib, unchanged); frame removal tracked as 05.3 | xray-landing (P0.1 only) | `web/src/intro/*`; intro tests pass among the 170 web tests |
| 02.2 | Public landing page: selective editorial motion, real data with periods | not started | xray-landing (P0.2) | see 05.4; `contracts/public.py` |
| 02.3 | Operational dashboard: functional motion (layout, chart updates, numbers, panels) | not started on feature screens | xray-web (P1.6) | no `motion` import under `web/src/features` |
| 02.4 | Standalone Claude AI Analyst with a typed component registry | in progress: /ai-analyst with the typed 12-block registry merged; review fixes under way | xray-analyst (P1.7) | 697d5b5 (8388580) |
| 02.5 | Streaming and execution motion (real tool rows, no simulated events) | in progress: real tool rows and streamed validated blocks merged | xray-analyst | 697d5b5 |
| 02.6 | Unified motion system (tokens, primitives, one library per job) | in progress: tokens with a TS mirror and parity test; primitives are not used by the screens | lead (tokens), xray-web (adoption) | `web/src/design-system/motion.ts`, `motion.test.ts` |
| 02.7 | Visual quality (no default AI patterns, professional radii) | in progress: design system learned from UZEX-final; radii decision 5 applied (c8b919c); no visual review recorded | lead (radii), xray-web, xray-landing | `docs/design/DESIGN_SYSTEM.md`; c8b919c |
| 02.8 | Verification in a real browser (desktop, tablet, mobile, reduced motion, chart accuracy) | not started for 05 screens; web unit tests only | each UI owner; review verifies | 170 vitest tests; no browser verification record on `platform/v1` |

## 03: Claude AI market analyst (definition of done)

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 03.DoD | Items 1–15 of 03 `definition_of_done` | not started as a feature. Met in part: 2 (official `anthropic` SDK, verified API facts). Open: 1 (navigable feature), 3–11 (questions → real tools → charts, follow-ups, evidence, persisted sessions, standard and deep modes), 12 (no routes yet to protect), 13–14 (no UI, no visual check), 15 (prerequisite reporting: `provider_status` exists, nothing shows it) | xray-analyst (P1.7) | `analyst/provider.py` (5ad3b14); `pyproject.toml` `anthropic>=0.50,<1`; `contracts/{analyst,tools,blocks}.py`; README clarification 8 limits pre-G work to the core |

## 04: strategic pivot

### Product areas (04 `product_information_architecture`)

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 04.1 | Monitoring Center | in progress: screen built, `ready = false`; waits for the surveillance fixes and verification on the real snapshot | xray-web | `web/src/features/monitoring/*` (70139b3) |
| 04.2 | UZEX Surveillance: matrix, filters, episodes, red only for documented conditions, source inspection, Excel export, investigation creation | in progress: engine, matrix, export and verify-upload merged; review found 2 high and 7 medium issues (fixes under way, contract v3); web matrix built with `ready = false`; investigation creation not started | xray-surveillance, xray-web | `server/src/xray/modules/surveillance/*` (c4df678); `tests/surveillance/*` (69 passed at 29a47c4); `web/src/features/uzex/*` |
| 04.3 | Essential Goods: registries, wholesale and retail dynamics, regional differences, specifications, coverage | in progress: registries A and B from stored lex.uz text; `/tovarlar` screen with `ready = false`; regional differences need narxtahlil, which has 81 rows | xray-data (registries, observations), xray-web (UI) | `GET /regulatory/*` (4c747fc), `tests/regulatory/test_registries.py`; `web/src/features/goods/*` |
| 04.4 | Enterprises and Market DNA | in progress: Market DNA backend merged (versioned profiles, provenance, not-identifiable states); review fixes and screens under way | xray-dna | d3fbb98, 5e0e061; `tests/market_dna` |
| 04.5 | Price Explanation (observed vs expected, drivers, residuals, alternatives, evidence; reachable from alerts) | in progress: price explanation backend merged (log decomposition, benchmark without the candidate, five evidence states); screens under way | xray-dna | d3fbb98, 5e0e061; `tests/explanation` |
| 04.6 | Local Market Intelligence (district level) | in progress: district local markets backend merged; catchments not possible without store coordinates (README clarification 6) | xray-dna | d3fbb98; `/geographic-markets` |
| 04.7 | Market Simulator (editor, controls, population, DNA parameters, baseline, horizon, seed, uncertainty, runs, playback, comparison, sensitivity, detector evaluation, consumer impact) | in progress: simulator UI merged with playback of stored states, baseline against scenario, consumer impact, calibration with validation status, detector evaluation, sensitivity, inspector | xray-simulation (backend), xray-simweb (UI, P0.4) | 5ece88e, 75e99fd |
| 04.8 | Investigations | not started | xray-surveillance (after the fixes) | see 01.F6; `contracts/investigations.py` |
| 04.9 | AI Analyst connected to the new engines | not started | xray-analyst (P1.7) | see 03.DoD |
| 04.10 | Data and Methodology (inventory, coverage, ingestion, quality, registry versions, model docs, calibration, parameter provenance) | done for the screen and API (see 01.F8); model documentation in `docs/methodology` | xray-data | 4516e3c; `docs/methodology/DNA_AND_EXPLANATION.md` |

### Engines and validation (other 04 sections)

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 04.REG | Regulatory registries A and B, versioned, from legal text | done for the backend, checked: stored text with URL, date and hash; Registry B verified from 716 Annex 1; Nizom point 3 requirement; CBU base-rate history | xray-data | `regulatory/{lexuz,documents,service}.py`; `tests/regulatory/test_registries.py`; `reg.reference_rates` (`cbu_base_rate`, 2,519 rows per `INVENTORY.md`) |
| 04.SRC | UZEX ingestion (scheduled, backfill, checksums, idempotent, drift, checkpoints, retries, provenance) | in progress: adapters, idempotent ingestion with drift detection and per-record errors; scheduling and backfill not seen; the only observed uzex.uz series is sugar 2024 (2 sellers) | xray-data | `sources/{ingest,net}.py`, `adapters/uzex.py`; `tests/sources/test_ingest.py`, `test_net.py`, `test_adapters.py` (f0b4ff0) |
| 04.RET | Retail essential-goods monitoring | in progress, partial: SIAT 3780 (monthly Tashkent) and narxtahlil (weekly districts, 81 rows) as `aggregated_observations`; no store-level retail data | xray-data | `INVENTORY.md` datasets `siat_3780`, `narxtahlil_districts` |
| 04.CAL | Simulation calibration and validation | in progress: observed targets from snapshot `obs.*`, independent windows, simulated moments with plausible sets; routes and job; claims to be checked in the simulation review | xray-simulation | `simulation/calibration/*`, `tests/simulation/test_calibration.py` (da07d32); `POST/GET /calibration/runs` |
| 04.DET | Cartel screening and detector validation (hidden truth, matched seeds, metrics) | in progress: production detectors, including surveillance, evaluated truth-blind on artefact observations; truth boundary test | xray-simulation | `simulation/evaluation/*`; `tests/simulation/test_detector_evaluation.py`, `test_truth_boundary.py`, `test_scoring.py` (f1a7e81, 093526d) |
| 04.CI | Consumer impact engine | in progress: `GET /simulation/runs/{id}/consumer-impact` (simulation_output only); no UI | xray-simulation, xray-simweb | `simulation/impact.py`; route in `simulation/router.py` |
| 04.AUC | Exchange auction intelligence (separate module; concentration, relationships, start-to-final, brokers, winner sequences; no bid-rigging claims without bid data) | in progress: spec agreed (six services over executed deals, synthetic evaluation only, no bid-rigging claims; area `/auksion`); built after investigations | xray-surveillance (after investigations) | lead approval 2026-12-02 |
| 04.VER | Mandatory verification (automated tests per engine; browser checks of the screens; builds, migrations, security, performance; no invented results) | in progress: surveillance, simulation, sources and regulatory tests exist; no DNA, explanation, local-market or frontend browser tests; matrix latency measured on the fixture only (registry scale: 11.9 s per first page in the review probe) | every owner; review verifies | the test directories under `server/tests`; review report on surveillance (2026-12-02) |

## Server checks on a3c55e7

`XRAY_REGISTRY_DIR=… uv run pytest -q -rfs` in `server/`: 362 passed, 5 skipped, 0 failed (exit 0).
- 3 skipped: live Anthropic tests, which need `XRAY_LIVE_TESTS=1` and a key.
- 2 skipped: `tests/screening/stats/test_stats_dataset.py`, because no real snapshot with `uzex_registry_sample` was
  configured (`XRAY_SNAPSHOT_PATH`).
