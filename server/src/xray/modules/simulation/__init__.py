"""Market simulation laboratory (directive 04: market_digital_twin, simulation_calibration_and_validation,
cartel_screening_and_detector_validation, consumer_impact_engine).

  parameters.py   versioned parameter registry with identifiability (sim.parameter_sets)
  units.py        shock targets, their allowed units, channels and the causal dependency graph
  validation.py   ScenarioSpecV1 validation report (units, channels, double counting, ranges, assumptions)
  mechanisms.py   evaluation mechanisms (observation model, behaviour) kept module-local until the contract has them
  seeds.py        numpy SeedSequence streams per component (common random numbers)
  population.py   virtual owners and branches (V-0001...), strategies, heterogeneity
  plan.py         compiles a spec into per-variant shock arrays and the mechanism plan (with the truth events)
  engine.py       the vectorised daily engine (variants x agents x products), paired baseline and scenario
  artifacts.py    immutable DuckDB artefacts of a run in the object store, with sha256
  runs.py         run lifecycle in PostgreSQL (sim.runs), progress, cancellation
  impact.py       consumer impact from stored run outputs
  results.py      AnalyticResult tables over a run artefact
  evaluation/     detector evaluation: truth store (the only reader of sim.truth_events), pipeline, metrics
  calibration/    method of simulated moments against observed aggregates
  router.py, jobs.py, cli.py
"""
