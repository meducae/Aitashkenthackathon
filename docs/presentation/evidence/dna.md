# Evidence: Market DNA and price explanation (directive 12 §11; owner xray-dna)

Read-only, 2026-12-03 ~14:30. Live numbers come from the public deployment (https://xray.86-106-181-114.sslip.io) through
the judge persona «Tahlilchi (hakam)», on snapshot `snp_20261203T082107_8e42ed`. Code references are on `session/dna`
`033f7dc`. No run was created for this file (phase A is read-only).

## 1. What Market DNA is, in one line

A deterministic profile of how one enterprise prices one product, estimated from its own stored observations: every
parameter carries its method, source, coverage, uncertainty, model version (`market_dna/1.1.0`,
`server/src/xray/modules/market_dna/estimate.py:54`) and one of four states, `observed`, `estimated`,
`assumed_for_simulation`, `not_identifiable` (`server/src/xray/contracts/dna.py:35`). Sparse data gives a partial profile,
never a filled-in one. No AI model and no score: estimators and tests.

## 2. Live numbers (source: `GET /api/v1/market-dna/profiles?dataset_id=<id>&latest=true`, all pages, aggregated)

| Dataset | Class | Stored profiles | Profile type | Window | Parameters: observed / estimated / not identifiable |
|---|---|---|---|---|---|
| `uzex_monitoring` (uzex.uz daily, real) | observed_public | 554 | wholesale enterprise (554) | 2026-11-01 – 2026-12-02 | 1,392 / 44 / 14,076 (of 15,512) |
| `uzex_registry_sample` (organizer's sample) | synthetic_evaluation | 2,000 (prerun cap; 1,377 more units not profiled, per the supervisor's prerun) | wholesale enterprise (2,000) | 2022-01-01 – 2026-10-30 | 21,094 / 4,277 / 30,629 (of 56,000) |

Frequencies of the profiled series: real data day 436, week 116, month 2; sample day 807, week 715, month 478. Price
types: real `range_min` 277 and `range_max` 277 (published daily bounds, never a store's pricing); sample `executed` 1,013
and `initial_offered` 987.

Parameters by state, organizer sample (2,000 profiles):
- observed: price change frequency 1,814; upward episodes 1,814; median rise and fall 1,814 each; volatility 1,814;
  price level dispersion 1,901; dispersion change 1,606; level against the benchmark 1,515; competitors observed 2,000.
- estimated: structural change frequency 1,742; residual similarity to peers 834; lead–lag 679; rigidity (median
  unchanged duration, Kaplan–Meier) 398; USD/UZS long-run effect and asymmetry 251 each; USD/UZS response lag 107.
- not identifiable, with the reason stored per parameter: wholesale pass-through (2,000: the series is itself an
  exchange price), same-owner and branch parameters (2,000: no verified ownership), USD/UZS where the factor model does
  not beat drift out of sample (1,749).

Real uzex.uz data (554 profiles): the open window is 28 days, so only coverage (554), independent competitors (554),
bound change frequency and step (46), upward episodes (46), volatility (46) and dispersion (58) are observed, and
structural change frequency is estimated (44). Every sensitivity is not identifiable. This is the rule working: no
false precision from four weeks of data.

Decision history (`GET /api/v1/market-dna/decision-history`, computed on demand from the snapshot):
- Real: АО «Максам Чирчик», ammonium nitrate, `range_min` (published bound, origin public_source): 4 observations,
  2 valid intervals, 0 changes, so frequencies and the typical step are withheld (they need 10 intervals and 3 changes).
- Sample: `S-0561706e`, aluminium profile, `executed` (transaction, origin synthetic_test): 1,093 observations,
  406 changes in 406 valid intervals, 201 up and 205 down, up frequency 49.5 % (95 % Wilson interval 44.7–54.4 %),
  typical step 2.87 %, flagged stale (last observation 2026-03-23).

## 3. Done, verified

- Market DNA estimation, storage and versioned reads: `POST /market-dna/estimate` (job), `GET /market-dna/profiles`,
  `GET /market-dna/profiles/{id}`.
- Shared parameter sets (README decision 42): `GET /market-dna/parameters` (`server/src/xray/modules/market_dna/router.py:96`),
  as of a date: a set qualifies only when every input dataset's rows were published by then
  (`service.py:326`, `set_known_from`). A price explanation records the set it compared against
  (`ExplanationOut.dna_parameter_set_id`).
- Decision history (directive 06 frame 4/5, `history.py:451`): change days, up and down frequency with Wilson intervals,
  typical step, observed period, documented events, parallel moves tested against each peer's own rate
  (Poisson-binomial, Bonferroni), as of a date (`test_rows_after_the_cutoff_change_nothing`,
  `server/tests/market_dna/test_decision_history.py:394`).
- Price explanation (`price_explanation/1.1.0`, `server/src/xray/modules/explanation/engine.py:69`): trained only on
  data before the event; per-period observed against expected path with its 95 % band (`expected_path`, `engine.py:469`;
  `test_expected_path_reproduces_the_end_point`); factor contributions with evidence states; a chronological comparison
  against drift, zero change, seasonal naive, the control-group median and a Huber fit on the same origins
  (`model_comparison`, `engine.py:308`; `test_models_are_compared_on_the_same_origins`); the waterfall is drawn only when
  the drivers beat drift by more than one standard error (`attribution_rule`, `engine.py:384`;
  `test_a_noise_driver_does_not_earn_the_waterfall`: a no-effect USD/UZS gains 5e-7 against an SE of 4.6e-6 and is
  refused, wholesale gains 2.1e-4 against 2.8e-5 and is kept). The residual is never called an overcharge.
- Screens: `/korxonalar` (unit rail, KPI strip, price series with decision markers, decision bars in up/down colours,
  lineage inspector, parameter interval charts, profile table), `/narx-izohi` (request form and run page),
  MarketDnaPanel in the terminal inspector at `/grafik` (xray-web's mount). Browser-checked on the deployment at 1440,
  768 and 390 (`/korxonalar`) and 1440/390 (`/narx-izohi` request).
- Tests: 207 server tests (`tests/market_dna`, `tests/explanation`, the indicator and as-of tests), 64 web tests
  (`web/src/features/dna`), all passing on `033f7dc`.

## 4. Profile kinds (§11: enterprise, aggregate, virtual agent)

- Enterprise profiles: yes, all 2,554 stored profiles on the live snapshot (wholesale enterprises).
- Retail store profiles: implemented (`profile_type = retail`); none on the live snapshot, which holds no store-level
  retail dataset. Store histories appear when retail observations are uploaded (`/chakana`).
- Aggregate market profiles: implemented (`profile_type = aggregate`); seller parameters are not identifiable for
  them, and a store's policy is never built from district averages (422 `aggregate_not_a_store`). The prerun profiled
  seller datasets only, so none are stored live.
- Virtual-agent profiles: owned by the Market Digital Twin (session simulation); DNA marks such values
  `assumed_for_simulation`. None are stored among DNA profiles.

## 5. Not done, in honest words

- Promotion and availability parameters: not identifiable until the retail engine's contract (session fiscal) exists.
- Chain-level profiles are not a separate kind yet; branches of a verified owner are linked, never counted as
  competitors.
- Combined reporting of collinear drivers (VIF) in the explanation: planned, not built.
- Lag-profile and up/down asymmetry charts: planned, not built (the values exist in the profile table).
- On real uzex.uz data the history is 28 days old: most parameters are not identifiable yet. They become identifiable
  as the daily collection accumulates (README decision 54).
- No explanation run was read live for this file. A run is created by POST from `/narx-izohi` (a stored, append-only
  write), so a capture in phase B creates one; the lead decides.

## 6. Screenshot states (1920×1080, judge persona «Tahlilchi»)

1. Real partial profile: `/korxonalar` lands on the first real unit (uzex_monitoring). Shows the honest partial
   profile and the «Manba: www.uzex.uz» link.
2. Rich sample profile:
   `/korxonalar/S-0561706e?dataset=uzex_registry_sample&product=aluminium_profile~ca4dfbc0&eval=1&price_type=executed`.
   KPI strip, the price series with decision markers, decision bars (up/down colours, from 033f7dc onwards), the
   «Sintetik baholash» badge.
3. The same page scrolled to «DNK profili»: the interval chart and the parameter table with states and reasons.
4. A decision's evidence: on page 2, press «Dalil» on any decision; the inspector shows the original rows and the
   formula.
5. Price explanation (a write): on page 2, press «Izohlash» on a decision, then «Izohlash» on the form. This shows the
   observed against expected path, the waterfall or its withheld reason, and the model comparison table.
6. Terminal: `/grafik` with entity, product and dataset chosen; MarketDnaPanel in the inspector (xray-web).

## 7. Risks a juror could raise

- "Most parameters are not identifiable on your real data." Correct and deliberate: 28 days of daily bounds do not
  identify sensitivities, and the product says so per parameter instead of inventing a value.
- "The rich profile is synthetic." Yes: the organizer's sample is labelled `synthetic_evaluation` on every surface and
  never presented as market prices.
- "Is this cartel detection?" No. Parallel moves are checkable questions with each peer's rows. The residual of an
  explanation is what the data do not explain, never an overcharge.
- "Are the elasticities causal?" No. They are partial associations from a distributed-lag model with HAC intervals, kept
  only when they forecast better than drift out of sample.
- "2,000 of 3,377 sample units are profiled." The prerun's per-call cap; the rest are listed, not hidden (supervisor's
  prerun summary).
