# Market DNA, price explanation, local markets and statistical services: methodology

Owner: session `dna`. Code: `server/src/xray/modules/{market_dna,explanation,screening/stats}`. Contracts:
`server/src/xray/contracts/{dna,analytics}.py`. Every method below is also registered as a `MethodSpec` in
`screening/stats/methods.py` (served by `GET /api/v1/analysis/methods`), so the UI shows the same text as this file.

Statistical signals are leads for analysts, not findings of wrongdoing. Scores are ranks, not probabilities. A residual
is the part the available data do not explain; it is never called cartel activity.

## 1. Common rules

### 1.1 Data classes

Every result carries one `DataContext.provenance`. Inputs are listed with their classes (`input_datasets`).

| Inputs | Output class |
|---|---|
| all observed family (`observed_public`, `observed_authorized`, `aggregated_observations`) | `estimated_parameters` for estimates (DNA parameters, explanations); the input class for observed medians (local markets) |
| any `synthetic_evaluation` input | `synthetic_evaluation` |
| any `simulation_output` input | `simulation_output` |
| synthetic and simulation together | refused: 422 `mixed_data_classes` |

Drivers come from a compatible class only (`obs_series.factor_scope`, `price_scope`): an observed series may use any
observed-family factor; a synthetic dataset uses only its own rates and prices (same `dataset_id` and class). Groups,
controls and benchmarks are single-class and single price type.

Screens read a result by its class. A price explanation on observed prices carries `estimated_parameters` and is shown
with observed data; a run on the organizer's sample only in evaluation mode. Generated demo datasets (contract 2.5.0
`demo`) are not used on the Explain screens (`/korxonalar`, `/narx-izohi`, the `/grafik` DNA panel): synthetic demo data
serves simulation and evaluation only (`docs/PRODUCT.md`).

### 1.2 Series on the observation layer (`stats/obs_series.py`)

* A series is one `dataset_id × product_key × price_type` (× entity). Price types are never mixed: `range_min` and
  `range_max` are two series; minimum and maximum are never averaged.
* **Frequency** (`choose_freq`): the finest of day/week/month that is not finer than the source frequency and has
  period coverage ≥ 0.5; the reason is reported. Daily behaviour is never inferred from weekly or monthly rows.
* **Grid** (`Grid`): daily series use the dataset's trading calendar (`meta.datasets.calendar_id`,
  `obs.trading_calendar`) when there is one, else weekdays; weekly series use ISO weeks; monthly series use calendar
  months. A missing observation on a trading day is a **gap**, never "unchanged"; a holiday is not a gap.
* **Changes**: Δlog p between consecutive grid positions only; across a gap the change is undefined (NaN).
* **Coverage** = observed periods / grid periods between the first and last observation.

### 1.3 Distributed-lag driver models (`stats/drivers.py`)

    Δlog P_t = α + Σ_{l=0..L} β_l Δlog X_{t−l} + ε_t

* **Identification guards** per driver (`driver_identifiable`): ≥ 24 finite changes; not a constant drift
  (sd / (|mean| + sd) ≥ 0.1, else its effect cannot be separated from α); variation in ≥ 5 periods (|v − median| >
  0.5 sd), so one jump never identifies a slope.
* **Lag length** L ∈ 0..max (day 5, week 4, month 3): one-step-ahead rolling-origin errors with an expanding window
  (first origin after 16 rows), all candidates scored on the same rows. Selection: **paired one-standard-error rule** —
  the shortest L whose squared errors exceed those of the lowest-MSE L by no more than one standard error of the mean
  paired difference. (Plain minimum MSE picked 4 lags on noise and biased the long-run pass-through to 0.867 against a
  true 0.9; the unpaired 1-SE rule failed with an outlier common to all candidates. The paired rule recovers the truth
  in both cases — see tests.)
* Estimation: OLS; **HAC** (Newey-West, Bartlett, truncation ⌊4(n/100)^{2/9}⌋, dof n/(n−k)); condition number > 1e6 →
  refused (collinear drivers).
* **Validation**: out-of-sample RMSE vs a drift-only null; skill = 1 − RMSE/RMSE_null; Ljung-Box p on residuals;
  ADF p on the price level; split-sample stability (max |z| of coefficient differences; `unstable` above 1.96).
* Long-run effect Σβ with SE from the coefficient covariance; response lag = first lag with |z| ≥ 1.96; asymmetry =
  separate regressors for positive and negative driver changes (≥ 8 of each).
* Verified against statsmodels OLS (identical coefficients) and on simulated data with known β.

## 2. Statistical services (`/api/v1/analysis/*`, `AnalyticResult`)

Conventions (all services except `detection_methods` return `AnalyticResult`): unknown `dataset_id` → 422 `unknown_dataset`; unknown `product_key` → 200 with `eligible=false` and the
reason; per-product services take exactly one `product_key` (else 422); `reliability=all` means every realized deal
except `rejected` ones.

| Service | Method id | Summary |
|---|---|---|
| `detect_anomalies` | `robust_z_returns`, `iqr_returns`, `rolling_mad_returns` | Flags on period-median log changes (not levels): robust z (median, 1.4826·MAD), Tukey fences with c = (k − 0.6745)/1.349, or a trailing window that excludes the current point; materiality floor 0.05 log. |
| `detect_structural_changes` | `pelt_piecewise_linear`, `cusum_returns` | PELT on log levels with piecewise-linear segments, BIC penalty 3σ̂² ln n, Hampel pre-filter, immaterial breaks pruned (< 1 %); CUSUM (k 0.5, h 5) on standardized changes. |
| `market_shock_indicators` | `shock_breadth` | Per period, the share of active sellers (observed this and the previous period) whose posted start price moved ≥ `min_move_pct`: market-wide (≥ 60 % of ≥ 3), partial (≥ 2 sellers, < 60 %), single, mixed, none, insufficient. |
| `data_contamination` | `contamination_sensitivity` | The same period statistics on eligible deals and on all realized deals (quarantined included, rejected never): median vs mean shift in %. |
| `forecast_prices` | `forecast_benchmark_models` | Naive, drift and seasonal naive on the trailing gap-free run; rolling-origin backtest; lowest MAE wins (ties: simpler); 95 % interval ŷ ± 1.96·RMSE_h. Refused below `min_history`. |
| `market_benchmarks` | `reference_benchmark` | Exchange medians vs class-compatible external series mapped by `ref.series.product_hint`; levels only with compatible units (t ↔ kg), changes always; context, never a control group. |
| `economic_context` | `economic_context_drivers` | USD/UZS distributed lags (§1.3), month-dummy F-test (≥ 2 full years), shock breadth, reference correlations (Fisher z). Association, not causation. |
| `analysis_limitations` | `analysis_limitations` | Prerequisites per topic (general, fiscal receipts, retail prices, ownership, regional retail, forecast, concentration), each met / partial / missing with counted evidence and the missing source. |
| `rolling_indicators` | `rolling_indicators` | For the chart (`/grafik`): moving average, rolling median and rolling volatility (sample standard deviation of the window's log changes, % per period) of one observed series (dataset, product key, price type; one unit or the market series) over a window of grid periods (`window` 2–52, default 4); a window holding an unobserved period gives no value, nothing is filled; the frequency is never finer than the source. |
| `detection_methods` | — | The method registry (this file's methods), stats and signals, as a plain list of `MethodOut` (id, version, owner, name, description, thresholds, prerequisites, references). Metadata, not data: no `DataContext`, no data class, no snapshot read; unknown `method_id` → 422 `unknown_method`. |

## 3. Market DNA (`modules/market_dna`, model `market_dna/1.1.0`)

**Unit**: one entity × `product_key` × price type × window in one dataset, with the entity's verified owner (if any) and
geography (`region_id`, `district`). `profile_type`: `aggregate` for market/city/district averages, else `retail` or
`wholesale` by market type. Aggregate profiles describe the average, never an enterprise.

**Parameter fields**: id, component, label, value, unit, method, source dataset, period, n, coverage, uncertainty,
validation, model version, status. Status `observed` (a direct statistic of observations), `estimated` (model-based),
`not_identifiable` (value null; the note says exactly why). `assumed_for_simulation` is never produced here. Profiles
are partial when data are thin; no value is ever filled in. `missing_components` lists components with no identified
parameter. Stored JSON is strict: a diagnostic that is not finite (e.g. Ljung-Box on constant residuals) is null.

**Versioning**: every estimate inserts a new profile; `ana.dna_parameters` is append-only (database trigger). Reads
return the newest profile per dataset × entity × product × price type (`latest=false` returns history); the dataset is
the indexed `dataset_id` column (migration 0005), or the first input dataset for profiles stored before it. Estimation runs
as a job (`market_dna.estimate`) on the snapshot pinned at enqueue time. `GET /market-dna/{entity_id}` returns at most
500 latest profiles; above that it refuses (422 `too_many_profiles`) instead of truncating, and `/profiles` pages.

| Component | Parameter | Method | Prerequisite |
|---|---|---|---|
| price behaviour | `observation_coverage` | observed / grid periods | — |
| | `price_change_frequency` | changes / valid consecutive intervals at the stated frequency, change = \|Δlog p\| > 1e-6; Wilson 95 % CI | ≥ 10 valid intervals; not for published range bounds |
| | `bound_change_frequency` | the same, for a published daily bound (`range_min`, `range_max`): the change frequency of the bound, reported under this name only and never as a price change or rigidity | ≥ 10 valid intervals |
| | `median_positive_change`, `median_negative_change` | median observed Δlog, as 100(e^x − 1) | ≥ 1 change of that sign |
| | `volatility` | 100 × sd of valid Δlog | ≥ 10 intervals |
| | `upward_episodes` | maximal runs of ≥ 2 consecutive increases | ≥ 10 intervals |
| | `structural_change_frequency` | PELT breaks (as `detect_structural_changes`) per 100 periods | ≥ 16 periods |
| | `price_level_dispersion` | 100 × 1.4826 × MAD(log p) | ≥ 10 periods |
| | `level_vs_benchmark` | median over periods of log(p / median of other independent units); moving-block bootstrap CI (block n^{1/3}, 499 draws, seeded) | ≥ 2 other units in ≥ 8 periods |
| rigidity | `implied_price_duration` | −1 / ln(1 − f) in the series' own periods (Bils & Klenow 2004): the mean duration under a constant hazard; the Kaplan–Meier median below needs no such assumption, and a large gap between the two means changes come in clusters | non-aggregate, posted price type (`initial_offered`, `listed`, `retail_shelf`), analysed at source frequency, 0 < f < 1 |
| | `small_change_share` | share of changes with \|Δ\| < ln 1.01 | ≥ 5 changes |
| | `round_price_share` | share of prices that are multiples of 10^{⌊lg p⌋−2} | as `implied_price_duration` |
| | `median_unchanged_duration` | Kaplan–Meier median of spells that start at an observed change: a spell ends at the next change (all intervals between valid) or is right-censored at the periods it was seen unchanged when a gap or the window end cuts it; spells whose start is unknown (before the window or a gap) are left out. Completed and censored counts in validation. If S(t) stays above 0.5 the median is longer than every spell and is `not_identifiable` | as `implied_price_duration`; ≥ 5 changes and ≥ 1 completed spell |
| sensitivity | `fx_long_run`, `fx_response_lag`, `fx_asymmetry` | §1.3 with USD/UZS of a compatible class | guards of §1.3 and out-of-sample skill > 0 (not evaluable, e.g. a price that never changed → `not_identifiable`) |
| pass-through | `wholesale_long_run`, `wholesale_response_lag`, `wholesale_asymmetry` | §1.3 with a wholesale index: per period, the median over sellers (each seller's period median first; sellers never pooled with aggregate rows — sellers if any, else aggregates) of one exchange/wholesale price type of the same `product_id` (priority executed > weighted_avg > avg_transaction > range_min > range_max > initial_offered > exchange_quote) | retail series only; both levels observed |
| competition | `independent_competitors` | other independent units observed (one verified owner = one unit) — coverage, not a market count | non-aggregate |
| | `residual_similarity` | median pairwise correlation of Δlog minus the market median change | ≥ 2 competitors with ≥ 20 common intervals |
| | `lead_lag` | lag (−3..3 periods of a contiguous grid, so unobserved periods still count) of the strongest cross-correlation with the benchmark change; reported only if \|r\| ≥ 1.96/√n | ≥ 2 competitors |
| | `dispersion_change` | median log-IQR across units, second half − first half of the window | ≥ 16 periods with ≥ 3 units |
| chain | `same_owner_entities`, `branch_deviation`, `centralized_change_share` | other entities of the verified owner; median log gap to them; share of the entity's changes matched in sign and period by a sibling | verified owner only; unverified entities are assumed independent |
| local | `local_competitors_observed`, `local_relative_position` | independent units in the same district of the same region (else the same region) and the median log gap to them; a unit enters with its entities inside the area only (a chain's branch elsewhere is not a local price) | non-aggregate, geography known |

**Guards**: aggregates are compared only with aggregates and get no rigidity, competition, chain or local parameters;
transaction prices (executed, averages), exchange quotations (`exchange_quote`: the source does not say whether
it is an offer or a transaction price) and published daily bounds (`range_min`, `range_max`: the source does not say
whether they bound deals or offers, and a daily minimum or maximum also moves with the lot mix) are labelled "not a
seller-posted price" and get no rigidity or duration parameters (a bound's changes are `bound_change_frequency`; the
median increase and decrease, volatility and upward episodes of a bound describe the bound and carry its note);
a sensitivity
whose in-sample estimate fails the out-of-sample test (skill ≤ 0) is `not_identifiable`, with the in-sample estimate
and CI quoted in the note (in the test world the monthly city average showed an FX "elasticity" of 0.65 with CI
excluding 0 while the truth is 0; the gate removes it).

### 3.0 Shared parameter sets (decision 42)

`GET /market-dna/parameters` (`dataset_id`, `entity_id`, `product_key`, `price_type`, `as_of`; market.read) serves the
stored parameter set of one unit and product, the same object as `GET /market-dna/profiles/{id}`, so explanation,
simulation and the hypothesis engine reuse it by its id and record which set they used. The newest set wins; with
`as_of`, only a set every input of which was known by then qualifies: for each input dataset of the set (prices,
factors, wholesale), the window's last day plus that dataset's stated or observed lag, else the end of the window's
period (`xray.warehouse.asof`), and the latest of these. So no reader gets parameters estimated from rows it could not
have known. Each parameter keeps its state (observed, estimated, assumed for simulation, not identifiable). The price
type is decided on every stored set: several give 422 `price_type_required` with `known`, whatever the date; no
qualifying set gives 404 `dna_parameters_not_found`. A plain read needs no snapshot (sets live in PostgreSQL); `as_of`
reads the snapshot's publication lags (503 `no_snapshot` without one). A price
explanation records the unit's set known by its event start as `dna_parameter_set_id`, for comparison with its own,
independently estimated model (none for the market median or a unit without a set).

### 3.1 Decision history (`market_dna/history.py`, directive 06 frame 4)

`GET /market-dna/decision-history?dataset_id&entity_id&product_key&price_type` (market.read) computes one unit's
price decisions on the current snapshot. Nothing is stored, so the history always matches the snapshot it cites.
`/korxonalar` asks for a type the unit has, from the units list: the dataset's primary type when the unit has it, else
the first of the dataset's own types that it has (on uzex.uz the primary is the min/max pair, so the lower bound opens).
The screen names the type and switches between the unit's types; it never mixes them.

* **Series**: one dataset × entity × product × price type at the source frequency on the dataset's grid (the entity's
  own rows decide the frequency; mixed resolves to the coarsest). Several rows in a period → the period median, with
  every row kept and the conflict counted in `limitations`. Rows on non-trading days are left out and counted: on a
  dataset without a trading calendar the daily grid is Mon–Fri and a weekend date is off the grid, never merged
  into Monday. Non-positive prices are not read.
* **Decision**: a change between two *adjacent* grid periods (|Δlog p| > `CHANGE_TOL`), never across a gap. Each
  carries both original rows (dataset, observation id, date, exact price, file, line). Parity with hackathonuzdec2
  `movements()`: the adjacent change, `consecutive_rises` (1, 2, … over adjacent rises; any non-rise resets it) and
  `rise_started`.
* **Counts**: valid intervals, changes, ups, downs and unchanged. Up and down frequencies have Wilson 95 % intervals
  (≥ `MIN_INTERVALS` valid intervals). The typical step (median absolute move in % and in price units) and the median
  up and down moves need ≥ 3 moves.
* **Series kind and origin**: `posted` (initial_offered, listed, retail_shelf) is the store's own pricing.
  * `published_bound` (range_min, range_max) is labelled «e’lon qilingan chegara … do‘konning o‘z narx siyosati
    emas» and carries the bound's note.
  * `published_quote` and `transaction` say they are not a seller-posted price.
  * District and city averages, and aggregate entities, are refused (422 `aggregate_not_a_store`): a store's policy is
    never built from averages.
  * The origin is `uploaded` (source `price_observation_csv`), `public_source`, `authorized_source`, `synthetic_test`
    or `computed_scenario`, each with an Uzbek label. The context keeps the dataset's own class.
* **Empty history**: 0 observations and «Bu do‘kon uchun kuzatuv yuklanmagan.» first in `limitations` (the screen
  offers the upload). A unit with no rows of a product that has several price types gets the empty history with
  `series_kind` and `price_type` null rather than a request to choose a type.
* **Documented events**:
  * The promo column reads yes / no / unknown (or the promotion's own text), with apostrophes normalised
    (yo‘q = yo'q) and a zero discount ("0%") read as no. Only a known no → yes or yes → no between adjacent periods
    is an event (`promo_started`, `promo_ended`); unknown never is.
  * With `obs.observation_evidence` (contract 2.4.0, option B: `event_type`, `event_note`, `event_source` from CSV
    v1.1, at most one row per observation, joined by dataset and observation id), each documented event is listed
    with its rows; an observation without an evidence row states no event. A snapshot without the table gets a
    limitation saying only promo is read.
* **USD/UZS context**: the factor row of the decision's date (same class family) and its change against the previous
  factor observation, with file and line. It is context, never a cause.
* **Parallel moves** (a checkable question, never a finding):
  * For each own decision, the other independent units that moved the same way in the same period are counted, with
    a verified owner as one unit.
  * Each unit's chance of that move is its own up (or down) rate over its valid intervals, 1 − Π(1 − p) over the
    unit's entities.
  * The period is reported when the Poisson-binomial P(at least the observed count) is below 0.05 / the number of
    decisions (Bonferroni). It carries `expected_same_way`, `p_value` (6 significant digits), the peers with their two
    rows (at most 20 listed, `peers_total` counted) and an Uzbek question.
  * The same owner's other units are listed with `same_owner` but never counted, and the question names them as a
    possible central decision.
  * In the test world, where every store moves almost every week, three independent peers moving together is chance
    and nothing is reported.
* **Staleness** (directive 05 item 7): `as_of` is the last observation. `stale` when it is older than 2 × cadence
  + 7 days (day 1, week 7, month 31) at the snapshot's build date (at the cutoff when `as_of` is asked), with the
  reason in Uzbek. Without either date a limitation says staleness was not assessed.
* **Series** (`periods`): every observed period of the unit once, ascending, with the price the decisions compare
  (the median of its rows) and the rows' observation ids; `gap_before` marks a period whose previous grid period was
  not observed (`missing_from`: that period's own date, a trading day, a week's Monday or a month's first day), so a
  chart breaks its line there and never interpolates. Each decision sits on one of these periods.
* **Screens** show one class family at a time: observed data outside evaluation mode, the synthetic sample in it (or as
  the decision-53 demo when the snapshot has no observed seller data); estimates and simulation outputs never. The
  class is checked before any request (a dataset the list does not name is never fetched) and again on the answer.
* **Cutoff** (`as_of`, directive 07 scenario 13): only rows available by that date are read, for the unit, its peers
  (parallel moves) and the USD/UZS context alike, and the price type and frequency are chosen on them. Availability
  is `xray.warehouse.asof`, the one definition every reader uses: obs_date + the stated or observed lag of
  `meta.dataset_publication`, otherwise the end of the observation's own period. With no stated lag, a daily row is
  known from the next day, so `as_of=D` reads daily rows up to D − 1, and a weekly or monthly row once its week or
  month has ended (the limitation states the rule that applied: the stated lag, or the period end); the reference app's
  "up to the selected day" corresponds to `as_of=D+1` there. A snapshot without `meta.dataset_publication` (before
  2.4.0) reads every lag as unknown, never as zero. The answer echoes `requested_as_of`. It is `retrospective`, with
  `retrospective_reasons_uz`, when availability rests on the period-end fallback or a lower-bound lag, or when a file
  used was received after the cutoff (`meta.source_file_receipts`; a file without a receipt is not flagged). The
  existence of the product and of a requested price type is checked on the whole snapshot, so a misspelt key or type
  is still a 422; this reveals only that the key or type exists, never a value. Without a requested type, the choice
  (and the 422 `price_type_required`) is made on the rows known by the cutoff.
* **Owners**: a verified owner is named (`owner_id`) for observed sources only; synthetic samples and simulated sellers
  appear as codes alone. The same rule holds in the units list. `model_version` names the Market DNA model used.

`GET /market-dna/units?dataset_id&product_key` (market.read) lists the units that have their own positive, eligible
rows: their price types (whether any is a posted price), the number of products and observations and the observed
period. District, city and region averages are left out and counted (`aggregates_left_out`), because a store's
policy is never built from them. Each unit carries its finest frequency and `stale` by the same rule as the history (null without
a build date); the `stale` fact, with its reason as the note, belongs to the headline latest date. The screens `/korxonalar` and `/korxonalar/:entityId` read these two routes and the
stored profiles; every decision opens its rows through `GET /sources/lineage`.

## 4. Price explanation (`modules/explanation/engine.py`, model `price_explanation/1.1.0`)

Request: dataset, product key, entity (or none for the market median), price type (required when the series has more
than one), event window, optional signal/episode ids, drivers (default USD/UZS, wholesale price, seasonality, common
market shock).

1. **Series and interval.** Frequency by §1.2 using data up to `event_end` only. Base = last observed period before the
   event; end = last observed period inside it. Observed change m = log(P_end/P_base) over k grid steps.
2. **Training** = all periods up to the base (nothing from the event or after it is used).
3. **Macro drivers** (USD/UZS, CPI and fuel when such factors exist in a compatible class, the wholesale index for
   retail series) jointly in one distributed-lag model (§1.3). A driver that fails the identification guards is
   reported `insufficient_evidence` and left out. The identification guards and diagnostics see training periods
   only (driver values after the base are masked for the fit). With no usable driver the model is drift-only.
4. **Seasonality** on the macro residuals: centered calendar-month means and the month-dummy F-test (≥ 2 full years
   of training periods); contribution = Σ of the event months' effects; variance Σ c_m² σ²/n_m. The profile is applied
   whether or not the F-test rejects (its p-value is reported): a noisy profile carries its variance into the expected
   change, so it cannot be `supported` without a contribution whose interval excludes 0.
5. **Common market shock** (entity series only). Benchmark = per period the median Δlog over other independent units of
   the same dataset, product and price type (§3 membership: the candidate and its verified owner's entities excluded,
   aggregates only with aggregates, ≥ 2 units per period). The same macro specification is re-estimated on the
   benchmark; its residuals (also deseasonalized) are the common shock. The candidate's loading γ comes from regressing
   its residuals on the benchmark residuals in training (HAC SE). Contribution = γ × the benchmark's residual over the
   event, SE = |shock| × SE(γ). When γ cannot be estimated (no model, < 24 overlapping rows, flat benchmark), a
   direction-and-size cross-check is reported instead, without a contribution: `consistent` when the benchmark moved
   the same way by at least half the candidate's move (or the move is immaterial), `contradicted` when it moved the
   other way or stayed flat (< 10 % of the move: the market-wide move this explanation needs did not happen),
   `insufficient_evidence` otherwise.
6. **No double counting.** Order: macro drivers → seasonality (on their residuals) → common shock (the benchmark's
   residual after the same drivers and seasonality). A benchmark that moved because wholesale moved contributes
   nothing extra (test: week-90 shock). Retail benchmarks are not added again as a driver. Correlated macro drivers
   share one regression, so each gets its partial effect.
7. **Decomposition** (log points): m = trend (α·k) + Σ driver contributions + seasonal + common shock + residual.
   Percent values are 100(e^x − 1) of each term and do not add up. `diagnostics.decomposition_check` = 0.
8. **Uncertainty.** Var(expected) = k·σ²_innov + parameter variance of the macro sum (z′Σz, covariances included) +
   seasonal and shock variances; σ_innov = in-sample sd of the final residual × max(1, out-of-sample RMSE / in-sample
   σ of the macro model). The 95 % interval is reported for the expected change (`se` in log units, bounds in %);
   `residual_z` = residual / sd.
9. **Evidence states** (the five of directive 04; 95 % interval [lo, hi] of a contribution c, both aligned with the
   sign of m, so a factor pushing the price the way it moved is positive):
   * `contradicted_by_available_data`: hi < 0, the whole interval on the other side of the move;
   * `supported_by_available_data`: lo > 0 and c ≥ 10 % of |m|;
   * `consistent_with_available_data`: lo > 0 with c < 10 % of |m|, or the interval includes 0 and c > 0. When c is
     below 10 % of |m|, `details.minor_contribution` = c / |m| (the share of the move) and the screen shows "kichik
     hissa" under this state: the factor acted the move's way, but explains little of it;
   * `insufficient_evidence`: the interval includes 0 and c ≤ 0, or the factor could not be modelled with these data;
   * `not_evaluated`: not requested, or no source exists.
   For an immaterial move (|m| < 0.01) a factor is contradicted when its whole 95 % interval lies beyond ±0.01 (it
   alone predicts a material move that did not happen); otherwise it is consistent, with no share (there is no move
   to share). Each boundary is a case of `test_evidence_state_rule`.
10. **Unavailable variables** are listed with the exact missing source: procurement costs, inventory, operating costs,
    distribution costs, chain pricing policy (no source connected), promotions (`promo` empty), CPI and fuel (no
    factor series), supply (`obs.supply_observations` empty), market structure (volumes and the full seller list).
11. **Refusals** (422): `unknown_dataset`, `unknown_product_key`, `unknown_entity`, `unknown_price_type`,
    `price_type_required`, `invalid_event_window`, `no_observations`, `no_pre_event_observation`,
    `no_event_observation`. With fewer than 24 training changes the run returns 200 and is stored with
    `decomposition_valid=false`, no expected value and no contributions (`status = insufficient_data`); the reason is
    the first entry of `limitations` (and `diagnostics.reason`).
12. **Model comparison** (`model_comparison`, directive 09 §10): the driver model against simple baselines,
    chronologically. Every model is scored on the training rows the driver model uses, with the same rolling origins
    (expanding window from 16 rows), so the one-step errors pair: the driver model, the same design with Huber's
    M-estimator (c = 1.345, MAD scale, iteratively reweighted least squares warm-started from the previous origin),
    drift only (absent for a trend-only model, which is drift itself), zero change (random walk), a seasonal naive
    (the change one year earlier; weekly and monthly series with a full year at every origin) and the control-group
    median (the independent units' change in the same period, entity runs only: a nowcast with information the
    forecasts lack, labelled so). The driver model's lag count was chosen on these same origins, so its score is
    mildly optimistic against the baselines; the one-SE margin below and the stated note account for it. Differences
    are kept to 8 significant digits, so the rule never reads a rounded zero. Each row gives the out-of-sample RMSE and the paired mean squared-error
    difference to the driver model with its standard error; a baseline whose inputs are missing at some origin is
    listed with the reason and no score. **Attribution rule**: the waterfall is drawn only when the model has drivers
    and they forecast better than drift by more than one standard error of the paired difference (the one-SE rule of
    the lag choice), so a noise driver's chance gain does not earn it; otherwise `attribution_defensible` is false,
    the reason is a limitation, and the expected path with its interval stays. A trend-only model attributes nothing
    to drivers and is not judged. The other baselines are reported, not used to veto: the full model already includes
    seasonality and the benchmark.
13. **Per-step path** (`path`, with `base_price` and `unit_label`): every grid period from the base to the end period,
    cumulative from the base (price ≈ `base_price` · e^value). Each step applies the end point's own formulas to the
    steps so far: `expected_log` = trend + drivers + seasonality + common shock, the 95 % band from k·σ² plus each
    term's parameter variance, `contributions` per factor with their se, `residual_log`, `n_obs`. The base step is zero
    and the last step is the end-point decomposition exactly. A missing period keeps `observed_log` null (never
    filled); without a valid decomposition the path carries only the observed steps.

Runs are stored in `ana.explanation_runs` (event, scope, model spec incl. lags and training end, benchmark membership,
results, inputs and classes, snapshot) and `ana.explanation_factors` (append-only; `position` keeps the order of the
decomposition, and runs stored before migration 0005 use `model_spec.factor_order`). `GET /price-explanations/{id}`
returns the stored result unchanged.

## 5. Local markets (`modules/explanation/local_markets.py`, district level only)

No store coordinates exist: no PostGIS, H3, GeoPandas or MapLibre. A geographic market is an administrative district
with observed prices; id = `<region-slug>.<district-slug>`. A district is always identified together with its region
(district names repeat across regions).

* `GET /geographic-markets`: districts with observed coverage (entities, aggregate entities, products, price types,
  observations, first/last date, observed dates, frequency); filters `dataset_id` (picked automatically when exactly one
  dataset has district observations, else 422 `dataset_required` / `no_district_data`), `product_key`, `region_id`.
* `GET /geographic-markets/{id}/competitors`: without `product_key`, the products observed in the district; with it, per
  period the district price (median over independent units, one verified owner = one unit), the median of the other
  districts, the relative position in %, districts observed, units in the district, and log-IQR dispersion within the
  district (≥ 3 units) and across districts (≥ 3 districts). One kind per comparison: aggregates only with aggregates.
  One frequency per comparison: the coarsest observed for that product and price type (finer rows are summarised as
  each unit's period median, never dropped).
* `GET /geographic-markets/observations` (`dataset_id`, `product_key`, `price_type`, `region_id`, `date_from`,
  `date_to`): the evidence path of directive 06. `price_type` is optional: the only type with district rows is used
  (narxstat_weekly: `district_average`; its `average_market` rows are the region level, without a district), several
  give 422 `price_type_required` with `known`, and a type without district rows 422 `unknown_price_type` naming the
  district types. The type used is stated (fact `price_type`, its label as the note, and `params`). One row per
  (district, period), ordered by district then period:
  * `period` (series period start, the ISO Monday for weekly rows) and `source_date` (the date the source publishes:
    narxtahlil `sana`, the narx.stat.uz file date), joined from `ref.observations` by file and line;
  * `value` in the snapshot's normalized unit and `published_value` as the source's own text
    (`ref.observations.raw_value`) with `published_unit` (`ref.series.unit`, e.g. so‘m/kg). Neither is converted
    into the other;
  * the same district's previous *observed* period: `previous_period`, `previous_source_date`, `previous_value` and
    `previous_published_value`. `missing_periods` counts the unobserved grid periods in between, so a change across a gap
    is never shown as a week-on-week change;
  * `change` (exact decimal, snapshot unit), `published_change` (exact difference of the two published texts, only when
    both parse as plain numbers in the same published unit; labelled «manba qatorlaridan qayta hisoblangan») and
    `change_pct`;
  * `observation_id`, `previous_observation_id`, `source_file_id`, `source_line` (header = 1), and `source_column`,
    `source_sheet`, `source_url` and `soato` from `obs.observation_evidence` (contract 2.4.0, joined by dataset and
    observation id; null for a row without evidence, and a limitation pointing to `/sources/lineage` when the snapshot
    has no such table).
  Values are never averaged or picked. Two units in one district and period (422 `several_units_per_district`;
  `/competitors` compares units) or two observations of one unit (422 `several_observations_per_period`) are refused
  when the request shows or pairs with that period.
  The window selects periods: a date inside a period selects it (25 November selects the week of 23 November). Each
  row keeps its previous period even when that period lies before `date_from`.
  The published text, date and unit come from `ref.observations` only when exactly one ref row shares the price row's
  file and line; a wide source line leaves them null and is counted.
  District ids transliterate Uzbek and Russian Cyrillic (Яшнобод → `yashnobod`), and two districts with one id are
  refused (422 `market_id_collision`).
  Facts: districts, periods, latest period, unit and published unit (null when the rows differ).
  Acceptance: Yashnobod sugar 13 000 → 12 917 (narxtahlil, 18 and 25 November 2026) gives `change` −83 and
  `published_change` −83.
* Values are observed medians or the observed rows themselves: the result keeps the dataset's own class.
* Every result states: administrative boundaries are not economic market boundaries; no market shares are computed from
  counts; catchments need store coordinates and customer flows, which do not exist.

## 6. Real inputs and what they support

| Source (data/reference) | Class | Supports | Does not support |
|---|---|---|---|
| uzex.uz sugar TS-2 daily min/max, 2 sellers | observed_public | the bound's change frequency (on the 2024 file since removed from the repository under decision 13, the first seller's minimum had 12 changes in 141 valid intervals on the live snapshot, whose weekday calendar leaves gaps on days without a publication; the tests now use a synthetic uzex.uz-shaped set with the same shape) | rigidity and durations (published bounds are not posted prices), benchmarks or competition (needs ≥ 2 other independent units), FX sensitivity (3 CBU days) |
| CBU USD/UZS (3 days) | observed_public | factor lineage | any slope (< 24 changes) |
| SIAT 3780 monthly Tashkent averages | aggregated_observations | aggregate monthly behaviour (sugar: 58 months from 2022-01; earlier zero cells are missing values) | enterprise behaviour, rigidity; sugar pass-through (9 months overlap with the exchange series) |
| narxtahlil weekly district prices (3 weeks) | aggregated_observations | district comparisons | any change-based parameter (2 intervals) |

## 7. Tests

`cd server && uv run pytest -q tests/market_dna tests/explanation tests/screening/stats`

* Synthetic ground truth: the registry fixture (`warehouse/testing.py`: daily E1–E4 sugar with known changes, a gap and
  a holiday; weekly sellers with a common shock, a single jump and group moves) and the DNA world
  (`market_dna/testing.py`: wholesale → retail pass-through 0.6 + 0.3 lag, a chain of two branches with one price, an
  unverified independent store, a district and a city aggregate, independent FX, an idiosyncratic +6 % move and a
  common +8 % wholesale shock).
* Real reference data: `market_dna/testing.build_reference_snapshot` loads the files of `data/reference` into the
  observation layer with their own classes.
