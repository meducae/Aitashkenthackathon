# Directive gaps (01–05): status of every requirement area

Directive 05, item 6 and README decision 8: nothing from 01–05 is silently dropped. Each row is one requirement area,
with its status, its owner session and the evidence on `platform/v1` at **a3c55e7**. The review session drafted the
table on 2026-12-02 (read-only) and checked the evidence it cites. Update a row whenever its status changes.

**Lead updates (2026-12-02):** 05.5 done (c8b919c); owners assigned for 01.F10, 01.ME, 01.MF and 04.AUC.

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
| 05.1 | Real market simulation shown in the dashboard and at `/simulyator`, as a working system | in progress: backend done (scenarios, runs, results, observations, compare, consumer impact, cards); the web screen and dashboard panel are not started | xray-simweb (UI), xray-simulation (backend) | `server/src/xray/modules/simulation/router.py` (12 routes); `tests/simulation/*` (merge 3877e01); `web/src/features/simulator/routes.tsx` is a single placeholder file with `ready = false` |
| 05.2 | Apply directive 02 (new technologies and animations) | in progress: `motion` and `echarts` installed; motion tokens tested; only `main.tsx` and `WorkspaceLayout.tsx` import `motion`, no feature screen does | xray-web (P1.6), xray-landing (landing motion) | `web/package.json` (`motion` ^12.43, `echarts` ^6.1); `web/src/design-system/motion.ts` and `motion.test.ts` |
| 05.3 | Remove the frame around the logo | not started: `drawFrame` still draws the four corner brackets | xray-landing (P0.1) | `web/src/intro/engine/hud.ts:51-67` (`drawFrame` corners); brief `docs/sessions/landing.md` |
| 05.4 | Landing page not black, boring or default: UZEX-final visual language | not started: `HomePage.tsx` (67 lines) is still the intro plus the old hero; the public API contract exists, but the `public` module does not | xray-landing (P0.2) | `web/src/pages/HomePage.tsx`; `server/src/xray/contracts/public.py` (a3c55e7); `app_modules.py` logs "module public not present" |
| 05.5 | UZEX-final corner radii (README decision 5) | done: the compact density keeps heights, paddings and text and no longer overrides radii; the six components with literal radii use tokens; checked in the browser on `/dizayn` and `/uzex` | lead | c8b919c: `web/src/design-system/tokens.css` (`[data-density='compact']`, `--tz-radius-none`, `--tz-radius-round`); `docs/design/DESIGN_SYSTEM.md` |
| 05.6 | Re-review 01–04 and list what was ignored | in progress: this file | lead (owner of the file), review (draft) | `docs/directives/GAPS.md` (this file) |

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
| 01.F7 | Fiscal Receipt Integrity | not possible: no authorised fiscal (Soliq / FAIR PRICE) data exists | lead (prerequisite docs) | CONTRACTS.md, data honesty rules; `web/src/features/fiscal/routes.tsx` (placeholder) |
| 01.F8 | Data Sources and Operations | in progress: catalogue, adapters, idempotent ingestion, snapshot builder and reports exist, but there is no `sources` router and no `/manbalar` screen | xray-data | `server/src/xray/modules/sources/*`, `tests/sources/test_ingest.py`, `test_build.py` (2925346); startup logs "module sources not present"; `docs/data/INVENTORY.md`, `QUALITY.md` |
| 01.F9 | AI Analyst integrated in views (context-aware) | not started: analyst core only (SDK client, tool schemas), no router and no UI | xray-analyst (P1.7) | `server/src/xray/modules/analyst/{provider,config,tool_schema}.py` (5ad3b14, 2ffa8dd); `web/src/features/analyst/routes.tsx` (placeholder) |
| 01.F10 | Administration (not in the 1–9 list, added so it is not dropped) | in progress: backend done (users, roles, audit log, audit-chain verification, system); no admin screen | lead (backend), xray-simweb (screen, after P0.4) | `GET/POST /admin/*` (7 routes); `tests/test_foundation.py::test_role_change_revokes_sessions`, `::test_audit_chain_and_append_only`; `web/src/features/admin/routes.tsx` (placeholder) |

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
| 01.D6 | Sampling bias of cashback receipts | not possible: no cashback data | lead (fiscal prerequisite docs) | none |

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
| 02.4 | Standalone Claude AI Analyst with a typed component registry | not started (backend core only) | xray-analyst (P1.7) | `contracts/blocks.py` (blocks.v1, 12 types); `web/src/features/analyst/routes.tsx` (placeholder) |
| 02.5 | Streaming and execution motion (real tool rows, no simulated events) | not started | xray-analyst | SSE contract `contracts/analyst.py`; no router |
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
| 04.4 | Enterprises and Market DNA | not started on `platform/v1` | xray-dna | no `market_dna` module; `contracts/dna.py`, `db/schema/ana.py` only |
| 04.5 | Price Explanation (observed vs expected, drivers, residuals, alternatives, evidence; reachable from alerts) | not started on `platform/v1` | xray-dna | no `explanation` module |
| 04.6 | Local Market Intelligence (district level) | not started; catchments not possible without store coordinates (README clarification 6) | xray-dna | `narxtahlil_districts` dataset (81 rows, `INVENTORY.md`); `web/src/features/local/routes.tsx` (placeholder) |
| 04.7 | Market Simulator (editor, controls, population, DNA parameters, baseline, horizon, seed, uncertainty, runs, playback, comparison, sensitivity, detector evaluation, consumer impact) | in progress: backend for scenarios, validation, runs, cancel, results, observations, compare, consumer impact, parameters, cards; no UI | xray-simulation (backend), xray-simweb (UI, P0.4) | `simulation/router.py`; `tests/simulation/test_engine.py`, `test_runs_api.py`, `test_validation.py` (3877e01) |
| 04.8 | Investigations | not started | xray-surveillance (after the fixes) | see 01.F6; `contracts/investigations.py` |
| 04.9 | AI Analyst connected to the new engines | not started | xray-analyst (P1.7) | see 03.DoD |
| 04.10 | Data and Methodology (inventory, coverage, ingestion, quality, registry versions, model docs, calibration, parameter provenance) | in progress: reports in `docs/data`; `GET /observations/datasets`, `/regulatory/documents`, `/simulation/parameters`, `/calibration/runs`; no `sources` router and no `/manbalar` screen; `/metod` page exists | xray-data | `docs/data/{INVENTORY,QUALITY,PRICE_OBSERVATION_CSV}.md`; `web/src/pages/MethodPage.tsx`; `web/src/features/sources/routes.tsx` (placeholder) |

### Engines and validation (other 04 sections)

| # | Requirement | Status | Owner | Evidence |
|---|---|---|---|---|
| 04.REG | Regulatory registries A and B, versioned, from legal text | done for the backend, checked: stored text with URL, date and hash; Registry B verified from 716 Annex 1; Nizom point 3 requirement; CBU base-rate history | xray-data | `regulatory/{lexuz,documents,service}.py`; `tests/regulatory/test_registries.py`; `reg.reference_rates` (`cbu_base_rate`, 2,519 rows per `INVENTORY.md`) |
| 04.SRC | UZEX ingestion (scheduled, backfill, checksums, idempotent, drift, checkpoints, retries, provenance) | in progress: adapters, idempotent ingestion with drift detection and per-record errors; scheduling and backfill not seen; the only observed uzex.uz series is sugar 2024 (2 sellers) | xray-data | `sources/{ingest,net}.py`, `adapters/uzex.py`; `tests/sources/test_ingest.py`, `test_net.py`, `test_adapters.py` (f0b4ff0) |
| 04.RET | Retail essential-goods monitoring | in progress, partial: SIAT 3780 (monthly Tashkent) and narxtahlil (weekly districts, 81 rows) as `aggregated_observations`; no store-level retail data | xray-data | `INVENTORY.md` datasets `siat_3780`, `narxtahlil_districts` |
| 04.CAL | Simulation calibration and validation | in progress: observed targets from snapshot `obs.*`, independent windows, simulated moments with plausible sets; routes and job; claims to be checked in the simulation review | xray-simulation | `simulation/calibration/*`, `tests/simulation/test_calibration.py` (da07d32); `POST/GET /calibration/runs` |
| 04.DET | Cartel screening and detector validation (hidden truth, matched seeds, metrics) | in progress: production detectors, including surveillance, evaluated truth-blind on artefact observations; truth boundary test | xray-simulation | `simulation/evaluation/*`; `tests/simulation/test_detector_evaluation.py`, `test_truth_boundary.py`, `test_scoring.py` (f1a7e81, 093526d) |
| 04.CI | Consumer impact engine | in progress: `GET /simulation/runs/{id}/consumer-impact` (simulation_output only); no UI | xray-simulation, xray-simweb | `simulation/impact.py`; route in `simulation/router.py` |
| 04.AUC | Exchange auction intelligence (separate module; concentration, relationships, start-to-final, brokers, winner sequences; no bid-rigging claims without bid data) | in progress, partial: start-to-final premium and offered-supply signals in surveillance (synthetic registry only); no separate module, no concentration, broker or winner-sequence analyses | xray-surveillance (after investigations) | `surveillance/detectors.py:771-977` (supply, premium) |
| 04.VER | Mandatory verification (automated tests per engine; browser checks of the screens; builds, migrations, security, performance; no invented results) | in progress: surveillance, simulation, sources and regulatory tests exist; no DNA, explanation, local-market or frontend browser tests; matrix latency measured on the fixture only (registry scale: 11.9 s per first page in the review probe) | every owner; review verifies | the test directories under `server/tests`; review report on surveillance (2026-12-02) |

## Server checks on a3c55e7

`XRAY_REGISTRY_DIR=… uv run pytest -q -rfs` in `server/`: 362 passed, 5 skipped, 0 failed (exit 0).
- 3 skipped: live Anthropic tests, which need `XRAY_LIVE_TESTS=1` and a key.
- 2 skipped: `tests/screening/stats/test_stats_dataset.py`, because no real snapshot with `uzex_registry_sample` was
  configured (`XRAY_SNAPSHOT_PATH`).
