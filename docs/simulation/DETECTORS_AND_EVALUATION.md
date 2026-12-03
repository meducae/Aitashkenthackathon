# Cartel screens, signals and detector evaluation

Statistical signals are **leads for analysts, not findings of wrongdoing**. Scores and priorities are ranks, never
probabilities.

## Production screens (`server/src/xray/modules/screening/signals/`)

| Method | Route (permission `signals.read`) | What it measures |
|---|---|---|
| `exchange_weekly_sync@2` | `GET /analysis/synchronization` | Weekly group-specific moves of exchange sellers, owners merged into one unit |
| `residual_correlation@2` | `GET /analysis/residual-correlation` | Co-movement of seller pairs after the market move is removed |
| `repeated_parallel_movements@2` | `GET /analysis/parallel-movements` | Episodes of group-specific moves that repeat after a quiet week |
| `retail_daily_sync@1` | `GET /analysis/retail-synchronization` | AI-11 daily retail detector over `retail_shelf` observations, as an investigation queue |

**Weekly windows (version 2).** The three weekly screens read a week only when it is complete: its Monday + 6 days ≤
`date_to`. Version 1 also read the week that contains `date_to`, i.e. up to six days of deals after it. The bump
changes results only for requests with a `date_to`; screening runs and detector evaluation read the whole dataset. The
residual test's shift draws are seeded as in version 1, so the same weeks give the same p-values. Signal keys do not
contain the version, so triage states carry over.

**`residual_correlation`.** Input is weekly series, with sellers merged into units by verified ownership.
1. Only valid consecutive-week log returns count.
2. A unit's return is the median of its sellers' returns.
3. The market move is the median of all units' returns in that product-week. Weeks with too few units are dropped.
4. Residual = unit return − market move.
5. For each pair with enough common weeks, compute the Pearson ρ of the residuals.
6. Test ρ with a circular-shift null:
   - the exact rank p (it cannot go below 1/n);
   - a normal-approximation p, so that many pairs can be compared at all.
7. Apply Benjamini–Hochberg within each product.
8. A pair is flagged when q ≤ fdr, ρ > 0 and the exact p ≤ fdr. A diagnostic shows ρ without the two most
   influential weeks.

**`repeated_parallel_movements`.**
- An *episode* is consecutive weeks of group-specific events for one product and direction, where each week's group
  shares at least `min_group` units with the previous week's.
- An episode *repeats* an earlier one when all three hold:
  - it starts within `repeat_window_weeks` of the earlier episode's end;
  - the two share at least `min_group` units;
  - at least one observed non-signal week lies between them.
- A gap made only of missing weeks is not a quiet week.

**`retail_daily_sync`** (AI-11). The flow is daily shelf prices → quality → moves → group-specific events against a
control → cards in queue order. Every card can be recomputed by hand from the listed source lines. Rows without a
region or not eligible in the snapshot are excluded and counted. The request takes `dataset_id`, `product_key`,
search and control regions, `owner_id`, `date_from`, `date_to`, `limit` and `evidence`.

## Screening runs and signals

| Route | Permission | |
|---|---|---|
| `POST /screening/runs` | `screening.run` | Job `screening.run`: every screen over one dataset → one ranked list in `ana.signals` |
| `GET /screening/runs`, `GET /screening/runs/{id}` | `signals.read` | Runs of method `cartel_screens` |
| `GET /signals`, `GET /signals/{id}` | `signals.read` | Signals with metrics, entities and their roles, priority components, reliability, alternatives and evidence references |
| `POST /signals/{id}/triage` | `signals.triage` | `reviewing`, `escalated` or `dismissed` (reason required for the last two). Refused with 409 `signal_under_open_case` while an open investigation case holds the signal. |

Signal kinds:
- `group_sync`
- `repeated_parallel_movement`
- `price_similarity`
- `single_jump`
- `dispersion_drop`
- `concentration`
- `auction_competition`

Priority is a tier (high, medium, low, info) and then the kind's own magnitude. The tier rule is written into each
row.

Triage state lives per `signal_key` in `ana.signal_states`. Its only writer is `signals/store.py`: triage, plus
`set_case_state` for investigations, which keeps status, reason and case id after a case closes.

## Detector evaluation on the virtual market (`server/src/xray/modules/simulation/evaluation/`)

Routes: `POST /detector-evaluations` (permission `simulation.run`, job `simulation.detector_evaluation`),
`GET /detector-evaluations`, `GET /detector-evaluations/{id}`.

1. A request names a scenario, a split (`development` or `test`) and a number of runs. Each run's seed derives from
   the split; the two splits use disjoint spawn keys, so thresholds tuned on development never see a test seed. The
   holdout is recorded with the result.
2. Each matched baseline/scenario pair runs with the **unchanged production detectors**:
   - `exchange_weekly_sync@2`;
   - `retail_daily_sync@1`;
   - a `naive_comovement@1` baseline;
   - `daily_surveillance@1`, which runs up to a series cap; above it the skip and its reason are recorded.
   The detectors see only the artefact's `obs.*` tables (prices, owners where disclosed, promotion flags, regions).
   `tests/simulation/test_truth_boundary.py` enforces that no detector module reads the hidden truth.
3. The scorer compares the stored cards with the truth.
   - **Match rule:** a card matches a target event once, and only when all of these hold:
     - type, product, direction and region match;
     - the card and the event overlap on at least one day;
     - the Jaccard ratio of their owners is ≥ 0.75.
   - Cards are taken in rank order.
   - Metrics:
     - precision@5 (the denominator is always 5) and recall@20;
     - event precision and recall;
     - detection delay;
     - false cards, attributed to the truth mechanism they overlap: same owner, promotion, data quality, common shock,
       leader/follower, coordination unwind, independent move, or unexplained.
   - Metrics are pooled with their numerators and denominators. The number of independent runs and the per-run spread
     are shown with them.
4. An optional sweep repeats the evaluation over a few values of one mechanism or parameter. Examples are robustness
   to missing observations and sensitivity to a parameter. Each value gets its own derived scenario.

Results are labelled **synthetic**. They measure detector behaviour on simulated data and are never real-world cartel
detection accuracy.

## Measured results

One test-split evaluation is stored on the deployed server: job `01a23b3c-49b9-7d7b-8041-6a44010817c7`, run on
2026-12-03 on `sim-engine.3`.
- Scenario: evaluation scenario `01a23b3c-49ac-7bb7-8a3c-f1ff8d6426ab`, derived from the calibrated sugar showcase.
- Design: one hidden 4-owner episode at +8 % on days 100–113; a common +10 % wholesale shock from day 30;
  independent 8 % jumps at 2 per store and year; 2 % missing observations.
- Sample: 5 matched pairs × 3 observation replicates, seeds `split_seed(20261202, "test", 0..4)`.
- Results: its four evaluation ids, the pairs and the metrics, with how to read them, are in
  [`docs/presentation/evidence/twin.md`](../presentation/evidence/twin.md) §15. They are synthetic, as above.

Not yet run on the server:
- a development-split evaluation;
- a robustness sweep;
- the harder mechanisms (promotions, price leadership, product mismatch, missing blocks, partial disclosure,
  contamination).
