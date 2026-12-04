# The market model (`market_digital_twin`, engine `sim-engine.3`)

Everything here is read from the code under `server/src/xray/modules/simulation/`. The two tables (shock units and
parameters) are generated from `units.py` and `parameters.py`. Output of the model is `simulation_output`: it is never
an observation, never a retail or exchange price, and never mixed with observed data in one analysis.

## What is simulated

A virtual market of owners and their branches (`population.py`):
- agents are `V-0001`…, owners `O-001`…, branches `O-001/B1`; they are never real merchants;
- branches of one owner share its id;
- branches of a `central_chain` owner share its pricing parameters (the head office decides);
- entrant slots (`competitor_entry`) are allocated up front, so the baseline and the scenario have the same arrays;
- each region of a scenario has a cost level L_r = exp(σ_loc · (z_r − z̄)), with z_r standard normal from its own
  random stream (`location`) and σ_loc = `location_dispersion_sd`. The levels are centred, so their geometric mean is
  1 and location moves prices between regions, never the price level. Calibration estimates σ_loc from the district
  averages of one region ([CALIBRATION.md](CALIBRATION.md)).

**The region cost level in the engine (`sim-engine.3`).** L_r multiplies every cost component of every store in
region r: purchase, distribution and operating costs, and so the cost-based target price. A store's demand reference
price is its own day-0 price, so it scales too.
- An independent store's regular price is exactly L_r times its price at σ_loc = 0, on every day of the baseline and
  the scenario.
- Its demand does not move. Constant-elasticity demand reads the price against the store's own reference price, and
  logit shares are computed within a region, where every independent store scales alike.
- A central chain prices uniformly. Its branches start at the geometric mean of their day-0 prices and carry the
  geometric mean of their regions' levels. Under logit demand, a chain branch in a dear region is therefore cheaper
  than its region's independents and gains share, by design.
- At σ_loc = 0, the default, every level is exactly 1. Every other random draw and output is bit-identical to
  `sim-engine.2`: the level is drawn from its own stream, and the chain start changes nothing when a chain's branches
  start at one price.

`tests/simulation/test_location.py` checks the identity, the per-region levels and the pass-through.

State is held as NumPy arrays over variants × agents × products (S × N × K) and stepped once per day (`engine.py`).
There are no agent objects and no per-agent Python loop. Every agent decides from the previous day's state, so
iteration order cannot matter. Variant 0 is the baseline: the same spec, population, parameters, mechanisms and random
streams, without shocks or coordination tests. Variant 1 is the scenario.

## Daily schedule (fixed order)

| Step | Component | What happens |
|---|---|---|
| 1 | External factors | USD/UZS, general price level (separate cost and demand bases), fuel and transport index |
| 2 | Wholesale | Domestic wholesale index (jump process + seasonality + drift); import component in so‘m |
| 3 | Costs | C = (procurement + distribution + operating) × L_r, the cost level of the store's region (1 at σ_loc = 0). Each external factor enters exactly one term. |
| 4 | Inventory | Yesterday's orders arrive, limited by replenishment capacity (offered supply) |
| 5 | Demand | Expected demand at reference prices sets the target inventory |
| 6 | Pricing policy | log P\* = log C (seen with the agent's lag) + log(1 + markup + scarcity) + idiosyncratic noise. Central chains price at the head office's target; coordination episodes raise the target. |
| 7 | Adjustment | log P = log P_prev + λ (asymmetric up/down) × (log P\* − log P_prev). Applied only when the move exceeds the menu-cost threshold. Followers copy the leader after their lag; promotions discount the shelf price. |
| 8 | Allocation | Constant-elasticity (or logit) demand at shelf prices; sales = min(demand, inventory) |
| 9 | Inventory and finance | Inventory falls by sales; orders restore the target and arrive tomorrow |
| 10 | Persist | Daily aggregates for every replicate; agent-level traces for the observation replicates |
| 11 | Detectors | Run by the evaluation pipeline over the persisted observations after the run. A result for day d uses only observations up to d. |
| 12 | Truth | The planned mechanisms' truth events, written with the run into the hidden truth table |

Prices are exponentials of finite logs and quantities are clipped at zero. The checks stored with every replicate
(`sim.checks`) assert both.

## Causal graph

```
USD/UZS ──► import component (procurement) ─┐
import_cost, tax_tariff ──► import component ┤
wholesale_price ──► domestic component ──────┼─► procurement ─┐
fuel_transport ──► distribution ─────────────┼────────────────┼─► unit cost C ─► target price P* ─► shelf price P
inflation (channel costs) ──► operating ─────┘                │        ▲                 ▲
                                                              │        │                 │
inflation (channel demand), seasonal_demand, local_demand ──► demand ─► target inventory ─┘ (scarcity markup)
offered_supply ──► replenishment ──► inventory ──► sales = min(demand, inventory)
pricing_behavior ──► adjustment speed λ or markup
competitor_entry / competitor_exit ──► active agents
```

`usd_uzs` enters only the import component. The rate is already inside that component, so it is never applied
again to distribution, operating costs or the domestic wholesale index. `inflation` must name one channel (costs or
demand), never both (`validation.py` refuses double counting).

## Shocks and their units

Shock semantics (`plan.py`):
- `percent_change` multiplies the target's baseline path by (1 + v/100) on [start_day, end_day]. The path returns to
  its baseline afterwards.
- `percentage_points` (inflation) changes the annual rate on the active days. The level difference persists after
  end_day, because prices do not fall back when inflation slows.
- `percentage_points` (tax_tariff) adds to the tariff rate on the active days.
- `absolute` (usd_uzs) replaces the baseline rate on the active days.
- `trajectory` interpolates linearly between the given (day, value) points from start_day. The last value holds until
  end_day; the value is zero before the first point.

Every (target, unit) pair has one documented meaning. A scenario with any validation error is never run.

| Target | Channels (first = default) | Enters | Unit | Meaning (uz) | Allowed range |
|---|---|---|---|---|---|
| `usd_uzs` | fx_pass_through | Xarid narxining import komponenti | `percent_change` | foiz o‘zgarish: bazaviy yo‘lga nisbatan daraja siljishi (+10 = 10% yuqori), faol davrda | -90 – 500 |
| `usd_uzs` | fx_pass_through | Xarid narxining import komponenti | `absolute` | kurs darajasi, so‘m/USD (faol davrda bazaviy yo‘l o‘rniga) | 1 – 1e+06 |
| `usd_uzs` | fx_pass_through | Xarid narxining import komponenti | `trajectory` | kunlar bo‘yicha foiz o‘zgarish yo‘li (bazaviy yo‘lga nisbatan), nuqtalar orasida chiziqli | — |
| `inflation` | costs, demand | costs: operatsion xarajat; demand: talabning nominal bazaviy narxi | `percentage_points` | yillik inflyatsiya sur’ati o‘zgarishi, foiz punkti (faol davrda; daraja saqlanadi) | -50 – 200 |
| `inflation` | costs, demand | costs: operatsion xarajat; demand: talabning nominal bazaviy narxi | `trajectory` | kunlar bo‘yicha yillik sur’at o‘zgarishi yo‘li, foiz punkti | — |
| `wholesale_price` | wholesale | Xarid narxining ichki ulgurji komponenti | `percent_change` | foiz o‘zgarish: bazaviy yo‘lga nisbatan daraja siljishi (+10 = 10% yuqori), faol davrda | -90 – 500 |
| `wholesale_price` | wholesale | Xarid narxining ichki ulgurji komponenti | `trajectory` | kunlar bo‘yicha foiz o‘zgarish yo‘li (bazaviy yo‘lga nisbatan), nuqtalar orasida chiziqli | — |
| `offered_supply` | supply | Zaxirani to‘ldirish quvvati | `percent_change` | foiz o‘zgarish: bazaviy yo‘lga nisbatan daraja siljishi (+10 = 10% yuqori), faol davrda | -100 – 500 |
| `offered_supply` | supply | Zaxirani to‘ldirish quvvati | `trajectory` | kunlar bo‘yicha foiz o‘zgarish yo‘li (bazaviy yo‘lga nisbatan), nuqtalar orasida chiziqli | — |
| `import_cost` | costs | Import narxi (USD) indeksi | `percent_change` | foiz o‘zgarish: bazaviy yo‘lga nisbatan daraja siljishi (+10 = 10% yuqori), faol davrda | -90 – 500 |
| `import_cost` | costs | Import narxi (USD) indeksi | `trajectory` | kunlar bo‘yicha foiz o‘zgarish yo‘li (bazaviy yo‘lga nisbatan), nuqtalar orasida chiziqli | — |
| `fuel_transport` | costs | Tashish va tarqatish xarajati | `percent_change` | foiz o‘zgarish: bazaviy yo‘lga nisbatan daraja siljishi (+10 = 10% yuqori), faol davrda | -90 – 500 |
| `fuel_transport` | costs | Tashish va tarqatish xarajati | `trajectory` | kunlar bo‘yicha foiz o‘zgarish yo‘li (bazaviy yo‘lga nisbatan), nuqtalar orasida chiziqli | — |
| `tax_tariff` | costs | Import komponentiga boj | `percentage_points` | import komponentiga boj stavkasi o‘zgarishi, foiz punkti | -100 – 100 |
| `tax_tariff` | costs | Import komponentiga boj | `trajectory` | kunlar bo‘yicha boj stavkasi o‘zgarishi yo‘li, foiz punkti | — |
| `seasonal_demand` | demand | Mahsulot talabi | `percent_change` | foiz o‘zgarish: bazaviy yo‘lga nisbatan daraja siljishi (+10 = 10% yuqori), faol davrda | -90 – 500 |
| `seasonal_demand` | demand | Mahsulot talabi | `trajectory` | kunlar bo‘yicha foiz o‘zgarish yo‘li (bazaviy yo‘lga nisbatan), nuqtalar orasida chiziqli | — |
| `local_demand` | demand | Hudud va mahsulot talabi | `percent_change` | foiz o‘zgarish: bazaviy yo‘lga nisbatan daraja siljishi (+10 = 10% yuqori), faol davrda | -90 – 500 |
| `local_demand` | demand | Hudud va mahsulot talabi | `trajectory` | kunlar bo‘yicha foiz o‘zgarish yo‘li (bazaviy yo‘lga nisbatan), nuqtalar orasida chiziqli | — |
| `competitor_entry` | structure | Faol agentlar (yangi raqobatchi talab ulushini oladi) | `count` | start_day da faollashadigan yangi mustaqil agentlar soni | 1 – 500 |
| `competitor_exit` | structure | Faol agentlar | `count` | start_day da yopiladigan agentlar soni (talabi qolganlarga o‘tadi) | 1 – 500 |
| `pricing_behavior` | behavior | Narx siyosati | `absolute` | moslashish tezligi λ ning yangi qiymati (0 < λ ≤ 1) | 0.01 – 1 |
| `pricing_behavior` | behavior | Narx siyosati | `percentage_points` | ustama o‘zgarishi, foiz punkti | -50 – 200 |

## Parameters

Each parameter carries its unit, valid range, identifiability (`directly_observed`, `estimated_from_data`,
`borrowed_from_research`, `scenario_assumption`, `unidentified`), source, method and calibration date. Defaults are
scenario assumptions until a calibration run replaces them with estimates from observed data; see
[CALIBRATION.md](CALIBRATION.md). The active set and its records are served by `GET /simulation/parameters`.

Registry `sim-params.v1`, 29 parameters (generated from `parameters.py`). `location_dispersion_sd` was added to v1
without a version change: a stored set without it resolves to 0, which is exactly the model before it existed.

| Name | Scope | Default | Unit | Valid range | Identifiability | Meaning (uz) |
|---|---|---|---|---|---|---|
| `fx_drift_annual_pct` | external | 5 | %/yil | -50 – 100 | scenario_assumption | USD/UZS kursining bazaviy yillik o‘zgarishi (log-o‘rtacha). |
| `fx_vol_daily_pct` | external | 0.25 | %/kun | 0 – 5 | scenario_assumption | USD/UZS kunlik log-o‘zgarishining standart chetlanishi. |
| `fx_initial_level` | external | 12700 | so‘m/USD | 1 – 1e+06 | scenario_assumption | Simulyatsiya boshidagi kurs darajasi (kalibrlashda CBU dan olinadi). |
| `inflation_annual_pct` | external | 10 | %/yil | -20 – 200 | scenario_assumption | Bazaviy umumiy narx darajasi o‘sishi: operatsion xarajatlar va talabning nominal bazasi. |
| `fuel_vol_daily_pct` | external | 0.3 | %/kun | 0 – 5 | scenario_assumption | Yoqilg‘i va transport indeksi kunlik tasodifiy o‘zgarishi. |
| `import_price_vol_daily_pct` | external | 0.3 | %/kun | 0 – 5 | scenario_assumption | Import narxi (USD) indeksining kunlik tasodifiy o‘zgarishi. |
| `tariff_rate_pct` | external | 0 | % | 0 – 100 | scenario_assumption | Import komponentiga bazaviy boj (ad valorem). |
| `wholesale_change_prob_daily` | product | 0.05 | ulush/kun | 0 – 1 | scenario_assumption | Ulgurji narx indeksi biror kunda o‘zgarish ehtimoli (sakrashli jarayon). |
| `wholesale_change_sd_pct` | product | 2 | % | 0 – 50 | scenario_assumption | Ulgurji narx o‘zgarganda log-o‘zgarish standart chetlanishi. |
| `seasonal_amplitude_pct` | product | 2 | % | 0 – 50 | scenario_assumption | Ulgurji narxdagi yillik mavsumiy tebranish amplitudasi. |
| `seasonal_peak_day_of_year` | product | 60 | kun | 1 – 366 | scenario_assumption | Mavsumiy tebranish cho‘qqisi (yil kuni). |
| `import_share` | product | 0.3 | ulush | 0 – 1 | scenario_assumption | Xarid narxidagi import komponenti ulushi (valyuta kursi faqat shu komponent orqali o‘tadi). |
| `cost_share_procurement` | product | 0.75 | ulush | 0 – 1 | scenario_assumption | Birlik tannarxida xarid narxi ulushi. |
| `cost_share_distribution` | product | 0.1 | ulush | 0 – 1 | scenario_assumption | Birlik tannarxida tashish va tarqatish ulushi. |
| `cost_share_operating` | product | 0.15 | ulush | 0 – 1 | scenario_assumption | Birlik tannarxida operatsion xarajatlar ulushi. |
| `price_level` | product | 10000 | so‘m/birlik | 1 – 1e+09 | scenario_assumption | Boshlang‘ich chakana narx darajasi (mahsulot bo‘yicha kalibrlanmagan bo‘lsa — faraz). |
| `markup_dispersion_sd` | agent | 0.05 | log | 0 – 1 | scenario_assumption | Agentlar ustamasi tarqoqligi (log-normal standart chetlanish). |
| `procurement_dispersion_sd` | agent | 0.03 | log | 0 – 1 | scenario_assumption | Agentlar xarid shartlari tarqoqligi. |
| `location_dispersion_sd` | agent | 0 | log | 0 – 1 | scenario_assumption | Hududlar (tumanlar) xarajat darajasi tarqoqligi: hududdagi barcha savdo nuqtalari birlik tannarxining umumiy ko‘paytuvchisi (ijara, logistika, mahalliy yetkazib beruvchilar), log-normal; hududlar bo‘yicha geometrik o‘rtachasi 1. 0 — hududlar o‘rtasida xarajat farqi yo‘q. |
| `adjustment_speed_dispersion` | agent | 0.3 | ulush | 0 – 0.9 | scenario_assumption | λ ning agentlar bo‘yicha nisbiy tarqoqligi (±). |
| `response_lag_max_days` | agent | 3 | kun | 0 – 30 | scenario_assumption | Tannarx o‘zgarishini ko‘rish kechikishi: 0..max kun (tekis taqsimot). |
| `idiosyncratic_price_sd_pct` | agent | 0.5 | % | 0 – 20 | scenario_assumption | Agentning maqsad narxidagi mustaqil kunlik shovqin. |
| `scarcity_markup_coef` | agent | 0.05 | ulush | 0 – 2 | scenario_assumption | Zaxira kamayganda ustamaning oshishi: κ·max(0, 1 − I/I*). |
| `base_demand_per_agent` | agent | 100 | birlik/kun | 0 – 1e+09 | scenario_assumption | Agentning bazaviy kunlik talabi. Haqiqiy savdo hajmi emas: faqat simulyatsiya masshtabi. |
| `demand_dispersion_sd` | agent | 0.3 | log | 0 – 2 | scenario_assumption | Agentlar talab ulushi tarqoqligi. |
| `demand_noise_sd` | agent | 0.1 | log | 0 – 2 | scenario_assumption | Kunlik talab shovqini. |
| `logit_price_sensitivity` | model | 5 | 1/log-narx | 0 – 100 | scenario_assumption | Logit tanlovda nisbiy narxga sezgirlik (faqat logit talab modelida). |
| `inventory_cover_days` | agent | 7 | kun | 0.5 – 120 | scenario_assumption | Maqsadli zaxira: necha kunlik kutilgan talab. |
| `replenishment_capacity` | agent | 1.5 | × kunlik talab | 0 – 100 | scenario_assumption | Kunlik to‘ldirish quvvati (taklif indeksi shu quvvatni o‘zgartiradi). |

## Evaluation mechanisms (`mechanisms.py`)

These are behaviours a detector could mistake for coordination, and observation defects:
- **Behaviour:** independent cost jumps, promotions (optionally with synchronized endings), price leadership,
  coordination episodes.
- **Observation model:** missing observations (sparse and in blocks), product mismatch (another pack under the same
  key), contaminated records (unit errors), and how much ownership is disclosed to the detectors.

Each mechanism writes truth events with the classification a correct analysis should reach. Promotions write both
moves a calendar makes at once: the start (a cut, `promotion_start`) and the end (a rise, `promotion_end`), each
`promotion_effect` for 7 days. Contaminated records write one event per day and product naming every agent whose
record carries the unit error (`contaminated_records`, `data_quality`), drawn from the same random stream as the
observations. Each covers that day and the next 7: a wrong value enters the day-on-day changes of its day and the
next, and the week-on-week changes of its week and the next. The truth table
(`sim.truth_events`, PostgreSQL) is append-only and written in the transaction that marks the run succeeded. Only the
evaluation service reads it; `tests/simulation/test_truth_boundary.py` fails if a detector module imports it.

## Randomness and reproducibility (`seeds.py`)

- Each model component draws from its own `numpy.random.SeedSequence` child. The child's spawn key is the first four
  bytes of sha256 of the component name; an import-time check refuses collisions.
- Adding a shock or a mechanism never shifts another component's draws.
- Baseline and scenario are simulated in one engine call. Every daily draw is made once and broadcast to both
  (common random numbers).
- Run-level streams (population, mechanism plans) do not depend on the replicate: every replicate simulates the same
  virtual market and the same planned events. Replicate-level streams (factors, prices, demand) differ.
- The same seed, spec, parameter set and engine version give identical output (tested with hashes in
  `tests/simulation/test_engine.py`). Changing how stream keys are derived bumps `ENGINE_VERSION`.
- Detector development and test splits derive scenario seeds from disjoint spawn keys (`split_seed`).

## Storage (`artifacts.py`)

One immutable DuckDB file per run variant, stored in the content-addressed object store with its sha256:

| Table | Contents |
|---|---|
| `meta.run` | Run id, role, engine version, seed, spec, parameters, mechanisms, data class |
| `obs.entities` | The virtual agents in the `obs.entities` shape (`entity_type virtual_agent`, `real_identity false`; owner only where disclosed) |
| `obs.price_observations` | Simulated observations after the observation model (`data_class simulation_output`, `dataset_id sim:<run>:r<replicate>`); observation replicates only |
| `sim.product_day` | Per replicate, product and day: price mean, sales-weighted mean and percentiles; quantities; expenditure; cost components; inventory; price changes |
| `sim.region_day` | Per replicate, product, region and day |
| `sim.impact_region_day` | Paired scenario runs only: the consumer impact inputs (see [IMPACT_AND_SCENARIOS.md](IMPACT_AND_SCENARIOS.md)) |
| `sim.factor_day`, `sim.wholesale_day`, `sim.checks` | External factor paths, wholesale paths, invariant checks |

Every result route reads the stored artefact; nothing is recomputed from the model. A number is therefore
reproducible from the stored file and its sha256.

## Intervals

Run results show the mean across replicates and the 2.5th–97.5th percentile across replicates. This is Monte Carlo
noise only: parameters are fixed within a run. The band is labelled "95% oraliq (Monte-Karlo)" only with at least
40 replicates (`MIN_REPLICATES_95`); otherwise it is labelled "N replikatsiya oralig‘i".
