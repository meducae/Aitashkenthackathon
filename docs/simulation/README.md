# Simulation lab and cartel screens

The computational part of *Narxlar skriningi*: a calibrated virtual market (digital twin), the production cartel
screens and their signals, the evaluation of those screens on the virtual market, consumer impact, and the
conditional price scenario of directive 06.

| Document | Contents |
|---|---|
| [MODEL.md](MODEL.md) | Agents, daily schedule, causal graph, shock units, the parameter registry, mechanisms, randomness, storage, intervals |
| [CALIBRATION.md](CALIBRATION.md) | Observed targets, independent windows, the district cost level and the CV check, validation statuses, parameter sets |
| [DETECTORS_AND_EVALUATION.md](DETECTORS_AND_EVALUATION.md) | Screens, screening runs, signals and triage; detector evaluation and its metrics |
| [IMPACT_AND_SCENARIOS.md](IMPACT_AND_SCENARIOS.md) | Consumer impact, the one-month conditional price scenario, the calibrated sugar showcase |
| [BENCHMARK.md](BENCHMARK.md) | The measured 300 agents × 30 products × 730 days run |

## Data classes

| Output | Class |
|---|---|
| Simulation runs, observations, impact, the scenario's computed columns | `simulation_output` |
| Calibration estimates and parameter sets | `estimated_parameters` (from observed classes only) |
| Detector evaluation metrics | Synthetic: behaviour on simulated data, never real-world accuracy |
| Screens and signals | The class of the screened dataset, never mixed in a group, control or baseline |

The organizer registry is `synthetic_evaluation`: it is never a calibration target and is never called market or
retail prices.

## Routes (`/api/v1`)

| Route | Permission |
|---|---|
| `POST /simulation/scenarios`, `POST /simulation/scenarios/{id}/validate`, `POST /simulation/runs`, `POST /simulation/runs/{id}/cancel` (owner only) | `simulation.run` |
| `GET /simulation/scenarios`, `GET /simulation/scenarios/{id}` | `market.read` |
| `GET /simulation/runs` (filters include `evaluation`, `showcase`; `calibrated=true` and `showcase` list only runs whose calibration is admissible on the current snapshot, `include_history=true` adds the rest, each with `calibration_admissibility`), `GET /simulation/runs/{id}` | `market.read` |
| `GET /simulation/runs/{id}/results`, `/paths`, `/observations`, `/agents`, `/cards`, `/consumer-impact` | `market.read` |
| `POST /simulation/compare` | `market.read` |
| `GET /simulation/parameters` (the registry defaults and «Joriy kalibrlangan hisob yo‘q» when the active set's calibration is not admissible; CALIBRATION.md) | `market.read` |
| `POST /simulation/price-scenario` | `market.read` |
| `POST /detector-evaluations`, `POST /calibration/runs` | `simulation.run` |
| `GET /detector-evaluations[/{id}]`, `GET /calibration/runs[/{id}]` | `market.read` |
| `GET /analysis/synchronization`, `/residual-correlation`, `/parallel-movements`, `/retail-synchronization` | `signals.read` |
| `POST /screening/runs` | `screening.run` |
| `GET /screening/runs[/{id}]`, `GET /signals[/{id}]` | `signals.read` |
| `POST /signals/{id}/triage` | `signals.triage` |

Jobs (run by `uv run xray worker`): `simulation.run`, `simulation.calibration`, `simulation.detector_evaluation`,
`screening.run`.

## Commands

```sh
cd server
uv run pytest -q tests/simulation tests/screening/signals
uv run python -m xray.modules.simulation.showcase --user <username> [--activate]
uv run python -m xray.modules.simulation.benchmark [--detectors all] [--out FILE.json]
```

## Limitations

- **The model is a stylised market**, calibrated to aggregates. Monthly SIAT categories, district averages and CBU
  rates cannot identify seller-level behaviour. The daily price-change frequency of a seller, markups, markup and
  purchase-cost dispersion, menu costs and adjustment speeds stay scenario assumptions with that label. The district
  cost level is estimated, but a district's category-specific deviations are not modelled. The cross-district CV is
  reported against the calibrated model, not fitted.
- **Exchange calibration waits for data.** The 2024 uzex.uz rows are quarantined (README decision 13). The exchange
  target and the showcase stress need the open-window archive to accumulate.
- **Inflation is a proxy.** The monthly growth target comes from Tashkent food categories, not the CPI. On short
  windows its validation is low power, shown as "tasdiqlandi (kuchsiz test)".
- **Intervals are Monte Carlo only.** Parameter uncertainty is not propagated into run intervals. Each estimate's
  interval is stored with its record.
- **Detector evaluation is synthetic.** Its precision and recall describe behaviour on the virtual market under the
  planned mechanisms. They are not real-world detection rates.
- **Consumer impact is simulated.** It is excess expenditure under the scenario's assumptions, never damage or an
  overcharge.
- **The conditional price scenario** is a one-month what-if with full pass-through. It is not a forecast and not the
  agent model.
- **Signals are leads.** A flagged pair, group or repetition is a statistical pattern for an analyst to review, not
  evidence of an agreement.

## Next stage

Not built; each is named here so that nothing reads as finished.
- **Promotion, availability and substitution shocks.** A scenario takes the twelve shock targets of `ScenarioSpecV1`
  (`server/src/xray/contracts/simulation.py`); these three are not among them.
- **Market DNA in the engine.** The engine does not read the `market_dna` profiles. Its behaviour comes from the
  calibrated set and stated assumptions.
- **Per-district `/paths`.** `/paths` has one path per product. Per-district paths exist only in `/results`, as the
  `region_paths` table for the virtual districts V-1..V-11.
- **A per-period detector-response time axis.** The evaluation measures each matched event's detection delay
  (`detection_delay_days`), not detector response by period.
- **More detector evaluation on the server:** a development-split evaluation, a robustness sweep and the harder
  mechanisms (DETECTORS_AND_EVALUATION.md, "Measured results").
- **The exchange target** (`exchange_daily_moves`), once the open-window archive holds the 30 moves it needs.
