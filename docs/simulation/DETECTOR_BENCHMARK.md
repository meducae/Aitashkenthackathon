# Detector benchmark (directive 14 §14): test split, run once

Synthetic evaluation (`simulation_output`): how the methods behave on a simulated market whose truth is known, never
real-world cartel-detection accuracy. A score orders cards and is never a probability. One run of the benchmark driver
on the test split (5 runs, seeds `split_seed(20261202, "test", 0..4)`, code
`5b544af`, engine `sim-engine.3`), no threshold tuned. The result file is
[`detector_benchmark_test.json`](detector_benchmark_test.json).

Scenarios: 1 ordinary market, 2 wholesale +10 %, 3 USD/UZS +20 %, 4 coordination (two 4-owner +8 % episodes per run),
5 individual 8 % jumps, 6 same-owner central pricing, 7 promotions on one calendar, 8 coordination with sparse and
contaminated observations, stored = the design of the server's stored evaluation B. Methods: A = a fixed 3 % change
threshold (grouped by product, day and direction, so that its cards can match multi-owner events at all), B = three or
more synchronised 3 % movers without economic controls, then the production detectors.

<!-- detector_benchmark_test.json: split test, 5 runs, code 5b544af, engine sim-engine.3 -->
| Method | R@20 (4 · 8 · stored) | Event precision (4 · 8 · stored) | P@5 (4 · 8 · stored) | Median delay, days (4 · 8 · stored) | False cards per queue (1 · 2 · 3 · 5 · 6 · 7) | Detection seconds, whole split |
|---|---|---|---|---|---|---|
| A: threshold_move@1 | 30/30 · 0/30 · 15/15 | 30/36 · 27/1620 · 15/415 | 30/75 · 0/75 · 15/75 | 0 · 0 · 0 | 0 · 1.1 · 0 · 30.1 · 4 · 13 | 2 |
| B: naive_comovement@1 | 30/30 · 27/30 · 15/15 | 30/31 · 27/64 · 15/22 | 30/75 · 27/75 · 15/75 | 0 · 0 · 0 | 0 · 0.1 · 0 · 0.3 · 3.8 · 13 | 2 |
| retail_daily_sync@1 (production) | 30/30 · 30/30 · 15/15 | 30/30 · 30/30 · 15/15 | 30/75 · 30/75 · 15/75 | 0 · 0 · 0 | 0 · 0 · 0 · 0 · 0.7 · 0 | 28 |
| exchange_weekly_sync@2 (production) | 30/30 · 30/30 · 14/15 | 30/40 · 30/41 · 14/33 | 30/75 · 30/75 · 14/75 | 5 · 5 · 4 | 0 · 0 · 0 · 0.7 · 1.1 · 12 | 8 |
| daily_surveillance@1 (production) | 0/30 · 0/30 · 0/15 | 0/1439 · 0/969 · 0/5707 | 0/75 · 0/75 · 0/75 | – · – · – | 34.7 · 167.5 · 132.1 · 233.5 · 205.9 · 555.1 | 124 |

Per scenario: 5 runs × 3 screened replicates = 15 queues per variant; target events 30, 30 and 15 in 4, 8 and stored, so P@5 cannot exceed 0.40, 0.40 and 0.20. Engine seconds, whole split: 5. Runtimes come from one shared development machine (macOS arm64) and are indicative
only.

Scenario 6 disclosure:
1. As first designed (central pricing, no cost change) and with the approved +10 % wholesale shock, scenario 6
   exposed no detector: no multi-branch central chain moved by production's 3 % minimum in a day. Chain agent-days
   with a daily move ≥ 3 % in development runs 0 / 1 / 2: +10 % → 0 / 0 / 0; +15 % → 14 / 20 / 12;
   +20 % → 17 / 31 / 23.
2. +15 % was chosen from that table (engine output only, no detector output) before the test split ran. No
   threshold changed.
3. A centrally priced chain that adjusts by less than 3 % a day is invisible to every method at production's minimum
   move: a stated limitation, not a pass.

Reproduce (from `server/`): `uv run python -m xray.modules.simulation.evaluation.comparison --split test --runs
5 --out result.json`; the numbers match the result file exactly except the runtimes (`comparable`).
