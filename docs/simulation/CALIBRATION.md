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
| `district_level` | narx.stat.uz district averages (`district_average`, SOATO districts) | The district cost level: the log sd across the districts of **one region** of the price level a district shares across categories and weeks, by the method of moments, with a 95 % interval (below). The region is `dispersion_region_id` (the showcase: `toshkent_shahri`), else the region with the most districts, recorded. Districts of different regions are never pooled | `location_dispersion_sd` | 4 districts, 3 categories |
| `district_dispersion` | The same rows and region | Coefficient of variation across the region's districts per category and week (≥ 3 districts), median | None: a check of the calibrated model by simulation (`msm.py`): one virtual region per district up to PopulationSpec's 14, at most 2,000 agents | 2 points |
| `price_level` | SIAT average for the product | Latest observed level | `price_level:<product>` (the initial condition) | — |

`monthly_price_growth` is a proxy for the general price level drawn from food categories of Tashkent markets. It is
**not the CPI**, and the method text says so.

A target with too little data is returned as `insufficient` with the reason, and its parameter stays a scenario
assumption. The daily seller-level price-change frequency is never calibrated from these aggregates.

### The district cost level (`targets.district_level`) and the CV check (`msm.py`)

**What the district averages contain.** Within one region, the log district averages decompose as

```
log p[c, w, d] = a[c, w] + L[d] + v[c, d] + u[c, w, d]
```

- `a`: the category-week mean.
- `L`: the district's price level, common to all its categories and weeks. This is what `location_dispersion_sd`
  models: one cost level per region of a scenario (rent, logistics, local suppliers), multiplying every store's unit
  cost there (MODEL.md).
- `v`: the district's persistent deviation for one category.
- `u`: week-to-week noise.

On the shared snapshot `snp_20261202T203829_f5ad28` (read-only, 2026-09-28 … 2026-11-23), per region (the code's
`level_components`, each category-week with ≥ 3 districts):

| Region | Districts used (left out) | Categories | Median CV | `L` sd [95 %] | `v` sd | `u` sd | Common share | Mean correlation between categories |
|---|---|---|---|---|---|---|---|---|
| andijon | 16 (0) | 36 | 0.0930 | 0.042 [0.028, 0.069] | 0.121 | 0.072 | 0.11 | 0.11 |
| buxoro | 13 (0) | 35 | 0.0764 | 0.046 [0.032, 0.079] | 0.080 | 0.058 | 0.25 | 0.34 |
| fargona | 19 (0) | 37 | 0.0800 | 0.025 [0.015, 0.042] | 0.101 | 0.067 | 0.06 | 0.10 |
| jizzax | 10 (3) | 35 | 0.1282 | 0.070 [0.045, 0.132] | 0.131 | 0.063 | 0.22 | 0.24 |
| namangan | 12 (0) | 35 | 0.0850 | 0.041 [0.025, 0.074] | 0.116 | 0.067 | 0.11 | 0.12 |
| navoiy | 10 (1) | 35 | 0.1040 | 0.043 [0.027, 0.082] | 0.097 | 0.058 | 0.16 | 0.17 |
| qashqadaryo | 15 (1) | 36 | 0.0903 | 0.040 [0.027, 0.067] | 0.098 | 0.052 | 0.15 | 0.16 |
| qoraqalpogiston | 17 (0) | 35 | 0.1078 | 0.053 [0.036, 0.086] | 0.143 | 0.073 | 0.12 | 0.15 |
| samarqand | 16 (0) | 37 | 0.1079 | 0.051 [0.035, 0.082] | 0.113 | 0.062 | 0.17 | 0.20 |
| sirdaryo | 6 (5) | 34 | 0.0958 | 0.020 [0.000, 0.081] | 0.161 | 0.069 | 0.02 | −0.01 |
| surxondaryo | 15 (0) | 35 | 0.0792 | 0.027 [0.015, 0.049] | 0.109 | 0.047 | 0.06 | 0.08 |
| **toshkent_shahri** | **11 (1)** | **36** | **0.0773** | **0.032 [0.019, 0.061]** | **0.093** | **0.047** | **0.11** | **0.09** |
| toshkent_viloyati | 16 (6) | 36 | 0.1094 | 0.065 [0.046, 0.105] | 0.136 | 0.059 | 0.19 | 0.15 |
| xorazm | 11 (2) | 35 | 0.0816 | 0.032 [0.016, 0.065] | 0.127 | 0.055 | 0.06 | 0.06 |

Common share is `L`'s part of the persistent district differences, σ_L² / (σ_L² + σ_v²). The last column is the mean
correlation, over pairs of categories, of the districts' deviations. In every region the common level is the smaller
part (2–25 %): a district that is dear for one category is barely dearer for another. The median CV mostly measures
`v`. A model with one cost level per district would overstate `L` about twofold if it were fitted to the CV. (The
earlier grid, d7982c1, fitted store-level dispersion to the CV and found the target beyond its reach.) So `L` is
estimated directly, and the CV is reported as a check.

**Estimator.** For one region, `b[d]` is the district's mean deviation from the category-week means, averaged over its
categories. `var(b[d]) = σ_L² + (σ_v² + σ_u²/W) / C[d]`. The second term is estimated from the doubly centred
category × district residuals around `b[d]` (divisor cells − D − C + 1) and removed:

```
σ̂_L = √max(0, var(b) − mean_d(1 / C[d]) · s²_r)
```

The 95 % interval treats `var(b)` as χ² with D − 1 degrees of freedom and the removed term as known. Its lower end is 0
when the data cannot tell the level from zero. The standard error passed to the validation comparison is the
interval's width / 3.92.

Coverage rules:
- A district enters only if it is seen in at least half as many categories as the best-covered district. Otherwise
  its mean is mostly category noise, and it is counted in `districts_left_out`.
- A category-week needs ≥ 3 districts.
- An estimate needs ≥ 4 districts and ≥ 3 categories. Otherwise the target is `insufficient` with the reason, and
  the parameter keeps its registry default of 0.

**Plausible limit.** `LOCATION_LIMIT` = 0.15 is a stated assumption, not estimated. At 0.15 the 5th and 95th
percentile districts sit at 0.78 and 1.28 times the region's level, so the dearer pays about 1.64 times the cheaper
for the same staples. A wider gap between neighbouring districts of one region is bridged by households and traders
buying in the next district, so it does not persist as a cost level. An estimate above the limit is stated in the
run (`rejected: beyond_plausible_limit`, with `note_uz`) and never stored; the parameter stays a scenario assumption
at 0. Every region's estimate on the real snapshot lies well inside it (0.020–0.070).

**Tashkent city.** `L` sd 0.032 [0.019, 0.061] over 11 districts (1 left out) and 36 categories. The calibration
window (2026-09-28 … 2026-10-25, 4 weeks) gives 0.034 [0.020, 0.065]. The validation window (2026-10-26 … 2026-11-23,
5 weeks) gives 0.031 [0.019, 0.060]. z = −0.15, consistent, `passed_low_power`: the test cannot detect a difference
smaller than 0.031. With no region stated, the run takes the region with the most districts, `toshkent_viloyati`:
0.065 [0.046, 0.105].

**Stated assumptions.** `markup_dispersion_sd` (0.05) and `procurement_dispersion_sd` (0.03) stay scenario
assumptions (`identifiability: scenario_assumption`). The snapshot holds no store-level prices. A district average's
dispersion cannot separate them from the number of outlets it averages, which narx.stat.uz does not state.

**The CV check.** `msm.cv_check` simulates the calibrated set over 84 days with one virtual region per observed
district (up to 14), `agents_per_district` stores each (default 10) and 8 independent seeds. It reports:
- `model_cv`: the mean, and the lowest and highest across seeds, of the model's median cross-district CV;
- `target_position`: `within` when the observed CV ± 1.96 se overlaps that range, otherwise `above` or `below`, with
  `note_uz` saying what the model would need.

A check is not a target: the run is never refused for it.

On Tashkent city at the calibrated level (0.032), the model's CV is 0.024–0.041 (mean 0.033). The observed CV is
0.0773 ± 0.0045, so the position is `above`. The note gives a reason only where the same rows' decomposition shows
one. Here the category-specific deviations are the larger part (`v` sd 0.093 against `L` sd 0.032), and they do not
move together across categories, so they are no cost level. The model produces such deviations only from store-level
markup and purchase-cost dispersion averaged over a district's outlets, and those two parameters and the outlet count
stay scenario assumptions. Where the common level is the larger part and above the model's (an estimate beyond the
limit, kept at 0), the note names that instead. Below the model, the note says the store-level assumptions may be too
large.

**Recovery and coverage** (`tests/simulation/test_location.py` and the study below):
- **An engine-made snapshot.** The engine simulates Tashkent city's 12 districts at σ_L = 0.06 with about 8 stores per
  district and 6 products. Their weekly averages replace the narx.stat.uz block. A full calibration recovers 0.0645
  [0.046, 0.110], `estimated_from_data`, validation passed. The calibrated model reproduces the block's CV
  (`within`). At σ_L = 0 the same pipeline gives 0.002 [0, 0.006].
- **Constructed panels with known components**, 1,000 per case:

  | Case | Districts × categories × weeks | σ_L | σ_v, σ_u | Coverage of the 95 % interval | Mean estimate |
  |---|---|---|---|---|---|
  | Real noise (Tashkent shape) | 11 × 36 × 9 | 0.033 | 0.089, 0.045 | 0.952 | 0.0319 |
  | Real noise (Tashkent shape) | 11 × 36 × 9 | 0.06 | 0.089, 0.045 | 0.955 | 0.0584 |
  | Real noise (Tashkent shape) | 11 × 36 × 9 | 0 | 0.089, 0.045 | 0.961 (interval from 0 in 96 %) | 0.0042 |
  | Test size | 11 × 12 × 8 | 0.04 | 0.06, 0.03 | 0.948 | 0.0388 |
  | Test size | 11 × 12 × 8 | 0 | 0.06, 0.03 | 0.966 | 0.0047 |
  | Few categories | 15 × 3 × 4 | 0.03 | 0.02, 0.012 | 0.953 | 0.0295 |

  The sd estimate is about 3 % low, as the square root of an unbiased variance estimate is. The interval is built on
  the variance, so its coverage holds.
- **Engine-made district averages**, 300 seeds per case. The engine simulates 11 districts × 6 products × 9 weeks,
  and the district averages are its stores' weekly means:

  | σ_L | Stores per district (about) | Coverage | Mean estimate |
  |---|---|---|---|
  | 0.033 | 8 | 0.957 | 0.0319 |
  | 0.06 | 8 | 0.957 | 0.0581 |
  | 0.033 | 3 | 0.940 | 0.0319 |
  | 0 | 8 | 0.937 (interval from 0 in 94 %) | 0.0011 |

  The Monte Carlo standard error of each coverage is about 0.013, so all four are consistent with 95 %. Store-level
  markup, purchase-cost and demand dispersion are drawn per product, so they land in `v`, not in the level. The
  σ_L = 0 row shows the estimate does not pick them up.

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

Every calibration run writes one versioned draft parameter set (`sim.parameter_sets`, statuses draft | active |
retired). Each record carries its identifiability, source (dataset ids, windows, sample size), method, calibration date
and uncertainty. With `activate` and no blocker, the set becomes active and the previous one retires. Runs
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
reason when an older estimate was not taken). The run's `results.parameter_origins` lists the same for the set.

## Admissibility on the current snapshot

A calibration stays the calibrated twin only while the sources it cites are still in the current snapshot, unchanged
(decision 13 on stored runs; `calibration/admissibility.py`).

**What is cited and pinned.** A target cites its datasets when it produced a number (status `ok`). That covers the
calibration-window and validation-window targets and the observed price levels, which are now stored too
(`targets.levels`). When the calibration runs, each cited target record gets `pins`: one entry per dataset and file,
with the file's sha256 (`meta.source_files`, or the file id when the snapshot records no sha256) and the number of
rows of that file the target's own selection read in its window. The selection is the target's: price type,
frequency, observed classes, eligible positive prices, the product for a price level, and the chosen region for the
two district targets (both read the same rows).

**Three cases**, against the current snapshot with the same selection:

| Status | When | Shown |
|---|---|---|
| `inadmissible` | a cited dataset has no rows in its target's window: it left the build (quarantine, the window rule), or no snapshot is current | never as calibrated; listed only with `include_history`, with every failing target |
| `stale` («Eskirgan kalibrlash») | every cited dataset has rows, but not the pinned ones: another file or sha256, rows added or removed; also a calibration that recorded no pins | only with that label; never as the showcase |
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
- `calibrated=true` and `showcase=…` filter with `admissibility.admissible_parameter_set_ids(conn)`. The public
  teaser that also used it left with the landing page (decision 50).

## Findings on real data

Measured on snapshot `snp_20261203T082107_8e42ed` by calibration run `01a23b03-4f20-7f1e-bdec-c2b32282c67d` (method
`direct_moments+district_level+cv_check.v2`, verdict `admissible`): calibration window 2013-01-01..2021-04-01,
validation window 2021-04-02..2026-10-01, read from `GET /api/v1/calibration/runs/{id}` on the demo server. The
showcase run built on it and every source are in
[`docs/presentation/evidence/twin.md`](../presentation/evidence/twin.md) (§14).

| Target | Calibration | Validation | Parameter |
|---|---|---|---|
| Price level (`siat_3780`, sugar) | 12 211 000 so‘m/t (Oct 2026), n 58 | n/a | `price_level:shakar` = 12 211 so‘m/kg |
| Monthly price growth (`siat_3780`) | 0.01204 (se 0.00347, n 99) | 0.00156 (n 65), consistent | `inflation_annual_pct` = 15.54, low power |
| Seasonal amplitude (`siat_3780`) | 0.0543 (n 35) | 0.0472 (n 39), consistent | `seasonal_amplitude_pct` = 10.33, peak day 63, low power |
| USD/UZS path (`cbu_rates`) | n 436 | n 291 | drift −1.257 %/yr, daily volatility 0.241 % |
| District cost level (`narxstat_weekly`, Tashkent city) | 0.0339 log sd (interval 0.0200–0.0648; 11 districts) | 0.0311 | `location_dispersion_sd` = 0.0339 |
| District dispersion (check, `narxstat_weekly`) | observed CV 0.0825 ± 0.0059 (n 180) | 0.0664 (n 144) | not a parameter: the model's CV is 0.025–0.043 over 8 seeds, so the observed value is "above" |
| Exchange daily moves | insufficient: «Birjaning kunlik narx oralig‘i (uzex.uz) oynada yo‘q» | insufficient | none: the showcase's exchange stress is a labelled assumption |

The parameter set built from it has 7 parameters estimated from data and 23 stated scenario assumptions.

The 2024 uzex.uz rows are quarantined (README decision 13). The exchange numbers measured on them earlier are
withdrawn, and `exchange_daily_moves` waits for the open-window archive to accumulate the 30 moves it needs.
