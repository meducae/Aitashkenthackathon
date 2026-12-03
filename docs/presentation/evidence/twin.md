# Evidence: the market digital twin (directive 12 §14–16)

Owner: xray-simulation. The screenshot states, URLs and UI risks are in [`twin-screens.md`](twin-screens.md)
(xray-simweb), which cites the same run.

**Source of every number below.**
- Server: the deployed server `https://xray.86-106-181-114.sslip.io`, read on 2026-12-03 between 14:11 and 14:16
  (Tashkent).
- Access: the judge persona `hakam-data-operator`, which holds `market.read`. All six judge roles can read these
  routes.
- Code: platform/v1 `2fd1313`.
- Every value is copied from an endpoint response; none is computed by hand.
- The exception is the pass-through check in §14, which is marked as arithmetic on stated parameters.

All of it is **simulation output** of a virtual market (virtual agents and virtual districts). None of it is an
observed price, a real enterprise or a forecast.

## The run under evidence

The simulator (`/simulyator`) opens this run by default. It is the newest admissible showcase:
`GET /api/v1/simulation/runs?showcase=sugar_market&status=succeeded&evaluation=false`.

| Item | Value |
|---|---|
| Scenario run | `01a23b03-556b-7a52-8ea0-10918d8c91d6` |
| Baseline run (common random numbers) | `01a23b03-556c-7c84-96d4-8cff7b9de330` |
| Scenario | `01a23b03-5554-7992-8f3f-6d6f5a008a4a`, "Shakar bozori — kalibrlangan raqamli egizak" |
| Engine | `sim-engine.3` |
| Seed / replicates / horizon | 20261202 / 20 / 365 days from 2026-11-02 |
| Snapshot | `snp_20261203T082107_8e42ed` |
| Calibration run | `01a23b03-4f20-7f1e-bdec-c2b32282c67d`, method `direct_moments+district_level+cv_check.v2`, verdict `admissible` («Kalibrlash manbalari joriy snapshotda o‘zgarmagan») |
| Parameter set | `01a23b03-5505-7dea-987f-1fc65000418a`, "Kalibrlash 2026-12-03", active |
| Artefact sha256 (scenario) | `fd05461926b4a0e5420405b90b5ce7ed759a6adac46c53e5c307180ff5678fa1` |
| Created | 2026-12-03 08:26:43 UTC |
| Wall time | 44.9 s in total, of which the engine 7.9 s |
| Population | 40 owners with 1, 2 or 3 branches = 89 agents; strategies: central chain 0.2, partial adjustment 0.8 |
| Geography | Virtual districts V-1..V-11. The count of 11 is the number of districts in Tashkent city's calibration sample. They are never named or drawn as real districts. |

**Reproduce.** Run `python -m xray.modules.simulation.showcase --user <user> --seed 20261202 [--activate]` on the
same snapshot.
- It gives the same numbers; only ids and timestamps differ. Stated in `server/src/xray/modules/simulation/showcase.py`
  and tested by `server/tests/simulation/test_showcase.py`.
- `GET /api/v1/simulation/runs/{id}/paths` returns the stored spec and its sha256.

**Judges can rerun.** The live check at 14:09 created test scenario `01a23b2a-76c0-7e5d-95cd-6c2969126be5`.
- It is the showcase spec at 3 replicates and 60 days, created as `hakam-data-operator`.
- The worker container executed it. `POST /api/v1/simulation/runs` returned 202, and the scenario run
  `01a23b2a-78b7-7826-8d6d-cf1324cc6ba9` and its baseline succeeded in about 14 s.
- `/results`, `/paths`, `/consumer-impact` and `/cards` all returned 200.
- Starting runs needs `simulation.run`: hakam-analyst, hakam-investigator and hakam-data-operator have it. hakam-admin,
  hakam-reviewer and hakam-auditor can only view.

## §14 Engine structure (code: `server/src/xray/modules/simulation/engine.py`)

One loop per day for every agent and product, with baseline and scenario stepped together:

| Step | Where | What |
|---|---|---|
| 1 | `engine.py:235` | External factors: USD/UZS, the general price level (operating costs and the nominal reference of demand), fuel |
| 2 | `engine.py:241` | Wholesale index = (1 − import share) × domestic wholesale + import share × (USD import price × rate × tariff) |
| 3 | `engine.py:251` | Unit cost = procurement share × wholesale × the agent's procurement terms + distribution share × fuel + operating share × price level. It is multiplied by the district cost level L_r and by independent cost jumps. |
| 4 | `engine.py:272` | Inventory: orders arrive within the replenishment capacity |
| 5 | `engine.py:277` | Expected demand at reference prices (seasonal and local demand) |
| 6 | `engine.py:283` | Pricing: the target is the cost the agent sees (after its information lag) × (1 + markup + scarcity markup) + noise. Central chains price uniformly, using the mean of their branches' targets. |
| 7 | `engine.py:301` | Partial adjustment: speed λ, up/down asymmetry, menu-cost threshold. Leader/follower copying where a mechanism asks for it. |
| 8 | `engine.py:329` | Demand allocation: constant elasticity or logit |
| 9–10 | `engine.py:338` | Inventory and finance identity, then the product, district and agent outputs and the observation layer |

**The chain, honestly mapped.**
- Exchange and wholesale prices enter through the wholesale index (step 2).
- Distribution is a cost component (step 3), not a separate agent.
- Retail agents are the 89 virtual stores.
- Consumers are the demand functions (steps 5 and 8).

**What enters from observed data.** Calibration run `01a23b03-4f20-…`: calibration window 2013-01-01..2021-04-01,
validation window 2021-04-02..2026-10-01, from `GET /api/v1/calibration/runs/01a23b03-4f20-7f1e-bdec-c2b32282c67d`.

| Target | Source (class) | Calibration | Validation | Parameter set from it |
|---|---|---|---|---|
| Price level | `siat_3780`, sugar `sugar~62e875a1` (aggregated_observations) | 12 211 000 so‘m/t (Oct 2026), n 58 | n/a | `price_level:shakar` = 12 211 so‘m/kg |
| Monthly price growth | `siat_3780` | 0.01204 (se 0.00347, n 99) | 0.00156 (n 65), consistent | `inflation_annual_pct` = 15.54, low power |
| Seasonal amplitude | `siat_3780` | 0.0543 (n 35) | 0.0472 (n 39), consistent | `seasonal_amplitude_pct` = 10.33, peak day 63, low power |
| USD/UZS path | `cbu_rates` (observed_public) | n 436 | n 291 | drift −1.257 %/yr, daily volatility 0.241 % |
| District cost level | `narxstat_weekly`, Tashkent city (aggregated_observations) | 0.0339 log sd (interval 0.0200–0.0648; 11 districts, 36 categories, 5 weeks to 2026-10-31) | 0.0311 | `location_dispersion_sd` = 0.0339 |
| District dispersion (check) | `narxstat_weekly` | observed CV 0.0825 ± 0.0059 (n 180) | 0.0664 (n 144) | not a parameter: the model's CV is 0.025–0.043 over 8 seeds, so the observed value is "above" (see the risks) |
| Exchange daily moves | none | insufficient: «Birjaning kunlik narx oralig‘i (uzex.uz) oynada yo‘q» | insufficient | none; the scenario's shock is therefore an assumption |

From `GET /api/v1/simulation/parameters`: the active set has **7 parameters estimated from data and 23 stated
scenario assumptions**.

Stated assumptions in the parameter set include:
- import share 0.3;
- cost shares 0.75 (procurement), 0.10 (distribution) and 0.15 (operating);
- inventory cover 7 days, scarcity coefficient 0.05;
- markup and procurement dispersion 0.05 and 0.03.

The scenario spec (`GET /api/v1/simulation/scenarios/01a23b03-5554-7992-8f3f-6d6f5a008a4a`) sets:
- markup 0.12, adjustment speed 0.3, menu-cost threshold 1 %, symmetric adjustment;
- constant-elasticity demand at −0.3.

**Market DNA parameter use: not implemented.** The engine does not read Market DNA profiles. Agent behaviour comes from
the parameter registry above, calibrated or stated.

**The scenario.** `wholesale_price` +10 % on shakar, persistent from day 90 (2027-01-31). The stored note reads
«Birja ma’lumoti yo‘q: 10% — ssenariy farazi»: no exchange series exists for sugar on the deployed snapshot, so the
size of the shock is an assumption, not a measurement.

**Baseline against scenario, paired.** From `POST /api/v1/simulation/compare {"baseline_run_id": "01a23b03-556c-…",
"scenario_run_id": "01a23b03-556b-…", "freq": "week"}`. Each week is the mean over 20 paired replicates; the brackets
give the 2.5–97.5 % range.

| Week (Monday) | Baseline so‘m/kg | Scenario so‘m/kg | Difference | Quantity |
|---|---|---|---|---|
| 2026-11-02 | 12 272.7 | 12 272.7 | 0.000 % | 0.000 % |
| 2027-01-25 (holds the shock day) | 13 195.7 | 13 203.3 | +0.057 % [0.048; 0.062] | −0.017 % |
| 2027-02-01 | 13 266.5 | 13 797.5 | +3.997 % [3.263; 4.324] | −1.164 % |
| 2027-03-01 | 13 500.5 | 14 269.1 | +5.690 % [5.467; 5.986] | −1.646 % |
| 2027-08-02 | 12 951.2 | 13 634.8 | +5.273 % [5.009; 5.631] | −1.530 % |
| 2027-11-01 (last) | 13 097.0 | 13 801.5 | +5.372 % [4.941; 5.696] | −1.557 % |

**Reading.**
- The shock passes through within about four weeks. Agents adjust partially and only past the 1 % menu-cost threshold.
- The pass-through check is arithmetic on the stated parameters: full pass-through would be 0.75 × (1 − 0.3) × 10 % =
  5.25 %. The paired difference settles at 5.3–5.7 %.
- The baseline itself moves, by inflation and seasonality, so the comparison is always paired, never against day 0.

**Uncertainty.** The ranges are Monte Carlo variation of the virtual market across 20 replicates on common random
numbers. They are not forecast intervals.

**Spatial.**
- `GET …/results` has a `region_paths` table for V-1..V-11, and the consumer impact can be grouped by region.
- These are virtual districts: their cost levels are drawn from the calibrated 0.0339, and they are never mapped onto
  real districts.

## §15 Detector validation

**Built and tested** (`server/src/xray/modules/simulation/evaluation/`):

| Element | Where | Test |
|---|---|---|
| Controlled synthetic scenarios: coordination tests; independent jumps; promotions with synchronized ends; price leadership; missing observations (sparse and in blocks); product mismatch; contaminated records; partial ownership disclosure | `contracts/simulation.py` (`CoordinationTest`), `simulation/mechanisms.py` | `test_detector_evaluation.py` |
| Hidden ground truth: `sim.truth_events`, never visible to a detector | `evaluation/truth_store.py`, `evaluation/detect.py` | `test_truth_boundary.py` |
| Independent seeds: development and test splits with disjoint seed keys | `evaluation/service.py` | `test_development_and_test_seeds_are_disjoint` |
| Matched baseline on the same seeds | `runs.py` | `test_evaluation_api.py` (the baseline has 0 targets) |
| Metrics: precision@5 (denominator always 5), recall@20, event precision and recall, detection delay, false cards by mechanism (same owner, promotion, data quality, common shock, leader/follower, independent move, unexplained), false cards during common shocks, from same-owner branches, and with a moved control | `evaluation/scoring.py` | `test_scoring.py` |
| A simple baseline detector, compared with the production detectors | `naive_comovement@1` in `evaluation/detect.py` | `test_detector_evaluation.py` |
| Robustness sweep, for example over `missing_rate` | `evaluation/service.py` (`SweepSpec`) | `test_evaluation_api.py` |

**The production detectors evaluated, unchanged:**
- `exchange_weekly_sync@2`;
- `retail_daily_sync@1`;
- `daily_surveillance@1`;
- the `naive_comovement@1` baseline.

**Chronological separation** applies to calibration (the windows above). Detector evaluation is separated by seeds
(splits), not by time.

**Measured on the deployed server: none yet.**
- `GET /api/v1/detector-evaluations` returns `total: 0` (read 14:26), and the lab says «Bu ssenariy uchun detektor
  baholashi hali yo‘q».
- A one-command evaluation was handed to the supervisor at 14:14 and dry-run on dev with rollback. The supervisor has
  queued it.
  - Base: a scenario derived from the deployed calibrated showcase: horizon 180, 3 replicates, the same parameter
    set.
  - Common wholesale shock at day 30; a hidden 4-owner coordination episode at +8 % on days 100–113.
  - Independent jumps 2 per year, 2 % missing observations, same-owner branches.
  - Test split, 5 matched runs, all four detectors, owner `hakam-data-operator`.
  - Seeds: `split_seed(20261202, "test", 0..4)` (`server/src/xray/modules/simulation/seeds.py:55`) =
    1352102725917700191, 15095685806288069036, 4089624203317896587, 6083529331960998765, 3950355577385226514.
    They are disjoint from the development seeds, and will be checked against the stored runs' `seed`.
- In the lab, `/simulyator/<its scenario run id>` → «Tahlil» → «Detektor baholash» shows it. The tab lists only
  evaluations of the opened run's scenario, and the default `/simulyator` view stays on the showcase: evaluation runs
  are skipped (`web/src/features/simulator/model.ts:292-302`, `server/tests/simulation/test_showcase.py:105-118`).
- An evaluation of the showcase scenario itself was considered and dropped. Only coordination tests create targets
  (`server/src/xray/modules/simulation/mechanisms.py:57-58`), so its Aniqlik@5 would read 0 % by construction.
- Until the evaluation runs and its metrics are copied here with their evaluation ids, **no detector metric may
  appear on a slide**.

**What the showcase run itself shows (one run, not an evaluation).**
- All four detectors screened it: `showcase.py:354` uses `run_detectors_on_artifact`, whose default is every
  detector (`evaluation/detect.py:349-350`).
- `GET …/cards` returns 591 cards over the 3 observation replicates, all from `daily_surveillance`.
  - 16 start in the 90 days before the shock date (2027-01-31); 447 start in the 30 days from it; 128 start later.
  - The burst is the common +10 % wholesale shock passing through: per-series rules flag it store by store.
- The three group detectors (`exchange_weekly_sync`, `retail_daily_sync`, `naive_comovement`) raised **0 cards**,
  although the shock moved every store. The scenario has no hidden coordination, so any group card would have been
  false.
- This is one run with no matched-baseline scoring. The stored evaluation is what measures false signals under
  common shocks.

Synthetic-market results measure detector behaviour. They are never accuracy on the real Uzbek market, and a
statistical signal is a lead for an analyst, not a finding of wrongdoing.

## §16 Consumer impact

Source: `GET /api/v1/simulation/runs/01a23b03-556b-7a52-8ea0-10918d8c91d6/consumer-impact?group_by=total`. The run
covers 20 replicates and 365 days across all 11 virtual districts; each bracket gives the 2.5–97.5 % range.

| Measure | Value |
|---|---|
| Per-unit price effect | +541.77 so‘m/kg [497.67; 598.15] |
| Fixed-basket difference Σ(Ps − Pb)·Q_ref | 1 769 065 901 so‘m [1 646 499 515; 1 928 058 850] |
| Q_ref (the baseline's simulated quantity) | 3 266 621 kg [3 218 699; 3 313 298] |
| Simulated spending, baseline → scenario | 42 757 464 612 → 43 985 820 020 so‘m |
| Spending change | +1 228 355 408 so‘m [1 143 546 159; 1 338 262 095] |
| Quantity change | −1.18 % [−1.24; −1.13] |
| Consumer surplus change (constant elasticity −0.3) | −1 754 793 439 so‘m [−1 911 802 992; −1 633 637 370] |
| Illustrative buyer of 1 kg a day, over the year | +197 746 so‘m (`illustrative_basket_diff`, 1 unit/day) |

The payload's own limitations, quoted:
- «Simulyatsiya natijasi: virtual bozor (V-agentlar), haqiqiy korxonalar va haqiqiy savdo hajmi emas.»
- «Q_mos — bazaviy simulyatsiya miqdorlari; haqiqiy aholi iste’moli emas.»
- «Ijobiy farq — ssenariy farazlari ostidagi simulyatsiya qilingan ortiqcha xarajat; huquqiy zarar yoki kartel ustamasi
  emas.»
- «Iste’mol kamayishi zarar kamayishi degani emas: miqdor va iste’molchi ortiqchaligi alohida ko‘rsatiladi.»

So these are **not national consumer losses and not cartel damages**. The so‘m totals are for the virtual market's
volume. The per-unit effect and the 1-kg-a-day buyer are the figures that carry over to a real reader.

## Done and not done

| Item | Status |
|---|---|
| Engine, baseline and scenario on common random numbers, replicate intervals | done (`sim-engine.3`) |
| Calibration on the deployed snapshot, independent validation window, admissibility gate | done: 7 parameters from data, 23 stated |
| Virtual districts from the calibration sample | done (V-1..V-11) |
| Consumer impact (per unit, fixed basket, spending, quantity, consumer surplus) | done |
| Judges' own reruns through the worker | done, verified live |
| A stored detector evaluation on the deployed server | **not done**: queued by the supervisor (command sent 14:14) |
| An exchange-calibrated shock size | **not done**: no exchange series for sugar on the snapshot, so +10 % is a labelled assumption |
| Promotion, availability and substitution as scenario shocks | **not done**: designs approved and recorded, not built under the freeze |
| Engine use of Market DNA profiles | **not done** |
| Per-district `/paths` and the detector-response time axis | **not done** |

## Risks a juror could raise

- **"Is this a replica of the real sugar market?"** No. It is a data-calibrated simulation environment: 89 virtual
  agents in 11 virtual districts, calibrated to SIAT, narx.stat.uz and CBU moments. 23 of its 30 parameters are stated
  assumptions, listed with their sources in `GET /simulation/parameters`.
- **"Why +10 %?"** It is an assumption, labelled in the run. The open uzex.uz window has no sugar trades, and the
  organizer's exchange sample is synthetic, which is never a calibration target.
- **"The district check is 'above'."** The model reproduces the common district level (0.034) but not the observed
  category-specific deviations (sd 0.104). The calibration note says so.
- **"Low power."** Growth and seasonality are labelled low power, with their detectable differences in the calibration
  record.
- **"Where are the detector metrics?"** None are stored on the deployed server yet (see §15). Synthetic metrics,
  once stored, are detector behaviour, not real-world cartel detection accuracy.
- **"Those are billions of so‘m."** They are virtual-market volumes, not national losses. Cite the per-unit effect.
- **"I pressed «Baholashni boshlash» on the showcase and precision is 0 %."** The showcase has no hidden coordination,
  so it has 0 targets. Aniqlik@5 then reads 0 % by construction, because its denominator is always 5 per replicate,
  and recall is undefined.
  - The panel doesn't show the target count; simweb and the lead have been told.
  - On such a scenario, the meaningful numbers are the false cards: `metrics.by_value[].scenario.false_cards` and
    `false_during_common_shock` in `GET /api/v1/detector-evaluations`.
