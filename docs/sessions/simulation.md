# Session `simulation`: market digital twin, calibration, detector evaluation, consumer impact (directive 04, stage E)

Read `docs/sessions/_common.md` first. Lead session: `competition-xrayai-d2`. Branch `session/simulation`.

## Goal
A real computational simulation lab. It runs matched baseline and scenario runs of a data-calibrated virtual market,
feeds the simulated observations to the production detectors, scores them against a hidden truth table, and computes
consumer impact. Nothing here is an animation, a slider over a formula, or an LLM guess.

## Your files
- `server/src/xray/modules/simulation/**`: engine, scenario validation, runs, artefacts, calibration, evaluation,
  impact, router, jobs, cli.
- `server/src/xray/modules/screening/signals/**`: the cartel detectors. `price_synchronization` is already merged:
  `grouping.py`, `exchange_sync.py`, `ownership.py`, `service.py`.
- `server/tests/simulation/**`, `server/tests/screening/signals/**`, `docs/simulation/**`.

## Contracts
- `server/src/xray/contracts/simulation.py`: ScenarioSpecV1 with explicit units, validation, runs and the endpoint list.
- `db/schema/sim.py`. `truth_events` is readable ONLY by your evaluation service: keep it behind a module boundary and
  add a test that fails if any detector module imports or queries it.
- Simulated observations use the `obs.price_observations` shape, with data class `simulation_output`, price_type
  `simulated`, virtual entities `V-0001…` and `real_identity=false`.
- Results are `AnalyticResult` (`contracts/results.py`).
- The lead adds permission `simulation.run` (already in `iam/permissions.py`).

## Engine (04 `market_digital_twin`; vectorised NumPy, no Mesa)
- **Arrays:** state is arrays over agents × products, stepped per day.
- **Daily schedule** (fixed, documented): external factors → wholesale → costs → inventory → demand → pricing policy →
  adjustment → allocation → inventory/finance → persist → run detectors → record truth.
- **Agents** decide simultaneously from the previous day's state, so iteration order cannot matter.
- **Costs:** C = procurement + distribution + operating allocation. A causal dependency graph applies each shock
  through exactly one channel, so exchange-rate effects inside wholesale costs are not applied twice.
- **Prices:**
  - target log P* = log C + log(1 + markup);
  - partial adjustment log P = log P_prev + λ(log P* − log P_prev);
  - a menu-cost threshold, asymmetry and response lags.
  - Prices and quantities are never negative (validated).
- **Demand:** constant elasticity Q = Q0·(P/P0)^ε (ε < 0, never assume 0) or logit. Every unobserved parameter is
  labelled an assumption in the parameter registry (`sim.parameter_sets` with identifiability).
- **Population:** owners with branches. Same-owner branches share an owner id. Centralised chain pricing is a scenario
  mechanism.
- **Seeds:** `numpy.random.SeedSequence` streams per component, so a baseline and its scenario share common random
  numbers. Replicates give intervals. Identical seed gives identical output (test with hashes).
- **Benchmark:** measure 300 agents × 30 products × 730 days for wall time and memory, and report the measurement.
  Make no throughput claim you did not measure.
- **Storage:** run artefacts are immutable DuckDB/Parquet files in the object store, with sha256. Metadata, progress,
  cancellation, failure recovery and the truth table live in PostgreSQL (`sim.*`). Jobs report progress and can be
  cancelled.

## Detector evaluation (04 `cartel_screening_and_detector_validation`)
- **Mechanisms:** competitive common cost shocks, independent increases, seasonal demand, chain-wide central pricing,
  simultaneous promotion endings, missing observations, product mismatch, price leadership, repeated unusual parallel
  movements, supply disruptions, contaminated records, synthetic coordination (coordination_tests in the spec).
- **Truth table:** mechanism, agents, owners, product, scope, start and end, expected classification.
- **Pipeline:** run the SAME production detectors on simulated observations: `price_synchronization` (adapt its input
  from `ana.seller_week_returns` to a series source so it accepts obs-shaped simulated data, keeping its exact
  behaviour and tests), the surveillance engine's episodes and signals when session `surveillance` has merged, and a
  simple statistical baseline.
- **Metrics:**
  - precision@5, recall@20;
  - event-level precision and recall, detection delay;
  - false signals during common shocks and from same-owner branches;
  - robustness to missing observations, sensitivity to parameters.
- **Seeds:** development and test use independent seeds. Results are labelled synthetic. Never report them as
  real-world cartel detection accuracy.
- **Finish the detectors still missing from the earlier attempt:** `residual_correlation` (circular-shift test, FDR
  within product, full-week market median), `repeated_parallel_movements` (episodes, repetition with an observed
  non-signal week between), and the `screening.run` job with `ana.signals` rows (single_jump with one signal per jump
  and its reversal noted, dispersion_drop, concentration, auction_competition), list/detail/triage routes, and the
  AI-11 retail detector with the full acceptance table of `~/Desktop/hackathonuzdec2/TEXNIK-TOPSHIRIQ.md` §5
  (read-only).

## Calibration (04 `simulation_calibration_and_validation`)
- **Targets:** observed aggregates only, never the synthetic registry:
  - SIAT monthly level, growth and seasonality;
  - CBU USD/UZS paths;
  - uzex.uz sugar daily range moves;
  - narxtahlil district dispersion.
- **Method:** the method of simulated moments over a few identifiable parameters, with calibration and validation
  windows kept independent. Keep several plausible parameter sets when the data cannot pick one.
- **Reporting:** daily seller price-change frequency is a scenario assumption unless validated on daily seller-level
  data.

## Consumer impact (04 `consumer_impact_engine`)
- **Fixed-basket difference:** Σ(P_scenario − P_baseline)·Q_reference, with Q_reference's source stated.
- **Also report:** simulated expenditure, quantity changes and consumer surplus where the demand model supports it, with
  intervals.
- **Without real volumes:** report per unit and an illustrative basket, clearly labelled.
- Every value must be reproducible from the stored run outputs.

## Done when
- Tests cover:
  - deterministic seeds and repeatable baselines;
  - matched comparisons and valid shock units (ambiguous units are rejected);
  - positive and negative shocks; lags, rigidity and inventory consistency;
  - no negative prices or quantities; parameter sensitivity;
  - cancellation and output provenance;
  - detector evaluation on common shocks, same-owner branches, coordination, promotions and missing data;
  - truth separation and metric correctness; consumer-impact arithmetic.
- The benchmark is measured and reported.
- Endpoints pass router tests.
- Commit, then message the lead.
