# Calibration and validation

Code: `server/src/xray/modules/simulation/calibration/` (`targets.py`, `msm.py`, `service.py`). Routes:
`POST /calibration/runs` (permission `simulation.run`, job `simulation.calibration`), `GET /calibration/runs`,
`GET /calibration/runs/{id}`.

## Principle

Parameters are estimated only from **observed** data classes (`observed_public`, `observed_authorized`,
`aggregated_observations`) in a snapshot's `obs.*` layer. The organizer registry (`synthetic_evaluation`) and
simulation outputs are never a target; a test plants a poisoned synthetic copy and checks that it is ignored.

A request names a snapshot (default: the current one) and two **independent windows**: a calibration window and a
validation window. They must not overlap. Every target is computed in both windows. The calibration-window target
gives the estimate; the validation-window target checks it.

## Targets → parameters

| Target | Observed source | Statistic | Parameter(s) | Minimum data |
|---|---|---|---|---|
| `monthly_price_growth` | SIAT average market prices (monthly, Tashkent food categories) | Mean month-on-month log growth, equal weight across categories; SE clustered by calendar year | `inflation_annual_pct` | 12 months, 3 years |
| `seasonal_amplitude` | Same series | Per category (≥ 24 months): detrended log price on annual sine and cosine; median amplitude, circular-mean peak; bootstrap over categories (400) | `seasonal_amplitude_pct`, `seasonal_peak_day_of_year` | 24 months |
| `exchange_daily_moves` | uzex.uz published daily range (`range_min`, `range_max`) | Per bound, never averaged: share of consecutive trading-day pairs (dataset calendar) where a bound moved; identical series once; SE clustered by day; SD of the moves | `wholesale_change_prob_daily`, `wholesale_change_sd_pct` | 30 moves |
| `usd_uzs_path` | CBU official rates | Log change per elapsed day | `fx_drift_annual_pct`, `fx_vol_daily_pct` | 60 changes |
| `district_dispersion` | narx.stat.uz district averages (`district_average`, SOATO districts) | Coefficient of variation across the districts of **one region** per category and week (≥ 3 districts), median. The region is `dispersion_region_id` (the showcase: `toshkent_shahri`), else the region with the most districts, recorded. Districts of different regions are never pooled | Markup and procurement dispersion, by simulated moments: one virtual region per district up to PopulationSpec's 14, at most 2,000 agents | 2 points |
| `price_level` | SIAT average for the product | Latest observed level | `price_level:<product>` (the initial condition) | — |

`monthly_price_growth` is a proxy for the general price level drawn from food categories of Tashkent markets. It is
**not the CPI**, and the method text says so.

A target with too little data is returned as `insufficient` with the reason, and its parameter stays a scenario
assumption. The daily seller-level price-change frequency is never calibrated from these aggregates.

### Simulated moments (`msm.py`)

One observed moment (district dispersion) cannot separate two dispersion parameters, because district averages also
depend on how many stores each covers (a scenario assumption). The method scans a grid with common random numbers.
It keeps every point whose distance to the target is within the χ²(1) 95% bound, and returns several plausible
parameter sets along that ridge instead of one winner. Each becomes a draft parameter set.

**Grid limits.** The grid stops at the economically plausible limits for one city's retail staples, never at the
target. Both limits are stated assumptions: the snapshot holds no store-level prices to estimate them from.

| Parameter | Grid | Upper limit means |
|---|---|---|
| `markup_dispersion_sd` (log sd of the agent's markup multiplier) | 0, 0.05, 0.10, 0.15, 0.20, 0.30, 0.40, 0.50 | Around the scenario's 12 % markup, the 5th–95th percentile markups are 5.3–27.3 %. At 0.6 the 95th percentile passes 32 %. |
| `procurement_dispersion_sd` (log sd of the agent's purchase-cost multiplier) | 0, 0.02, 0.04, 0.06, 0.08, 0.10, 0.12, 0.15 | Purchase costs run from 0.78 to 1.28 times the city mean at the 5th–95th percentiles, so the 95th percentile shop pays 1.64 times what the 5th pays for the same sugar. |

In the engine a markup multiplier moves the price only through the markup, so its effect on log price is about
0.12 / 1.12 ≈ 0.107 per unit of log sd. A purchase-cost multiplier moves it through the procurement cost share
(0.75). A district average over *n* stores divides store-level dispersion by about √n.

**Reach.** Every run records `attainable_cv`, the lowest and highest moment the grid attains, and `target_position`:
`within`, or `above` / `below` when even the nearest attained moment is outside the target's χ²(1) 95 % bound. Outside
the reach the note says so plainly, with the reach and the assumptions. No grid point is stored, and the two
parameters stay scenario assumptions with that reason in `parameter_origins`. An edge point is never reported as an
estimate.

Measured reach (seed 20261202; the agents per district average is the request's `agents_per_district`, default 10):

| Virtual regions × stores per district | Attainable CV |
|---|---|
| 12 × 10 (Tashkent city, the default) | 0–0.0355 |
| 12 × 5 | 0–0.0522 |
| 12 × 3 | 0.0008–0.0731 |
| 14 × 10 | 0.0001–0.0358 |

**Finding on the real target (2026-12-03).** On the shared snapshot `snp_20261202T203829_f5ad28` (read-only),
`district_dispersion` for `toshkent_shahri` has 12 districts and 37 categories, 2026-09-28 … 2026-11-23. Its median CV
is **0.0773 ± 0.0045** (324 category-weeks). The lead's per-product check gives sugar a median of 0.067. At the
plausible limits with 10 stores per district average, the model reaches 0.0355. The target is beyond the reach by
far more than its error, so the run reports `target_position: above` and keeps both dispersion parameters as
assumptions. Two explanations fit, and the data here cannot tell them apart:
- **The model has no district-level price component.** Location and store format (bazaar, supermarket, kiosk) move
  every store of a district together, and the virtual market draws stores independently. A district-level parameter
  would map to this moment directly.
- **narx.stat.uz may average few outlets per district.** At 3 per district, plausible limits reach 0.0731. That
  covers sugar, and it puts the all-category target inside its 95 % bound, but only at the grid's corner (one
  plausible point). How many outlets a narx.stat.uz district average covers is not stated in the snapshot.

The parameters are not stretched past these limits to hit the target.

## Validation of each estimate

For an estimate with standard error `cal_se` and the validation-window value `val` with `val_se`:

```
z          = (val − cal) / sqrt(cal_se² + val_se²)
consistent = |z| ≤ 2
detectable = 2 · sqrt(cal_se² + val_se²)        smallest difference the test can detect
low power  = detectable > 0.5 · |cal|
```

| Status | Label (uz) | Meaning | Activation |
|---|---|---|---|
| (rejected) | — | `validation_failed: \|z\| = …`: the validation window contradicts the estimate. It is never stored. | — |
| `passed` | tasdiqlandi | Consistent, and the test could have detected a difference of half the estimate | Allowed |
| `passed_low_power` | tasdiqlandi (kuchsiz test) | Consistent, but the test cannot tell the estimate from one half or twice as large | Allowed, shown as weak |
| `validation_insufficient` | tekshirib bo‘lmadi | The validation window lacks the data | **Blocks activation** (`activation_refused` recorded) |
| `not_tested` | tekshiruv belgilanmagan | No independent check is defined (peak day, FX volatility; the price level is an initial condition with no independent window) | Allowed |

Each validation record stores the status, label, z, validation value, validation interval (val ± 2·val_se),
detectable difference and **unit**. The interval and the detectable difference are in the target's unit (for
example log/month), not the parameter's (for example %/yr), so a view must not draw them on one axis without
converting.

Estimates outside the registry's valid range are rejected with the reason.

## Parameter sets and activation

Every calibration run writes versioned draft parameter sets (`sim.parameter_sets`, statuses draft | active | retired), one per plausible dispersion
point. Each record carries its identifiability, source (dataset ids, windows, sample size), method, calibration date
and uncertainty. With `activate` and no blocker, the best set becomes active and the previous one retires. Runs
created afterwards use it. Runs already created keep the set they recorded (`summary.parameter_set_id`).

**What a new set starts from.** A parameter this run does not re-estimate comes from the previous active set only
when its source is admissible today:
- A data-derived record (`estimated_from_data`, `directly_observed`, or anything with a calibration date, which
  includes simulated moments and product price levels) is inherited only if it was estimated on **this run's
  snapshot**. Those are rows that today's build admits under the window rule and quarantine.
- An estimate from another snapshot cannot be checked against today's rules. It may rest on rows that are no longer
  admitted (decision 13), so the registry default takes its place, with the reason «manba endi ruxsat etilmaydi yoki
  tekshirib bo‘lmaydi (13-qaror)» and the source it did not take. A product price level is dropped instead, and the
  general `price_level` applies.
- When this run rejects its own estimate (out of range, or failed validation), an inherited estimate of that parameter
  is dropped too, and the parameter stays the registry default.
- Assumptions and research values carry over as they are.
- The rule is strict. A data-derived record without a snapshot source is not inherited either.

Every record in a new set carries `origin`: `re_estimated`, `inherited` (with its source) or `default` (with the
reason when an older estimate was not taken). The run's `results.parameter_origins` lists the same for the best set.

## Admissibility on the current snapshot

A calibration stays the calibrated twin only while the sources it cites are still in the current snapshot, unchanged
(decision 13 on stored runs; `calibration/admissibility.py`).

**What is cited and pinned.** A target cites its datasets when it produced a number (status `ok`). That covers the
calibration-window and validation-window targets and the observed price levels, which are now stored too
(`targets.levels`). When the calibration runs, each cited target record gets `pins`: one entry per dataset and file,
with the file's sha256 (`meta.source_files`, or the file id when the snapshot records no sha256) and the number of
rows of that file the target's own selection read in its window. The selection is the target's: price type,
frequency, observed classes, eligible positive prices, the product for a price level, and the chosen region for the
district dispersion.

**Three cases**, against the current snapshot with the same selection:

| Status | When | Shown |
|---|---|---|
| `inadmissible` | a cited dataset has no rows in its target's window: it left the build (quarantine, the window rule), or no snapshot is current | never as calibrated; listed only with `include_history`, with every failing target |
| `stale` («Eskirgan kalibrlash») | every cited dataset has rows, but not the pinned ones: another file or sha256, rows added or removed; also a calibration that recorded no pins | only with that label; never as the showcase or the public teaser |
| `admissible` | every pin is the same, or the calibration was made on the current snapshot itself | as calibrated |

A calibration that kept data-derived estimates of the previous active set takes the worse of its own verdict and
that calibration's; a problem then names the calibration it came from. The trading calendar the exchange target reads
is a calendar, not an observed source, and is not pinned. A new dataset added in a cited window does not change the
verdict: the rule is about the sources the calibration cites. Verdicts are cached per calibration run and current
snapshot, since both are immutable.

**Where it applies.**
- `GET /simulation/runs` and `GET /simulation/runs/{id}`: every run on a calibrated set carries
  `calibration_admissibility` with `status`, `sources_admissible`, `label_uz`, the two snapshot ids and the failing
  targets (`problems`: target, dataset, window, `missing` | `changed` | `unpinned`, rows then and now, reason). Runs
  on defaults have `null`.
- `calibrated=true` and `showcase=…` list only admissible runs. `include_history=true` lists the others too, labelled.
- `GET /simulation/parameters`: when the active set's calibration is not admissible, the response is the registry
  defaults (`status: defaults`). `note_uz` begins «Joriy kalibrlangan hisob yo‘q», `calibration_admissibility` holds
  the verdict and `skipped_parameter_set_id` names the active set left out. The simulator offers to run the
  calibration on the current snapshot.
- New runs without an explicit set use the defaults in that case and record `summary.active_set_skipped` (set,
  calibration, status, label). A set named explicitly in the scenario is used as named, and its runs carry the
  verdict.
- `GET /calibration/runs[/{id}]`: a succeeded run carries `admissibility`.
- The public teaser selects with `admissibility.admissible_parameter_set_ids(conn)`.

## Findings on real data

Pending: re-measured on the current snapshot after the decision-13 rebuild. The 2024 uzex.uz rows are quarantined (README decision 13). The exchange numbers measured
on them earlier are withdrawn, and `exchange_daily_moves` waits for the open-window archive to accumulate the 30
moves it needs.
