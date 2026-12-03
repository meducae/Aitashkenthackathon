# Benchmark: 300 agents × 30 products × 730 days

What was measured, on one machine, and what was not. There is no throughput claim here beyond the numbers in the
tables.

## How

```sh
cd server
uv run python -m xray.modules.simulation.benchmark --agents 300 --products 30 --days 730 --replicates 3 \
    --detectors all --out FILE.json
```

`xray.modules.simulation.benchmark` runs the code that the `simulation.run` job calls, in the job's order, without
the PostgreSQL bookkeeping. It times each stage with `time.perf_counter` and records the process's maximum resident set
size (`ru_maxrss`) after each stage. The JSON is rewritten after every stage, so a stopped run keeps what it measured.

| Stage | What runs |
|---|---|
| plan | `build_population` + `compile_plan`: baseline and scenario variants, common random numbers |
| artefact_setup | an `ArtifactWriter` (DuckDB file) per variant |
| per replicate | `simulate_replicate` (engine), then `write_replicate` to both variants (persistence) |
| detectors | per variant and observation replicate: `load_observations`, then `detect_cards` per detector (surveillance series cap as in the job) |
| store | finalize each DuckDB file and copy it into the object store with its sha256 |

Size: 300 agents × 30 products × 730 days = 6,570,000 agent-product-days per replicate and variant, 3 replicates.
All 3 replicates are observation replicates: every agent's daily state is written, as the job does for them.

Machine: Apple M3 Pro, 11 cores, 18 GB RAM, macOS 27.2.1, Python 3.12.14, NumPy 2.5.5, DuckDB 2.0.1, engine
`sim-engine.2` for every measurement here except the last section, which reads the current engine
(`sim-engine.3`) from a stored run. Other team sessions were running tests on the same machine during both runs.
The shared gate lock did not exist yet.

## Measured: engine and persistence (two runs, `sim-engine.2`)

| Stage | Run 1 | Run 2 |
|---|---|---|
| plan (population + compile) | 0.004 s | 0.004 s |
| artefact_setup | 0.044 s | 0.056 s |
| engine, 3 replicates | 6.966 s | 6.557 s |
| persistence, 3 replicates × 2 variants | 124.570 s | 76.194 s |
| replicates stage total | 131.537 s | 82.751 s |
| max RSS after the replicates stage | 1,969.0 MB | 2,596.7 MB |

Per replicate (engine / persistence, seconds):

| Replicate | Run 1 | Run 2 |
|---|---|---|
| 0 | 1.908 / 52.271 | 1.393 / 25.495 |
| 1 | 2.331 / 34.613 | 1.784 / 27.376 |
| 2 | 2.727 / 37.686 | 3.380 / 23.323 |

**What this shows.**
- The vectorised engine took 1.4–3.4 s per replicate at this size.
- Writing the observation layer to DuckDB took 23–52 s per replicate. It is about 92–95 % of the replicates stage.
- The spread between the runs (persistence 76 s against 125 s) is as large as any effect one could read from them, so
  these are two observations, not a rate.

## Not measured: the detector stage at full size

Both full-size runs were stopped before any detector finished. Run 1 was stopped to free the machine for a test gate.
Run 2 entered the detector stage at 17:12 and had not finished the first observation replicate's load and first
detector by 17:31. The JSON is flushed after every detector, and none had been recorded.

Diagnosis (macOS `sample` of the process at 17:31, and `vm.swapusage`):
- The process's physical footprint was **16.7 GB, with a peak of 19.6 GB**, on a machine with 18 GB of RAM. Its
  resident set was small because most of its pages were swapped or compressed. Swap use was 20.3 of 21.5 GB.
- The main thread was in NumPy's object-array deallocation (`clear_object_strided_loop`), with about 18 % CPU.
- The cause is in the detector path, not the engine. `evaluation.detect.load_observations` reads one observation
  replicate (up to 6.57 M rows) into a pandas frame with Python-object columns: dates converted to `datetime.date`,
  identifiers and labels as strings. The detectors then derive further frames from it. At this size that working set
  exceeds physical memory, and the process pages.

So no detector time or memory at 300 × 30 × 730 is known, and none is claimed. Re-measuring at full size needs a
quiet machine under the gate lock. The detector path's memory use is the thing to fix before that number means
anything.

## Measured: the detector stage at 30 agents × 30 products × 730 days (`sim-engine.2`)

The same command with `--agents 30`: 657,000 agent-product-days per replicate and variant, which is one tenth of the
full size with the full horizon. 3 replicates, all four detectors, both variants. It ran under the shared gate lock,
so no other full test gate ran at the same time. It finished (`"complete": true`) in **310.3 s** in total
(`/usr/bin/time`: 311.4 s wall, 265.4 s user, 25.4 s sys). Peak RSS was **3,275 MB** (`/usr/bin/time`, the Python
process) and 3,123 MB as the benchmark recorded it.

| Stage | Seconds | Max RSS after |
|---|---|---|
| plan + artefact_setup | 0.092 | 146.1 MB |
| engine, 3 replicates | 0.971 | |
| persistence, 3 replicates × 2 variants | 6.086 | |
| replicates stage total | 7.057 | 870.3 MB |
| detectors, baseline (3 observation replicates) | 161.323 | 3,123.4 MB |
| detectors, scenario (3 observation replicates) | 141.703 | 3,123.4 MB |
| store (2 DuckDB files: 58.2 MB and 62.9 MB, 1,971,000 rows each) | 0.156 | 3,123.4 MB |

Per observation replicate (657,000 rows), seconds, as the range over the 6 variant-replicates:

| Step | Min | Max |
|---|---|---|
| `load_observations` | 0.812 | 2.560 |
| `naive_comovement` | 0.283 | 1.188 |
| `exchange_weekly_sync` | 1.360 | 3.634 |
| `retail_daily_sync` | 5.372 | 8.554 |
| `daily_surveillance` (900 series, under the 2,000 cap) | 32.467 | 59.338 |

**What this shows.**
- At this size the detectors take 97.6 % of the run (303.0 of 310.3 s).
- `daily_surveillance` alone takes 72–85 % of each replicate's detector time (load excluded).
- At full size (300 agents × 30 products = 9,000 series) `daily_surveillance` is over the series cap, so the job and
  the benchmark skip it and record the reason.
- Memory grows across observation replicates. In the baseline, max RSS after the last detector was 1,680 MB after
  replicate 0, 2,440 MB after the third detector of replicate 1 and 3,123 MB in replicate 1's surveillance step. RSS
  is a high-water mark, so each rise means more memory was live at that point than ever before.
- The detector path keeps more than one replicate's working set alive, or does not return it to the system. That fits
  the full-size diagnosis above.

**Not claimed.**
- No full-size detector time and no rate per agent, product or day: these are measurements at one size on one
  machine.
- Card counts in the JSON are a by-product of the timing run. Detection quality is measured by the detector
  evaluation (DETECTORS_AND_EVALUATION.md), not here.

The measured JSON is written by `--out`. This run's sha256 values for the two artefacts are `8a3f836a…` (baseline) and
`dd99632e…` (scenario).

## Recorded by a run: the showcase on `sim-engine.3`

No benchmark was re-run for the current engine. Every run records its own timings in its `metrics`
(`execute_runs` in `server/src/xray/modules/simulation/runs.py`). The showcase run
`01a23b03-556b-7a52-8ea0-10918d8c91d6` (2026-12-03 08:26 UTC, stored on the demo server;
[`twin.md`](../presentation/evidence/twin.md)):

| Item | Value |
|---|---|
| Size | 89 agents × 1 product × 365 days, 20 replicates (3 of them observation replicates), scenario and baseline |
| `wall_seconds_engine`: the engine, 20 replicates, both variants | 7.916 s |
| `wall_seconds_total`: the engine, writing both artefacts, the detectors on the observation replicates, storing | 44.946 s |
| `process_maxrss_mb`: the process's high-water mark | 487.7 MB |

One run at one size, on a machine whose hardware the record does not name: it is not comparable with the tables
above.
