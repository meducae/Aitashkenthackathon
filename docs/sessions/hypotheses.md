# Session `hypotheses`: directive 07, the Investigation Hypothesis Engine (backend)

Read `docs/sessions/_common.md`.

**First, `git merge lead/docs`.** It brings:
- directive 07 verbatim;
- README decisions 9–26;
- GAPS rows 07.*.

Then read:
- `docs/directives/07-investigation-hypothesis-engine.md` in full;
- README decisions 9–26 (17–26 are the supervisor's clarifications for 07);
- `server/src/xray/contracts/{investigations,dna,results,analytics}.py`;
- `docs/architecture/CONTRACTS.md`.

The lead session is `competition-xrayai-d2`. The supervisor audits the capability matrix and each merge.

## You own

- **`server/src/xray/modules/hypotheses/**`** (a new module; ask the lead to register it in app_modules).
- `server/tests/hypotheses/**`.
- `docs/architecture/HYPOTHESIS_CAPABILITY.md`.
- **The first draft of `server/src/xray/contracts/hypotheses.py`** and its `CONTRACTS.md` section. Contracts are lead-owned, so this is your first commit, and the lead and xray-review audit it before anything builds on it.
- New tables are a lead migration: send your schema request together with the contract draft.

## Order

1. **Capability matrix** (`HYPOTHESIS_CAPABILITY.md`). For each of H01–H14:
   - observed / simulation-only / needs more data;
   - the exact snapshot datasets it can use: the uzex open window, `narxstat_weekly`, `siat_3780`, `cbu_rates`, `cbu_base_rate`, the registry (synthetic evaluation only), CSV v1 uploads, manual receipts;
   - the methods it reuses;
   - its exact INSUFFICIENT_DATA conditions.
   Send it to the lead.
2. **Contract draft:**
   - `MarketEvent`;
   - `HypothesisDefinition` and `HypothesisVersion`: the registry is versioned data with a methodology version, not code branches or hard-coded text;
   - `HypothesisEvaluation`, with the two separate status dimensions of the directive's result contract. Never a probability or a confidence percentage.
   - `EvidenceItem` and `EvidenceRelationship`: a relational evidence graph in PostgreSQL;
   - `EvidenceRequest`.
3. **The engine:**
   - registry, evaluators and persistence, with deterministic recompute and an as-of cutoff (scenario 13);
   - the action planner (evidence requests);
   - the API under `/api/v1`, with permissions from the existing roles.
   - Hypotheses attach to cases (`contracts/investigations.py`), and reviews go through the case audit.
4. **Gating order:**
   - H07 and H14 first;
   - then H01, H02 and H05, through the explanation engine;
   - then H08, H10 and H11, through screening;
   - then H04 and H13, in the UZEX open window only;
   - the rest return INSUFFICIENT_DATA with exact evidence requests.
5. **The 15 validation scenarios as tests.**
   - Scenarios 3, 4, 8 and 12 use isolated synthetic fixtures under tests, or labelled simulation output.
   - Scenario 11 returns INSUFFICIENT_DATA.
   - Scenario 13 tests the as-of cutoff.

## Reuse map (the supervisor's scan; confirm it in the matrix)

- **Events:**
  - surveillance (detectors, changepoint, episodes);
  - screening/signals (parallel, residual, exchange_sync, retail_sync);
  - an analyst-selected interval.
- **H01, H02, H05:**
  - `explanation/engine.py`: fit_macro with lags, rolling-origin out-of-sample, seasonal_profile, evidence_state, _not_evaluated;
  - `screening/stats/drivers.py`: lagged_design, rolling_origin_errors, HAC, asymmetry, cumulative_contribution;
  - stats forecast and benchmarks.
- **H04, H13:** surveillance UZEX data, plus stats structural and shocks.
- **H07:** `sources/products.py` (matching, units), plus the needs_review mappings (qolipli non, fresh milk).
- **H08:** `screening/signals/ownership.py`.
- **H09:** `explanation/local_markets.py` and DNA's geographic markets.
- **H10, H11:** screening/signals `parallel.py`, `residual.py` and `grouping.py`.
- **H12:** INSUFFICIENT_DATA with exact evidence requests.
- **H14:** `stats/contamination.py`, the surveillance runner's integrity checks, and `sources/verify.py`.
- **DNA:** `market_dna`.
- **Twin:** simulation mechanisms and calibration, with the scenario spec prefilled from the event.

## Rules (README decisions 17–26)

- No probabilities.
- The engine runs fully without the Anthropic key. Claude never changes an assessment state.
- UZEX: open window only.
- H03 is INSUFFICIENT_DATA until an official CPI series exists.
- Fiscal: manual receipts only.
- No catchments on real data, and a district is not a market.
- Synthetic data only in tests or evaluation mode.
- No new dependencies.

Cooperating sessions:
- xray-dna: event against history;
- xray-simulation: counterfactual and scenario 12;
- xray-analyst: 12 tools once your API exists;
- xray-data: the dataset column and the CPI check;
- xray-hypweb: the workspace.

## Done

The full checks (`_common.md`, Commits). Then message the lead: commits, what works, what doesn't, and contract, schema or migration requests.
