# Session `dna`: Market DNA, price explanation, local markets (directive 04, stages C/D)

Read `docs/sessions/_common.md` first. Lead session: `competition-xrayai-d2`. Branch `session/dna`.

## Goal
Explain WHY prices moved, and profile HOW sellers price. Every number comes with its provenance, and every hypothesis
gets an honest evidence state. Show WHERE, at district level, from real observations.

## Your files
- `server/src/xray/modules/market_dna/**` and `server/src/xray/modules/explanation/**`, which also hosts the district
  local-markets endpoints.
- `server/src/xray/modules/screening/stats/**`: statistical services such as change points, anomalies, context and
  forecast. Reuse and extend them.
- `server/tests/{market_dna,explanation,screening/stats}/**`, `docs/methodology/**`.

## Contracts
- `server/src/xray/contracts/dna.py`: models, endpoint list, evidence-state labels.
- Tables `ana.dna_profiles`, `ana.dna_parameters`, `ana.explanation_runs`, `ana.explanation_factors`.
- Contract services in `contracts/analytics.py` owned by `screening`: detect_anomalies, detect_structural_changes,
  market_benchmarks, economic_context, market_shock_indicators, forecast_prices, data_contamination,
  analysis_limitations, detection_methods.
- Read `obs.*` (price, supply, factors), `ref.*` and `meta.*`.

## What already exists (merged from an earlier helper; reuse it)
- `screening/stats`: `common.py` (DataContext from meta.datasets, scope filters, NaN to null, limitation texts),
  `series.py` (period median series per product or seller from `norm.deals`), `robust.py` (robust z, IQR fences,
  rolling MAD, piecewise-linear PELT, CUSUM, Hampel filter), `methods.py` (`MethodSpec`, `METHODS`).
- `detect_anomalies` and `detect_structural_changes` are implemented, with 58 tests and measured false-break rates.
- Still to build: market_benchmarks, economic_context, market_shock_indicators, forecast_prices, data_contamination,
  analysis_limitations, detection_methods.
- Design notes left by that helper:
  - shock indicators use `start_lr`, and a week is market-wide at ≥ 60% of at least 3 active sellers;
  - the forecast needs ≥ 24 months;
  - `detection_methods` merges `stats.methods.METHODS` with `signals.methods.METHODS`.
- The fixture now carries synthetic registry USD rates (`norm.fx_rates` and the obs factor `usd_uzs`) with a 4% step
  at week 30.

## Conventions (decided by the lead; align existing code)
- Unknown `dataset_id`: 422 with code `unknown_dataset`, as `screening/signals` already does. The stats services
  currently return 404, so change them.
- An unknown product_key returns 200 with `eligible=false` and the reason.
- `reliability=all`: realized deals except `rejected`, so quarantined deals are included.
- Per-product services take exactly one product_key; any other count is 422.

## Market DNA (04 `market_dna_engine`)
- **Profile unit:** owner × entity × comparable product × geography × window. Wholesale, retail and aggregate types
  are kept separate; an aggregate profile is never shown as an enterprise's.
- **Components and parameters:**
  - price behaviour: level versus benchmark, change frequency (= price-changing intervals ÷ valid consecutive
    intervals, observation frequency explicit), median positive and negative change, unchanged durations, volatility,
    episodes, structural-change frequency, dispersion;
  - sensitivity and pass-through: distributed lags over wholesale and USD/UZS, asymmetry, response lag, estimated only
    when the data supports it;
  - rigidity: never daily rigidity from monthly data;
  - competition: residual similarity, lead-lag, benchmark deviation, dispersion changes;
  - chain: same-owner branches are one competitor;
  - local: district context.
- **Provenance:** every parameter has id, value, unit, method, source dataset, period, n, coverage, uncertainty where
  justified, validation, model version and status (observed, estimated, assumed_for_simulation, not_identifiable).
  Profiles may be partial. Fictional values are never filled in.

## Price explanation (04 `price_explanation_engine`)
- **Workflow:** event → series → interval → valid drivers → benchmark (candidates excluded; membership documented) →
  expected movement → residual → alternatives → uncertainty → explanation.
- **Models:** Δlog P = α + Σβ_l Δlog W_{t−l} + Σγ_l Δlog FX_{t−l}, with lags chosen by rolling-origin validation and
  time-based splits, residual diagnostics, stability, stationarity checks and model comparison.
- **Decomposition:** in log space, transformed consistently, without double counting correlated drivers (state how).
  A residual is never called cartel activity.
- **Evidence states:** each factor gets supported_by_available_data, consistent_with_available_data,
  insufficient_evidence, contradicted_by_available_data or not_evaluated. Unavailable variables (internal costs,
  inventory, promotions, fuel) are listed with the exact missing source.
- **Real inputs:**
  - CBU USD/UZS (observed);
  - uzex.uz sugar daily min/max (observed wholesale; two separate series);
  - SIAT monthly Tashkent averages (aggregated: retail-level context only, never a seller control);
  - narxtahlil weekly districts (aggregated).
  - Wholesale-to-retail pass-through is estimated only where both levels exist for the same product, with honest n.

## Local markets (04 `local_market_intelligence`, district level only)
- No store coordinates exist, so there is no PostGIS, H3, GeoPandas or MapLibre.
- `GET /geographic-markets` lists districts with observed coverage. `GET /geographic-markets/{id}/competitors`
  returns district comparisons of observed prices and dispersion over time.
- No market shares are estimated from counts. Catchments are listed as a data prerequisite, not built on assumptions.

## Done when
- Tests cover:
  - observation frequency and insufficient history;
  - parameter estimation on the fixture's daily ground truth and real reference data;
  - model versioning and independent ownership;
  - no individual inference from aggregates;
  - out-of-sample validation and parameter provenance;
  - common shocks and correlated drivers; benchmark membership; missing internal data;
  - residual arithmetic, uncertainty and no double counting;
  - district filters and boundary notes.
- The endpoints pass router tests.
- `docs/methodology/DNA_AND_EXPLANATION.md` documents every method.
- Commit, then message the lead.
