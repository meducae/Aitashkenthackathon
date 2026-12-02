# Consumer impact, the conditional price scenario and the showcase run

## Consumer impact (`impact.py`, `GET /simulation/runs/{id}/consumer-impact`)

Computed only from the stored artefact of a **paired** scenario run (`sim.impact_region_day`). The data class is
`simulation_output`. Per replicate, product, region and day, the engine stored these over the agents active in both
variants:

| Field | Definition |
|---|---|
| `q_ref` | Q_reference = the baseline's simulated quantities (never real sales volumes) |
| `fixed_basket_diff` | Σ (P_scenario − P_baseline) × Q_reference |
| `exp_baseline`, `exp_scenario` | Σ P × Q of each variant (simulated expenditure) |
| `q_baseline`, `q_scenario` | Simulated quantities |
| `dcs` | Consumer-surplus change on the scenario's constant-elasticity demand: −A (P_s^(e+1) − P_b^(e+1)) / (e+1), A = Q_s / P_s^e (e = −1: −A ln(P_s/P_b)). Unavailable for the logit demand model. |

Each group shows the mean across replicates and the 2.5th–97.5th percentile across replicates. This is Monte Carlo
noise only, and is labelled "95%" only from 40 replicates. Per-unit impact is `fixed_basket_diff / q_ref`. The
illustrative basket multiplies it by a stated number of units per day, and is labelled illustrative, not a household
consumption estimate.

A positive fixed-basket difference is simulated excess expenditure under the scenario's assumptions. It is not a
legally established damage or a cartel overcharge. Lower spending caused by lower consumption is not lower harm,
which is why the quantity change and the consumer-surplus change are reported separately.

## Conditional one-month price scenario (`price_scenario.py`, `POST /simulation/price-scenario`)

Directive 06 item 5: a deterministic what-if per seller, without the agent model. Permission `market.read`; nothing
is stored.

```
scenario_i = base_i × (1 + m_i / 100)
m_i        = s · fx + (1 − s) · local + internal_i
```

| Input | Meaning | Source shown in the result |
|---|---|---|
| `base_i` | The seller's price on the base day `as_of` (default: the latest day with prices). No price or a non-positive price that day: the seller is excluded and counted. | The dataset (its own class) |
| `s` | FX-exposed cost share | The active parameter set's `import_share` with its record, or "foydalanuvchi farazi" when given |
| `fx` | Change of FX-exposed costs, % | User assumption |
| `local` | Change of the remaining costs, %. A **local cost assumption, not official inflation**: an inflation index would need its own unit, period, source and linking model. | User assumption |
| `internal_i` | The chosen seller's own change, %; 0 for every other seller | User assumption |

The two cost shares are disjoint and pass through in full within the month: a stated assumption, with markup and
demand unchanged. A summed change of −100% or below is refused (422 `scenario_price_not_positive`).

**Historical-step rule (optional).** The threshold is the median |r| of the seller's non-zero daily changes
(|r| > 0.01%) between consecutive trading days of the dataset's calendar, up to the base day. It needs at least 3
such moves. A move across a missing trading day is not a daily step. With the rule on:
- |m| below the threshold keeps the base price (`below_threshold_kept`);
- fewer than 3 moves gives no result (`insufficient_history`), and the reason is shown.

The rule is approximate: it compares a one-month change with a daily step, and the output says so. Sellers who trade
intermittently often get no result.

**Data classes.**
- Allowed bases: `observed_public`, `observed_authorized`, `aggregated_observations` and labelled
  `synthetic_evaluation` test data.
- Refused bases: `simulation_output` and `estimated_parameters` (422 `base_class_not_allowed`).
- Rows are filtered to the dataset's own class.
- `context` carries the base dataset's id, class and label, e.g. "… · sotuvchi · e’lon qilingan minimal narx".
- The computed columns are marked by the fact `scenario_data_class = simulation_output`.
- uzex.uz bounds are labelled wholesale exchange prices, never retail; synthetic data is labelled "Sun’iy sinov
  ma’lumoti".

**Output.**
- Tables:
  - `entities`: base, modelled change, scenario price, difference, threshold, moves, status, whether the internal
    change applied;
  - `assumptions`: each input with its value and source;
  - `lookback`: the chosen seller's observed prices for up to 90 days, with source file and line.
- Facts: covered sellers, equal-weight mean base and scenario price, and the import share.
- `quality`: exclusions with their reasons, and all status counts.

**Agent-model counterpart.** "Agent modelida sinash" pre-fills a full run approximately:
- `usd_uzs` percent_change = fx;
- `wholesale_price` and `fuel_transport` percent_change = local.

The operating-cost component and the seller's internal change have no non-inflation counterpart, so they are not
mapped. The agent model adds partial adjustment and menu costs, so its result differs from the formula by design.

## The calibrated sugar-market showcase (`showcase.py`)

```sh
cd server
uv run python -m xray.modules.simulation.showcase --user <username> [--snapshot ID] [--seed 20261202] \
    [--replicates 20] [--horizon-days 365] [--owners 40] [--activate]
```

From a snapshot, the command:
1. finds the observed sources and splits each source's coverage 60/40 into calibration and validation windows;
2. runs a calibration inline;
3. creates the scenario "Shakar bozori — kalibrlangan raqamli egizak" (owners with 1–3 branches; partial adjustment
   0.8, central chains 0.2);
4. starts it on the first Monday of the month after the latest SIAT month;
5. applies a wholesale stress from day 90 and pins the calibration's parameter set;
6. runs a paired baseline and scenario with the production detectors.

**The stress.**
- It is measured, not assumed, whenever an observed exchange series exists:
  - the largest rise of one published bound of one seller between two days exactly 20 trading days apart;
  - on the dataset's calendar, in one dataset;
  - observed classes only, with deterministic ties.
- With no such series it is a labelled 10% assumption ("ssenariy farazi" in the shock note). After decision 13 this
  is the case until the open-window archive holds 20 trading days.

The runs are findable with `GET /simulation/runs?showcase=sugar_market`. The same snapshot and seed give the same
numbers.
