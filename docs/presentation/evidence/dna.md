# Evidence: Market DNA and price explanation (directive 12 §11; owner xray-dna)

Live numbers come from the public deployment (https://xray.86-106-181-114.sslip.io) through the judge persona
«Tahlilchi (hakam)». Sections 2–4 were read on 2026-12-03 ~14:15 (phase A, read-only) on snapshot
`snp_20261203T082107_8e42ed`. Round 2's snapshot `snp_20261203T092100_4b0329` (built 14:21) adds `demo_retail`, and the
stored profiles stay on the earlier snapshot until the approved re-profile. One explanation run was created in phase B
with the lead's approval (section 3a). Code references are on `session/dna` `a4abdc4`.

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
- Tests: 207 server tests (`tests/market_dna`, `tests/explanation`, the indicator and as-of tests) on `033f7dc`; 65 web
  tests (`web/src/features/dna`) on `a4abdc4`, all passing.

## 3a. The phase B explanation run: sugar, Tashkent markets (lead-approved, created 2026-12-03 14:26)

- Run id `01a23b39-e950-79b4-975f-a3c7b47b5e89` (`GET /api/v1/price-explanations/01a23b39-e950-79b4-975f-a3c7b47b5e89`),
  created through `/narx-izohi` by «Tahlilchi» with the default drivers, on snapshot `snp_20261203T092100_4b0329`
  (round 2), `price_explanation/1.1.0`.
- Series: SIAT 3780 «Toshkent bozorlaridagi o‘rtacha narxlar (oylik)», sugar (`sugar~62e875a1`), `average_market`,
  aggregated observations, market level (no seller), so‘m/t. It is the only sugar series long enough: 58 months from
  January 2022, against the model's minimum of 24 changes (`MIN_ROWS`, `server/src/xray/modules/screening/stats/drivers.py:31`).
  The narx.stat.uz (9 weeks) and uzex.uz weekly (7 weeks) sugar series are shorter.
- Event 2026-07-01 – 2026-10-01: four monthly falls in a row after the June 2026 level of 13,481,000 so‘m/t, to
  12,211,000 in October. October's −5.41 % is the largest monthly fall in the series.
- Observed −9.42 %; expected −3.88 % (log contributions: seasonality −3.28, USD/UZS −0.51, trend −0.16 points); residual
  −5.77 %, inside the 95 % prediction interval −13.11 % … +6.34 % (residual z −1.15).
- `attribution_defensible`: **false**. On 14 rolling origins (monthly, 30 training rows), the driver model's
  out-of-sample RMSE is 0.0221, against drift 0.0206, no change 0.0201, seasonal naive 0.0213 and Huber 0.0221. The
  drivers do not beat drift by more than one standard error, so the waterfall is withheld and its reason stated
  (`attribution_note_uz`). The expected path and its band remain.
- Factors, with the server's own reasons:
  - Seasonality fits the data: F = 3.12, p = 0.016 on 30 rows.
  - USD/UZS: lag-0 coefficient 0.58; the rate moved −0.88 % in the window.
  - Wholesale (uzex.uz weekly quotes): insufficient evidence, «omil o‘zgarishlari 0 ta; kamida 24 ta kerak». The quotes
    begin 2026-10-05, after the training window.
  - Common market shock: not evaluated, «bozor qatori: umumiy shok qatorning o‘zi». No benchmark is needed for a
    market series.
  - The firm-level factors (purchase cost, inventory, operating, logistics, chain policy, promotions, supply) are not
    evaluated, and the run names each missing source.
- Found while creating it: the run page refused every run on observed prices («Bu bo‘limda ko‘rsatilmaydi»), because
  the server stores such a run under its output class `estimated_parameters`. Fixed in `a4abdc4` (in the next server
  round). The page renders this run once that round is live.

## 4. Profile kinds (§11: enterprise, aggregate, virtual agent)

- Enterprise profiles: yes, all 2,554 stored profiles on the live snapshot (wholesale enterprises).
- Retail store profiles: implemented (`profile_type = retail`); none on the live snapshot. Round 2 adds `demo_retail`
  (generated demo data, store level, daily 2026-10-05 – 2026-12-03, 12 products), but `docs/PRODUCT.md` keeps
  synthetic demo data for simulation and evaluation, so the Explain screens do not show it. Real store histories need
  an authorized retail export (next stage).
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
- The explanation run page refused runs on observed prices until `a4abdc4`. Section 3a has the details.

## 6. Screenshot states (1920×1080, judge persona «Tahlilchi»)

1. Real partial profile: `/korxonalar` lands on the first real unit (uzex_monitoring), named as the list names it, on
   its lower published bound with the switch to the upper (final round F1). Shows «Kuzatilgan · ochiq manba», the
   honest partial profile and the «Manba: www.uzex.uz» link.
2. Rich sample profile:
   `/korxonalar/S-0561706e?dataset=uzex_registry_sample&product=aluminium_profile~ca4dfbc0&eval=1&price_type=executed`.
   KPI strip, the price series marking its 12 largest moves of 406 (the panel says so), decision bars in up/down
   colours, the «Sintetik baholash» badge.
3. The same page scrolled to «DNK profili»: the interval chart and the parameter table with states and reasons.
4. A decision's evidence: on page 2, press «Dalil» on any decision; the inspector shows the original rows and the
   formula.
5. Price explanation, the stored sugar run (after `a4abdc4` is live): `/narx-izohi/01a23b39-e950-79b4-975f-a3c7b47b5e89`.
   It shows the observed against expected path with its band, the withheld waterfall with its reason in its place,
   the factors with their evidence states, the missing sources, and the model comparison table. No new run is needed.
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
- "Your explanation model loses to a random walk." On the sugar run, yes, and the product says so: no model beats no
  change on these 14 monthly origins, so it withholds the attribution and keeps only the expected path with its band.
  The residuals are autocorrelated (Ljung–Box p = 2.2e-5, shown in the model check). The residual is unexplained
  movement, not a finding against anyone.
- "Is the sugar fall a seller's decision?" No. SIAT is the Tashkent markets' monthly average: a market-level series,
  explained as such.
- "2,000 of 3,377 sample units are profiled." The prerun's per-call cap; the rest are listed, not hidden (supervisor's
  prerun summary).
