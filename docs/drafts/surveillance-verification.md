# Surveillance calculations: independent verification (directive 14 §6 and §7, signals)

**Verdict:** for uzex_monitoring, every number the engine stored matches an independent recomputation from the
snapshot's rows. Every sampled stored row also matches its raw uzex.uz page. No calculation defect was found in
surveillance, so no fix was made. Two data-coverage findings belong to xray-data (§4).

## 1. What was checked, and how

- **Run:** the latest succeeded uzex_monitoring run in the local stack, `01a239e7-39f2-7c06-80fb-f41b42d650d0`.
  - Snapshot: `snp_20261203T031551_ce3410`.
  - Coverage: 05.11.2026 – 02.12.2026.
  - Trading calendar: `uzex_monitoring:weekdays`, 21 trading days.
- **Rules:** the run's own versions from `ana.screening_runs.params`, with their stored parameters from
  `ana.monitoring_rules`:
  - price_episode v3: strict, min_move 0.01 %, max_gap 2.
  - price_data_guard v1: max_ratio 10.
  - sudden_price_increase v1: ≥ 5 %, gap ≤ 2.
  - persistent_price_increase v2: ≥ 3 increases and R ≥ 2 %.
  - insufficient_data v2: < 10 observations, or > 50 % missing trading days, caps the tier at «low».
- **Independence:** `surveillance-verify_signals.py`, beside this file, reimplements the documented rules. Its sources
  are the module docstring of `surveillance/engine.py` and `rules.py` DEFAULTS. It does not import the engine. It
  recomputes, from `obs.price_observations` (eligible rows, price > 0) and `obs.trading_calendar`:
  - the series, the day points and the conflict days;
  - the changes r = 100 × (P_t / P_prev − 1) and the missing trading days between points;
  - the strict episodes, with before, start and end dates, before and end prices, R, increases, missing days and
    status as of the coverage end;
  - the sudden and persistent signals and their tiers, including the insufficient_data cap.

  It then compares each result with `ana.price_episodes` and `ana.signals`.
- **Raw check:** stored rows against the raw source pages (`var/objects/<sha[:2]>/<sha>`). The script parses the
  uzex.uz table itself («2026.12.02 | 3813999.99 сум | 3855000.00 сум»). The sample, 38 series:
  - both series of contract 424896;
  - every series with a stored rule signal;
  - 30 random series (seed 14).
- **Read-only:** DuckDB opened read_only, and only SELECTs on Postgres.

Command (from `server/`): `uv run python ../docs/drafts/surveillance-verify_signals.py [run_id]`

## 2. Results

| Check | Recomputed | Stored | Result |
|---|---|---|---|
| Strict episodes: dates, prices, R, increases, missing days, status | 153 | 153 | 153 identical (R to 1e-4 %) |
| Sudden + persistent signals: period, %, tier | 12 | 12 | 12 identical |
| insufficient_data: series that fail the rule | 498 | 498 signals, covering 498 series | identical |
| Priority ranks: 512 signals | | | unique, ordered by tier (high → info) |
| Conflict days (several prices on one day) | 0 | | none in this snapshot |
| Price data guard breaks | | | none stored in this run (no guard signals) |
| Raw pages: 38 series, 240 stored rows | 240 found on their pages | | 0 missing; stored ÷ raw constant per series |

On the raw check: 37 series are stored exactly as published. One series, contract 60732 (wheat, minimum), is stored
at ×1000 its published value on every day. This is the adapter's normalisation to so‘m/t, which it applies only when
the contract states both unit and lot (`sources/adapters/uzex.py`, `_monitoring_record`). The factor is the same
every day, so no rows of different lots or units are mixed within the series.

## 3. Contract 424896 (TRIMARD BIZNES, liquefied gas), the regression example

| Series | Days | Recomputed and stored |
|---|---|---|
| maximum | 13.11 11 515 999 → 16.11 11 525 000 → 17.11 15 550 999 | sudden increase on 17.11: **+34,93 %** (16 → 17), tier medium. Episode 16–17.11 (before 13.11): R **+35,04 %**, 2 increases, closed. Not persistent, because it needs 3 increases. |
| maximum | 24.11 – 02.12 | episode R +4,79 %, 7 increases, ongoing: persistent, medium |
| minimum | 16.11 11 499 999 → 17.11 11 550 000 | episode 17.11 (before 16.11): R **+0,43 %**, 1 increase, closed. No signal. |
| minimum | 24.11 – 02.12 | episode R +4,11 %, 7 increases, ongoing: persistent, medium |

These match the audit's independent reading of the official page: +34,93 % for the maximum (16 → 17), 35,04 %
against the 13 Nov base, and +0,43 % for the minimum.

- The two bounds moved differently. They are two series and two results, and the event view (d47d620) now shows
  them under one event.
- 15 550 999 is ×1,349 of the day before. That is under the guard's ×10, so it is a valid extreme. It keeps its
  source rows and its methodology, and is not hidden (§7: "do not hide an extreme value merely because it looks
  unrealistic").

## 4. Findings outside surveillance (for xray-data)

1. **Unmapped products never reach the analysis.**
   - 23 of the 302 contracts with a monitoring page have rows in the open window (116 contract-days) but none in
     `obs.price_observations`. Examples: contracts 38130, 78646 and 92772.
   - Their files are ingested without errors. The snapshot build leaves out records without a catalogue product
     (`warehouse/build/observed.py:235`, «unmapped … stay in ref.* as published, never in obs.*»).
   - This is by design and is not a calculation error, but these contracts are not monitored. Mapping their products
     in the catalogue would bring them in.
2. **88 rows are quarantined** (`reliability_state = quarantined`, not eligible), for example contracts 40445 and
   40961 between 05.11 and 30.11. Surveillance correctly leaves ineligible rows out. Data owns the reasons and their
   review.

## 5. Limits of this check

- Only uzex_monitoring, on the local stack's latest run. The live server's later snapshot was not recomputed: the
  live database is read-only for this session.
- abnormal_market_deviation and structural_price_change (2 stored signals, PELT) were not reimplemented.
  abnormal_market_deviation cannot fire on this data: every product key has a single seller, so there is no
  comparable series.
- The organizer's synthetic sample (`uzex_registry_sample`) was not part of this check.
